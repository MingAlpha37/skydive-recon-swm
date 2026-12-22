"""Agent methods used in the SWM-like experiment."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .backends import Completion, ModelBackend
from .memory import NotesMemory, SWMStore, SkillRun
from .policies import PUBLIC_HANDBOOK
from .schema import Bill, Decision, Review, extract_json_object
from .skills import execute_program_skill

METHODS = ("raw", "notes", "swm_assist", "swm_program")


@dataclass
class AgentResult:
    task_id: str
    method: str
    decision: Decision
    valid_json: bool
    used_model: bool
    latency_s: float
    prompt_chars: int
    output_text: str
    skill_run: dict[str, Any] | None = None
    generation: dict[str, Any] | None = None


def _bill_json(bill: Bill) -> str:
    return json.dumps(bill.public_dict(), ensure_ascii=False, sort_keys=True)


class Agent:
    def __init__(self, method: str, backend: ModelBackend, memory_root: str | Path, notes_max_chars: int = 8000) -> None:
        if method not in METHODS:
            raise ValueError(f"Unknown method {method!r}; choose from {METHODS}")
        self.method = method
        self.backend = backend
        self.memory_root = Path(memory_root)
        self.memory_root.mkdir(parents=True, exist_ok=True)
        self.notes: NotesMemory | None = None
        self.swm: SWMStore | None = None
        if method == "notes":
            self.notes = NotesMemory(self.memory_root / "memory_notes.md", max_chars=notes_max_chars)
        elif method in {"swm_assist", "swm_program"}:
            self.swm = SWMStore(self.memory_root / "swm_store")

    # ------------------------------------------------------------------
    # Prompt construction
    # ------------------------------------------------------------------
    def _prompt_model(self, bill: Bill) -> str:
        if self.method == "raw":
            memory = "No persistent memory. Decide from the starter handbook and the bill alone."
        elif self.method == "notes":
            assert self.notes is not None
            memory = (
                "\n\nAPPRENTICE MEMORY NOTES (unstructured Markdown from earlier tasks; may contain useful rules and prior invoices):\n"
                + self.notes.context_for(bill)
            )
        elif self.method in {"swm_assist", "swm_program"}:
            assert self.swm is not None
            memory = (
                "\n\nYou are assisted by a SYMBOLIC WORLD MODEL built from apprentice reviews. "
                "Use the structured rules and ledger below exactly:\n"
                + self.swm.context_for(bill)
            )
        else:
            raise AssertionError(self.method)
        return (
            PUBLIC_HANDBOOK
            + memory
            + "\n\nNow process this bill. Return ONLY the JSON decision object.\nBILL_JSON:\n"
            + _bill_json(bill)
            + "\n"
        )

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------
    def _call_model(self, prompt: str, *, max_new_tokens: int, reasoning_effort: str) -> tuple[Decision, bool, Completion]:
        completion = self.backend.generate(
            prompt, max_new_tokens=max_new_tokens, reasoning_effort=reasoning_effort
        )
        try:
            obj = extract_json_object(completion.text)
            decision = Decision.from_dict(obj)
            valid = decision.decision in {"approve", "hold", "reject"}
        except Exception:
            decision = Decision("hold", None, None, "none", [])
            valid = False
        return decision, valid, completion

    def solve(
        self, bill: Bill, *, max_new_tokens: int = 160, reasoning_effort: str = "none"
    ) -> AgentResult:
        start = time.time()
        skill_run: SkillRun | None = None
        if self.method == "swm_program":
            assert self.swm is not None
            skill_run = execute_program_skill(bill, self.swm)
            if skill_run.handled and skill_run.output is not None:
                decision = Decision.from_dict(skill_run.output)
                return AgentResult(
                    task_id=bill.task_id,
                    method=self.method,
                    decision=decision,
                    valid_json=True,
                    used_model=False,
                    latency_s=time.time() - start,
                    prompt_chars=0,
                    output_text=json.dumps(skill_run.output, ensure_ascii=False),
                    skill_run=asdict(skill_run),
                )
        prompt = self._prompt_model(bill)
        decision, valid, completion = self._call_model(
            prompt, max_new_tokens=max_new_tokens, reasoning_effort=reasoning_effort
        )
        return AgentResult(
            task_id=bill.task_id,
            method=self.method,
            decision=decision,
            valid_json=valid,
            used_model=True,
            latency_s=time.time() - start,
            prompt_chars=len(prompt),
            output_text=completion.text,
            skill_run=asdict(skill_run) if skill_run else None,
            generation=completion.raw,
        )

    # ------------------------------------------------------------------
    # Learning from apprentice reviews only
    # ------------------------------------------------------------------
    def observe(self, bill: Bill, review: Review) -> None:
        if self.method == "notes":
            assert self.notes is not None
            self.notes.observe(bill, review)
        elif self.method in {"swm_assist", "swm_program"}:
            assert self.swm is not None
            self.swm.observe(bill, review)
        # raw learns nothing across tasks

    def memory_stats(self) -> dict[str, Any]:
        if self.notes is not None:
            return {"kind": "notes", **self.notes.stats()}
        if self.swm is not None:
            return {"kind": "swm_like", **self.swm.stats()}
        return {"kind": "none"}

