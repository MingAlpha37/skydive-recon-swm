import json
import threading
import unittest
import urllib.parse
import urllib.request

from swm_repro.mock_erp import make_server


class MockERPHttpTests(unittest.TestCase):
    def setUp(self):
        self.server, self.state = make_server("127.0.0.1", 0, "exp-022")
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_get_page_and_bills_json(self):
        page = urllib.request.urlopen(self.base + "/").read().decode("utf-8")
        self.assertIn("Northstar Mock ERP", page)
        self.assertIn("BILL-0022", page)
        self.assertIn("bill-form", page)
        bill = json.loads(urllib.request.urlopen(self.base + "/api/bills").read().decode("utf-8"))["bill"]
        self.assertEqual(bill["task_id"], "exp-022")
        self.assertEqual(bill["vendor_id"], "V003")

    def test_json_submit_wrong_then_correct(self):
        wrong = {"decision": "approve", "expense_account": "6200_SOFTWARE", "tax_code": "EXEMPT", "approver": "owner", "reason_codes": "APPROVED"}
        req = urllib.request.Request(self.base + "/api/submit", data=json.dumps(wrong).encode(), headers={"Content-Type": "application/json"})
        res = json.loads(urllib.request.urlopen(req).read().decode())
        self.assertFalse(res["passed"])
        good = {"decision": "hold", "reason_codes": "MISSING_PO"}
        req = urllib.request.Request(self.base + "/api/submit", data=json.dumps(good).encode(), headers={"Content-Type": "application/json"})
        res = json.loads(urllib.request.urlopen(req).read().decode())
        self.assertTrue(res["passed"])
        self.assertEqual(res["expected_reason_codes"], ["MISSING_PO"])

    def test_form_submit_returns_reviewer_html(self):
        form = urllib.parse.urlencode({"decision": "hold", "expense_account": "", "tax_code": "", "approver": "none", "reason_codes": "MISSING_PO"}).encode()
        req = urllib.request.Request(self.base + "/submit", data=form, headers={"Content-Type": "application/x-www-form-urlencoded"})
        page = urllib.request.urlopen(req).read().decode("utf-8")
        self.assertIn("Passed: True", page)
        self.assertIn("MISSING_PO", page)


if __name__ == "__main__":
    unittest.main()

