"""Tiny local mock ERP UI for DSH CUA integration experiments.

Standard-library only. It serves ONE synthetic bill from our own dataset and
grades the submitted form/API decision. It is NOT Odoo and contains no real or
NeoCognition data.

Run:
  PYTHONPATH=src python -m swm_repro.mock_erp --port 8765
Then open http://127.0.0.1:8765/ in a browser (for a manually observed / DSH CUA
driven demo). The HTTP API is also tested headlessly in unit tests.
"""

from __future__ import annotations

import argparse
import html
import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .dataset import build_tasks
from .environment import APEnvironment
from .policies import ACCOUNT_CHOICES, lesson_for
from .schema import Bill, Decision


class DemoState:
    def __init__(self, bill_id: str = "exp-022") -> None:
        data = build_tasks()
        item = next(x for x in data["expert"] if x["bill"]["task_id"] == bill_id)
        self.bill = Bill(**item["bill"])
        self.env = APEnvironment()
        self.expected = self.env.expected(self.bill)
        self.submissions: list[dict[str, Any]] = []
        self.lock = threading.Lock()

    def reset(self) -> None:
        with self.lock:
            self.env.reset()
            self.submissions.clear()
            self.expected = self.env.expected(self.bill)

    def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        reasons = payload.get("reason_codes") or []
        if isinstance(reasons, str):
            reasons = [x.strip() for x in reasons.replace(",", " ").split() if x.strip()]
        decision = Decision(
            decision=str(payload.get("decision", "")),
            expense_account=payload.get("expense_account") or None,
            tax_code=payload.get("tax_code") or None,
            approver=str(payload.get("approver", "none")),
            reason_codes=list(reasons),
        ).normalized()
        with self.lock:
            # In this demo duplicate checks are against prior submissions only
            # for bills that repeat our chosen invoice; the selected exp-022 is
            # not a duplicate, so resubmitting a corrected form should be
            # allowed. Keep pristine expected label.
            env_expected = self.expected
            passed = decision.decision == env_expected.decision
            score = 1.0 if passed else 0.0
            result = {
                "passed": passed,
                "score": score,
                "expected_decision": env_expected.decision,
                "expected_reason_codes": env_expected.reason_codes,
                "observed": decision.to_dict(),
                "lesson": lesson_for(self.bill, env_expected),
                "submission_index": len(self.submissions) + 1,
            }
            self.submissions.append(result)
        return result


def _page(state: DemoState, result: dict[str, Any] | None = None) -> str:
    b = state.bill
    bill_rows = "".join(
        f"<tr><th>{html.escape(k)}</th><td>{html.escape(str(v))}</td></tr>"
        for k, v in b.public_dict().items()
    )
    account_opts = "".join(f'<option value="{html.escape(a)}">{html.escape(a)}</option>' for a in ACCOUNT_CHOICES)
    result_html = ""
    if result:
        result_html = (
            "<section id='review'><h2>Reviewer</h2>"
            f"<p id='passed'>Passed: {result['passed']} (score {result['score']})</p>"
            f"<p id='expected'>Expected decision: {html.escape(str(result['expected_decision']))}; "
            f"reason_codes: {html.escape(','.join(result['expected_reason_codes']))}</p>"
            f"<p id='lesson'>Lesson: {html.escape(result['lesson'])}</p></section>"
        )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Northstar Mock ERP (synthetic SWM-like reproduction)</title>
<style>body{{font-family:system-ui,sans-serif;max-width:920px;margin:2rem auto;line-height:1.45}}table{{border-collapse:collapse}}th,td{{border:1px solid #999;padding:.35rem .6rem;text-align:left}}label{{display:block;margin:.6rem 0}}button{{padding:.6rem 1.2rem}}</style></head>
<body>
<h1>Northstar Mock ERP <small>synthetic research fixture</small></h1>
<p>This is OUR toy accounts-payable environment, not Odoo and not ApprenticeBench. One vendor bill waits for review.</p>
<section id="bill"><h2>Vendor bill {html.escape(b.bill_id)} / {html.escape(b.task_id)}</h2><table>{bill_rows}</table></section>
<section id="decision"><h2>Submit decision</h2>
<form id="bill-form" method="post" action="/submit">
<label>Decision
<select id="decision" name="decision"><option value="">-- choose --</option><option value="approve">approve</option><option value="hold">hold</option><option value="reject">reject</option></select></label>
<label>Expense account <select id="expense_account" name="expense_account"><option value="">(null)</option>{account_opts}</select></label>
<label>Tax code <select id="tax_code" name="tax_code"><option value="">(null)</option><option value="TAXABLE">TAXABLE</option><option value="EXEMPT">EXEMPT</option></select></label>
<label>Approver <select id="approver" name="approver"><option value="none">none</option><option value="manager">manager</option><option value="owner">owner</option></select></label>
<label>Reason codes <input id="reason_codes" name="reason_codes" value=""></label>
<button id="submit-btn" type="submit">Submit bill decision</button>
</form></section>
{result_html}
<p><a href="/api/bills">/api/bills</a> · <a href="/api/state">/api/state</a> · <a href="/">reset view</a></p>
</body></html>"""


def make_handler(state: DemoState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # quiet in tests
            return

        def _send(self, code: int, body: bytes, content_type: str = "text/html; charset=utf-8") -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in {"/", "/index.html"}:
                self._send(200, _page(state).encode("utf-8"))
            elif parsed.path == "/api/bills":
                data = {"bill": state.bill.public_dict(), "note": "synthetic mock ERP fixture"}
                self._send(200, json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"), "application/json")
            elif parsed.path == "/api/state":
                data = {
                    "bill": state.bill.public_dict(),
                    "note": "expected label is intentionally omitted from the unauthenticated UI state; reviewer only reveals it after submit for this demo",
                    "submissions": state.submissions,
                }
                self._send(200, json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"), "application/json")
            else:
                self._send(404, b"not found", "text/plain; charset=utf-8")

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(length)
            if parsed.path == "/submit":
                form = {k: v[0] if len(v) == 1 else v for k, v in urllib.parse.parse_qs(raw.decode("utf-8")).items()}
                result = state.submit(form)
                self._send(200, _page(state, result).encode("utf-8"))
            elif parsed.path == "/api/submit":
                try:
                    payload = json.loads(raw.decode("utf-8"))
                    result = state.submit(payload)
                except Exception as exc:
                    self._send(400, json.dumps({"error": str(exc)}).encode("utf-8"), "application/json")
                    return
                self._send(200, json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8"), "application/json")
            elif parsed.path == "/api/reset":
                state.reset()
                self._send(200, json.dumps({"reset": True}).encode("utf-8"), "application/json")
            else:
                self._send(404, b"not found", "text/plain; charset=utf-8")

    return Handler


def make_server(host: str = "127.0.0.1", port: int = 0, bill_id: str = "exp-022") -> tuple[ThreadingHTTPServer, DemoState]:
    state = DemoState(bill_id)
    return ThreadingHTTPServer((host, port), make_handler(state)), state


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--bill-id", default="exp-022")
    args = ap.parse_args()
    server, state = make_server(args.host, args.port, args.bill_id)
    print(f"Northstar Mock ERP on http://{args.host}:{server.server_address[1]}/ — synthetic bill {state.bill.task_id}; Ctrl+C to stop", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
