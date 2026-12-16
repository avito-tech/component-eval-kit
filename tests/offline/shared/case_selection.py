"""
Shared case selection helpers for offline eval runs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from tests.offline.shared.case_schema import ALLOWED_CASE_STATUSES, load_case


@dataclass(frozen=True)
class CaseSelectionIssue:
    code: str
    field: str
    message: str
    value: str | None = None


class CaseSelectionError(ValueError):
    def __init__(self, issues: Sequence[CaseSelectionIssue]) -> None:
        self.issues = tuple(issues)
        super().__init__("; ".join(issue.message for issue in self.issues))


@dataclass(frozen=True)
class CaseSelection:
    case_ids: frozenset[str] | None = None
    risk_ids: frozenset[str] | None = None
    case_statuses: frozenset[str] | None = None

    def __post_init__(self) -> None:
        issues: list[CaseSelectionIssue] = []
        _validate_non_empty_values(self.case_ids, field="case_id", issues=issues)
        _validate_non_empty_values(self.risk_ids, field="risk_id", issues=issues)
        _validate_non_empty_values(self.case_statuses, field="case_status", issues=issues)

        if self.case_statuses:
            for status in sorted(self.case_statuses):
                if status not in ALLOWED_CASE_STATUSES:
                    issues.append(
                        CaseSelectionIssue(
                            code="invalid_case_status",
                            field="case_status",
                            value=status,
                            message="case_status filter must be one of: candidate, stable",
                        )
                    )

        if issues:
            raise CaseSelectionError(issues)

    @property
    def has_filters(self) -> bool:
        return bool(self.case_ids or self.risk_ids or self.case_statuses)


def parse_filter_values(values: Sequence[str] | None) -> frozenset[str] | None:
    """
    Parse repeated CLI values with optional CSV fragments.

    Example: ["a,b", "c"] -> frozenset({"a", "b", "c"}).
    """
    if not values:
        return None

    parsed = frozenset(
        part.strip() for value in values for part in value.split(",") if part.strip()
    )
    return parsed or None


def select_cases(
    raw_cases: Sequence[Mapping[str, Any]],
    selection: CaseSelection | None = None,
) -> list[Mapping[str, Any]]:
    """
    Return dataset cases matching the requested filters while preserving dataset order.
    """
    selection = selection or CaseSelection()
    if not selection.has_filters:
        return list(raw_cases)

    cases = [load_case(raw_case) for raw_case in raw_cases]
    issues = _unknown_filter_issues(cases, selection)
    if issues:
        raise CaseSelectionError(issues)

    selected: list[Mapping[str, Any]] = []
    for case in cases:
        if selection.case_ids and case.case_id not in selection.case_ids:
            continue
        if selection.risk_ids and case.risk_id not in selection.risk_ids:
            continue
        if selection.case_statuses and case.case_status not in selection.case_statuses:
            continue
        selected.append(case.raw)
    return selected


def describe_selection(
    *,
    selected_count: int,
    total_count: int,
    selection: CaseSelection | None = None,
) -> str:
    selection = selection or CaseSelection()
    if not selection.has_filters:
        return f"full dataset: {selected_count}/{total_count} cases"

    filters: list[str] = []
    if selection.case_ids:
        filters.append("case_id=" + ",".join(sorted(selection.case_ids)))
    if selection.risk_ids:
        filters.append("risk_id=" + ",".join(sorted(selection.risk_ids)))
    if selection.case_statuses:
        filters.append("case_status=" + ",".join(sorted(selection.case_statuses)))
    return f"subset: {selected_count}/{total_count} cases ({'; '.join(filters)})"


def _unknown_filter_issues(
    cases: Sequence[Any],
    selection: CaseSelection,
) -> list[CaseSelectionIssue]:
    issues: list[CaseSelectionIssue] = []

    if selection.case_ids:
        known_case_ids = {case.case_id for case in cases}
        for case_id in sorted(selection.case_ids - known_case_ids):
            issues.append(
                CaseSelectionIssue(
                    code="unknown_case_id",
                    field="case_id",
                    value=case_id,
                    message=f"case_id {case_id!r} was not found in dataset",
                )
            )

    if selection.risk_ids:
        known_risk_ids = {case.risk_id for case in cases}
        for risk_id in sorted(selection.risk_ids - known_risk_ids):
            issues.append(
                CaseSelectionIssue(
                    code="unknown_risk_id",
                    field="risk_id",
                    value=risk_id,
                    message=f"risk_id {risk_id!r} was not found in dataset",
                )
            )

    return issues


def _validate_non_empty_values(
    values: frozenset[str] | None,
    *,
    field: str,
    issues: list[CaseSelectionIssue],
) -> None:
    if not values:
        return
    for value in sorted(values):
        if not isinstance(value, str) or not value.strip():
            issues.append(
                CaseSelectionIssue(
                    code="invalid_filter_value",
                    field=field,
                    value=value if isinstance(value, str) else None,
                    message=f"{field} filter values must be non-empty strings",
                )
            )
