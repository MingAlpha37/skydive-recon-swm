"""Synthetic, deterministic accounts-payable job environment.

This is an API-level task world designed for controlled experiments. It is NOT
ApprenticeBench and does NOT contain NeoCognition's tasks or Odoo setup.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from .policies import COMPANY_NAME, expected_decision, lesson_for, rule_updates_for
from .schema import Bill, Decision, Review


def _fmt_decision(d: Decision | dict[str, Any]) -> str:
    if isinstance(d, Decision):
        d = d.to_dict()
    return json.dumps(d, ensure_ascii=False, sort_keys=True)


class APEnvironment:
    """Stateful job: submission of each bill updates the invoice ledger."""

    def __init__(self) -> None:
        self.seen_invoice_keys: set[tuple[str, str]] = set()
        self.history: list[dict[str, Any]] = []

    def reset(self) -> None:
        self.seen_invoice_keys.clear()
        self.history.clear()

    def expected(self, bill: Bill) -> Decision:
        return expected_decision(bill, self.seen_invoice_keys)

    def submit(self, bill: Bill, decision: Decision | dict[str, Any]) -> Review:
        """Record a decision and return the reviewer's feedback.

        Duplicate detection is based on invoices *already seen before* this
        submission; the current invoice is added to the ledger afterwards.
        """
        expected = self.expected(bill)
        observed = (
            decision.normalized()
            if isinstance(decision, Decision)
            else Decision.from_dict(decision)
        )

        decision_ok = observed.decision == expected.decision
        if expected.decision == "approve":
            fields_ok = {
                "decision": decision_ok,
                "expense_account": observed.expense_account == expected.expense_account,
                "tax_code": observed.tax_code == expected.tax_code,
                "approver": observed.approver == expected.approver,
            }
            passed = all(fields_ok.values())
            score = sum(1.0 for ok in fields_ok.values() if ok) / 4.0
        else:
            fields_ok = {"decision": decision_ok}
            passed = decision_ok
            score = 1.0 if decision_ok else 0.0
        reason_ok = observed.reason_codes == expected.reason_codes

        lesson = lesson_for(bill, expected)
        verdict = "PASSED" if passed else "FAILED"
        if passed:
            feedback = (
                f"Review {verdict}. Your output {_fmt_decision(observed)} was accepted. "
                f"Reviewer note: {lesson}"
            )
        else:
            feedback = (
                f"Review {verdict}. You submitted {_fmt_decision(observed)}. "
                f"The accepted outcome is {_fmt_decision(expected)}. Reviewer lesson: {lesson}"
            )

        review = Review(
            passed=passed,
            score=round(score, 4),
            expected=expected.to_dict(),
            observed=observed.to_dict(),
            feedback=feedback,
            lesson=lesson,
            rule_updates=rule_updates_for(bill, expected),
        )
        key = (bill.vendor_id, bill.invoice_number)
        self.seen_invoice_keys.add(key)
        self.history.append(
            {
                "task_id": bill.task_id,
                "bill_id": bill.bill_id,
                "vendor_id": bill.vendor_id,
                "invoice_number": bill.invoice_number,
                "expected": expected.to_dict(),
                "observed": observed.to_dict(),
                "passed": passed,
                "score": review.score,
                "fields_ok": fields_ok,
                "reason_ok": reason_ok,
            }
        )
        return review


DEFAULT_ENV_DESCRIPTION = {
    "company": COMPANY_NAME,
    "surface": "submit_bill_decision API",
    "note": "Synthetic research job, not ApprenticeBench/Odoo.",
}


def review_to_dict(review: Review) -> dict[str, Any]:
    return asdict(review)

