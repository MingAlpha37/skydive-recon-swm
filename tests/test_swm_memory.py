import json
import tempfile
import unittest
from pathlib import Path

from swm_repro.agent import Agent
from swm_repro.backends import MockBackend
from swm_repro.dataset import build_tasks
from swm_repro.environment import APEnvironment
from swm_repro.memory import NotesMemory, SWMStore
from swm_repro.schema import Bill, Decision, Review, extract_json_object
from swm_repro.skills import execute_program_skill


class SWMLearningTests(unittest.TestCase):
    def setUp(self):
        self.data = build_tasks()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _oracle_review(self, env, bill, item):
        return env.submit(bill, Decision.from_dict(item["expected"]))

    def test_skill_abstains_without_knowledge(self):
        store = SWMStore(self.root / "swm")
        bill = Bill(**self.data["apprentice"][0]["bill"])
        run = execute_program_skill(bill, store)
        self.assertFalse(run.handled)
        self.assertIn("vendor_status:V001", run.missing)

    def test_swm_program_matches_reference_after_apprenticeship(self):
        store = SWMStore(self.root / "swm")
        env = APEnvironment()
        for item in self.data["apprentice"]:
            bill = Bill(**item["bill"])
            review = self._oracle_review(env, bill, item)
            self.assertTrue(review.passed)
            store.observe(bill, review)
        K = store.knowledge
        self.assertEqual(K["approval"]["below_usd"], 750.0)
        self.assertEqual(K["po"]["threshold_usd"], 1000.0)
        self.assertEqual(K["po"]["exempt_categories"], ["utility_electric"])
        self.assertEqual(K["receiving"]["threshold_usd"], 500.0)
        self.assertEqual(K["duplicate"]["match_fields"], ["vendor_id", "invoice_number"])
        self.assertEqual(len(K["vendors"]), 8)
        for item in self.data["expert"]:
            bill = Bill(**item["bill"])
            expected = env.expected(bill).to_dict()
            run = execute_program_skill(bill, store)
            self.assertTrue(run.handled, run.missing)
            self.assertEqual(run.output["decision"], expected["decision"], bill.task_id)
            if expected["decision"] == "approve":
                for field in ("expense_account", "tax_code", "approver"):
                    self.assertEqual(run.output[field], expected[field], bill.task_id)
            env.submit(bill, run.output)

    def test_store_persists_artifacts_and_provenance(self):
        store = SWMStore(self.root / "swm")
        env = APEnvironment()
        bill = Bill(**self.data["apprentice"][0]["bill"])
        review = self._oracle_review(env, bill, self.data["apprentice"][0])
        store.observe(bill, review)
        for name in ("map.json", "knowledge.json", "ledger.json", "skills.json", "episodes.jsonl"):
            self.assertTrue((self.root / "swm" / name).exists(), name)
        knowledge = json.loads((self.root / "swm" / "knowledge.json").read_text("utf-8"))
        self.assertEqual(knowledge["vendors"]["V001"], True)
        self.assertIn("V001/NOR-A001", store.ledger)

    def test_notes_grow_and_can_be_truncated(self):
        notes = NotesMemory(self.root / "notes.md", max_chars=500)
        env = APEnvironment()
        for item in self.data["apprentice"][:5]:
            bill = Bill(**item["bill"])
            review = self._oracle_review(env, bill, item)
            notes.observe(bill, review)
        text = notes.context_for()
        self.assertLessEqual(len(text), 700)  # header + bounded content
        self.assertIn("Lesson:", text)
        self.assertEqual(notes.stats()["entries"], 5)

    def test_agent_mock_returns_valid_json(self):
        agent = Agent("raw", MockBackend(), self.root / "raw")
        bill = Bill(**self.data["expert"][0]["bill"])
        res = agent.solve(bill)
        self.assertTrue(res.valid_json)
        self.assertEqual(res.decision.decision, "approve")

    def test_extract_json_from_inkling_style_output(self):
        text = "<|message_model|><|content_thinking|>maybe {not json}<|end_message|><|content_text|>{\"decision\":\"hold\",\"expense_account\":null,\"tax_code\":null,\"approver\":\"none\",\"reason_codes\":[\"MISSING_PO\"]}<|end_message|>"
        obj = extract_json_object(text)
        self.assertEqual(obj["decision"], "hold")
        self.assertEqual(obj["reason_codes"], ["MISSING_PO"])


if __name__ == "__main__":
    unittest.main()

