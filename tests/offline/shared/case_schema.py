"""
Shared schema helpers for offline eval dataset cases.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Mapping, Sequence

CaseStatus = Literal["stable", "candidate"]

ALLOWED_CASE_STATUSES: frozenset[str] = frozenset({"stable", "candidate"})
LEGACY_TOP_LEVEL_FIELDS: frozenset[str] = frozenset({"id", "type"})


@dataclass(frozen=True)
class CaseSchemaIssue:
    code: str
    field: str
    message: str
    case_id: str | None = None


class CaseSchemaError(ValueError):
    def __init__(self, issues: Sequence[CaseSchemaIssue]) -> None:
        self.issues = tuple(issues)
        super().__init__("; ".join(issue.message for issue in self.issues))


@dataclass(frozen=True)
class CaseSource:
    type: str
    trace_id: str | None = None
    span_id: str | None = None
    raw: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class OfflineCase:
    case_id: str
    component: str
    risk_id: str
    case_status: CaseStatus
    expected: Mapping[str, Any]
    reason: str
    source: CaseSource | None
    raw: Mapping[str, Any]


def load_case(
    raw_case: Mapping[str, Any], *, expected_component: str | None = None
) -> OfflineCase:
    """
    Validate and normalize a single raw YAML case.

    Legacy top-level fields are intentionally rejected instead of being treated as aliases.
    """
    issues: list[CaseSchemaIssue] = []
    raw_case_id = raw_case.get("case_id")
    case_id = raw_case_id if isinstance(raw_case_id, str) else None

    for field in sorted(LEGACY_TOP_LEVEL_FIELDS.intersection(raw_case)):
        issues.append(
            CaseSchemaIssue(
                code="legacy_field_not_allowed",
                field=field,
                case_id=case_id,
                message=f"legacy field {field!r} is not supported; use the new case schema",
            )
        )

    case_id_value = _required_str(raw_case, "case_id", issues, case_id)
    component = _required_str(raw_case, "component", issues, case_id)
    risk_id = _required_str(raw_case, "risk_id", issues, case_id)
    case_status = _case_status(raw_case, issues, case_id)
    expected = _required_mapping(raw_case, "expected", issues, case_id)
    reason = _required_str(raw_case, "reason", issues, case_id)
    source = _optional_source(raw_case, issues, case_id)

    if (
        expected_component is not None
        and component is not None
        and component != expected_component
    ):
        issues.append(
            CaseSchemaIssue(
                code="component_mismatch",
                field="component",
                case_id=case_id,
                message=(
                    f"case component {component!r} does not match expected "
                    f"component {expected_component!r}"
                ),
            )
        )

    if issues:
        raise CaseSchemaError(issues)

    return OfflineCase(
        case_id=case_id_value,
        component=component,
        risk_id=risk_id,
        case_status=case_status,
        expected=expected,
        reason=reason,
        source=source,
        raw=raw_case,
    )


def load_cases(
    raw_cases: Sequence[Mapping[str, Any]], *, expected_component: str | None = None
) -> list[OfflineCase]:
    return [load_case(raw_case, expected_component=expected_component) for raw_case in raw_cases]


def get_case_id(raw_case: Mapping[str, Any]) -> str:
    value = raw_case["case_id"]
    if not isinstance(value, str) or not value.strip():
        raise ValueError("case_id must be a non-empty string")
    return value


def _required_str(
    raw_case: Mapping[str, Any],
    field: str,
    issues: list[CaseSchemaIssue],
    case_id: str | None,
) -> str:
    value = raw_case.get(field)
    if value is None:
        issues.append(
            CaseSchemaIssue(
                code="missing_required_field",
                field=field,
                case_id=case_id,
                message=f"case must define {field}",
            )
        )
        return ""
    if not isinstance(value, str) or not value.strip():
        issues.append(
            CaseSchemaIssue(
                code="invalid_field_type",
                field=field,
                case_id=case_id,
                message=f"case field {field} must be a non-empty string",
            )
        )
        return ""
    return value


def _required_mapping(
    raw_case: Mapping[str, Any],
    field: str,
    issues: list[CaseSchemaIssue],
    case_id: str | None,
) -> Mapping[str, Any]:
    value = raw_case.get(field)
    if value is None:
        issues.append(
            CaseSchemaIssue(
                code="missing_required_field",
                field=field,
                case_id=case_id,
                message=f"case must define {field}",
            )
        )
        return {}
    if not isinstance(value, Mapping):
        issues.append(
            CaseSchemaIssue(
                code="invalid_field_type",
                field=field,
                case_id=case_id,
                message=f"case field {field} must be a mapping",
            )
        )
        return {}
    return value


def _case_status(
    raw_case: Mapping[str, Any],
    issues: list[CaseSchemaIssue],
    case_id: str | None,
) -> CaseStatus:
    value = raw_case.get("case_status")
    if value is None:
        issues.append(
            CaseSchemaIssue(
                code="missing_required_field",
                field="case_status",
                case_id=case_id,
                message="case must define case_status",
            )
        )
        return "candidate"
    if value not in ALLOWED_CASE_STATUSES:
        issues.append(
            CaseSchemaIssue(
                code="invalid_case_status",
                field="case_status",
                case_id=case_id,
                message="case_status must be one of: candidate, stable",
            )
        )
        return "candidate"
    return value


def _optional_source(
    raw_case: Mapping[str, Any],
    issues: list[CaseSchemaIssue],
    case_id: str | None,
) -> CaseSource | None:
    value = raw_case.get("source")
    if value is None:
        return None
    if not isinstance(value, Mapping):
        issues.append(
            CaseSchemaIssue(
                code="invalid_field_type",
                field="source",
                case_id=case_id,
                message="case field source must be a mapping when present",
            )
        )
        return None

    source_type = value.get("type")
    if not isinstance(source_type, str) or not source_type.strip():
        issues.append(
            CaseSchemaIssue(
                code="invalid_source",
                field="source.type",
                case_id=case_id,
                message="case source.type must be a non-empty string when source is present",
            )
        )
        return None

    trace_id = _optional_source_str(value, "trace_id", issues, case_id)
    span_id = _optional_source_str(value, "span_id", issues, case_id)
    return CaseSource(type=source_type, trace_id=trace_id, span_id=span_id, raw=value)


def _optional_source_str(
    source: Mapping[str, Any],
    field: str,
    issues: list[CaseSchemaIssue],
    case_id: str | None,
) -> str | None:
    value = source.get(field)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        issues.append(
            CaseSchemaIssue(
                code="invalid_source",
                field=f"source.{field}",
                case_id=case_id,
                message=f"case source.{field} must be a non-empty string when present",
            )
        )
        return None
    return value
