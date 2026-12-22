# Deployment notes from our first live run

These are lab notes, not a polished production guide. Our setup was constrained: a shared Ubuntu GPU server with no outbound internet, no sudo/passwordless sudo and no Docker permission for our user. We used it anyway to get an honest end-to-end path; if you control a normal GPU machine, prefer the official native-quantized stacks.

## 1. What actually runs in this repo

`scripts/serve_inkling.py` is a **functional reference gateway** around the public HF checkpoint using Hugging Face Transformers. It is deliberately localhost-only and dependency-light. It is not an official Thinking Machines server and not performance-optimized.

Needed runtime packages on the GPU host: Python ≥3.10 with torch+CUDA, Transformers with `inkling2_loop` support (we used 5.24.1), accelerate, tokenizers, tiktoken, Pillow, fastapi, uvicorn. Our project-local dependency directory was outside the repo because of its size; the code imports ordinary packages from the active Python environment.

Environment variables used by the script:

```bash
export INKLING_MODEL=/models/Inkling-2-Mini          # directory with config.json + weights + tokenizer files
export INKLING_MAX_MEMORY="27GiB,26GiB,26GiB,25GiB"  # optional per-GPU caps, CUDA_VISIBLE_DEVICES selects cards
python scripts/serve_inkling.py --host 127.0.0.1 --port 18080
```

Workstation:

```powershell
ssh -N -L 18080:127.0.0.1:18080 your-gpu-host
python scripts/smoke_gateway.py --base-url http://127.0.0.1:18080 --out evidence/gateway_smoke.json
```

## 2. Checkpoint files

From <https://huggingface.co/thinkingmachines/Inkling-2-Mini> (public, non-gated):

- `model-00001-of-00001.safetensors` — 19,526,019,168 bytes
- `mtp.safetensors` — optional DSpark drafter (~636MB); not used by our Transformers gateway
- `config.json`, `generation_config.json`, `hf_quant_config.json`, `model.safetensors.index.json`
- `tokenizer.json` (~26MB), `tiktoken/tokenizer.model`, `tokenizer_config.json`, `special_tokens_map.json`
- `processor_config.json`, `chat_template.jinja`
- plus `preprocessor_config.json` compatibility copy: the fetched HF repo exposed `image_processor` nested inside `processor_config.json`; Transformers 5.24's `AutoProcessor` looked for `preprocessor_config.json`. We wrote the nested `image_processor` object to that file locally. Newer versions may handle this natively; document what your runtime requires.

The model is mixed NVFP4/MXFP8 in the public checkpoint. Do not commit weights here.

## 3. Why our Python path was slow / noncanonical

- The host only had Python 3.10 packages and an old Transformers. The official vLLM/SGLang builds we inspected wanted Python ≥3.11 and/or Docker images; Docker was inaccessible and the host had no outbound network. We staged Linux wheels from a workstation and installed dependencies into a project-local directory.
- Transformers 5.24.1's Inkling implementation declared Python ≥3.11; we added project-local compatibility shims for Python 3.10 (`typing` attributes/backports). This is a hack for our constrained host, not recommended upstream usage. It did import `Inkling2LoopForConditionalGeneration`, load the public checkpoint and generate coherent text.
- Transformers converts the packed expert weights to BF16 at load (our estimate ~53GB of weights) instead of running native NVFP4/MXFP8. Four shared H20-3e cards had enough leftover memory when capped around 27/26/26/25GiB; one card with ~20GB would not hold this dequantized path.
- `causal_conv1d` was missing, so the code fell back to reference PyTorch convolution. All timings in our results (roughly 4–5 token/s) reflect this slow shared reference path. They say nothing about Inkling's official speed or energy claims.
- We observed `reasoning_effort="none"` still producing `<|content_thinking|>` scratchpad text before `<|content_text|>`. Our agent must budget enough generation tokens for that channel or use a runtime/chat-template mode that truly suppresses it. Short caps caused the invalid-JSON results in Pilot 01.

## 4. Recommended paths for others

For real work / performance tests use Thinking Machines' official recommendations:

- vLLM nightly recipe: <https://recipes.vllm.ai/thinkingmachines/Inkling-2-Mini>
- SGLang day-zero cookbook: <https://docs.sglang.io/cookbook/autoregressive/ThinkingMachines/Inkling-2-Mini>
- llama.cpp / Unsloth GGUF quantized variants for local inference; Ollama on Apple Silicon ≥32GB; DGX Spark for native NVFP4.

The agent harness/Runner only needs an HTTP `/generate` endpoint; swapping our slow reference gateway for a native-quantized server does not require changing the memory experiment.

## 5. Process hygiene / safety

- The gateway has **no authentication** and binds loopback only. Do not expose it directly to a LAN/WAN. Use SSH port forwarding or put it behind your own authenticated gateway.
- On a shared GPU host, check free VRAM/utilization before launching, cap `max_memory`, monitor other workloads, and stop only your own processes.
- A persistent gateway holds GPU memory while idle; on our shared host we kept it alive for interactive experiments and can stop it when finished. (`pkill -f scripts/serve_inkling.py` only within your own account and after confirming PIDs; never kill other users' jobs.)
- The local model endpoint does not make data-leak risk zero. Our job data is synthetic; real company bills/SWMs are sensitive. Add authentication, disk encryption, log retention rules and network egress controls before any non-toy use.

