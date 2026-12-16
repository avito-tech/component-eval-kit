"""Compare two prompt versions on paired cases using a bootstrap interval."""

import argparse
import json
import subprocess
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Mapping, Sequence, TypedDict

from tests.offline.shared.bootstrap import INSUFFICIENT_DATA, REGRESSION, bootstrap_ci, verdict
from tests.offline.shared.case_selection import (
    CaseSelection,
    describe_selection,
    parse_filter_values,
    select_cases,
)
from tests.offline.shared.compare_html_report import render_compare_html_report
from tests.offline.shared.constants import DEFAULT_CONCURRENCY, RESULTS_DIR
from tests.offline.shared.dataset_utils import load_dataset
from tests.offline.shared.diagnostics import (
    configure_run, finish_run, mark_run_invalid, run_invalid_reasons,
)
from tests.offline.shared.run_artifact import (
    dependency_hashes, file_sha256, filters_from_selection, safe_git_sha, write_compare_run_artifact,
)

DEFAULT_COMPARE_JSON_PATH = RESULTS_DIR / "compare.json"


class ComparisonIdentity(TypedDict):
    run_id: str
    git_sha: str | None
    dataset_sha256: str | None
    prompt_path: str
    prompt_sha256: str | None
    baseline_ref: str
    baseline_git_sha: str | None
    dependency_sha256: Mapping[str, str | None]


class ArtifactArgs(ComparisonIdentity):
    component: str
    dataset_path: Path
    selection: CaseSelection
    selected_cases: Sequence[Mapping[str, Any]]
    model: str | None
    concurrency: int


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def read_prompt_versions(path: str, ref: str, parse_prompt: Callable[[str], str]) -> tuple[str, str]:
    baseline = subprocess.check_output(["git", "show", f"{ref}:{path}"], text=True)
    candidate = Path(path).read_text(encoding="utf-8")
    return parse_prompt(baseline), parse_prompt(candidate)


def parse_compare_args(
    description: str, *, parser: argparse.ArgumentParser | None = None, argv: Sequence[str] | None = None
) -> argparse.Namespace:
    """Parse common prompt comparison arguments."""
    if parser is None:
        parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--ref", default="HEAD", help="Git ref for the baseline prompt (default: HEAD)"
    )
    parser.add_argument(
        "--n-bootstrap",
        type=_positive_int,
        default=10_000,
        help="Number of bootstrap samples (default: 10000)",
    )
    parser.add_argument(
        "--skip-llm-judge", action="store_true", help="Skip the LLM judge where supported"
    )
    parser.add_argument(
        "--concurrency",
        type=_positive_int,
        default=DEFAULT_CONCURRENCY,
        help=f"Concurrent requests (default: {DEFAULT_CONCURRENCY})",
    )
    parser.add_argument(
        "--case-id",
        action="append",
        help="Filter by case ID. Repeat or use a comma-separated list.",
    )
    parser.add_argument(
        "--risk-id",
        action="append",
        help="Filter by risk ID. Repeat or use a comma-separated list.",
    )
    parser.add_argument(
        "--case-status",
        action="append",
        help=(
            "Filter by case status (stable or candidate). "
            "Repeat or use a comma-separated list."
        ),
    )
    return parser.parse_args(argv)


def selection_from_compare_args(args: argparse.Namespace) -> CaseSelection:
    return CaseSelection(
        case_ids=parse_filter_values(args.case_id),
        risk_ids=parse_filter_values(args.risk_id),
        case_statuses=parse_filter_values(args.case_status),
    )


