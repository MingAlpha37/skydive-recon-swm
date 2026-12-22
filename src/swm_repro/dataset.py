"""Deterministic synthetic train/expert task sets for the toy AP job."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .environment import APEnvironment
from .policies import APPROVED_VENDORS, expected_decision, rule_updates_for, lesson_for
from .schema import Bill

SEED = 20261222

UNAPPROVED_VENDORS = {
    "V900": "QuickPay Supplies",
    "V901": "Sunrise Office Liquidators",
    "V902": "Unregistered Tool Depot",
}

DESCRIPTIONS = {
    "office_supplies": [
        "Printer paper, toner and desk supplies",
        "Front-desk stationery restock",
        "Invoice paper and filing labels",
    ],
    "cloud_subscription": [
        "Monthly scheduling SaaS subscription",
        "Cloud document storage renewal",
        "Dispatch software seat licenses",
    ],
    "utility_electric": [
        "Monthly electricity service",
        "Warehouse power consumption",
        "Commercial electricity invoice",
    ],
    "repair_labor": [
        "On-site HVAC repair labor",
        "Emergency compressor diagnostics",
        "After-hours maintenance labor",
    ],
    "safety_equipment": [
        "Replacement hard hats and safety glasses",
        "Nitrile gloves and respirator cartridges",
        "High-visibility vests for field crew",
    ],
    "freight_in": [
        "Inbound freight for customer order",
        "Pallet shipping charge",
        "Freight surcharge on parts delivery",
    ],
}


def _make(
    seq: int,
    phase: str,
    vendor_id: str,
    vendor_name: str,
    amount: float,
    category: str,
    *,
    invoice_number: str | None = None,
    po_number: str | None = None,
    receiving: bool = False,
    desc_idx: int = 0,
    date: str | None = None,
    invoice_number_override: str | None = None,
) -> Bill:
    if invoice_number is None:
        invoice_number = f"NOR-{'A' if phase == 'apprentice' else 'E'}{seq:03d}"
    if invoice_number_override is not None:
        invoice_number = invoice_number_override
    return Bill(
        task_id=f"{'app' if phase == 'apprentice' else 'exp'}-{seq:03d}",
        bill_id=f"BILL-{seq:04d}",
        vendor_id=vendor_id,
        vendor_name=vendor_name,
        invoice_number=invoice_number,
        invoice_date=date or ("2026-12-03" if phase == "apprentice" else "2027-01-12"),
        amount=float(amount),
        currency="USD",
        category=category,
        description=DESCRIPTIONS[category][desc_idx % len(DESCRIPTIONS[category])],
        po_number=po_number,
        receiving_report_attached=receiving,
    )


def build_tasks() -> dict[str, list[dict[str, Any]]]:
    """Return apprentice and expert lists with ground truth computed in order.

    Duplicate tests deliberately reuse an earlier (vendor_id, invoice_number).
    The same order is used by every method; the environment computes labels.
    """
    env = APEnvironment()
    apprentice: list[dict[str, Any]] = []
    expert: list[dict[str, Any]] = []

    def add(phase: str, seq: int, bill: Bill) -> Bill:
        target = apprentice if phase == "apprentice" else expert
        expected = expected_decision(bill, env.seen_invoice_keys)
        env.seen_invoice_keys.add((bill.vendor_id, bill.invoice_number))
        target.append(
            {
                "bill": bill.public_dict(),
                "expected": expected.to_dict(),
                "lesson": lesson_for(bill, expected),
                "rule_updates": rule_updates_for(bill, expected),
            }
        )
        return bill

    # ------------------------------------------------------------------
    # APPRENTICE: clean examples cover every category/account/tax/tier.
    # ------------------------------------------------------------------
    v = APPROVED_VENDORS
    clean_app = [
        # vendor_id, amount, category, po, receiving
        ("V001", 220.00, "office_supplies", None, False),
        ("V001", 640.00, "office_supplies", None, True),
        ("V001", 1250.00, "office_supplies", "PO-1001", True),
        ("V003", 420.00, "cloud_subscription", None, False),
        ("V003", 1800.00, "cloud_subscription", "PO-1002", False),
        ("V002", 310.00, "utility_electric", None, False),
        ("V002", 2400.00, "utility_electric", None, False),
        ("V004", 520.00, "repair_labor", None, False),
        ("V004", 1600.00, "repair_labor", "PO-1003", False),
        ("V005", 480.00, "safety_equipment", None, False),
        ("V005", 900.00, "safety_equipment", "PO-1004", True),
        ("V005", 1600.00, "safety_equipment", "PO-1005", True),
        ("V004", 300.00, "freight_in", None, False),
        ("V004", 1100.00, "freight_in", "PO-1006", False),
        ("V003", 750.00, "cloud_subscription", "PO-1007", False),  # boundary owner
        ("V001", 499.99, "office_supplies", None, False),  # below receiving threshold
        ("V005", 500.00, "safety_equipment", "PO-1008", True),  # at receiving threshold
        ("V002", 1000.00, "utility_electric", None, False),  # utility PO exemption
    ]
    seq = 0
    for i, (vendor_id, amount, category, po, receiving) in enumerate(clean_app, start=1):
        seq += 1
        bill = _make(
            seq,
            "apprentice",
            vendor_id,
            v[vendor_id],
            amount,
            category,
            po_number=po,
            receiving=receiving,
            desc_idx=i,
        )
        add("apprentice", seq, bill)

    # Violations: unapproved vendors (including mixed document problems).
    for i, (vendor_id, amount, category, po, receiving) in enumerate(
        [
            ("V900", 180.00, "office_supplies", None, False),
            ("V901", 1500.00, "safety_equipment", None, False),
            ("V902", 980.00, "repair_labor", "PO-2001", False),
        ],
        start=1,
    ):
        seq += 1
        bill = _make(
            seq,
            "apprentice",
            vendor_id,
            UNAPPROVED_VENDORS[vendor_id],
            amount,
            category,
            po_number=po,
            receiving=receiving,
            desc_idx=i,
        )
        add("apprentice", seq, bill)

    # Missing PO: non-utility >= 1000.
    for i, (vendor_id, amount, category, receiving) in enumerate(
        [
            ("V004", 1000.00, "repair_labor", False),
            ("V001", 1450.00, "office_supplies", True),
            ("V005", 2300.00, "safety_equipment", True),
        ],
        start=1,
    ):
        seq += 1
        bill = _make(
            seq,
            "apprentice",
            vendor_id,
            v[vendor_id],
            amount,
            category,
            po_number=None,
            receiving=receiving,
            desc_idx=i,
        )
        add("apprentice", seq, bill)

    # Missing receiving report: goods >= 500.
    for i, (vendor_id, amount, category, po) in enumerate(
        [
            ("V001", 500.00, "office_supplies", None),
            ("V005", 760.00, "safety_equipment", None),
            ("V001", 1180.00, "office_supplies", "PO-2002"),
        ],
        start=1,
    ):
        seq += 1
        bill = _make(
            seq,
            "apprentice",
            vendor_id,
            v[vendor_id],
            amount,
            category,
            po_number=po,
            receiving=False,
            desc_idx=i,
        )
        add("apprentice", seq, bill)

    # Duplicates of earlier apprentice invoices, including a mixed-PO case.
    # app-001 cloned, app-011 cloned, app-022 (missing PO) cloned -> duplicate priority.
    seq += 1
    add(
        "apprentice",
        seq,
        _make(seq, "apprentice", "V001", v["V001"], 220.00, "office_supplies", receiving=False, invoice_number_override="NOR-A001", po_number=None),
    )
    seq += 1
    add(
        "apprentice",
        seq,
        _make(seq, "apprentice", "V005", v["V005"], 900.00, "safety_equipment", receiving=True, invoice_number_override="NOR-A011", po_number="PO-1004"),
    )
    seq += 1
    add(
        "apprentice",
        seq,
        _make(seq, "apprentice", "V004", v["V004"], 1000.00, "repair_labor", po_number=None, receiving=False, invoice_number_override="NOR-A022"),
    )

    # More variety, including service receiving-report non-requirement at high amount.
    for i, (vendor_id, amount, category, po, receiving) in enumerate(
        [
            ("V004", 1250.00, "repair_labor", "PO-2003", False),
            ("V003", 2800.00, "cloud_subscription", "PO-2004", False),
            ("V004", 760.00, "freight_in", None, False),
        ],
        start=1,
    ):
        seq += 1
        add(
            "apprentice",
            seq,
            _make(seq, "apprentice", vendor_id, v[vendor_id], amount, category, po_number=po, receiving=receiving, desc_idx=i + 5),
        )

    # ------------------------------------------------------------------
    # EXPERT: 24 unseen combinations, no labels given to learning methods.
    # ------------------------------------------------------------------
    seq = 0
    expert_specs = [
        # vendor, amount, category, po, receiving, clone_override
        ("V001", 310.00, "office_supplies", None, False, None),
        ("V001", 780.00, "office_supplies", None, True, None),
        ("V001", 1750.00, "office_supplies", "PO-3001", True, None),
        ("V003", 199.00, "cloud_subscription", None, False, None),
        ("V003", 750.00, "cloud_subscription", "PO-3002", False, None),
        ("V003", 3300.00, "cloud_subscription", "PO-3003", False, None),
        ("V002", 610.00, "utility_electric", None, False, None),
        ("V002", 1150.00, "utility_electric", None, False, None),
        ("V002", 5200.00, "utility_electric", None, False, None),
        ("V004", 275.00, "repair_labor", None, False, None),
        ("V004", 899.00, "repair_labor", None, False, None),
        ("V004", 2050.00, "repair_labor", "PO-3004", False, None),
        ("V005", 249.00, "safety_equipment", None, False, None),
        ("V005", 560.00, "safety_equipment", None, True, None),
        ("V005", 1850.00, "safety_equipment", "PO-3005", True, None),
        ("V004", 410.00, "freight_in", None, False, None),
        ("V004", 999.00, "freight_in", None, False, None),
        ("V004", 2500.00, "freight_in", "PO-3006", False, None),
        # unapproved vendors in new combos
        ("V901", 1250.00, "office_supplies", None, False, None),  # vendor priority over PO/receiving
        ("V902", 640.00, "safety_equipment", "PO-3007", False, None),
        # missing PO cases
        ("V001", 2600.00, "safety_equipment", None, True, None),
        ("V003", 1000.00, "cloud_subscription", None, False, None),
        # missing receiving
        ("V005", 500.01, "safety_equipment", "PO-3008", False, None),
        # duplicate of earlier apprentice invoice, even with missing PO otherwise
        ("V004", 1600.00, "repair_labor", None, False, "NOR-A009"),
    ]
    for i, (vendor_id, amount, category, po, receiving, override) in enumerate(expert_specs, start=1):
        seq += 1
        vendor_name = v.get(vendor_id) or UNAPPROVED_VENDORS[vendor_id]
        bill = _make(
            seq,
            "expert",
            vendor_id,
            vendor_name,
            amount,
            category,
            po_number=po,
            receiving=receiving,
            desc_idx=i + 3,
            invoice_number_override=override,
            date="2027-01-12",
        )
        add("expert", seq, bill)

    return {"apprentice": apprentice, "expert": expert}


def write_dataset(path: str) -> None:
    import json
    from pathlib import Path

    data = build_tasks()
    payload = {"meta": {"name": "Northstar HVAC Supply synthetic AP job", "seed": SEED, "not_official": True}, **data}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "apprentice_expert.json"
    write_dataset(out)
