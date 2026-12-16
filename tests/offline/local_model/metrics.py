from dataclasses import dataclass
from typing import Any, Mapping

from language import Plan
from tests.offline.local_model.runner import Observation


@dataclass(frozen=True)
class MetricResult:
    test_case_id: str
    risk_id: str
    phrase: str
    intent: str | None
    edits: list[dict]
    finish_reason: str | None
    completion_valid_passed: bool
    intent_matches_passed: bool
    actions_match_passed: bool
    pizza_fields_match_passed: bool
    passed: bool


def evaluate(case: Mapping[str, Any], output: Observation) -> MetricResult:
    expected = case['expected']
    plan = output.plan
    intent: str | None
    edits = []
    if isinstance(plan, Plan):
        intent = 'edit' if plan.edits else 'unclear'
        edits = [
            {'action': edit.action, 'kind': edit.pizza.kind, 'size': edit.pizza.size, 'qty': edit.pizza.qty}
            for edit in plan.edits
        ]
    else:
        intent = plan

    expected_edits = expected['edits']
    completion_valid = output.finish_reason == 'stop' and plan is not None
    intent_matches = intent == expected['intent']
    actions_match = [edit['action'] for edit in edits] == [edit['action'] for edit in expected_edits]
    pizza_fields_match = [pizza_fields(edit) for edit in edits] == [
        pizza_fields(edit) for edit in expected_edits
    ]
    return MetricResult(
        test_case_id=case['case_id'],
        risk_id=case['risk_id'],
        phrase=case['user_message'],
        intent=intent,
        edits=edits,
        finish_reason=output.finish_reason,
        completion_valid_passed=completion_valid,
        intent_matches_passed=intent_matches,
        actions_match_passed=actions_match,
        pizza_fields_match_passed=pizza_fields_match,
        passed=completion_valid and intent_matches and actions_match and pizza_fields_match,
    )


def pizza_fields(edit: dict) -> tuple:
    return edit['kind'], edit['size'], edit['qty']
