"""Command-line entry point for the SWM-like reproduction harness."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import METHODS
from .dataset import build_tasks, write_dataset
from .runner import run_experiment


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="swm-repro", description="Unofficial SWM-like reproduction harness")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run apprentice -> expert comparison")
    p_run.add_argument("--backend", choices=["mock", "inkling"], default="mock")
    p_run.add_argument("--base-url", default="http://127.0.0.1:18080")
    p_run.add_argument("--methods", nargs="+", choices=list(METHODS), default=list(METHODS))
    p_run.add_argument("--out", default="runs/pilot")
    p_run.add_argument("--max-new-tokens", type=int, default=160)
    p_run.add_argument("--effort", default="none")
    p_run.add_argument("--notes-max-chars", type=int, default=8000)
    p_run.add_argument("--apprentice-mode", choices=["solve", "oracle-seed"], default="solve",
                       help="solve=full apprentice inference; oracle-seed=execution-only pilot with memory compiled from oracle reviews (disclose in results)")
    p_run.add_argument("--expert-ids", default="", help="optional comma-separated subset of expert task ids, e.g. exp-001,exp-022")

    p_data = sub.add_parser("dataset", help="write deterministic synthetic dataset")
    p_data.add_argument("--out", default="apprentice_expert.json")

    p_stat = sub.add_parser("stats", help="print dataset label counts")

    args = parser.parse_args(argv)
    if args.command == "dataset":
        write_dataset(args.out)
        print(f"Wrote {args.out}")
        return 0
    if args.command == "stats":
        data = build_tasks()
        for phase, items in data.items():
            counts: dict[str, int] = {}
            for item in items:
                d = item["expected"]
                key = "/".join(d["reason_codes"])
                counts[key] = counts.get(key, 0) + 1
            print(phase, len(items), json.dumps(counts, sort_keys=True))
        return 0
    if args.command == "run":
        summary = run_experiment(
            backend_name=args.backend,
            base_url=args.base_url,
            methods=args.methods,
            out_dir=args.out,
            max_new_tokens=args.max_new_tokens,
            reasoning_effort=args.effort,
            notes_max_chars=args.notes_max_chars,
            apprentice_mode=args.apprentice_mode,
            expert_ids=[x.strip() for x in args.expert_ids.split(",") if x.strip()] or None,
        )
        print(json.dumps({k: v["expert"] for k, v in summary["summaries"].items()}, ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
