from tests.offline.local_model.metrics import MetricResult


def print_report(results: list[MetricResult]) -> None:
    for result in results:
        print(
            f'{result.test_case_id} {"PASS" if result.passed else "FAIL"} '
            f'completion_valid={result.completion_valid_passed} intent_matches={result.intent_matches_passed} '
            f'actions_match={result.actions_match_passed} pizza_fields_match={result.pizza_fields_match_passed} '
            f'intent={result.intent} edits={result.edits}'
        )
