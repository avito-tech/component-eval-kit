"""
Build a human-readable PR summary from offline eval run artifacts.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from tests.offline.pr_plan import build_pr_plan
from tests.offline.shared.bootstrap import CI_VERDICTS, INSUFFICIENT_DATA, REGRESSION, bootstrap_ci, verdict
from tests.offline.shared.case_schema import ALLOWED_CASE_STATUSES
from tests.offline.shared.constants import RESULTS_DIR
from tests.offline.shared.dataset_utils import dataset_pass_threshold, read_dataset
from tests.offline.shared.run_artifact import dependency_hashes, file_sha256, safe_git_sha

DEFAULT_RUN_PATH = RESULTS_DIR / "run.json"
DEFAULT_COMPARE_PATH = RESULTS_DIR / "compare.json"
DEFAULT_PR_PLAN_PATH = RESULTS_DIR / "pr_plan.json"
DEFAULT_MD_PATH = RESULTS_DIR / "pr_summary.md"


@dataclass(frozen=True)
class PrSummary:
    component: str
    run_id: str
    run_valid: bool
    verdict: str
    regressions: tuple[Mapping[str, Any], ...]
    improvements: tuple[Mapping[str, Any], ...]
    failed_cases: tuple[Mapping[str, Any], ...]
    gaps: tuple[str, ...]
    invalid_reasons: tuple[Mapping[str, Any], ...]
    compare_ref: str | None
    other_gaps: tuple[str, ...] = ()
    stable_passed: int = 0
    stable_paired: int = 0
    pass_threshold: float | None = 1.0
    stable_bootstrap: str | None = None

    @property
    def regression_warning(self) -> str | None:
        count = sum(row.get("case_status") == "stable" for row in self.regressions)
        if count and self.verdict == "pass":
            cases = "case" if count == 1 else "cases"
            return f"Warning: {count} stable {cases} changed from pass to fail. Review before merging."
        return None


def build_pr_summary(
    *,
    component: str,
    run: Mapping[str, Any],
    compare: Mapping[str, Any],
    pr_plan: Mapping[str, Any] | None = None,
) -> PrSummary:
    dataset_path = _optional_path(run.get("dataset_path"))
    dataset = read_dataset(dataset_path) if dataset_path and dataset_path.is_file() else {}
    cases_by_id = {case["case_id"]: case for case in dataset.get("test_cases", [])}
    case_deltas = []
    for row in compare.get("case_deltas") or ():
        case = cases_by_id.get(row.get("case_id"), {})
        result = {**row, "case_status": _case_status(row, case)}
        if _valid_pair(row):
            result["delta"] = int(row["new_passed"]) - int(row["old_passed"])
        case_deltas.append(result)
    regressions = tuple(delta for delta in case_deltas if delta.get("delta") == -1)
    improvements = tuple(delta for delta in case_deltas if delta.get("delta") == 1)
    report_path = _optional_path((run.get("artifacts") or {}).get("json_report"))
    report_cases = _run_report_cases(report_path, cases_by_id)
    failed_cases = _merge_failed_cases(
        tuple(delta for delta in case_deltas if delta.get("new_passed") is False),
        tuple(row for row in report_cases if not row["new_passed"] or row["failed_metrics"]),
    )
    evidence_gaps, conflicts = _comparison_evidence(component, run, compare, case_deltas)
    try:
        pass_threshold = dataset_pass_threshold(dataset)
    except ValueError as exc:
        pass_threshold = None
        conflicts.append(str(exc))
    stable_ids = {case_id for case_id, case in cases_by_id.items() if case.get("case_status") == "stable"}
    stable_pairs = {
        row["case_id"]: row for row in case_deltas
        if row.get("case_id") in stable_ids and _valid_pair(row)
    }
    for failure in failed_cases:
        if failure.get("case_status") == "candidate":
            continue
        case_id = failure["case_id"]
        if case_id not in stable_pairs:
            evidence_gaps.append(f"Cannot verify failed case against a stable pair: {case_id}")
    for report_case in report_cases:
        case_id = report_case["case_id"]
        if case_id not in stable_pairs:
            continue
        if report_case["new_passed"] and report_case["failed_metrics"]:
            conflicts.append(f"Run status and failed metrics disagree for {case_id}")
        elif stable_pairs[case_id]["new_passed"] != report_case["new_passed"]:
            conflicts.append(f"Run and comparison disagree on the new result for {case_id}")
    stable_passed = sum(1 for row in stable_pairs.values() if row["new_passed"])
    missing_stable = stable_ids - stable_pairs.keys()
    below_threshold = False
    stable_bootstrap = None
    if not stable_pairs:
        evidence_gaps.append("No paired stable cases")
    elif missing_stable:
        evidence_gaps.append(f"Missing stable pairs: {', '.join(sorted(missing_stable))}")
    else:
        below_threshold = pass_threshold is not None and stable_passed / len(stable_pairs) < pass_threshold
        stable_bootstrap = _stable_bootstrap([row["delta"] for row in stable_pairs.values()])
    if pr_plan is not None:
        plan_ref = pr_plan.get("ref")
        if not plan_ref or plan_ref != run.get("baseline_ref"):
            evidence_gaps.append("PR plan does not match the comparison reference")
        if pr_plan.get("baseline_git_sha") != run.get("baseline_git_sha"):
            evidence_gaps.append("PR plan revision is missing or stale")
        elif plan_ref and plan_ref == run.get("baseline_ref"):
            try:
                current = build_pr_plan(ref=plan_ref).to_dict()
            except (RuntimeError, OSError, ValueError):
                evidence_gaps.append("Cannot verify current PR plan coverage")
            else:
                fields = ("baseline_git_sha", "impacted_components", "coverage", "component_gaps", "gaps")
                if any(pr_plan.get(key) != current[key] for key in fields):
                    evidence_gaps.append("PR plan is stale or incomplete. Regenerate it before review.")
    planned_gaps = tuple((pr_plan or {}).get("gaps", []))
    component_gaps = (pr_plan or {}).get("component_gaps", {})
    other_gaps = tuple(
        gap for owner, items in component_gaps.items() if owner != component for gap in items
    )
    gaps = (*[gap for gap in planned_gaps if gap not in other_gaps], *evidence_gaps)
    invalid_reasons = (
        *(run.get("invalid_reasons") or ()),
        *({"reason": "inconsistent_evidence", "message": conflict} for conflict in conflicts),
    )
    run_valid = run.get("valid") is True and run.get("status", "ok") == "ok" and not invalid_reasons
    return PrSummary(
        component=component,
        run_id=str(run.get("run_id") or ""),
        run_valid=run_valid,
        verdict=_summary_verdict(
            run_valid=run_valid,
            below_threshold=below_threshold,
            stable_bootstrap=stable_bootstrap,
            gaps=gaps,
        ),
        regressions=regressions,
        improvements=improvements,
        failed_cases=failed_cases,
        gaps=gaps,
        other_gaps=other_gaps,
        stable_passed=stable_passed,
        stable_paired=len(stable_pairs),
        pass_threshold=pass_threshold,
        stable_bootstrap=stable_bootstrap,
        invalid_reasons=invalid_reasons,
        compare_ref=_optional_str(compare.get("ref")),
    )


def _comparison_evidence(
    component: str,
    run: Mapping[str, Any],
    compare: Mapping[str, Any],
    case_deltas: Sequence[Mapping[str, Any]],
) -> tuple[list[str], list[str]]:
    gaps: list[str] = []
    conflicts: list[str] = []
    ci_verdict = (compare.get("binary_ci") or {}).get("verdict")
    if ci_verdict is not None and ci_verdict not in CI_VERDICTS:
        gaps.append("Unrecognized bootstrap verdict. Rerun the comparison with the current kit.")
    required_text = (
        "run_id", "dataset_sha256", "prompt_path", "prompt_sha256", "baseline_ref", "baseline_git_sha",
    )
    required_records = ("filters", "selected_cases", "processed_cases", "dependency_sha256")
    for field in (*required_text, *required_records, "git_sha"):
        if field in run and field in compare and run[field] != compare[field]:
            conflicts.append(f"Run and compare artifacts disagree on {field}")
        elif field in required_text and (
            not run.get(field) or not compare.get(field)
        ):
            gaps.append(f"Missing paired artifact metadata: {field}")
        elif field in required_records and (
            run.get(field) is None or compare.get(field) is None
        ):
            gaps.append(f"Missing paired artifact metadata: {field}")

    for path_field, hash_field in (
        ("dataset_path", "dataset_sha256"), ("prompt_path", "prompt_sha256"),
    ):
        path = _optional_path(run.get(path_field))
        observed_hash = file_sha256(path) if path is not None else None
        if observed_hash is None:
            gaps.append(f"Cannot verify {path_field} in the working tree")
        elif run.get(hash_field) and run[hash_field] != observed_hash:
            conflicts.append(f"Working tree no longer matches {hash_field}")
    current_sha = safe_git_sha()
    if current_sha:
        if not run.get("git_sha") or not compare.get("git_sha"):
            gaps.append("Missing Git revision")
        elif run["git_sha"] != current_sha:
            conflicts.append("Working tree HEAD no longer matches the run")
    baseline_ref = _optional_str(run.get("baseline_ref"))
    if baseline_ref and safe_git_sha(baseline_ref) != run.get("baseline_git_sha"):
        conflicts.append("Comparison base revision no longer matches the run")
    dependencies = dependency_hashes(component)
    if run.get("dependency_sha256") is not None and run["dependency_sha256"] != dependencies:
        conflicts.append("Registered dependency files no longer match the run")
    if any(digest is None for digest in dependencies.values()):
        gaps.append("Cannot verify all registered dependency files")

    selected_ids = run.get("selected_cases") or []
    processed_ids = run.get("processed_cases") or []
    comparison_ids = [row.get("case_id") for row in case_deltas]
    paired_ids = [row.get("case_id") for row in case_deltas if _valid_pair(row)]
    if "selected_cases" in run and list(selected_ids) != comparison_ids:
        conflicts.append("Compared cases do not match the run selection")
    if "processed_cases" in run and list(processed_ids) != paired_ids:
        conflicts.append("Actual OLD/NEW pairs do not match processed cases")
    if not selected_ids or list(selected_ids) != paired_ids or len(set(paired_ids)) != len(paired_ids):
        gaps.append("No complete OLD/NEW pairing for the selected cases")
    return gaps, conflicts


def _valid_pair(row: Mapping[str, Any]) -> bool:
    return (
        isinstance(row.get("case_id"), str)
        and row.get("paired") is True
        and isinstance(row.get("old_passed"), bool)
        and isinstance(row.get("new_passed"), bool)
    )


def write_pr_summary(summary: PrSummary, *, path: Path = DEFAULT_MD_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(format_pr_summary_markdown(summary), encoding="utf-8")
    return path


def format_pr_summary_markdown(summary: PrSummary) -> str:
    threshold = f"{summary.pass_threshold:g}" if summary.pass_threshold is not None else "invalid"
    lines = [
        "# Offline eval PR summary",
        "",
        "## Status",
        "",
        f"- Verdict: `{summary.verdict}`",
        f"- Component: `{summary.component}`",
        f"- Run valid: `{str(summary.run_valid).lower()}`",
        f"- Run ID: `{summary.run_id or 'unknown'}`",
        f"- Compare ref: `{summary.compare_ref or 'unknown'}`",
        f"- Stable cases passed: {summary.stable_passed}/{summary.stable_paired} paired "
        f"(pass_threshold = {threshold})",
        f"- Stable bootstrap: `{summary.stable_bootstrap or 'unavailable'}`",
    ]
    if summary.regression_warning:
        lines.extend(["", f"> {summary.regression_warning}"])
    lines.extend(["", "## Regressions", ""])
    lines.extend(_case_table(summary.regressions))
    lines.extend(["", "## Improvements", ""])
    lines.extend(_case_table(summary.improvements))
    lines.extend(["", "## Failed stable cases", ""])
    lines.extend(_case_table([row for row in summary.failed_cases if row.get("case_status") == "stable"]))
    lines.extend(["", "## Failed candidate cases", ""])
    lines.extend(_case_table([row for row in summary.failed_cases if row.get("case_status") == "candidate"]))
    unknown_failures = [row for row in summary.failed_cases if row.get("case_status") is None]
    if unknown_failures:
        lines.extend(["", "## Failed cases without a recorded status", ""])
        lines.extend(_case_table(unknown_failures))
    lines.extend(["", "## Gaps", ""])
    lines.extend(f"- {gap}" for gap in summary.gaps) if summary.gaps else lines.append("- none")
    if summary.other_gaps:
        lines.extend(["", "## Other components requiring review", ""])
        lines.extend(f"- {gap}" for gap in summary.other_gaps)
    lines.extend(["", "## Invalid reasons", ""])
    if summary.invalid_reasons:
        lines.extend(_format_invalid_reason(reason) for reason in summary.invalid_reasons)
    else:
        lines.append("- none")
    lines.extend(["", "## Merge recommendation", "", _merge_recommendation(summary)])
    return "\n".join(lines) + "\n"


def load_summary_inputs(
    *,
    component: str,
    run_arg: str,
    compare_path: Path,
    pr_plan_path: Path | None,
) -> tuple[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any] | None]:
    run = _load_run(run_arg)
    compare = _read_json(compare_path)
    _validate_component(component=component, run=run, compare=compare)
    pr_plan = _read_json(pr_plan_path) if pr_plan_path is not None else _read_optional_json(DEFAULT_PR_PLAN_PATH)
    if pr_plan is not None:
        _validate_plan(pr_plan)
    return run, compare, pr_plan


def _validate_plan(plan: Mapping[str, Any]) -> None:
    def is_gap_list(value: Any) -> bool:
        return isinstance(value, list) and all(isinstance(item, str) for item in value)

    by_component = plan.get("component_gaps", {})
    if not (is_gap_list(plan.get("gaps", [])) and isinstance(by_component, dict)
            and all(is_gap_list(items) for items in by_component.values())):
        raise ValueError("Malformed PR plan. Expected lists of gap descriptions.")


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build offline eval PR summary.")
    parser.add_argument("--component", required=True)
    parser.add_argument(
        "--run",
        default=str(DEFAULT_RUN_PATH),
        help="Path to run.json or run_id stored in tests/offline/results/run.json.",
    )
    parser.add_argument("--compare", type=Path, default=DEFAULT_COMPARE_PATH)
    parser.add_argument("--pr-plan", type=Path, help="Require a specific plan. Otherwise use the default if present.")
    parser.add_argument("--md-path", type=Path, default=DEFAULT_MD_PATH)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        run, compare, pr_plan = load_summary_inputs(
            component=args.component,
            run_arg=args.run,
            compare_path=args.compare,
            pr_plan_path=args.pr_plan,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

    summary = build_pr_summary(
        component=args.component,
        run=run,
        compare=compare,
        pr_plan=pr_plan,
    )
    path = write_pr_summary(summary, path=args.md_path)
    print(f"PR summary: {path}")
    print(f"Verdict: {summary.verdict}")
    if summary.regression_warning:
        print(summary.regression_warning)
    return 0 if summary.verdict == "pass" else 1


def _stable_bootstrap(deltas: Sequence[float]) -> str:
    # The comparison may include candidates or use a custom resample count.
    if len(deltas) < 2:
        return INSUFFICIENT_DATA
    _, lower, upper = bootstrap_ci(deltas, n_bootstrap=10_000)
    return verdict(lower, upper)


def _summary_verdict(
    *,
    run_valid: bool,
    below_threshold: bool,
    stable_bootstrap: str | None,
    gaps: Sequence[str],
) -> str:
    if not run_valid:
        return "invalid"
    if below_threshold or stable_bootstrap == REGRESSION:
        return "fail"
    if gaps:
        return "review_required"
    return "pass"


def _run_report_cases(
    report_path: Path | None,
    cases_by_id: Mapping[str, Mapping[str, Any]],
) -> tuple[Mapping[str, Any], ...]:
    if report_path is None or not report_path.is_file():
        return ()

    report = json.loads(report_path.read_text(encoding="utf-8"))
    if not isinstance(report, list):
        return ()

    results: list[Mapping[str, Any]] = []
    for row in report:
        if not isinstance(row, Mapping):
            continue
        case_id = _optional_str(row.get("test_case_id") or row.get("case_id"))
        if not case_id:
            continue
        metrics = {
            key: value for key, value in row.items()
            if key.endswith("_passed") and isinstance(value, bool)
        }
        failed_metrics = sorted(key for key, passed in metrics.items() if not passed)
        passed = row.get("passed")
        if not isinstance(passed, bool):
            if not metrics:
                continue
            passed = not failed_metrics
        case = cases_by_id.get(case_id, {})
        results.append({
            "case_id": case_id,
            "case_status": _case_status(row, case),
            "risk_id": case.get("risk_id"),
            "delta": 0,
            "new_passed": passed,
            "failed_metrics": failed_metrics,
        })
    return tuple(results)


def _merge_failed_cases(
    compare_failed: Sequence[Mapping[str, Any]],
    run_failed: Sequence[Mapping[str, Any]],
) -> tuple[Mapping[str, Any], ...]:
    merged: dict[str, dict[str, Any]] = {}
    for row in (*compare_failed, *run_failed):
        case_id = _optional_str(row.get("case_id"))
        if not case_id:
            continue
        existing = merged.setdefault(case_id, dict(row))
        existing["case_status"] = existing.get("case_status") or row.get("case_status")
        existing["risk_id"] = existing.get("risk_id") or row.get("risk_id")
        existing["new_passed"] = False
        if existing.get("delta") is None:
            existing["delta"] = row.get("delta")
        failed_metrics = {
            str(metric)
            for metric in (*existing.get("failed_metrics", []), *row.get("failed_metrics", []))
        }
        existing["failed_metrics"] = sorted(failed_metrics)
    return tuple(merged.values())


def _case_status(row: Mapping[str, Any], dataset_case: Mapping[str, Any]) -> str | None:
    status = dataset_case.get("case_status")
    if status in ALLOWED_CASE_STATUSES:
        return status
    status = row.get("case_status")
    if status in ALLOWED_CASE_STATUSES:
        return status
    return None


def _case_table(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    if not rows:
        return ["- none"]
    lines = [
        "| Risk | Case | Delta | Failed metrics |",
        "|---|---|---|---|",
    ]
    for row in rows:
        failed_metrics = ", ".join(str(item) for item in row.get("failed_metrics", [])) or "-"
        lines.append(
            f"| `{row.get('risk_id') or ''}` | `{row.get('case_id') or ''}` | "
            f"`{_delta_label(row.get('delta'))}` | {failed_metrics} |"
        )
    return lines


def _delta_label(delta: Any) -> str:
    if delta == -1:
        return "regression"
    if delta == 1:
        return "improvement"
    if delta == 0:
        return "unchanged"
    return "unknown"


def _format_invalid_reason(reason: Mapping[str, Any]) -> str:
    code = reason.get("reason") or "invalid"
    case_id = reason.get("case_id")
    message = reason.get("message")
    details = []
    if case_id:
        details.append(f"case `{case_id}`")
    if message:
        details.append(str(message))
    suffix = f": {'; '.join(details)}" if details else ""
    return f"- `{code}`{suffix}"


def _merge_recommendation(summary: PrSummary) -> str:
    if summary.verdict == "pass":
        if summary.other_gaps:
            return "This component passed. Review the other components before merging."
        return "This component passed its offline evaluation."
    if summary.verdict == "invalid":
        return "Do not merge based on this run: rerun offline eval and fix invalid reasons first."
    if summary.verdict == "fail":
        if summary.stable_bootstrap == REGRESSION:
            return "Do not merge. The paired bootstrap shows a significant drop on stable cases."
        return "Do not merge. The stable pass rate is below the dataset threshold."
    return "Review coverage gaps before merge."


def _load_run(run_arg: str) -> Mapping[str, Any]:
    run_path = Path(run_arg)
    if run_path.exists():
        return _read_json(run_path)
    run = _read_json(DEFAULT_RUN_PATH)
    if run.get("run_id") != run_arg:
        raise ValueError(f"run {run_arg!r} not found at {DEFAULT_RUN_PATH}")
    return run


def _read_json(path: Path) -> Mapping[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def _read_optional_json(path: Path | None) -> Mapping[str, Any] | None:
    if path is None or not path.exists():
        return None
    return _read_json(path)


def _validate_component(
    *,
    component: str,
    run: Mapping[str, Any],
    compare: Mapping[str, Any],
) -> None:
    run_component = run.get("component")
    compare_component = compare.get("component")
    if run_component != component:
        raise ValueError(f"run component {run_component!r} does not match {component!r}")
    if compare_component != component:
        raise ValueError(f"compare component {compare_component!r} does not match {component!r}")


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _optional_path(value: Any) -> Path | None:
    text = _optional_str(value)
    return Path(text) if text else None


if __name__ == "__main__":
    sys.exit(main())
