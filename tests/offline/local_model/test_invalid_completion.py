"""Check model failure handling without relying on a live model to fail."""

from io import BytesIO
import json
from unittest.mock import patch

import pytest

from tests.offline.local_model.metrics import evaluate
from tests.offline.local_model.runner import run_plan
from tests.offline.shared.compare_utils import _failed_metric_fields


@pytest.mark.parametrize("reason,content", [("length", "{"), ("stop", "invalid JSON")])
def test_invalid_completion(reason, content):
    case = {
        "case_id": "invalid-response", "risk_id": "local_model.invalid_completion",
        "user_message": "One small pepperoni",
        "expected": {"intent": "edit", "edits": [
            {"action": "add", "kind": "pepperoni", "size": "small", "qty": 1},
        ]},
    }
    reply = {"choices": [{"message": {"content": content}, "finish_reason": reason}]}
    with patch("local_model.build_opener") as opener, patch(
        "tests.offline.local_model.runner.log_llm_call"
    ) as log_call, patch("tests.offline.local_model.runner.register_llm_call_start"):
        opener.return_value.open.return_value = BytesIO(json.dumps(reply).encode())
        observation = run_plan(case)
    assert observation.plan is None
    assert observation.finish_reason == reason
    assert log_call.call_args.kwargs["status"] == "invalid_completion"
    result = evaluate(case, observation)
    assert not result.passed
    assert set(_failed_metric_fields(result)) == {
        "completion_valid_passed", "intent_matches_passed",
        "actions_match_passed", "pizza_fields_match_passed",
    }
