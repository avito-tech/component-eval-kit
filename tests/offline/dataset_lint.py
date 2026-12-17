"""
Lint offline eval datasets against the MVP case schema.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence

import yaml

from tests.offline.shared.case_schema import CaseSchemaError, load_case
from tests.offline.shared.dataset_utils import dataset_pass_threshold
from tests.offline.shared.risk_index import RiskRecord, build_risk_index

Severity = Literal["error", "warning"]

DEFAULT_DATASET_PATHS = tuple(sorted(Path("tests/offline").glob("*/dataset.yaml")))


@dataclass(frozen=True)
class LintFinding:
    severity: Severity
    component: str
    dataset_path: str
    case_id: str | None
    field: str
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def lint_dataset(
    path: Path,
    *,
    risk_index: Mapping[str, RiskRecord] | None = None,
) -> list[LintFinding]:
    component = path.parent.name
    dataset_path = str(path)
    findings: list[LintFinding] = []
    known_risks = risk_index if risk_index is not None else _risk_index_for_dataset(path)

    try:
        raw_dataset = yaml.safe_load(path.read_text())
    except OSError as exc:
        return [
            LintFinding(
                severity="error",
                component=component,
                dataset_path=dataset_path,
                case_id=None,
                field="dataset_path",
                code="dataset_read_failed",
                message=str(exc),
            )
        ]

    if not isinstance(raw_dataset, Mapping):
        return [
            LintFinding(
                severity="error",
                component=component,
                dataset_path=dataset_path,
                case_id=None,
                field="dataset",
                code="invalid_dataset_format",
                message="dataset must be a mapping",
            )
        ]

    raw_cases = raw_dataset.get("test_cases")
    if not isinstance(raw_cases, list):
        return [
            LintFinding(
                severity="error",
                component=component,
                dataset_path=dataset_path,
                case_id=None,
                field="test_cases",
                code="invalid_dataset_format",
                message="dataset must define test_cases as a list",
            )
        ]

    try:
        dataset_pass_threshold(raw_dataset)
    except ValueError as exc:
        findings.append(
            LintFinding(
                severity="error",
                component=component,
                dataset_path=dataset_path,
                case_id=None,
                field="pass_threshold",
                code="invalid_pass_threshold",
                message=str(exc),
            )
        )

    seen_case_ids: dict[str, int] = {}
    for index, raw_case in enumerate(raw_cases):
        if not isinstance(raw_case, Mapping):
            findings.append(
                LintFinding(
                    severity="error",
                    component=component,
                    dataset_path=dataset_path,
                    case_id=None,
                    field=f"test_cases[{index}]",
                    code="invalid_case_format",
                    message="test case must be a mapping",
                )
            )
            continue

        case_id = raw_case.get("case_id") if isinstance(raw_case.get("case_id"), str) else None
        findings.extend(
            _schema_findings(raw_case, path=path, component=component, case_id=case_id)
        )

        if case_id:
            if case_id in seen_case_ids:
                findings.append(
                    LintFinding(
                        severity="error",
                        component=component,
                        dataset_path=dataset_path,
                        case_id=case_id,
                        field="case_id",
                        code="duplicate_case_id",
                        message=(
                            f"case_id {case_id!r} is duplicated; first occurrence "
                            f"at index {seen_case_ids[case_id]}"
                        ),
                    )
                )
            else:
                seen_case_ids[case_id] = index

        risk_id = raw_case.get("risk_id")
        if isinstance(risk_id, str) and risk_id and not risk_id.startswith(f"{component}."):
            findings.append(
                LintFinding(
                    severity="error",
                    component=component,
                    dataset_path=dataset_path,
                    case_id=case_id,
                    field="risk_id",
                    code="risk_namespace_mismatch",
                    message=f"risk_id must start with {component}.",
                )
            )
        elif isinstance(risk_id, str) and risk_id and known_risks and risk_id not in known_risks:
            findings.append(
                LintFinding(
                    severity="error",
                    component=component,
                    dataset_path=dataset_path,
                    case_id=case_id,
                    field="risk_id",
                    code="unknown_risk_id",
                    message=f"risk_id {risk_id!r} is not defined in METRICS.md",
                )
            )

    return findings


def lint_datasets(paths: Sequence[Path]) -> list[LintFinding]:
    findings: list[LintFinding] = []
    risk_indexes = {
        root: build_risk_index(sorted(root.glob("*/METRICS.md")))
        for root in {path.parent.parent for path in paths}
    }
    for path in paths:
        findings.extend(lint_dataset(path, risk_index=risk_indexes.get(path.parent.parent)))
    return findings


def has_errors(findings: Sequence[LintFinding]) -> bool:
    return any(finding.severity == "error" for finding in findings)


def _schema_findings(
    raw_case: Mapping[str, Any],
    *,
    path: Path,
    component: str,
    case_id: str | None,
) -> list[LintFinding]:
    try:
        load_case(raw_case, expected_component=component)
    except CaseSchemaError as exc:
        return [
            LintFinding(
                severity="error",
                component=component,
                dataset_path=str(path),
                case_id=issue.case_id or case_id,
                field=issue.field,
                code=issue.code,
                message=issue.message,
            )
            for issue in exc.issues
        ]
    return []


def _risk_index_for_dataset(path: Path) -> dict[str, RiskRecord]:
    root = path.parent.parent
    metrics_paths = sorted(root.glob("*/METRICS.md"))
    if not metrics_paths:
        return {}
    return build_risk_index(metrics_paths)


def _format_human(findings: Sequence[LintFinding]) -> str:
    if not findings:
        return "dataset lint: OK"

    lines = ["dataset lint findings:"]
    for finding in findings:
        case_part = f" case={finding.case_id}" if finding.case_id else ""
        lines.append(
            f"- {finding.severity} {finding.code} "
            f"{finding.dataset_path} field={finding.field}{case_part}: {finding.message}"
        )
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lint offline eval dataset YAML files.")
    parser.add_argument(
        "datasets",
        nargs="*",
        type=Path,
        default=list(DEFAULT_DATASET_PATHS),
        help="Dataset paths. Defaults to tests/offline/*/dataset.yaml.",
    )
    parser.add_argument("--json", action="store_true", help="Print structured findings as JSON.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    findings = lint_datasets(args.datasets)
    if args.json:
        print(
            json.dumps([finding.to_dict() for finding in findings], ensure_ascii=False, indent=2)
        )
    else:
        print(_format_human(findings))
    return 1 if has_errors(findings) else 0


if __name__ == "__main__":
    sys.exit(main())
