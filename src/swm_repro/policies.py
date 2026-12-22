"""Ground-truth policy for the synthetic job "Northstar HVAC Supply".

This is OUR OWN toy accounts-payable job, not NeoCognition's ApprenticeBench
data or Odoo environment. It is intentionally small enough to inspect by hand.
The policy parameters below are hidden from the agents in the raw baseline;
they must be learned from apprentice reviews (or supplied to SWM by its
symbolic learner).
"""

from __future__ import annotations

from typing import Any

from .schema import Bill, Decision

COMPANY_NAME = "Northstar HVAC Supply (synthetic)"

# ---------------------------------------------------------------------------
# Hidden job policy (the "world" the SWM is supposed to learn)
# ---------------------------------------------------------------------------
APPROVED_VENDORS = {
    "V001": "Summit Office Supply",
    "V002": "Prairie Power & Light",
    "V003": "Harbor Cloud Services",
    "V004": "Keystone Facilities Maintenance",
    "V005": "Lakeshore Safety Equipment",
}

ACCOUNT_BY_CATEGORY = {
    "office_supplies": "6100_OFFICE",
    "cloud_subscription": "6200_SOFTWARE",
    "utility_electric": "6300_UTILITIES",
    "repair_labor": "6400_REPAIRS",
    "safety_equipment": "6500_EQUIPMENT",
    "freight_in": "6600_FREIGHT",
}

TAXABLE_CATEGORIES = {"office_supplies", "safety_equipment"}
EXEMPT_CATEGORIES = set(ACCOUNT_BY_CATEGORY) - TAXABLE_CATEGORIES

MANAGER_LIMIT_USD = 750.00  # < 750 manager; >= 750 owner
PO_THRESHOLD_USD = 1000.00  # >= 1000 requires PO, except utilities
PO_EXEMPT_CATEGORIES = {"utility_electric"}
RECEIVING_THRESHOLD_USD = 500.00  # >= 500 goods need receiving report
RECEIVING_REQUIRED_CATEGORIES = {"office_supplies", "safety_equipment"}

# Deliberately public to all methods: the output schema / vocabulary.
CATEGORIES = tuple(ACCOUNT_BY_CATEGORY)
ACCOUNT_CHOICES = tuple(ACCOUNT_BY_CATEGORY.values())
PUBLIC_HANDBOOK = """You are an accounts-payable assistant for Northstar HVAC Supply.
Review ONE vendor bill and return ONE JSON object with exactly these keys:
  decision: "approve" | "hold" | "reject"
  expense_account: account code from the chart of accounts when approving, else null
  tax_code: "TAXABLE" | "EXEMPT" when approving, else null
  approver: "manager" | "owner" | "none"  (none unless approving)
  reason_codes: array of codes from [APPROVED, VENDOR_NOT_APPROVED, DUPLICATE_INVOICE, MISSING_PO, MISSING_RECEIVING_REPORT]

Known item categories: office_supplies, cloud_subscription, utility_electric,
repair_labor, safety_equipment, freight_in.
Known account codes: 6100_OFFICE, 6200_SOFTWARE, 6300_UTILITIES,
6400_REPAIRS, 6500_EQUIPMENT, 6600_FREIGHT.

Company-specific rules (approved vendors, which categories are taxable, approval
thresholds, purchase-order/receiving requirements, and duplicate handling) are
not in this starter handbook. Learn them from apprentice reviews, retrieve them
from your memory, or apply them from your symbolic world model.
Return JSON only, with no prose outside the object.
""".strip()


def expected_decision(bill: Bill, seen_invoice_keys: set[tuple[str, str]]) -> Decision:
    """Deterministic ground truth including rule priority."""
    key = (bill.vendor_id, bill.invoice_number)

    if bill.vendor_id not in APPROVED_VENDORS:
        return Decision(
            decision="reject",
            expense_account=None,
            tax_code=None,
            approver="none",
            reason_codes=["VENDOR_NOT_APPROVED"],
        )
    if key in seen_invoice_keys:
        return Decision(
            decision="reject",
            expense_account=None,
            tax_code=None,
            approver="none",
            reason_codes=["DUPLICATE_INVOICE"],
        )
    if (
        bill.amount >= PO_THRESHOLD_USD
        and bill.category not in PO_EXEMPT_CATEGORIES
        and not (bill.po_number or "").strip()
    ):
        return Decision(
            decision="hold",
            expense_account=None,
            tax_code=None,
            approver="none",
            reason_codes=["MISSING_PO"],
        )
    if (
        bill.category in RECEIVING_REQUIRED_CATEGORIES
        and bill.amount >= RECEIVING_THRESHOLD_USD
        and not bill.receiving_report_attached
    ):
        return Decision(
            decision="hold",
            expense_account=None,
            tax_code=None,
            approver="none",
            reason_codes=["MISSING_RECEIVING_REPORT"],
        )

    account = ACCOUNT_BY_CATEGORY[bill.category]
    tax_code = "TAXABLE" if bill.category in TAXABLE_CATEGORIES else "EXEMPT"
    approver = "manager" if bill.amount < MANAGER_LIMIT_USD else "owner"
    return Decision(
        decision="approve",
        expense_account=account,
        tax_code=tax_code,
        approver=approver,
        reason_codes=["APPROVED"],
    )


