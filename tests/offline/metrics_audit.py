"""
Audit METRICS.md risk taxonomy against dataset coverage.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence

import yaml

from tests.offline.shared.risk_index import RiskRecord, build_risk_index

Severity = Literal["error", "warning"]

DEFAULT_OFFLINE_ROOT = Path("tests/offline")


@dataclass(frozen=True)
class RiskCoverage:
    component: str
    risk_id: str
    stable_cases: int
    candidate_cases: int
    total_cases: int
    unit_test: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MetricsFinding:
    severity: Severity
    component: str
    file_path: str
    risk_id: str | None
    case_id: str | None
    field: str
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MetricsAuditResult:
    risks: tuple[RiskCoverage, ...]
    findings: tuple[MetricsFinding, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "risks": [risk.to_dict() for risk in self.risks],
            "findings": [finding.to_dict() for finding in self.findings],
        }


def _linked_test(risk: RiskRecord) -> str | None:
    """Identify a documented test without importing or executing project code."""
    name = "test_" + risk.risk_id.split(".", 1)[1].replace(".", "_")
    path = Path(risk.source_path)
    test = path.with_name(name + ".py")
    if not test.is_file() or test.is_symlink():
        return None
    line = path.read_text(encoding="utf-8").splitlines()[risk.source_line - 1]
    if f"[Unit test]({test.name})" not in line:
        return None
    try:
        tree = ast.parse(test.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeError):
        return None
    if any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name for node in tree.body):
        return test.name
    return None


def audit_metrics(root: Path = DEFAULT_OFFLINE_ROOT) -> MetricsAuditResult:
    metrics_paths = sorted(root.glob("*/METRICS.md"))
    dataset_paths = sorted(root.glob("*/dataset.yaml"))
    risk_index = build_risk_index(metrics_paths)

    findings: list[MetricsFinding] = []
    coverage: dict[str, Counter[str]] = defaultdict(Counter)

    for dataset_path in dataset_paths:
        component = dataset_path.parent.name
        raw_dataset = yaml.safe_load(dataset_path.read_text())
        for raw_case in _dataset_cases(raw_dataset):
            case_id = raw_case.get("case_id")
            risk_id = raw_case.get("risk_id")
            case_status = raw_case.get("case_status")

            if not isinstance(risk_id, str):
                continue
            if risk_id not in risk_index:
                findings.append(
                    MetricsFinding(
                        severity="error",
                        component=component,
                        file_path=str(dataset_path),
                        risk_id=risk_id,
                        case_id=case_id if isinstance(case_id, str) else None,
                        field="risk_id",
                        code="unknown_risk_id",
                        message=f"dataset case references unknown risk_id {risk_id!r}",
                    )
                )
                continue
            if isinstance(case_status, str):
                coverage[risk_id][case_status] += 1

    records = _coverage_records(risk_index, coverage)
    for record in records:
        risk = risk_index[record.risk_id]
        if record.total_cases == 0 and not record.unit_test:
            findings.append(
                MetricsFinding(
                    severity="warning",
                    component=risk.component,
                    file_path=risk.source_path,
                    risk_id=risk.risk_id,
                    case_id=None,
                    field="risk_id",
                    code="risk_without_dataset_coverage",
                    message=f"risk_id {risk.risk_id!r} has no dataset cases",
                )
            )

    return MetricsAuditResult(
        risks=tuple(records),
        findings=tuple(findings),
    )


def has_errors(result: MetricsAuditResult) -> bool:
    return any(finding.severity == "error" for finding in result.findings)


def _dataset_cases(raw_dataset: Any) -> Sequence[Mapping[str, Any]]:
    if not isinstance(raw_dataset, Mapping):
        return ()
    raw_cases = raw_dataset.get("test_cases")
    if not isinstance(raw_cases, list):
        return ()
    return [case for case in raw_cases if isinstance(case, Mapping)]


def _coverage_records(
    risk_index: Mapping[str, RiskRecord],
    coverage: Mapping[str, Counter[str]],
) -> list[RiskCoverage]:
    records: list[RiskCoverage] = []
    for risk_id in sorted(risk_index):
        risk = risk_index[risk_id]
        counts = coverage.get(risk_id, Counter())
        stable_cases = counts["stable"]
        candidate_cases = counts["candidate"]
        records.append(
            RiskCoverage(
                component=risk.component,
                risk_id=risk_id,
                stable_cases=stable_cases,
                candidate_cases=candidate_cases,
                total_cases=stable_cases + candidate_cases,
                unit_test=_linked_test(risk),
            )
        )
    return records


def _format_human(result: MetricsAuditResult) -> str:
    lines = ["metrics audit:"]
    lines.append("coverage:")
    for risk in result.risks:
        lines.append(
            f"- {risk.risk_id}: stable={risk.stable_cases}, "
            f"candidate={risk.candidate_cases}, total={risk.total_cases}"
            + (f", linked unit test={risk.unit_test}" if risk.unit_test else "")
        )

    if result.findings:
        lines.append("findings:")
        for finding in result.findings:
            case_part = f" case={finding.case_id}" if finding.case_id else ""
            risk_part = f" risk={finding.risk_id}" if finding.risk_id else ""
            lines.append(
                f"- {finding.severity} {finding.code} component={finding.component}"
                f"{risk_part}{case_part}: {finding.message}"
            )
    else:
        lines.append("findings: none")
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit METRICS.md risk coverage.")
    parser.add_argument("root", nargs="?", type=Path, default=DEFAULT_OFFLINE_ROOT)
    parser.add_argument("--json", action="store_true", help="Print audit result as JSON.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    result = audit_metrics(args.root)
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(_format_human(result))
    return 1 if has_errors(result) else 0


if __name__ == "__main__":
    sys.exit(main())
