import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from tests.offline.shared import change_impact

from tests.offline.pr_plan import build_pr_plan, format_pr_plan_markdown, write_pr_plan


@pytest.fixture(autouse=True)
def register_examples(monkeypatch):
    monkeypatch.setattr(change_impact, "COMPONENTS", {"example": None, "example_flow": None})


def _write_component(root: Path, component: str, risk_ids: list[str], cases: list[dict]) -> None:
    component_dir = root / component
    component_dir.mkdir(parents=True)
    component_dir.joinpath("METRICS.md").write_text(
        "\n".join(
            [
                f"# {component} metrics",
                "",
                "## Component risks",
                "",
                "| risk_id | Risk | Impact |",
                "|---|---|---|",
                *[
                    f"| `{risk_id}` | {risk_id.rsplit('.', 1)[-1]} | consequence |"
                    for risk_id in risk_ids
                ],
            ]
        ),
        encoding="utf-8",
    )
    component_dir.joinpath("dataset.yaml").write_text(
        json.dumps({"pass_threshold": 0.8, "test_cases": cases}, ensure_ascii=False),
        encoding="utf-8",
    )


def _case(case_id: str, component: str, risk_id: str, case_status: str) -> dict:
    return {
        "case_id": case_id,
        "component": component,
        "risk_id": risk_id,
        "case_status": case_status,
        "expected": {},
        "reason": "reviewed",
    }


def test_build_pr_plan_maps_files_to_components_and_coverage(tmp_path):
    _write_component(
        tmp_path,
        "example",
        ["example.route"],
        [
            _case("o-1", "example", "example.route", "stable"),
            _case("o-2", "example", "example.route", "candidate"),
        ],
    )
    _write_component(tmp_path, "example_flow", ["example_flow.order"], [])

    plan = build_pr_plan(
        ref="origin/master",
        paths=[
            "tests/offline/example/dataset.yaml",
            "README.md",
        ],
        offline_root=tmp_path,
    )

    assert plan.impacted_components == ("example",)
    assert plan.recommended_commands == (
        "python -m tests.offline.run --component example --case-status stable",
    )
    assert plan.coverage[0].component == "example"
    assert plan.coverage[0].stable_cases == 1
    assert plan.coverage[0].candidate_cases == 1
    assert plan.gaps == ()
    assert [impact.path for impact in plan.file_impacts] == [
        "tests/offline/example/dataset.yaml"
    ]


def test_build_pr_plan_reports_prompt_change_without_stable_coverage(tmp_path, monkeypatch):
    monkeypatch.setitem(change_impact.COMPONENTS, "example", SimpleNamespace(prompt_path="local_model.py"))
    _write_component(
        tmp_path,
        "example",
        ["example.route"],
        [_case("o-1", "example", "example.route", "candidate")],
    )

    plan = build_pr_plan(
        ref="origin/master",
        paths=["local_model.py"],
        offline_root=tmp_path,
    )

    assert plan.impacted_components == ("example",)
    assert plan.file_impacts[0].reason == "registered prompt path"
    assert plan.coverage[0].stable_cases == 0
    assert plan.gaps == ("example: no stable cases",)
    assert plan.recommended_commands == ()


def test_write_pr_plan_writes_json_and_markdown(tmp_path):
    _write_component(
        tmp_path / "offline",
        "example_flow",
        ["example_flow.contract"],
        [_case("of-1", "example_flow", "example_flow.contract", "stable")],
    )
    plan = build_pr_plan(
        ref="origin/master",
        paths=["tests/offline/example_flow/dataset.yaml"],
        offline_root=tmp_path / "offline",
    )

    json_path, md_path = write_pr_plan(
        plan,
        json_path=tmp_path / "pr_plan.json",
        md_path=tmp_path / "pr_plan.md",
    )

    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["impacted_components"] == ["example_flow"]
    markdown = md_path.read_text(encoding="utf-8")
    assert "# Offline eval PR plan" in markdown
    assert "`example_flow`" in markdown


def test_format_pr_plan_markdown_renders_empty_plan(tmp_path):
    plan = build_pr_plan(ref="origin/master", paths=[], offline_root=tmp_path)

    markdown = format_pr_plan_markdown(plan)

    assert "## Impacted components\n- none" in markdown
    assert "## Recommended commands\n- none" in markdown
