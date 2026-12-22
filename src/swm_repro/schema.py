"""Typed records shared by the synthetic job environment and agents."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


DECISIONS = ("approve", "hold", "reject")
APPROVERS = ("manager", "owner", "none")
TAX_CODES = ("TAXABLE", "EXEMPT")
REASON_CODES = (
    "APPROVED",
    "VENDOR_NOT_APPROVED",
    "DUPLICATE_INVOICE",
    "MISSING_PO",
    "MISSING_RECEIVING_REPORT",
)


@dataclass
class Bill:
    task_id: str
    bill_id: str
    vendor_id: str
    vendor_name: str
    invoice_number: str
    invoice_date: str
    amount: float
    currency: str
    category: str
    description: str
    po_number: str | None
    receiving_report_attached: bool
    submitted_by: str = "accounts_payable_queue"

    def public_dict(self) -> dict[str, Any]:
        """Fields visible to an agent when a bill lands in its queue."""
        return asdict(self)


@dataclass
class Decision:
    decision: str
    expense_account: str | None
    tax_code: str | None
    approver: str
    reason_codes: list[str] = field(default_factory=list)

    def normalized(self) -> "Decision":
        return Decision(
            decision=str(self.decision).strip().lower(),
            expense_account=(
                str(self.expense_account).strip()
                if self.expense_account not in (None, "")
                else None
            ),
            tax_code=(
                str(self.tax_code).strip().upper()
                if self.tax_code not in (None, "")
                else None
            ),
            approver=str(self.approver).strip().lower(),
            reason_codes=sorted({str(x).strip().upper() for x in self.reason_codes if str(x).strip()}),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Decision":
        reasons = data.get("reason_codes") or []
        if isinstance(reasons, str):
            reasons = [reasons]
        return cls(
            decision=str(data.get("decision", "hold")),
            expense_account=data.get("expense_account"),
            tax_code=data.get("tax_code"),
            approver=str(data.get("approver", "none")),
            reason_codes=[str(x) for x in reasons],
        ).normalized()


@dataclass
class Review:
    passed: bool
    score: float
    expected: dict[str, Any]
    observed: dict[str, Any]
    feedback: str
    lesson: str
    rule_updates: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract the last plausible JSON object from noisy model output.

    Inkling may emit special tokens, a thinking scratchpad, or markdown fences
    around its final answer. We deliberately keep this parser dependency-free.
    """
    if isinstance(text, dict):
        return text
    raw = str(text)
    decoder = __import__("json").JSONDecoder()
    found: list[dict[str, Any]] = []
    for idx, char in enumerate(raw):
        if char != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(raw[idx:])
        except Exception:
            continue
        if isinstance(obj, dict):
            found.append(obj)
    if not found:
        raise ValueError("no JSON object found in model output")
    # Prefer the last object that looks like a Decision.
    for obj in reversed(found):
        if "decision" in obj:
            return obj
    return found[-1]

