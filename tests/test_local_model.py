import json
import unittest
from io import BytesIO
from unittest.mock import patch

from local_model import LocalModel, decode


class LocalModelTests(unittest.TestCase):
    def test_invalid_generated_plan_still_falls_back_in_chat(self):
        response = {"choices": [{"message": {"content": '{"language":"Other"}'}, "finish_reason": "stop"}]}
        with patch("local_model.build_opener") as build_opener, self.assertLogs(level="WARNING"):
            build_opener.return_value.open.return_value = BytesIO(json.dumps(response).encode())
            plan = LocalModel("test-model", 11435)("one small margherita")
        self.assertEqual(plan.edits[0].pizza.kind, "margherita")

    def test_other_language_requires_complete_unclear_plan(self):
        other = {"language": "Other", "intent": "unclear", "edits": []}
        self.assertEqual(decode(other), "unsupported_language")
        for invalid in (
            {"language": "Other"},
            {**other, "intent": "menu"},
            {**other, "edits": {}},
            {**other, "edits": [{"action": "add", "pizza": {"kind": "pepperoni"}}]},
            {**other, "total": None},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                decode(invalid)
