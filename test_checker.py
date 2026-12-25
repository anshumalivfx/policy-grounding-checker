import subprocess
import sys
import unittest
from pathlib import Path

from checker import check, evaluate

ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"
POLICY = (EXAMPLES / "policy.txt").read_text(encoding="utf-8")


class CheckerTests(unittest.TestCase):
    def test_examples(self):
        expected = {
            "supported": ["supported"],
            "unsupported": ["unsupported"],
            "mixed": ["supported", "unsupported", "contradicted"],
            "contradicted": ["contradicted", "contradicted"],
            "uncertain": ["uncertain"],
            "off-topic": ["off-topic"],
        }
        for name, verdicts in expected.items():
            with self.subTest(name=name):
                answer = (EXAMPLES / f"{name}.txt").read_text(encoding="utf-8")
                summary, results = check(POLICY, answer)
                self.assertEqual(summary, name)
                self.assertEqual([r.verdict for r in results], verdicts)
                for result in results:
                    self.assertTrue(result.reason)
                    self.assertEqual(bool(result.evidence), result.verdict not in {"off-topic", "unsupported"})
                    for quote in result.evidence:
                        self.assertIn(quote, POLICY)

    def test_weak_matches_have_no_quote(self):
        for answer in ["Guests may use the cafeteria.", "Employees may claim a travel allowance.",
                       "Interns may use the cafeteria.", "Guests may enter the cafeteria."]:
            with self.subTest(answer=answer):
                summary, results = check(POLICY, answer)
                self.assertEqual(summary, "unsupported")
                self.assertEqual(results[0].evidence, [])

    def test_shared_subject_and_new_modal(self):
        summary, results = check("Staff may print forms. Staff must sign forms.",
                                 "Staff may print forms and must sign forms.")
        self.assertEqual(summary, "supported")
        self.assertEqual(results[1].claim, "Staff must sign forms")

    def test_shared_negative(self):
        policy = "Staff must not print forms. Staff must not copy forms."
        summary, results = check(policy, "Staff must not print forms and copy forms.")
        self.assertEqual(summary, "supported")
        self.assertEqual(results[1].claim, "Staff must not copy forms")

    def test_added_detail(self):
        summary, results = check(POLICY, "Guests cannot enter the archive on weekends.")
        self.assertEqual(summary, "unsupported")
        self.assertIn("weekends", results[0].reason)
        self.assertEqual(results[0].evidence, ["Guests cannot enter the archive."])

    def test_dropped_condition(self):
        self.assertEqual(check(POLICY, "Contractors may enter the archive.")[0], "unsupported")

    def test_same_words_different_roles(self):
        summary, _ = check("Managers may review staff.", "Staff may review managers.")
        self.assertEqual(summary, "uncertain")

    def test_negation(self):
        for answer in ["Guests can't enter the archive.", "Guests can not enter the archive."]:
            self.assertEqual(check(POLICY, answer)[0], "supported")
        self.assertEqual(check("Parking is prohibited.", "Parking is permitted.")[0], "contradicted")
        self.assertEqual(check("Staff must attend.", "Staff must not attend.")[0], "contradicted")

    def test_deadline_direction(self):
        for days, verdict in [(3, "unsupported"), (30, "supported"), (45, "contradicted")]:
            with self.subTest(days=days):
                summary, results = check(POLICY, f"Staff must submit receipts within {days} days.")
                self.assertEqual(summary, verdict)
                self.assertEqual(results[0].evidence, ["Staff must submit receipts within 30 days."])
                if days != 30:
                    self.assertIn("30", results[0].reason)
                    self.assertIn(str(days), results[0].reason)

    def test_deadline_scope(self):
        policy = "Staff must respond within 5 business days."
        self.assertEqual(check(policy, "Staff must respond within 2 business days.")[0], "unsupported")
        self.assertEqual(check(policy, "Staff must respond within 2 days.")[0], "unsupported")
        self.assertEqual(check("Staff may respond within 5 days.",
                               "Staff may respond within 2 days.")[0], "uncertain")

    def test_decimal_limit(self):
        policy = "The fee is 2.50%."
        self.assertEqual(check(policy, "The fee is 2.5%.")[0], "supported")
        self.assertEqual(check(policy, "The fee is 2.6%.")[0], "contradicted")

    def test_changed_unit_or_modality(self):
        for answer in ["Staff must submit receipts within 30 hours.",
                       "Staff may submit receipts within 30 days."]:
            self.assertEqual(check(POLICY, answer)[0], "uncertain")

    def test_nonexclusive_quantities(self):
        self.assertEqual(check("Staff may order 3 copies.", "Staff may order 2 copies.")[0],
                         "uncertain")

    def test_conflicts_cite_both_rules(self):
        policy = "The limit is 5 visits. The limit is 8 visits."
        summary, results = check(policy, "The limit is 5 visits.")
        self.assertEqual(summary, "uncertain")
        self.assertEqual(" ".join(results[0].evidence), policy)

    def test_hedged_policy(self):
        self.assertEqual(check("Staff may usually park.", "Staff may park.")[0], "uncertain")

    def test_empty_input(self):
        for policy, answer in [("", "Hello"), (POLICY, "  "), (POLICY, ".")]:
            with self.assertRaises(ValueError):
                check(policy, answer)

    def test_omitted_requirement(self):
        policy = "Staff must sign the form. Staff must attach receipts."
        report = evaluate(policy, "Staff must sign the form.")
        self.assertEqual(report.summary, "supported")
        self.assertEqual(report.missing_required_facts, ["Staff must attach receipts."])
        self.assertEqual(evaluate(policy, policy).missing_required_facts, [])

    def test_compound_requirement(self):
        policy = "Staff must sign the form and attach receipts."
        report = evaluate(policy, "Staff must sign the form.")
        self.assertEqual(report.claims[0].evidence, [policy])
        self.assertEqual(report.missing_required_facts, ["Staff must attach receipts."])
        self.assertEqual(evaluate(policy, policy).missing_required_facts, [])

    def test_conditional_and_optional_rules(self):
        policy = ("Staff may use a taxi. Staff should call ahead. Parking is not required. "
                  "Staff must attach receipts if traveling abroad. Guests cannot enter the archive.")
        report = evaluate(policy, "Staff may use a taxi.")
        self.assertEqual(report.missing_required_facts, [
            "Staff must attach receipts if traveling abroad.", "Guests cannot enter the archive."
        ])

    def test_wrong_facts_are_addressed(self):
        policy = "Staff must file within 30 days. Guests cannot enter the archive."
        report = evaluate(policy, "Staff must file within 45 days. Guests can enter the archive.")
        self.assertEqual(report.summary, "contradicted")
        self.assertEqual(report.missing_required_facts, [])

    def test_conflicting_duplicate_and_ambiguous_rules(self):
        policy = ("Staff must file. Staff must file. Interns may enter. Interns may not enter. "
                  "Guests must usually sign in. Staff shall provide ID. Receipts are required.")
        report = evaluate(policy, "The sky is blue.")
        self.assertEqual(report.missing_required_facts, [
            "Staff must file.", "Staff shall provide ID.", "Receipts are required."
        ])

    def test_coverage_uses_normalized_units_and_roles(self):
        report = evaluate("Staff must report within 48 hours.", "Employees must report within two days.")
        self.assertEqual(report.summary, "supported")
        self.assertEqual(report.missing_required_facts, [])

    def test_cli_omissions(self):
        result = subprocess.run([sys.executable, str(ROOT / "checker.py"), str(EXAMPLES / "policy.txt"),
                                 "--answer-file", str(EXAMPLES / "mixed.txt")],
                                capture_output=True, text=True, check=True)
        self.assertIn("Missing required facts (whole policy):", result.stdout)
        self.assertIn("- Staff must submit receipts within 30 days.", result.stdout)

    def test_cli(self):
        command = [sys.executable, str(ROOT / "checker.py"), str(EXAMPLES / "policy.txt")]
        result = subprocess.run(command + ["--answer", "Guests can enter the archive."],
                                capture_output=True, text=True, check=True)
        self.assertIn("Overall: contradicted", result.stdout)
        self.assertIn('Policy: "Guests cannot enter the archive."', result.stdout)
        self.assertIn("Reason:", result.stdout)
        missing = subprocess.run(command + ["--answer-file", str(EXAMPLES / "missing.txt")],
                                 capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2)
        self.assertIn("missing.txt", missing.stderr)


if __name__ == "__main__":
    unittest.main()
