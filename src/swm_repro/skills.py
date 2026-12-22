"""Programmatic skills for the SWM-like prototype.

IMPORTANT SCOPE NOTE
--------------------
The official NeoCognition article describes programmatic skills as executable
programs in a domain-specific language that agents build/refine during work.
Our MVP does NOT synthesize arbitrary DSL programs. It ships ONE hand-authored,
white-box composite skill (``process_bill_v1``) that is *parameterized by
knowledge learned during the synthetic apprenticeship* and abstains whenever a
required rule is missing. This is a deliberate, auditable first experiment:
it tests the value of executing learned symbolic rules, not autonomous
program synthesis.
"""

from __future__ import annotations

from typing import Any

from .memory import SWMStore, SkillRun
from .schema import Bill, Decision


def process_bill_v1(bill: Bill, store: SWMStore) -> SkillRun:
    """Apply learned symbolic rules; return handled=False if knowledge is missing.

    Rule order mirrors the synthetic company policy:
      vendor approval -> duplicate -> PO -> receiving -> account/tax/approval.
    """
    K = store.knowledge
    applied: list[str] = []
    missing: list[str] = []

    vendor = K["vendors"].get(bill.vendor_id)
    if vendor is None:
        missing.append(f"vendor_status:{bill.vendor_id}")
    elif vendor is False:
        applied.append("vendor_not_approved")
        return SkillRun(
            skill="process_bill_v1",
            task_id=bill.task_id,
            handled=True,
            applied_rules=applied,
            output=Decision(
                decision="reject",
                expense_account=None,
                tax_code=None,
                approver="none",
                reason_codes=["VENDOR_NOT_APPROVED"],
            ).to_dict(),
        )
    else:
        applied.append("vendor_approved")

    duplicate = K.get("duplicate") or {}
    if not duplicate:
        missing.append("duplicate_policy")
    elif store.key(bill) in store.ledger:
        applied.append("duplicate_invoice")
        return SkillRun(
            skill="process_bill_v1",
            task_id=bill.task_id,
            handled=True,
            applied_rules=applied,
            output=Decision(
                decision="reject",
                expense_account=None,
                tax_code=None,
                approver="none",
                reason_codes=["DUPLICATE_INVOICE"],
            ).to_dict(),
        )
    else:
        applied.append("not_duplicate")

    # Need approval/category rules only if this bill might be approved.
    approval = K.get("approval") or {}
    category_rules = K["categories"].get(bill.category, {})
    if not approval:
        missing.append("approval_tier")
    if "account" not in category_rules:
        missing.append(f"category_account:{bill.category}")
    if "tax_code" not in category_rules:
        missing.append(f"category_tax:{bill.category}")

    po = K.get("po") or {}
    if bill.amount >= 1000.0 and not po:
        # 1000 is this prototype's experiment design boundary; the learned
        # knowledge supplies the actual threshold/exemption once observed.
        missing.append("po_requirement")
    if po and bill.amount >= float(po["threshold_usd"]) and bill.category not in po["exempt_categories"]:
        if not (bill.po_number or "").strip():
            applied.append("missing_po")
            return SkillRun(
                skill="process_bill_v1",
                task_id=bill.task_id,
                handled=True,
                applied_rules=applied,
                output=Decision(
                    decision="hold",
                    expense_account=None,
                    tax_code=None,
                    approver="none",
                    reason_codes=["MISSING_PO"],
                ).to_dict(),
            )
        applied.append("po_present_or_exempt")
    elif po and bill.category in po["exempt_categories"] and bill.amount >= float(po["threshold_usd"]):
        applied.append("po_exempt_category")

    receiving = K.get("receiving") or {}
    if not receiving and bill.amount >= 500.0 and bill.category in {
        "office_supplies",
        "safety_equipment",
        "cloud_subscription",
        "repair_labor",
        "freight_in",
    }:
        missing.append("receiving_requirement")
    if receiving:
        if (
            bill.category in receiving["required_categories"]
            and bill.amount >= float(receiving["threshold_usd"])
            and not bill.receiving_report_attached
        ):
            applied.append("missing_receiving_report")
            return SkillRun(
                skill="process_bill_v1",
                task_id=bill.task_id,
                handled=True,
                applied_rules=applied,
                output=Decision(
                    decision="hold",
                    expense_account=None,
                    tax_code=None,
                    approver="none",
                    reason_codes=["MISSING_RECEIVING_REPORT"],
                ).to_dict(),
            )
        if bill.category in receiving["required_categories"]:
            applied.append("receiving_ok_or_below_threshold")
        elif bill.category in receiving["not_required_categories"]:
            applied.append("receiving_not_required_category")

    if missing:
        return SkillRun(
            skill="process_bill_v1",
            task_id=bill.task_id,
            handled=False,
            applied_rules=applied,
            missing=missing,
        )

    account = category_rules["account"]
    tax_code = category_rules["tax_code"]
    threshold = float(approval["below_usd"])
    approver = approval["approver_below"] if bill.amount < threshold else approval["approver_at_or_above"]
    applied.append("approval_tier")
    output = Decision(
        decision="approve",
        expense_account=account,
        tax_code=tax_code,
        approver=approver,
        reason_codes=["APPROVED"],
    ).to_dict()
    return SkillRun(
        skill="process_bill_v1",
        task_id=bill.task_id,
        handled=True,
        applied_rules=applied + ["category_account", "category_tax"],
        output=output,
    )


def execute_program_skill(bill: Bill, store: SWMStore) -> SkillRun:
    run = process_bill_v1(bill, store)
    # Record abstentions too: they are important evidence of whether a skill
    # was actually executable or the base model had to be called.
    store.record_skill_run(run)
    return run
