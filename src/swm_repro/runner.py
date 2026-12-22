"""Experiment runner: apprentice -> freeze -> expert for each method."""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .agent import METHODS, Agent
from .backends import make_backend
from .dataset import build_tasks
from .environment import APEnvironment
from .schema import Bill, Decision


def _record(
    phase: str,
    bill: Bill,
    result: Any,
    review: Any,
    *,
    index: int,
) -> dict[str, Any]:
    rec = {
        "phase": phase,
        "index": index,
        "task_id": bill.task_id,
        "bill": bill.public_dict(),
        "expected": review.expected,
        "observed": review.observed,
        "passed": review.passed,
        "score": review.score,
        "reason_codes_ok": result.decision.reason_codes == review.expected["reason_codes"],
        "valid_json": result.valid_json,
        "used_model": result.used_model,
        "latency_s": round(result.latency_s, 4),
        "prompt_chars": result.prompt_chars,
        "skill_run": result.skill_run,
        "output_text": result.output_text[:6000],
    }
    if result.generation:
        # Gateway metadata without duplicating the full generated text.
        rec["generation"] = {k: v for k, v in result.generation.items() if k not in {"text", "output", "output_text"}}
    return rec


def _metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(records)
    if n == 0:
        return {"tasks": 0}
    passed = sum(1 for r in records if r["passed"])
    expert_gen = [r.get("generation") or {} for r in records]
    new_tokens = [int(g.get("new_tokens") or 0) for g in expert_gen]
    gen_seconds = [float(g.get("generate_seconds") or 0.0) for g in expert_gen]
    skill_handled = sum(1 for r in records if r.get("skill_run") and r["skill_run"].get("handled"))
    skill_abstained = sum(1 for r in records if r.get("skill_run") and not r["skill_run"].get("handled"))
    return {
        "tasks": n,
        "passed": passed,
        "pass_rate": round(passed / n, 4),
        "mean_partial_score": round(statistics.mean(float(r["score"]) for r in records), 4),
        "reason_code_accuracy": round(sum(1 for r in records if r["reason_codes_ok"]) / n, 4),
        "valid_json_rate": round(sum(1 for r in records if r["valid_json"]) / n, 4),
        "model_calls": sum(1 for r in records if r["used_model"]),
        "model_call_rate": round(sum(1 for r in records if r["used_model"]) / n, 4),
        "mean_prompt_chars_for_model_calls": round(
            statistics.mean([r["prompt_chars"] for r in records if r["used_model"]]), 1
        )
        if any(r["used_model"] for r in records)
        else 0,
        "total_generation_tokens_reported": sum(new_tokens),
        "total_generation_seconds_reported": round(sum(gen_seconds), 3),
        "sum_agent_latency_s": round(sum(r["latency_s"] for r in records), 3),
        "mean_agent_latency_s": round(statistics.mean(r["latency_s"] for r in records), 4),
        "swm_skill_handled": skill_handled,
        "swm_skill_abstained": skill_abstained,
    }


def run_experiment(
    *,
    backend_name: str = "mock",
    base_url: str | None = None,
    methods: list[str] | None = None,
    out_dir: str | Path = "runs/pilot",
    max_new_tokens: int = 160,
    reasoning_effort: str = "none",
    notes_max_chars: int = 8000,
    task_data: dict[str, list[dict[str, Any]]] | None = None,
    only_methods: list[str] | None = None,
    apprentice_mode: str = "solve",
    expert_ids: list[str] | None = None,
) -> dict[str, Any]:
    methods = methods or list(METHODS)
    if only_methods:
        methods = only_methods
    data = task_data or build_tasks()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    backend = make_backend(backend_name, base_url)
    run_meta = {
        "backend": backend_name,
        "base_url": base_url if backend_name != "mock" else None,
        "methods": methods,
        "max_new_tokens": max_new_tokens,
        "reasoning_effort": reasoning_effort,
        "notes_max_chars": notes_max_chars,
        "apprentice_mode": apprentice_mode,
        "expert_ids": expert_ids,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "disclaimer": "Unofficial SWM-like toy prototype. Mock backend is plumbing only. Not ApprenticeBench/Skydive reproduction.",
    }
    summaries: dict[str, Any] = {}
    for method in methods:
        mdir = out / method
        memdir = mdir / "memory"
        if memdir.exists():
            # Fresh memory for every run; keep old run directories unique per experiment.
            import shutil
            shutil.rmtree(memdir)
        memdir.mkdir(parents=True, exist_ok=True)
        agent = Agent(method, backend, memdir, notes_max_chars=notes_max_chars)
        env = APEnvironment()
        records: list[dict[str, Any]] = []
        for phase in ("apprentice", "expert"):
            for idx, item in enumerate(data[phase], start=1):
                bill = Bill(**item["bill"])
                if phase == "expert" and expert_ids and bill.task_id not in expert_ids:
                    continue
                expected_now = env.expected(bill).to_dict()
                if expected_now != item["expected"]:
                    raise AssertionError(f"dataset order/label mismatch for {bill.task_id}: {expected_now} vs {item['expected']}")
                if phase == "apprentice" and apprentice_mode == "oracle-seed":
                    # Execution-only pilot ablation: memory is compiled from
                    # oracle reviewer feedback without spending model calls on
                    # the apprenticeship. This measures memory use at expert
                    # time, NOT end-to-end learning cost or apprentice ability.
                    review = env.submit(bill, Decision.from_dict(item["expected"]))
                    if review.passed is not True:
                        raise AssertionError("oracle seeding failed")
                    agent.observe(bill, review)
                    continue
                result = agent.solve(
                    bill, max_new_tokens=max_new_tokens, reasoning_effort=reasoning_effort
                )
                review = env.submit(bill, result.decision)
                records.append(_record(phase, bill, result, review, index=idx))
                if phase == "apprentice":
                    agent.observe(bill, review)  # feedback every apprentice task
                # expert phase: pure evaluation, no observe().
        (mdir / "episodes.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
            encoding="utf-8",
        )
        summary = {
            "method": method,
            "apprentice": _metrics([r for r in records if r["phase"] == "apprentice"]),
            "apprentice_mode": apprentice_mode,
            "note": "oracle-seed is an execution-only ablation; apprentice metrics are empty/0 and do not measure model learning cost.",
            "expert": _metrics([r for r in records if r["phase"] == "expert"]),
            "memory_after_apprentice": agent.memory_stats(),
        }
        (mdir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        summaries[method] = summary
        print(
            f"[{method}] expert pass {summary['expert']['passed']}/{summary['expert']['tasks']} "
            f"({summary['expert']['pass_rate']:.1%}), model calls={summary['expert']['model_calls']}, "
            f"latency={summary['expert']['sum_agent_latency_s']:.2f}s",
            flush=True,
        )
    run_meta["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    overall = {"meta": run_meta, "summaries": summaries}
    (out / "summary.json").write_text(json.dumps(overall, ensure_ascii=False, indent=2), encoding="utf-8")
    return overall
