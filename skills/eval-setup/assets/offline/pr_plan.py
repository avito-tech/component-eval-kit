"""
Build a PR-oriented offline eval plan from changed files.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence

from tests.offline.metrics_audit import audit_metrics
from tests.offline.shared.change_impact import (
    FileImpact,
    changed_files,
    impacted_component_names,
    impacted_components,
    recommended_evaluator_commands,
)
from tests.offline.shared.constants import RESULTS_DIR
from tests.offline.shared.run_artifact import safe_git_sha

DEFAULT_JSON_PATH = RESULTS_DIR / "pr_plan.json"
DEFAULT_MD_PATH = RESULTS_DIR / "pr_plan.md"


@dataclass(frozen=True)
class ComponentCoverage:
    component: str
    stable_cases: int
    candidate_cases: int
    total_cases: int


@dataclass(frozen=True)
class PrPlan:
    ref: str
    changed_files: tuple[str, ...]
    impacted_components: tuple[str, ...]
    file_impacts: tuple[FileImpact, ...]
    recommended_commands: tuple[str, ...]
    coverage: tuple[ComponentCoverage, ...]
    gaps: tuple[str, ...]
    baseline_git_sha: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ref": self.ref,
            "baseline_git_sha": self.baseline_git_sha,
            "changed_files": list(self.changed_files),
            "impacted_components": list(self.impacted_components),
            "file_impacts": [asdict(impact) for impact in self.file_impacts],
            "recommended_commands": list(self.recommended_commands),
            "coverage": [asdict(record) for record in self.coverage],
            "gaps": list(self.gaps),
            "component_gaps": {
                record.component: [f"{record.component}: no stable cases"]
                for record in self.coverage if not record.stable_cases
            },
        }


def build_pr_plan(
    *,
    ref: str,
    paths: Sequence[str] | None = None,
    offline_root: Path = Path("tests/offline"),
) -> PrPlan:
    baseline = safe_git_sha(ref) if paths is None else None
    files = tuple(paths if paths is not None else changed_files(baseline or ref))
    components = impacted_component_names(files)
    impacts = tuple(impacted_components(files))
    coverage = _component_coverage(components, offline_root=offline_root)
    gaps = tuple(
        f"{record.component}: no stable cases" for record in coverage if record.stable_cases == 0
    )
    components_with_stable = tuple(record.component for record in coverage if record.stable_cases)
    return PrPlan(
        ref=ref,
        baseline_git_sha=baseline,
        changed_files=files,
        impacted_components=components,
        file_impacts=impacts,
        recommended_commands=recommended_evaluator_commands(components_with_stable),
        coverage=coverage,
        gaps=gaps,
    )


def write_pr_plan(
    plan: PrPlan,
    *,
    json_path: Path = DEFAULT_JSON_PATH,
    md_path: Path = DEFAULT_MD_PATH,
) -> tuple[Path, Path]:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(plan.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(format_pr_plan_markdown(plan), encoding="utf-8")
    return json_path, md_path


def format_pr_plan_markdown(plan: PrPlan) -> str:
    lines = [
        "# Offline eval PR plan",
        "",
        f"Ref: `{plan.ref}`",
        "",
        "## Impacted components",
    ]
    if plan.impacted_components:
        lines.extend(f"- `{component}`" for component in plan.impacted_components)
    else:
        lines.append("- none")

    lines.extend(["", "## Recommended commands"])
    if plan.recommended_commands:
        lines.extend(f"- `{command}`" for command in plan.recommended_commands)
    else:
        lines.append("- none")

    lines.extend(["", "## Coverage"])
    if plan.coverage:
        for record in plan.coverage:
            lines.append(
                f"- `{record.component}`: stable={record.stable_cases}, "
                f"candidate={record.candidate_cases}, total={record.total_cases}"
            )
    else:
        lines.append("- none")

    lines.extend(["", "## Gaps"])
    if plan.gaps:
        lines.extend(f"- {gap}" for gap in plan.gaps)
    else:
        lines.append("- none")

    lines.extend(["", "## File impacts"])
    if plan.file_impacts:
        for impact in plan.file_impacts:
            components = ", ".join(impact.components)
            lines.append(f"- `{impact.path}` -> {components} ({impact.reason})")
    else:
        lines.append("- none")

    return "\n".join(lines) + "\n"


def _component_coverage(
    components: Sequence[str],
    *,
    offline_root: Path,
) -> tuple[ComponentCoverage, ...]:
    audit = audit_metrics(offline_root)
    totals: dict[str, dict[str, int]] = {
        component: {"stable": 0, "candidate": 0, "total": 0} for component in components
    }
    for risk in audit.risks:
        if risk.component not in totals:
            continue
        totals[risk.component]["stable"] += risk.stable_cases
        totals[risk.component]["candidate"] += risk.candidate_cases
        totals[risk.component]["total"] += risk.total_cases
    return tuple(
        ComponentCoverage(
            component=component,
            stable_cases=totals[component]["stable"],
            candidate_cases=totals[component]["candidate"],
            total_cases=totals[component]["total"],
        )
        for component in components
    )


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build offline eval PR plan.")
    parser.add_argument("--ref", default="origin/master", help="Git ref to diff against.")
    parser.add_argument("--json-path", type=Path, default=DEFAULT_JSON_PATH)
    parser.add_argument("--md-path", type=Path, default=DEFAULT_MD_PATH)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    plan = build_pr_plan(ref=args.ref)
    json_path, md_path = write_pr_plan(plan, json_path=args.json_path, md_path=args.md_path)
    print(f"PR plan JSON: {json_path}")
    print(f"PR plan MD:   {md_path}")
    print(f"Impacted components: {', '.join(plan.impacted_components) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
