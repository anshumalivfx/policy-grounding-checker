"""Regression cases for compound claims, exceptions and numeric scope."""

import unittest

from checker import check


class GroundingTests(unittest.TestCase):
    def test_joined_conditions(self):
        policy = "Employees may work remotely only if their manager approves and their probation has ended."
        summary, results = check(policy, policy)
        self.assertEqual(summary, "supported")
        self.assertEqual([item.claim for item in results], [policy.rstrip(".")])
        self.assertEqual(results[0].evidence, [policy])
        for missing in ["their manager approves", "their probation has ended"]:
            answer = f"Employees may work remotely only if {missing}."
            self.assertEqual(check(policy, answer)[0], "unsupported")

    def test_reimbursement_paraphrase(self):
        policy = "Employees may request reimbursement for taxi fares after 9 pm with manager approval."
        answer = "Staff may request reimbursement for cab fares after 9 pm with supervisor approval."
        summary, results = check(policy, answer)
        self.assertEqual(summary, "supported")
        self.assertEqual(results[0].evidence, [policy])
        self.assertEqual(results[0].claim, answer.rstrip("."))
        self.assertIn("supervisor", results[0].reason)
        for changed in [answer.replace("after", "before"), answer.replace("with supervisor approval", "")]:
            self.assertNotEqual(check(policy, changed)[0], "supported")
        for distinct in ["Staff may use taxis.", "Employees may request supervisor approval."]:
            self.assertNotEqual(check(policy + " " + distinct, answer)[0], "supported")

    def test_subgroup_exception(self):
        general = "Employees may work remotely up to 2 days per week."
        ban = "Employees on probation cannot work remotely."
        summary, results = check(general + " " + ban, general)
        self.assertEqual(summary, "uncertain")
        self.assertEqual(results[0].evidence, [general, ban])
        answer = "Employees on probation may work remotely up to 2 days per week."
        summary, results = check(general + " " + ban, answer)
        self.assertEqual(summary, "contradicted")
        self.assertEqual(results[0].evidence, [ban])
        self.assertEqual(check(general + " Employees on probation cannot travel.", general)[0],
                         "supported")
        self.assertEqual(check(general + " " + ban, general + " Employees on probation can work remotely.")[0],
                         "mixed")

    def test_multiple_limits(self):
        policy = "Staff must submit up to 3 receipts within 30 days."
        for count, days, verdict in [(3, 45, "contradicted"), (3, 15, "unsupported"),
                                     (4, 30, "contradicted"), (4, 45, "uncertain")]:
            with self.subTest(count=count, days=days):
                answer = f"Staff must submit up to {count} receipts within {days} days."
                summary, results = check(policy, answer)
                self.assertEqual(summary, verdict)
                self.assertEqual(results[0].evidence, [policy])
                if count == 3:
                    self.assertIn("30 days", results[0].reason)

    def test_elapsed_time(self):
        policy = "Staff must report incidents within 48 hours of discovery."
        for days, verdict in [(1, "unsupported"), (2, "supported"), (3, "contradicted")]:
            answer = f"Staff must report incidents within {days} days of discovery."
            self.assertEqual(check(policy, answer)[0], verdict)
        conflict = policy + " Staff must report incidents within 3 days of discovery."
        self.assertEqual(check(conflict, policy)[0], "uncertain")
        for changed in ["2 business days", "2 calendar days", "2 days of approval"]:
            answer = "Staff must report incidents within " + changed + "."
            self.assertNotEqual(check(policy, answer)[0], "supported")

    def test_passive_permission(self):
        policy = "Staff must submit receipts within 30 days. Guests cannot enter the archive."
        for phrase in ["are allowed into", "can enter", "are permitted to enter"]:
            answer = f"Staff must submit receipts within 30 days, but guests {phrase} the archive."
            summary, results = check(policy, answer)
            self.assertEqual(summary, "mixed")
            self.assertEqual([r.verdict for r in results], ["supported", "contradicted"])
            self.assertEqual(results[1].evidence, ["Guests cannot enter the archive."])
        self.assertEqual(check(policy, "Guests are not allowed into the archive.")[0], "supported")

    def test_actor_and_currency(self):
        policy = "Employees may claim up to $500 per trip. Contractors may claim up to $200 per trip."
        summary, results = check(policy, "Contractors may claim up to $500 per trip.")
        self.assertEqual(summary, "contradicted")
        self.assertEqual(results[0].evidence, ["Contractors may claim up to $200 per trip."])
        self.assertEqual(check(policy, "Contractors may claim up to £200 per trip.")[0], "uncertain")

    def test_qualified_pronoun(self):
        policy = "Guests cannot enter the archive without written approval. Guests with written approval may enter the archive."
        answer = "Guests with written approval may enter the archive. They can also photograph records."
        summary, results = check(policy, answer)
        self.assertEqual(summary, "mixed")
        self.assertEqual([r.verdict for r in results], ["supported", "unsupported"])
        self.assertEqual(results[1].claim, "Guests with written approval can photograph records")
        self.assertEqual(results[1].evidence, [])


if __name__ == "__main__":
    unittest.main()
