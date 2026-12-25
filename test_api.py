import unittest

from fastapi.testclient import TestClient

from api import app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_examples(self):
        samples = self.client.get("/api/examples").json()
        self.assertEqual(len(samples["answers"]), 6)
        for name, answer in samples["answers"].items():
            with self.subTest(name=name):
                response = self.client.post("/api/check", json={"policy": samples["policy"], "answer": answer})
                self.assertEqual(response.status_code, 200)
                report = response.json()
                self.assertEqual(report["summary"], name)
                self.assertTrue(report["claims"][0]["reason"])
                if name == "mixed":
                    self.assertEqual(report["claims"][1]["evidence"], [])

    def test_invalid_input(self):
        for answer in ["  ", ".", "x" * 5001]:
            response = self.client.post("/api/check", json={"policy": "Staff may print.", "answer": answer})
            self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
