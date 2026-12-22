import unittest

from swm_repro.dataset import build_tasks
from swm_repro.environment import APEnvironment
from swm_repro.schema import Bill, Decision


class DatasetPolicyTests(unittest.TestCase):
    def setUp(self):
        self.data = build_tasks()

    def test_split_sizes_and_all_reasons_present(self):
        self.assertEqual(len(self.data["apprentice"]), 33)
        self.assertEqual(len(self.data["expert"]), 24)
        for phase in ("apprentice", "expert"):
            reasons = {item["expected"]["reason_codes"][0] for item in self.data[phase]}
            self.assertEqual(
                reasons,
                {
                    "APPROVED",
                    "VENDOR_NOT_APPROVED",
                    "DUPLICATE_INVOICE",
                    "MISSING_PO",
                    "MISSING_RECEIVING_REPORT",
                },
            )

    def test_boundaries_and_priorities(self):
        expert = {x["bill"]["task_id"]: x for x in self.data["expert"]}
        # >= PO threshold non-utility without PO -> hold
        self.assertEqual(expert["exp-022"]["expected"]["reason_codes"], ["MISSING_PO"])
        # utility at >= threshold without PO -> approved
        self.assertEqual(expert["exp-008"]["expected"]["decision"], "approve")
        # goods >= receiving threshold missing report -> hold
        self.assertEqual(expert["exp-023"]["expected"]["reason_codes"], ["MISSING_RECEIVING_REPORT"])
        # unapproved vendor outranks PO/receiving problems
        self.assertEqual(expert["exp-019"]["expected"]["reason_codes"], ["VENDOR_NOT_APPROVED"])
        # duplicate outranks missing PO
        self.assertEqual(expert["exp-024"]["expected"]["reason_codes"], ["DUPLICATE_INVOICE"])
        # exactly 750 -> owner
        self.assertEqual(expert["exp-005"]["expected"]["approver"], "owner")

    def test_environment_scores_exact_fields(self):
        env = APEnvironment()
        bill = Bill(**self.data["apprentice"][0]["bill"])
        good = Decision.from_dict(self.data["apprentice"][0]["expected"])
        self.assertTrue(env.submit(bill, good).passed)
        env.reset()
        bad = Decision("approve", "6100_OFFICE", "EXEMPT", "manager", ["APPROVED"])
        review = env.submit(bill, bad)
        self.assertFalse(review.passed)
        self.assertLess(review.score, 1.0)

    def test_non_approve_only_grades_decision(self):
        env = APEnvironment()
        item = next(x for x in self.data["apprentice"] if x["expected"]["decision"] == "reject")
        bill = Bill(**item["bill"])
        observed = Decision("reject", "wrong", "WRONG", "owner", [])
        self.assertTrue(env.submit(bill, observed).passed)


if __name__ == "__main__":
    unittest.main()