async def run_comparison_flow(
    component: str,
    prompt_path: str,
    dataset_path: Path,
    ref: str,
    n_bootstrap: int,
    skip_llm_judge: bool,
    concurrency: int,
    build_and_run: Callable[..., Awaitable[tuple[list[Any], list[Any]]]],
    print_report: Callable[..., None],
    selection: CaseSelection | None = None,
    model: str | None = None,
    *,
    parse_prompt: Callable[[str], str],
) -> bool:
    """Run both prompt versions on one selection and save paired results.

    parse_prompt extracts the prompt from the file at ref and in the working tree.
    build_and_run receives both instructions, cases, the judge flag and concurrency.
    print_report receives the count, paired OLD and NEW results and the interval.

    Return True for a valid comparison with no detected regression. A single
    pair can show a case change but cannot yield a confidence interval.
    """
    selection = selection or CaseSelection()
    identity: ComparisonIdentity = {
        "run_id": configure_run(
            component=component, dataset_path=dataset_path, model=model, concurrency=concurrency,
        ),
        "git_sha": safe_git_sha(),
        "dataset_sha256": file_sha256(dataset_path),
        "prompt_path": prompt_path,
        "prompt_sha256": file_sha256(Path(prompt_path)),
        "baseline_ref": ref,
        "baseline_git_sha": safe_git_sha(ref),
        "dependency_sha256": dependency_hashes(component),
    }
    artifact_args: ArtifactArgs = {
        **identity,
        "component": component,
        "dataset_path": dataset_path,
        "selection": selection,
        "selected_cases": [],
        "model": model,
        "concurrency": concurrency,
    }
    try:
        # A previous compare.json is never current while this attempt is running.
        write_compare_run_artifact(**artifact_args, status="running", results=[])
        dataset, _ = load_dataset(dataset_path)
        all_cases = dataset["test_cases"]
        cases = select_cases(all_cases, selection)
        artifact_args["selected_cases"] = cases
        selection_text = describe_selection(
            selected_count=len(cases), total_count=len(all_cases), selection=selection,
        )
        print(f"Selection: {selection_text}\n")
        if not cases:
            reason: str | None = "empty_selection"
            message = "No cases match the selected filters."
        else:
            old_instruction, new_instruction = read_prompt_versions(
                prompt_path, identity["baseline_git_sha"] or ref, parse_prompt,
            )
            reason = "unchanged_prompt" if old_instruction == new_instruction else None
            message = f"The working tree prompt matches {ref}. Nothing to compare."
        if reason:
            print(f"[WARN] {message}")
            mark_run_invalid(reason=reason, message=message)
            invalid_reasons = run_invalid_reasons()
            finish_run(status="skipped", results_count=0)
            write_compare_run_artifact(
                **artifact_args, status="skipped", results=[], invalid_reasons=invalid_reasons,
            )
            return False

        print(f"Old prompt: {len(old_instruction)} characters")
        print(f"New prompt:  {len(new_instruction)} characters\n")
        results_old, results_new = await build_and_run(
            old_instruction,
            new_instruction,
            cases,
            skip_llm_judge,
            concurrency,
        )
        old_by_id = {_result_case_id(result): result for result in results_old}
        new_by_id = {_result_case_id(result): result for result in results_new}
        selected_ids = [_selected_case_id(case) for case in cases]
        paired_ids = [case_id for case_id in selected_ids if case_id in old_by_id and case_id in new_by_id]
        expected_ids = set(selected_ids)
        if (
            set(old_by_id) != expected_ids or set(new_by_id) != expected_ids
            or len(results_old) != len(expected_ids) or len(results_new) != len(expected_ids)
        ):
            mark_run_invalid(reason="incomplete_pairs", message="Expected exactly one OLD and NEW result per case.")
        binary_deltas = [int(new_by_id[k].passed) - int(old_by_id[k].passed) for k in paired_ids]
        binary_ci = bootstrap_ci(binary_deltas, n_bootstrap)
        if len(paired_ids) >= 2:
            print_report(
                len(cases),
                [old_by_id[k] for k in paired_ids],
                [new_by_id[k] for k in paired_ids],
                binary_ci,
            )
        elif paired_ids:
            print(f"{paired_ids[0]}: Δpass={binary_deltas[0]:+d}. {INSUFFICIENT_DATA} for a bootstrap CI.")
        else:
            print("No paired results.")

        compare_json_path = write_compare_json(
            **identity,
            component=component,
            ref=ref,
            selected_cases=cases,
            results_old=results_old,
            results_new=results_new,
            binary_ci=binary_ci,
            selection=selection,
            path=DEFAULT_COMPARE_JSON_PATH,
        )
        print(f"Written {compare_json_path}")
        compare_html_path = render_compare_html_report(
            compare_json_path=compare_json_path,
            out_path=default_compare_html_path(component),
        )
        print(f"Written {compare_html_path}")
    except Exception as exc:
        invalid_reasons = run_invalid_reasons()
        finish_run(status="error", error=exc)
        write_compare_run_artifact(
            **artifact_args, status="error", results=[], invalid_reasons=invalid_reasons,
        )
        raise

    _, b_lo, b_hi = binary_ci
    invalid_reasons = run_invalid_reasons()
    run_valid = finish_run(status="ok", results_count=len(paired_ids))
    path = write_compare_run_artifact(
        **artifact_args,
        results=results_new,
        processed_case_ids=paired_ids,
        status="ok" if run_valid else "invalid",
        invalid_reasons=invalid_reasons,
        artifacts={
            "compare_json": compare_json_path,
            "compare_html_report": compare_html_path,
        },
    )
    print(f"Written {path}")
    return run_valid and (len(paired_ids) < 2 or verdict(b_lo, b_hi) != REGRESSION)


