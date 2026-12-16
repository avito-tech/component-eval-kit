import pytest

from tests.offline.shared.case_selection import (
    CaseSelection,
    CaseSelectionError,
    describe_selection,
    parse_filter_values,
    select_cases,
)


def _case(
    case_id: str,
    *,
    risk_id: str = "clarifier.gather",
    case_status: str = "stable",
) -> dict:
    return {
        "case_id": case_id,
        "component": "clarifier",
        "risk_id": risk_id,
        "case_status": case_status,
        "expected": {"passed": True},
        "reason": f"Reviewed expected behavior for {case_id}.",
    }


def _issue_codes(exc_info):
    return {issue.code for issue in exc_info.value.issues}


def test_parse_filter_values_supports_repeated_csv_values():
    assert parse_filter_values(["case-1, case-2", "case-3"]) == frozenset(
        {"case-1", "case-2", "case-3"}
    )


def test_parse_filter_values_returns_none_for_empty_input():
    assert parse_filter_values(None) is None
    assert parse_filter_values(["", " , "]) is None


def test_select_cases_without_filters_returns_all_cases_in_dataset_order():
    cases = [_case("case-1"), _case("case-2", case_status="candidate")]

    selected = select_cases(cases)

    assert [case["case_id"] for case in selected] == ["case-1", "case-2"]


def test_select_cases_by_case_id_preserves_dataset_order():
    cases = [_case("case-1"), _case("case-2"), _case("case-3")]
    selection = CaseSelection(case_ids=frozenset({"case-3", "case-1"}))

    selected = select_cases(cases, selection)

    assert [case["case_id"] for case in selected] == ["case-1", "case-3"]


def test_select_cases_by_risk_id():
    cases = [
        _case("case-1", risk_id="clarifier.gather"),
        _case("case-2", risk_id="clarifier.summary"),
        _case("case-3", risk_id="clarifier.gather"),
    ]
    selection = CaseSelection(risk_ids=frozenset({"clarifier.gather"}))

    selected = select_cases(cases, selection)

    assert [case["case_id"] for case in selected] == ["case-1", "case-3"]


def test_select_cases_by_case_status_excludes_candidates():
    cases = [
        _case("stable-1", case_status="stable"),
        _case("candidate-1", case_status="candidate"),
        _case("stable-2", case_status="stable"),
    ]
    selection = CaseSelection(case_statuses=frozenset({"stable"}))

    selected = select_cases(cases, selection)

    assert [case["case_id"] for case in selected] == ["stable-1", "stable-2"]


def test_select_cases_combines_filters_as_intersection():
    cases = [
        _case("case-1", risk_id="clarifier.gather", case_status="candidate"),
        _case("case-2", risk_id="clarifier.gather", case_status="stable"),
        _case("case-3", risk_id="clarifier.summary", case_status="stable"),
    ]
    selection = CaseSelection(
        risk_ids=frozenset({"clarifier.gather"}),
        case_statuses=frozenset({"stable"}),
    )

    selected = select_cases(cases, selection)

    assert [case["case_id"] for case in selected] == ["case-2"]


def test_select_cases_reports_unknown_case_id():
    cases = [_case("case-1")]
    selection = CaseSelection(case_ids=frozenset({"missing-case"}))

    with pytest.raises(CaseSelectionError) as exc_info:
        select_cases(cases, selection)

    assert _issue_codes(exc_info) == {"unknown_case_id"}
    assert exc_info.value.issues[0].value == "missing-case"


def test_select_cases_reports_unknown_risk_id():
    cases = [_case("case-1", risk_id="clarifier.gather")]
    selection = CaseSelection(risk_ids=frozenset({"clarifier.unknown"}))

    with pytest.raises(CaseSelectionError) as exc_info:
        select_cases(cases, selection)

    assert _issue_codes(exc_info) == {"unknown_risk_id"}
    assert exc_info.value.issues[0].value == "clarifier.unknown"


def test_case_selection_rejects_invalid_case_status_filter():
    with pytest.raises(CaseSelectionError) as exc_info:
        CaseSelection(case_statuses=frozenset({"rotating"}))

    assert _issue_codes(exc_info) == {"invalid_case_status"}


def test_describe_selection_includes_subset_filters():
    selection = CaseSelection(
        case_ids=frozenset({"case-1"}),
        risk_ids=frozenset({"clarifier.gather"}),
        case_statuses=frozenset({"stable"}),
    )

    assert describe_selection(selected_count=1, total_count=3, selection=selection) == (
        "subset: 1/3 cases (case_id=case-1; risk_id=clarifier.gather; case_status=stable)"
    )
