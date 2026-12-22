#!/usr/bin/env python3
"""Dependency-free smoke test for a running Inkling gateway.

Usage:
  python scripts/smoke_gateway.py --base-url http://127.0.0.1:18080 --out evidence/gateway_smoke.json

The gateway must already be running (run it on the GPU host and forward the
port with SSH). This script sends one short deterministic query and records
the exact response, latency metadata and health snapshot.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request
from pathlib import Path


def call(url: str, payload: dict | None = None, timeout: float = 300.0) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Accept": "application/json", **({"Content-Type": "application/json"} if data else {})},
        method="GET" if data is None else "POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:18080")
    ap.add_argument("--out", default="evidence/gateway_smoke.json")
    ap.add_argument("--prompt", default="What is 17 times 23? Answer with the number only.")
    ap.add_argument("--max-new-tokens", type=int, default=64)
    ap.add_argument("--effort", default="none")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")
    health = call(base + "/health", timeout=20)
    t0 = time.time()
    result = call(base + "/generate", {"prompt": args.prompt, "max_new_tokens": args.max_new_tokens, "reasoning_effort": args.effort})
    wall = time.time() - t0
    record = {
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "base_url": base,
        "health": health,
        "request": {"prompt": args.prompt, "max_new_tokens": args.max_new_tokens, "reasoning_effort": args.effort},
        "response": result,
        "client_wall_seconds": round(wall, 3),
        "note": "Functional BF16-dequantized Transformers gateway; not official native-quantized performance.",
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"health": health.get("status"), "new_tokens": result.get("new_tokens"), "tok_per_s": result.get("tok_per_s"), "client_wall_seconds": round(wall, 2), "output_tail": str(result.get("text", ""))[-160:]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