def write_compare_json(
    *,
    component: str,
    ref: str,
    selected_cases: Sequence[Mapping[str, Any]],
    results_old: list[Any],
    results_new: list[Any],
    binary_ci: tuple[float, float, float],
    selection: CaseSelection | None = None,
    path: Path = DEFAULT_COMPARE_JSON_PATH,
    run_id: str | None = None,
    git_sha: str | None = None,
    dataset_sha256: str | None = None,
    prompt_path: str | None = None,
    prompt_sha256: str | None = None,
    baseline_ref: str | None = None,
    baseline_git_sha: str | None = None,
    dependency_sha256: Mapping[str, str | None] | None = None,
) -> Path:
    payload = build_compare_payload(
        component=component,
        ref=ref,
        selected_cases=selected_cases,
        results_old=results_old,
        results_new=results_new,
        binary_ci=binary_ci,
        selection=selection,
    )
    payload.update(
        run_id=run_id,
        git_sha=git_sha,
        dataset_sha256=dataset_sha256,
        prompt_path=prompt_path,
        prompt_sha256=prompt_sha256,
        baseline_ref=baseline_ref,
        baseline_git_sha=baseline_git_sha,
        dependency_sha256=dependency_sha256,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def build_compare_payload(
    *,
    component: str,
    ref: str,
    selected_cases: Sequence[Mapping[str, Any]],
    results_old: list[Any],
    results_new: list[Any],
    binary_ci: tuple[float, float, float],
    selection: CaseSelection | None = None,
) -> dict[str, Any]:
    old_by_id = {_result_case_id(result): result for result in results_old}
    new_by_id = {_result_case_id(result): result for result in results_new}
    case_deltas: list[dict[str, Any]] = []
    for case in selected_cases:
        case_id = _selected_case_id(case)
        old_result = old_by_id.get(case_id)
        new_result = new_by_id.get(case_id)
        new_failed_metrics = _failed_metric_fields(new_result)
        case_deltas.append(
            {
                "case_id": case_id,
                "risk_id": _selected_case_risk_id(case),
                "case_status": str(case.get("case_status") or ""),
                "case_type": str(case.get("case_type") or ""),
                "expected": case.get("expected") or {},
                "conversation": _selected_case_conversation(case),
                "last_user": _selected_case_last_user(case),
                "paired": old_result is not None and new_result is not None,
                "old_passed": _result_passed(old_result),
                "new_passed": _result_passed(new_result),
                "delta": _result_delta(old_result, new_result),
                "old_failed_metrics": _failed_metric_fields(old_result),
                "new_failed_metrics": new_failed_metrics,
                "failed_metrics": new_failed_metrics,
                "old_result": _result_payload(old_result),
                "new_result": _result_payload(new_result),
            }
        )

    mean, lo, hi = binary_ci
    paired_deltas = [delta["delta"] for delta in case_deltas if delta["paired"]]
    if len(paired_deltas) < 2:
        binary_summary = {
            "mean": float(paired_deltas[0]) if paired_deltas else None,
            "lo": None,
            "hi": None,
            "verdict": INSUFFICIENT_DATA,
        }
    else:
        binary_summary = {"mean": mean, "lo": lo, "hi": hi, "verdict": verdict(lo, hi)}
    return {
        "component": component,
        "ref": ref,
        "filters": filters_from_selection(selection),
        "selected_cases": [_selected_case_id(case) for case in selected_cases],
        "processed_cases": [delta["case_id"] for delta in case_deltas if delta["paired"]],
        "summary": _compare_summary(selected_cases, case_deltas),
        "binary_ci": binary_summary,
        "case_deltas": case_deltas,
    }


def default_compare_html_path(component: str, results_dir: Path = RESULTS_DIR) -> Path:
    return results_dir / f"{component}_compare_report.html"


def _selected_case_id(case: Mapping[str, Any]) -> str:
    value = case.get("case_id")
    return str(value) if value is not None else ""


def _selected_case_risk_id(case: Mapping[str, Any]) -> str:
    value = case.get("risk_id")
    return str(value) if value is not None else ""


def _selected_case_conversation(case: Mapping[str, Any]) -> list[Any]:
    value = case.get("conversation") or case.get("dialog") or []
    return value if isinstance(value, list) else []


def _selected_case_last_user(case: Mapping[str, Any]) -> str:
    for msg in reversed(_selected_case_conversation(case)):
        if not isinstance(msg, dict):
            continue
        if msg.get("role") in ("user", "buyer"):
            return str(msg.get("content") or msg.get("text") or "")
    return str(case.get("user_message") or "")


def _compare_summary(
    selected_cases: Sequence[Mapping[str, Any]],
    case_deltas: list[dict[str, Any]],
) -> dict[str, int]:
    return {
        "stable_cases": sum(case.get("case_status") == "stable" for case in selected_cases),
        "regressions": sum(delta["delta"] == -1 for delta in case_deltas),
        "improvements": sum(delta["delta"] == 1 for delta in case_deltas),
        "unchanged_failures": sum(
            delta["paired"] and delta["old_passed"] is False and delta["new_passed"] is False
            for delta in case_deltas
        ),
    }


def _result_case_id(result: Any) -> str:
    return str(getattr(result, "test_case_id"))


def _result_passed(result: Any | None) -> bool | None:
    if result is None:
        return None
    return bool(getattr(result, "passed", False))


def _result_delta(old_result: Any | None, new_result: Any | None) -> int | None:
    old_passed = _result_passed(old_result)
    new_passed = _result_passed(new_result)
    if old_passed is None or new_passed is None:
        return None
    return int(new_passed) - int(old_passed)


def _failed_metric_fields(result: Any | None) -> list[str]:
    if result is None:
        return []
    if is_dataclass(result) and not isinstance(result, type):
        values = asdict(result)
    else:
        values = dict(getattr(result, "__dict__", {}))
    return sorted(
        field for field, value in values.items() if field.endswith("_passed") and value is False
    )


def _result_payload(result: Any | None) -> dict[str, Any] | None:
    if result is None:
        return None
    if is_dataclass(result) and not isinstance(result, type):
        return asdict(result)
    return dict(getattr(result, "__dict__", {}))
