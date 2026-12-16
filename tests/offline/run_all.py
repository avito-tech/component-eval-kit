"""Run offline evals for registered components.

The eval-create-suite skill registers each component in COMPONENTS.
"""

import argparse
import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tests.offline.registry import COMPONENTS
from tests.offline.shared.constants import RESULTS_DIR
from tests.offline.shared.diagnostics import diagnostics_path
from tests.offline.shared.diagnostics_summary import (
    latest_run_events,
    load_jsonl_events,
    summarize_component_run,
)
from tests.offline.shared.eval_component_base import EvalComponentBase
from tests.offline.shared.run_all_html_report import render_run_all_html_report
from tests.offline.shared.run_artifact import write_run_all_artifact

@dataclass
class ComponentRun:
    component: EvalComponentBase | str
    results_count: int
    error: str | None = None
    pass_rate: float | None = None
    summary: dict[str, Any] | None = None
    json_path: Path | None = None
    html_path: Path | None = None

    @property
    def name(self) -> str:
        return self.component if isinstance(self.component, str) else self.component.name


def _pass_rate(results: list) -> float | None:
    if not results:
        return None
    passed = 0
    for result in results:
        if bool(getattr(result, "passed", False)):
            passed += 1
    return passed / len(results)


def _print_component_status(component_name: str, summary: dict) -> None:
    processed = summary.get("processed")
    total = summary.get("total")
    processed_text = f"{processed}/{total}" if total is not None else str(processed)
    error_types = summary.get("infra_error_types") or {}
    error_text = ", ".join(f"{k}={v}" for k, v in sorted(error_types.items())) or "-"
    print(
        f"\nInfra status [{component_name}]: "
        f"valid={summary.get('valid')} "
        f"processed={processed_text} "
        f"partial={summary.get('partial')} "
        f"infra_failed_cases={summary.get('infra_failed_cases')} "
        f"errors={error_text}"
    )


def _summary_for_run(events: list[dict[str, Any]], run: ComponentRun) -> dict[str, Any]:
    summary = run.summary or summarize_component_run(latest_run_events(events, run.name))
    if summary.get("processed") is None:
        summary["processed"] = run.results_count
    if summary.get("total") is None and run.results_count:
        summary["total"] = run.results_count
    if summary.get("valid") is None and run.error is None:
        summary["valid"] = True
    total = summary.get("total")
    processed = summary.get("processed")
    if total is not None and isinstance(processed, int):
        summary["partial"] = processed < total
    return summary


def _print_final_summary(runs: list[ComponentRun]) -> None:
    events = load_jsonl_events(diagnostics_path())
    print("\n" + "=" * 72)
    print("Offline run_all infra summary")
    print("=" * 72)
    print(
        f"{'component':20} {'processed':>12} {'partial':>8} "
        f"{'infra_cases':>12}  {'infra_error_types':30}  top_llm_call_cases"
    )

    total_infra_cases = 0
    for run in runs:
        component_name = run.name
        if run.error:
            print(f"{component_name:20} {'error':>12} {'?':>8} {'?':>12}  {run.error[:30]}")
            continue
        summary = _summary_for_run(events, run)
        processed = summary.get("processed")
        total = summary.get("total")
        processed_text = f"{processed}/{total}" if total is not None else str(processed)
        infra_cases = summary.get("infra_failed_cases") or 0
        total_infra_cases += infra_cases
        error_types = summary.get("infra_error_types") or {}
        error_text = ", ".join(f"{k}={v}" for k, v in sorted(error_types.items())) or "-"
        top_cases = ", ".join(summary.get("top_llm_call_cases") or []) or "-"
        print(
            f"{component_name:20} {processed_text:>12} {str(summary.get('partial')):>8} "
            f"{infra_cases:>12}  {error_text:30}  {top_cases}"
        )

    print(f"\nTotal infra failed cases: {total_infra_cases}")


def _select_components(names: list[str] | None) -> list[EvalComponentBase]:
    selected = names or list(COMPONENTS)
    unknown = sorted(set(selected) - set(COMPONENTS))
    if unknown:
        available = ", ".join(COMPONENTS)
        raise SystemExit(f"Unknown component(s): {', '.join(unknown)}. Available: {available}")
    return [COMPONENTS[name].evaluator() for name in selected]


async def run_all(components: list[EvalComponentBase]) -> list[ComponentRun]:
    runs: list[ComponentRun] = []
    for component in components:
        try:
            results = await component.run()
            component.print_report(results)
            component.save_report(results)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            print(f"\n[{component.name}] ERROR: {error}")
            runs.append(
                ComponentRun(
                    component=component,
                    results_count=0,
                    error=error,
                )
            )
            continue

        events = load_jsonl_events(diagnostics_path())
        summary = summarize_component_run(latest_run_events(events, component.name))
        summary["valid"] = bool(results) and component.run_valid
        _print_component_status(component.name, summary)
        runs.append(
            ComponentRun(
                component=component,
                results_count=len(results),
                pass_rate=_pass_rate(results),
                summary=summary,
                json_path=component.report_path,
                html_path=component.html_report_path,
            )
        )
    return runs


async def _run_registered_components(names: list[str]) -> list[ComponentRun]:
    runs = []
    for name in names:
        try:
            components = _select_components([name])
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            print(f"\n[{name}] ERROR: {error}")
            runs.append(ComponentRun(component=name, results_count=0, error=error))
        else:
            runs.extend(await run_all(components))
    return runs


def main() -> int:
    parser = argparse.ArgumentParser(description="Run offline evals for registered components.")
    parser.add_argument(
        "--component",
        action="append",
        choices=sorted(COMPONENTS),
        help="Run only the specified component. Repeat to select more components.",
    )
    args = parser.parse_args()

    names = args.component or list(COMPONENTS)
    if not names:
        print("No offline eval components registered.")
        return 1
    write_run_all_artifact(components=names, processed_components=[], artifacts={}, status="running")
    runs = asyncio.run(_run_registered_components(names))
    _print_final_summary(runs)
    out_path = RESULTS_DIR / "run_all_report.html"
    render_run_all_html_report(
        runs=runs,
        out_path=out_path,
        diagnostics_path=diagnostics_path(),
    )
    print(f"\nHTML run_all report: {out_path}")
    valid_runs = [run for run in runs if run.summary and run.summary.get("valid")]
    artifact_path = write_run_all_artifact(
        components=[run.name for run in runs],
        processed_components=[run.name for run in valid_runs],
        invalid_reasons=[
            {
                "reason": "component_error" if run.error else "invalid_component_run",
                "case_id": run.name,
                "message": run.error,
            }
            for run in runs if run not in valid_runs
        ],
        artifacts={
            "html_report": out_path,
            **{
                f"{run.name}_json_report": run.json_path
                for run in runs
                if run.json_path is not None
            },
            **{
                f"{run.name}_html_report": run.html_path
                for run in runs
                if run.html_path is not None
            },
        },
    )
    print(f"Run artifact: {artifact_path}")
    return 0 if len(valid_runs) == len(runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
