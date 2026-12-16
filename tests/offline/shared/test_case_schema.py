import pytest

from tests.offline.shared.case_schema import CaseSchemaError, get_case_id, load_case, load_cases


def _valid_case(**overrides):
    case = {
        "case_id": "clarifier_greeting_middle_no_repeat_001",
        "component": "clarifier",
        "risk_id": "clarifier.greeting_once",
        "case_status": "stable",
        "expected": {"repeated_greeting": False},
        "reason": "Regression case for repeated greeting in the middle of collection.",
        "source": {
            "type": "opik",
            "trace_id": "trace-1",
            "span_id": "span-1",
        },
    }
    case.update(overrides)
    return case


def _issue_codes(exc_info):
    return {issue.code for issue in exc_info.value.issues}


def _issue_fields(exc_info):
    return {issue.field for issue in exc_info.value.issues}


def test_load_case_returns_normalized_case_with_helper_fields():
    raw_case = _valid_case()
    case = load_case(raw_case, expected_component="clarifier")

    assert get_case_id(raw_case) == "clarifier_greeting_middle_no_repeat_001"
    assert case.case_id == "clarifier_greeting_middle_no_repeat_001"
    assert case.component == "clarifier"
    assert case.risk_id == "clarifier.greeting_once"
    assert case.case_status == "stable"
    assert case.expected == {"repeated_greeting": False}
    assert case.reason
    assert case.source is not None
    assert case.source.type == "opik"
    assert case.source.trace_id == "trace-1"
    assert case.source.span_id == "span-1"


def test_load_case_accepts_missing_optional_source():
    raw_case = _valid_case()
    raw_case.pop("source")

    case = load_case(raw_case)

    assert case.source is None


def test_load_case_rejects_legacy_id_and_type_fields():
    raw_case = _valid_case(id="TC-001", type="stable")

    with pytest.raises(CaseSchemaError) as exc_info:
        load_case(raw_case)

    assert _issue_codes(exc_info) == {"legacy_field_not_allowed"}
    assert _issue_fields(exc_info) == {"id", "type"}


@pytest.mark.parametrize("case_status", ["rotating", "archived", "", None])
def test_load_case_allows_only_stable_and_candidate_statuses(case_status):
    raw_case = _valid_case(case_status=case_status)

    with pytest.raises(CaseSchemaError) as exc_info:
        load_case(raw_case)

    assert "invalid_case_status" in _issue_codes(exc_info) or (
        "missing_required_field" in _issue_codes(exc_info)
    )
    assert "case_status" in _issue_fields(exc_info)


@pytest.mark.parametrize("field", ["case_id", "component", "risk_id", "reason"])
def test_load_case_requires_non_empty_string_fields(field):
    raw_case = _valid_case(**{field: ""})

    with pytest.raises(CaseSchemaError) as exc_info:
        load_case(raw_case)

    assert "invalid_field_type" in _issue_codes(exc_info)
    assert field in _issue_fields(exc_info)


def test_load_case_requires_expected_mapping():
    with pytest.raises(CaseSchemaError) as exc_info:
        load_case(_valid_case(expected=["not", "a", "mapping"]))

    assert "invalid_field_type" in _issue_codes(exc_info)
    assert "expected" in _issue_fields(exc_info)


def test_load_case_rejects_component_mismatch():
    with pytest.raises(CaseSchemaError) as exc_info:
        load_case(_valid_case(component="info_agent"), expected_component="clarifier")

    assert "component_mismatch" in _issue_codes(exc_info)
    assert "component" in _issue_fields(exc_info)


def test_load_cases_normalizes_multiple_cases():
    cases = load_cases(
        [
            _valid_case(case_id="case-1", case_status="stable"),
            _valid_case(case_id="case-2", case_status="candidate"),
        ],
        expected_component="clarifier",
    )

    assert [case.case_id for case in cases] == ["case-1", "case-2"]
    assert [case.case_status for case in cases] == ["stable", "candidate"]
