"""Persistent memory baselines:

* NotesMemory: free-text Markdown notes that accumulate every reviewer lesson.
* SWMStore: a tiny SWM-like external symbolic store with a software map,
  typed business knowledge, a processed-invoice ledger and executable skills.

Both receive the same apprentice reviews. They differ in representation and
in whether knowledge can be executed as typed, auditable skills.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .schema import Bill, Review


class NotesMemory:
    """Free-text notes baseline, a Markdown file that only grows."""

    def __init__(self, path: str | Path, max_chars: int = 8000) -> None:
        self.path = Path(path)
        self.max_chars = max_chars
        self.entries: list[str] = []
        if self.path.exists():
            self.path.unlink()

    def observe(self, bill: Bill, review: Review) -> None:
        e = review.expected
        entry = (
            f"- [{bill.task_id}] {bill.vendor_id} {bill.vendor_name} / {bill.invoice_number} "
            f"${bill.amount:.2f} {bill.category}; PO={bill.po_number}; receiving={bill.receiving_report_attached}. "
            f"Review accepted outcome: decision={e.get('decision')} account={e.get('expense_account')} "
            f"tax={e.get('tax_code')} approver={e.get('approver')} reasons={e.get('reason_codes')}. "
            f"Lesson: {review.lesson}"
        )
        self.entries.append(entry)
        self._flush()

    def _flush(self) -> None:
        text = "# Apprentice memory notes\n\n" + "\n".join(self.entries) + "\n"
        self.path.write_text(text, encoding="utf-8")

    def context_for(self, bill: Bill | None = None) -> str:
        # Notes have no schema and cannot be selectively retrieved reliably:
        # we return the most recent notes that fit a character budget.
        text = "# Apprentice memory notes\n\n" + "\n".join(self.entries) + "\n"
        if len(text) <= self.max_chars:
            return text
        return "# Apprentice memory notes (truncated oldest first)\n\n" + text[-self.max_chars :]

    def stats(self) -> dict[str, Any]:
        text = self.context_for()
        return {"entries": len(self.entries), "chars": len(text), "estimated_tokens": len(text) // 4}


def _empty_knowledge() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "vendors": {},
        "categories": {},
        "approval": {},
        "po": {},
        "receiving": {},
        "duplicate": {},
        "priority": [],
    }


@dataclass
class SkillRun:
    skill: str
    task_id: str
    handled: bool
    applied_rules: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    output: dict[str, Any] | None = None


class SWMStore:
    """A deliberately small symbolic world model.

    Persisted artifacts:
      map.json        environment/software map (fields, actions, observations)
      knowledge.json  typed business rules compiled from apprentice reviews
      ledger.json     invoices seen so far (keyed vendor_id + invoice_number)
      skills.json     registry/results of executable skills
      episodes.jsonl  provenance for every observation/update
    """

    def __init__(self, root: str | Path, clear: bool = True) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        if clear:
            for name in ("map.json", "knowledge.json", "ledger.json", "skills.json", "episodes.jsonl"):
                p = self.root / name
                if p.exists():
                    p.unlink()
        self.map: dict[str, Any] = {
            "environment": "Northstar HVAC Supply synthetic AP job",
            "surface": "submit_bill_decision",
            "agent_egocentric_view": {
                "input_bill_fields": [
                    "vendor_id/vendor_name",
                    "invoice_number/invoice_date",
                    "amount/currency",
                    "category/description",
                    "po_number",
                    "receiving_report_attached",
                ],
                "actions": ["submit_decision(bill, decision_json)"],
                "observation": "apprentice: Review(passed, expected, feedback, lesson); expert: score after freeze",
                "known_account_codes": [
                    "6100_OFFICE",
                    "6200_SOFTWARE",
                    "6300_UTILITIES",
                    "6400_REPAIRS",
                    "6500_EQUIPMENT",
                    "6600_FREIGHT",
                ],
            },
            "learned_interface_notes": [],
        }
        self.knowledge: dict[str, Any] = _empty_knowledge()
        self.ledger: dict[str, dict[str, Any]] = {}
        self.skills: dict[str, Any] = {
            "registry": {
                "process_bill_v1": {
                    "kind": "programmatic skill",
                    "entrypoint": "swm_repro.skills:process_bill_v1",
                    "requires": ["knowledge", "ledger"],
                    "description": "Apply learned vendor/duplicate/PO/receiving/account/tax/approval rules; abstain on missing knowledge.",
                }
            },
            "runs": [],
        }
        self.episodes: list[dict[str, Any]] = []

    @staticmethod
    def key(bill: Bill | dict[str, Any]) -> str:
        if isinstance(bill, Bill):
            return f"{bill.vendor_id}/{bill.invoice_number}"
        return f"{bill['vendor_id']}/{bill['invoice_number']}"

    @property
    def knowledge_path(self) -> Path:
        return self.root / "knowledge.json"

    def observe(self, bill: Bill, review: Review) -> dict[str, Any]:
        """Consolidate reviewer feedback into typed knowledge + ledger."""
        applied: list[str] = []
        for upd in review.rule_updates:
            kind = upd.get("kind")
            if kind == "vendor_status":
                self.knowledge["vendors"][upd["vendor_id"]] = bool(upd["approved"])
                applied.append(f"vendor_status:{upd['vendor_id']}={upd['approved']}")
            elif kind == "category_account":
                entry = self.knowledge["categories"].setdefault(upd["category"], {})
                entry["account"] = upd["account"]
                applied.append(f"category_account:{upd['category']}={upd['account']}")
            elif kind == "category_tax":
                entry = self.knowledge["categories"].setdefault(upd["category"], {})
                entry["tax_code"] = upd["tax_code"]
                applied.append(f"category_tax:{upd['category']}={upd['tax_code']}")
            elif kind == "approval_tier":
                self.knowledge["approval"] = {
                    "below_usd": float(upd["below"]),
                    "approver_below": "manager",
                    "approver_at_or_above": upd["approver_at_or_above"],
                }
                applied.append("approval_tier")
            elif kind == "po_requirement":
                self.knowledge["po"] = {
                    "threshold_usd": float(upd["threshold_usd"]),
                    "exempt_categories": list(upd["exempt_categories"]),
                    "decision_if_missing": upd["decision_if_missing"],
                    "reason": upd["reason"],
                }
                applied.append("po_requirement")
            elif kind == "receiving_requirement":
                self.knowledge["receiving"] = {
                    "threshold_usd": float(upd["threshold_usd"]),
                    "required_categories": list(upd["required_categories"]),
                    "not_required_categories": list(upd["not_required_categories"]),
                    "decision_if_missing": upd["decision_if_missing"],
                    "reason": upd["reason"],
                }
                applied.append("receiving_requirement")
            elif kind == "duplicate_policy":
                self.knowledge["duplicate"] = dict(upd)
                applied.append("duplicate_policy")
            elif kind == "vendor_rejection_priority":
                self.knowledge["priority"] = list(upd["before"])
                applied.append("vendor_rejection_priority")

        k = self.key(bill)
        was_seen = k in self.ledger
        self.ledger[k] = {
            "task_id": bill.task_id,
            "vendor_id": bill.vendor_id,
            "invoice_number": bill.invoice_number,
            "expected_decision": review.expected["decision"],
            "first_seen_order": self.ledger.get(k, {}).get("first_seen_order", len(self.ledger) + 1),
            "repeat_observations": self.ledger.get(k, {}).get("repeat_observations", 0) + (1 if was_seen else 0),
        }
        episode = {
            "task_id": bill.task_id,
            "bill_key": k,
            "passed": review.passed,
            "applied_updates": applied,
            "ledger_repeat": was_seen,
            "review_feedback": review.feedback,
        }
        self.episodes.append(episode)
        with (self.root / "episodes.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(episode, ensure_ascii=False) + "\n")
        self._flush()
        return episode

    def record_skill_run(self, run: SkillRun) -> None:
        self.skills["runs"].append(asdict(run))
        self._flush()

    def _flush(self) -> None:
        (self.root / "map.json").write_text(json.dumps(self.map, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.root / "knowledge.json").write_text(json.dumps(self.knowledge, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.root / "ledger.json").write_text(json.dumps(self.ledger, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.root / "skills.json").write_text(json.dumps(self.skills, ensure_ascii=False, indent=2), encoding="utf-8")

    def context_for(self, bill: Bill) -> str:
        """Select relevant symbolic facts for an LLM-assisted SWM call."""
        k = self.key(bill)
        K = self.knowledge
        lines = ["STRUCTURED SYMBOLIC WORLD MODEL (learned by apprentice; use it exactly):"]
        vendor = K["vendors"].get(bill.vendor_id)
        lines.append(
            f"- Vendor {bill.vendor_id}: "
            + ("approved" if vendor is True else "NOT approved -> reject (VENDOR_NOT_APPROVED)" if vendor is False else "unknown")
        )
        if K.get("duplicate"):
            lines.append(
                "- Duplicate rule: same vendor_id+invoice_number seen before -> reject (DUPLICATE_INVOICE), checked after vendor approval."
            )
        lines.append(f"- Current invoice key {k}: " + ("ALREADY SEEN in ledger -> duplicate." if k in self.ledger else "not previously seen in ledger."))
        cat = K["categories"].get(bill.category, {})
        lines.append(
            f"- Category {bill.category}: account={cat.get('account', 'unknown')}, tax_code={cat.get('tax_code', 'unknown')}."
        )
        if K.get("approval"):
            a = K["approval"]
            lines.append(
                f"- Approval: amount < ${a['below_usd']:.2f} -> manager; amount >= ${a['below_usd']:.2f} -> {a['approver_at_or_above']}."
            )
        if K.get("po"):
            p = K["po"]
            lines.append(
                f"- Purchase orders: amount >= ${p['threshold_usd']:.2f} requires PO number except categories {p['exempt_categories']}; if required and missing -> {p['decision_if_missing']} ({p['reason']})."
            )
        if K.get("receiving"):
            r = K["receiving"]
            lines.append(
                f"- Receiving reports: categories {r['required_categories']} at amount >= ${r['threshold_usd']:.2f} require receiving_report_attached=true; categories {r['not_required_categories']} do not require one; if required and missing -> {r['decision_if_missing']} ({r['reason']})."
            )
        if K.get("priority"):
            lines.append(f"- Vendor rejection outranks: {K['priority']}.")
        lines.append(f"- Ledger keys seen ({len(self.ledger)}): " + ", ".join(sorted(self.ledger))[:3000])
        return "\n".join(lines)

    def stats(self) -> dict[str, Any]:
        return {
            "vendor_rules": len(self.knowledge["vendors"]),
            "category_rules": len(self.knowledge["categories"]),
            "has_approval": bool(self.knowledge["approval"]),
            "has_po": bool(self.knowledge["po"]),
            "has_receiving": bool(self.knowledge["receiving"]),
            "has_duplicate": bool(self.knowledge["duplicate"]),
            "ledger_entries": len(self.ledger),
            "skill_runs": len(self.skills["runs"]),
            "episodes": len(self.episodes),
        }

