#!/usr/bin/env python3
"""Small localhost-only HTTP gateway for the bare Inkling 2 Mini model.

This file is intended to run on a Linux GPU host.
It loads the open-weight checkpoint ONCE with Transformers and exposes:
  GET  /health
  POST /generate
  POST /v1/chat/completions   (minimal OpenAI-compatible text endpoint)
  GET  /v1/models

Security/reproducibility:
* Bind to 127.0.0.1 only. Access it from your workstation with an SSH tunnel:
    ssh -N -L 18080:127.0.0.1:18080 your-gpu-host
* No API keys, no external network calls, no telemetry, no hidden state.
* This is a functional reference path (Transformers dequantizes NVFP4/MXFP8
  experts to BF16). It is NOT the official high-performance vLLM/SGLang native
  quantized serving path and must not be used for speed claims.

The server-side runtime needs: torch, transformers>=5.24 (Inkling2Loop support),
accelerate, tokenizers/tiktoken, fastapi, uvicorn, Pillow. See deploy notes.
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
import uuid
from typing import Any, Literal

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import torch
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

MODEL_ROOT = os.environ.get("INKLING_MODEL", "/models/Inkling-2-Mini")
MAX_MEMORY = os.environ.get("INKLING_MAX_MEMORY", "27GiB,26GiB,26GiB,25GiB")
MODEL_ID = "thinkingmachines/Inkling-2-Mini"

print(f"[gateway] loading processor/model from {MODEL_ROOT}", flush=True)
t0 = time.time()
from transformers import AutoModelForMultimodalLM, AutoProcessor

processor = AutoProcessor.from_pretrained(MODEL_ROOT, local_files_only=True)
max_memory = {i: x.strip() for i, x in enumerate(MAX_MEMORY.split(",")) if x.strip()}
model = AutoModelForMultimodalLM.from_pretrained(
    MODEL_ROOT, device_map="auto", max_memory=max_memory, local_files_only=True
)
LOAD_SECONDS = time.time() - t0
_LOCK = threading.Lock()
_DTYPE = str(next(model.parameters()).dtype)
print(f"[gateway] ready in {LOAD_SECONDS:.1f}s dtype={_DTYPE} max_memory={max_memory}", flush=True)

app = FastAPI(title="Inkling 2 Mini local reproduction gateway", version="0.1.0")


class GenerateRequest(BaseModel):
    prompt: str
    max_new_tokens: int = Field(default=160, ge=1, le=2048)
    reasoning_effort: str = "none"


class ChatMessage(BaseModel):
    role: str
    content: str | list[dict[str, Any]]


class ChatCompletionRequest(BaseModel):
    model: str = MODEL_ID
    messages: list[ChatMessage]
    max_tokens: int = Field(default=160, ge=1, le=2048)
    max_completion_tokens: int | None = None
    temperature: float | None = 0.0
    reasoning_effort: str = "none"
    stream: bool = False


def _gpu_mem() -> dict[str, Any]:
    out = {}
    for i in range(torch.cuda.device_count()):
        free, total = torch.cuda.mem_get_info(i)
        out[str(i)] = {"used_GiB": round((total - free) / 2**30, 2), "free_GiB": round(free / 2**30, 2)}
    return out


def _generate(prompt: str, max_new_tokens: int, reasoning_effort: str) -> dict[str, Any]:
    messages = [{"role": "user", "content": [{"type": "text", "text": prompt}]}]
    with _LOCK:
        inputs = processor.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
            reasoning_effort=reasoning_effort,
        )
        input_len = int(inputs["input_ids"].shape[-1])
        inputs = {k: (v.to(model.device) if torch.is_tensor(v) else v) for k, v in inputs.items()}
        started = time.time()
        with torch.no_grad():
            outputs = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
        gen_s = time.time() - started
    new_tokens = int(outputs.shape[-1]) - input_len
    text = processor.decode(outputs[0][input_len:], skip_special_tokens=False)
    return {
        "text": text,
        "model": MODEL_ID,
        "reasoning_effort": reasoning_effort,
        "input_tokens": input_len,
        "new_tokens": new_tokens,
        "generate_seconds": round(gen_s, 3),
        "tok_per_s": round(new_tokens / gen_s, 3) if gen_s > 0 else None,
    }


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "model": MODEL_ID,
        "model_root": MODEL_ROOT,
        "load_seconds": round(LOAD_SECONDS, 2),
        "dtype": _DTYPE,
        "note": "Bare base model gateway; no SWM, no agent tools. Functional BF16-dequantized reference path, not native quantized performance.",
        "gpus": _gpu_mem(),
    }


@app.post("/generate")
def generate(req: GenerateRequest) -> dict[str, Any]:
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")
    try:
        return _generate(req.prompt, req.max_new_tokens, req.reasoning_effort)
    except torch.cuda.OutOfMemoryError as exc:
        raise HTTPException(status_code=503, detail=f"CUDA OOM: {exc}") from exc


@app.get("/v1/models")
def models() -> dict[str, Any]:
    return {"object": "list", "data": [{"id": MODEL_ID, "object": "model", "owned_by": "thinkingmachines"}]}


@app.post("/v1/chat/completions")
def chat_completions(req: ChatCompletionRequest) -> dict[str, Any]:
    if req.stream:
        raise HTTPException(status_code=400, detail="stream=true not implemented in this minimal gateway")
    # Minimal text-only OpenAI compatibility. We deliberately reject rich/tool
    # messages rather than silently dropping them.
    parts: list[str] = []
    for msg in req.messages:
        if not isinstance(msg.content, str):
            raise HTTPException(status_code=400, detail="this minimal gateway accepts string content only")
        parts.append(f"{msg.role}: {msg.content}" if len(req.messages) > 1 else msg.content)
    prompt = "\n\n".join(parts)
    max_tokens = req.max_completion_tokens or req.max_tokens
    result = _generate(prompt, max_tokens, req.reasoning_effort)
    return {
        "id": "chatcmpl-" + uuid.uuid4().hex[:16],
        "object": "chat.completion",
        "created": int(time.time()),
        "model": MODEL_ID,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": result["text"]},
                "finish_reason": "length" if result["new_tokens"] >= max_tokens else "stop",
            }
        ],
        "usage": {"prompt_tokens": result["input_tokens"], "completion_tokens": result["new_tokens"], "total_tokens": result["input_tokens"] + result["new_tokens"]},
        "x_swm_repro": {"generate_seconds": result["generate_seconds"], "tok_per_s": result["tok_per_s"], "noncanonical_bf16_dequant_path": True},
    }


if __name__ == "__main__":
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=18080)
    args = ap.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
