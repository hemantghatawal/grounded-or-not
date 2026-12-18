import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from checker import check_grounding


ROOT = Path(__file__).resolve().parent
POLICY = (ROOT / "policy.txt").read_text(encoding="utf-8").strip()
CASES = json.loads((ROOT / "examples.json").read_text(encoding="utf-8"))


class CheckerTests(unittest.TestCase):
    def test_examples(self):
        expected = [
            ["SUPPORTED", "SUPPORTED"],
            ["UNSUPPORTED", "UNSUPPORTED", "MISSING"],
            ["SUPPORTED", "UNSUPPORTED", "CONTRADICTED"],
        ]
        self.assertEqual(len(CASES), len(expected))
        for case, labels in zip(CASES, expected):
            with self.subTest(name=case["name"]):
                required = case.get("required", [])
                results = check_grounding(POLICY, case["answer"], required=required)
                self.assertEqual([r["verdict"] for r in results], labels)
                self.assertEqual(results, check_grounding(POLICY, case["answer"], required=required))
                for row in results:
                    self.assertTrue(row["reason"])
                    if row["verdict"] == "UNSUPPORTED":
                        self.assertIsNone(row["evidence"])
                    else:
                        self.assertIn(row["evidence"], POLICY)

    def test_mixed_sentence(self):
        policy = "Returns are allowed within 30 days."
        answer = "Returns are allowed within 30 days and return shipping is free."
        rows = check_grounding(policy, answer)
        self.assertEqual([r["claim"] for r in rows],
                         ["Returns are allowed within 30 days", "return shipping is free."])
        self.assertEqual([r["verdict"] for r in rows], ["SUPPORTED", "UNSUPPORTED"])
        self.assertEqual(rows[0]["evidence"], policy)

    def test_shared_subject(self):
        answer = "We accept returns and cover postage."
        rows = check_grounding("We accept returns.", answer)
        self.assertEqual([(r["claim"], r["verdict"]) for r in rows], [
            ("We accept returns", "SUPPORTED"), ("We cover postage.", "UNSUPPORTED")
        ])
        row, = check_grounding(answer, "We cover postage.")
        self.assertEqual(row["verdict"], "SUPPORTED")
        self.assertEqual(row["evidence"], answer)

    def test_home_visit_paraphrase_preserves_fee_and_service(self):
        policy = "The home visit costs ₹499."
        for fee, service, expected in [
            ("₹499", "home visit", "SUPPORTED"),
            ("₹599", "home visit", "CONTRADICTED"),
            ("₹499", "repair", "UNSUPPORTED"),
            ("₹499", "home visit on weekdays", "UNSUPPORTED"),
        ]:
            with self.subTest(fee=fee, service=service):
                reply = f"The technician charges {fee} for a {service}."
                row, = check_grounding(policy, reply)
                self.assertEqual(row["verdict"], expected)

    def test_only_requested_and_absent_facts_are_missing(self):
        fee = "The home visit costs ₹499."
        fact = "Sunday appointments are available."
        policy = f"{fee} {fact} Spare parts cost extra."
        reply = "The technician charges ₹499 for a home visit."
        rows = check_grounding(policy, reply, required=[fee, fact, fact])
        self.assertEqual([r["verdict"] for r in rows], ["SUPPORTED", "MISSING"])
        self.assertEqual(rows[1]["claim"], fact)
        self.assertEqual(rows[1]["evidence"], fact)
        self.assertEqual(check_grounding(policy, reply), rows[:1])

    def test_contradicted_fact_is_not_also_missing(self):
        fee = "The home visit costs ₹499."
        row, = check_grounding(fee, "The home visit is free.", required=fee)
        self.assertEqual(row["verdict"], "CONTRADICTED")

    def test_required_fact_must_be_in_policy(self):
        with self.assertRaisesRegex(ValueError, "Required fact"):
            check_grounding("We accept returns.", "We accept returns.", required=["We cover postage."])

    def test_verdicts(self):
        cases = [
            ("Products may be returned within 14 days.",
             "You have 14 days to return your purchase.", "SUPPORTED"),
            ("Returns are allowed.", "Returns aren't allowed.", "CONTRADICTED"),
            ("Pickup is not available.", "Pickup is available.", "CONTRADICTED"),
            ("Delivery costs $4.50.", "Delivery costs $4.5.", "SUPPORTED"),
            ("Delivery costs $4.", "Delivery costs $5.", "CONTRADICTED"),
            ("Delivery costs $4.", "Delivery costs £4.", "UNSUPPORTED"),
            ("Repairs take exactly 5 days.", "Repairs take exactly 7 days.", "CONTRADICTED"),
            ("Delivery is not exactly 7 days.", "Delivery is not exactly 8 days.", "UNSUPPORTED"),
            ("Refunds are processed within 7 days.", "Refunds are processed within 3 days.", "UNSUPPORTED"),
            ("Repairs take 3 business days.", "Repairs take 3 working days.", "SUPPORTED"),
            ("Repairs take 3 working days.", "Repairs take 3 days.", "UNSUPPORTED"),
            ("Repairs take 5 days. Delivery takes 7 days.", "Repairs take 7 days.", "CONTRADICTED"),
            ("Delivery is free for members.", "Delivery is free.", "UNSUPPORTED"),
            ("Pickup is available.", "Our office is in Delhi.", "UNSUPPORTED"),
            ("Delivery costs $10. Delivery is free.", "Delivery is free.", "UNSUPPORTED"),
        ]
        for policy, answer, expected in cases:
            with self.subTest(policy=policy, answer=answer):
                row, = check_grounding(policy, answer)
                self.assertEqual(row["verdict"], expected)

    def test_lists_stay_together(self):
        for text in ("We accept coats and boots.", "Coats and boots are refundable."):
            with self.subTest(text=text):
                row, = check_grounding(text, text)
                self.assertEqual(row["claim"], text)

    def test_evidence_is_the_relevant_original_passage(self):
        policy = "Returns are allowed. Delivery costs ₹50. Pickup is free."
        row, = check_grounding(policy, "Delivery is free.")
        self.assertEqual(row["evidence"], "Delivery costs ₹50.")

    def test_stronger_deadline_is_unverified_not_impossible(self):
        policy = "Refunds are processed within 7 days."
        row, = check_grounding(policy, "Refunds are processed within 3 days.")
        self.assertEqual(row["verdict"], "UNSUPPORTED")
        self.assertEqual(row["evidence"], policy)
        self.assertIn("time limit", row["reason"])

    def test_shared_condition_is_preserved(self):
        policy = "If you are a member, delivery is free and returns are free."
        row, = check_grounding(policy, "Returns are free.")
        self.assertEqual(row["verdict"], "UNSUPPORTED")

    def test_blank_input(self):
        for args in [("", "answer"), ("reference", " \n")]:
            with self.assertRaises(ValueError):
                check_grounding(*args)


class CommandTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "main.py"), *args],
                              text=True, capture_output=True, cwd=self.folder)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_demo_from_another_directory(self):
        proc = self.run_cli("--demo", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        reports = json.loads(proc.stdout)
        self.assertEqual(len(reports), len(CASES))
        for case, report in zip(CASES, reports):
            required = case.get("required", [])
            self.assertEqual(report["reference"], POLICY)
            self.assertEqual(report["required"], required)
            self.assertEqual(report["results"], check_grounding(POLICY, case["answer"], required=required))

    def test_demo_shows_customer_context(self):
        proc = self.run_cli("--demo")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.count(f"Policy: {POLICY}"), 1)
        self.assertIn("[MISSING] Report a missing parcel", proc.stdout)
        for case in CASES:
            self.assertIn(f"Customer: {case['question']}", proc.stdout)
            self.assertIn(f"AI reply: {case['answer']}", proc.stdout)

    def test_default_policy_and_override(self):
        answer = "The home visit is free."
        (self.folder / "answer.txt").write_text(answer, encoding="utf-8")
        (self.folder / "custom.txt").write_text(answer, encoding="utf-8")

        default = self.run_cli("--answer", "answer.txt", "--json")
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertEqual(json.loads(default.stdout), check_grounding(POLICY, answer))
        self.assertEqual(json.loads(default.stdout)[0]["verdict"], "CONTRADICTED")

        custom = self.run_cli("--reference", "custom.txt", "--answer", "answer.txt", "--json")
        self.assertEqual(custom.returncode, 0, custom.stderr)
        self.assertEqual(json.loads(custom.stdout)[0]["verdict"], "SUPPORTED")

    def test_demo_uses_custom_policy(self):
        policy = "The home visit is free."
        (self.folder / "custom.txt").write_text(policy, encoding="utf-8")
        proc = self.run_cli("--demo", "--reference", "custom.txt", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for case in json.loads(proc.stdout):
            self.assertEqual(case["reference"], policy)
            self.assertEqual(case["results"], check_grounding(policy, case["answer"]))

    def test_required_facts_in_json(self):
        (self.folder / "reply.txt").write_text("Sunday appointments are available.", encoding="utf-8")
        proc = self.run_cli("--answer", "reply.txt", "--require", "Sunday appointments are available.",
                            "--require", "The home visit costs ₹499.", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = json.loads(proc.stdout)
        self.assertEqual([r["verdict"] for r in rows], ["SUPPORTED", "MISSING"])
        self.assertEqual(rows[1]["claim"], "The home visit costs ₹499.")

    def test_missing_file(self):
        proc = self.run_cli("--reference", "missing", "--answer", "answer")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("missing", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