def lesson_for(bill: Bill, expected: Decision) -> str:
    """Natural-language reviewer lesson, shared with every learning method."""
    reason = expected.reason_codes[0]
    if reason == "VENDOR_NOT_APPROVED":
        return (
            f"Vendor {bill.vendor_id} ({bill.vendor_name}) is not on Northstar's approved-vendor list. "
            "Reject bills from unapproved vendors; this rejection takes priority over document problems."
        )
    if reason == "DUPLICATE_INVOICE":
        return (
            f"Invoice {bill.vendor_id}/{bill.invoice_number} was already seen earlier in this job. "
            "Reject duplicate (vendor_id, invoice_number) pairs, even if other fields also have problems."
        )
    if reason == "MISSING_PO":
        return (
            f"This non-utility bill is ${bill.amount:.2f} and has no PO number. "
            "Northstar requires a PO for non-utility purchases of $1,000 or more; put the bill on hold if it is missing."
        )
    if reason == "MISSING_RECEIVING_REPORT":
        return (
            f"This {bill.category} bill is ${bill.amount:.2f} with no receiving report attached. "
            "Office supplies and safety equipment at $500 or more need a receiving report; hold if it is missing."
        )
    # approved
    tax = "is TAXABLE" if expected.tax_code == "TAXABLE" else "is EXEMPT from tax"
    approval = "needs manager approval" if expected.approver == "manager" else "needs owner approval"
    extra = ""
    if bill.category == "utility_electric" and bill.amount >= PO_THRESHOLD_USD:
        extra = " Utility bills are exempt from the PO requirement."
    if bill.category in {"cloud_subscription", "repair_labor", "freight_in"} and not bill.receiving_report_attached:
        extra += " Service/freight categories do not require a receiving report."
    return (
        f"{bill.category} is coded to {expected.expense_account} and {tax}. "
        f"Approved bills under ${MANAGER_LIMIT_USD:.2f} {approval.replace('needs ', 'need ')}; "
        f"${MANAGER_LIMIT_USD:.2f} or more need owner approval. This bill ({bill.amount:.2f}) {approval}."
        + extra
    )


def rule_updates_for(bill: Bill, expected: Decision) -> list[dict[str, Any]]:
    """Structured reviewer feedback consumed by the symbolic learner.

    A real SWM would extract/verify such rules with a learner. In this MVP the
    reviewer emits explicit typed updates so the experiment is deterministic.
    """
    updates: list[dict[str, Any]] = []
    reason = expected.reason_codes[0]
    updates.append(
        {
            "kind": "vendor_status",
            "vendor_id": bill.vendor_id,
            "approved": bill.vendor_id in APPROVED_VENDORS,
        }
    )
    updates.append(
        {
            "kind": "approval_tier",
            "currency": "USD",
            "below": MANAGER_LIMIT_USD,
            "manager_below_threshold": True,
            "at_or_above": MANAGER_LIMIT_USD,
            "approver_at_or_above": "owner",
        }
    )
    if reason in {"MISSING_PO", "APPROVED"} and (
        bill.amount >= PO_THRESHOLD_USD or bill.category in PO_EXEMPT_CATEGORIES
    ):
        updates.append(
            {
                "kind": "po_requirement",
                "threshold_usd": PO_THRESHOLD_USD,
                "exempt_categories": sorted(PO_EXEMPT_CATEGORIES),
                "decision_if_missing": "hold",
                "reason": "MISSING_PO",
            }
        )
    if reason in {"MISSING_RECEIVING_REPORT", "APPROVED"} and (
        bill.category in RECEIVING_REQUIRED_CATEGORIES
        or bill.category in {"cloud_subscription", "repair_labor", "freight_in"}
    ):
        updates.append(
            {
                "kind": "receiving_requirement",
                "threshold_usd": RECEIVING_THRESHOLD_USD,
                "required_categories": sorted(RECEIVING_REQUIRED_CATEGORIES),
                "not_required_categories": ["cloud_subscription", "repair_labor", "freight_in"],
                "decision_if_missing": "hold",
                "reason": "MISSING_RECEIVING_REPORT",
            }
        )
    if reason == "DUPLICATE_INVOICE":
        updates.append(
            {
                "kind": "duplicate_policy",
                "match_fields": ["vendor_id", "invoice_number"],
                "decision": "reject",
                "reason": "DUPLICATE_INVOICE",
                "priority_after": "vendor_approval",
            }
        )
    if expected.decision == "approve":
        updates.append(
            {
                "kind": "category_account",
                "category": bill.category,
                "account": expected.expense_account,
                "reason_codes": expected.reason_codes,
            }
        )
        updates.append(
            {
                "kind": "category_tax",
                "category": bill.category,
                "tax_code": expected.tax_code,
            }
        )
    if reason == "VENDOR_NOT_APPROVED":
        updates.append(
            {
                "kind": "vendor_rejection_priority",
                "before": ["DUPLICATE_INVOICE", "MISSING_PO", "MISSING_RECEIVING_REPORT"],
            }
        )
    return updates

