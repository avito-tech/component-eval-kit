import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from tests.offline import pr_summary
from tests.offline.shared.run_artifact import file_sha256


@pytest.fixture
def comparison_git(monkeypatch):
    refs = {"HEAD": "current-head", "base": "comparison-base"}
    monkeypatch.setattr(pr_summary, "safe_git_sha", lambda ref="HEAD": refs.get(ref))
    return refs


def test_format_pr_summary_lists_status_regressions_improvements_and_gaps():
    summary = pr_summary.build_pr_summary(
        component="pizza_parser",
        run={
            "run_id": "run-1",
            "component": "pizza_parser",
            "valid": True,
            "invalid_reasons": [],
        },
        compare={
            "component": "pizza_parser",
            "ref": "origin/master",
            "binary_ci": {"verdict": "NO SIGNIFICANT DIFFERENCE"},
            "case_deltas": [
                {
                    "case_id": "TC-001",
                    "risk_id": "pizza_parser.fields",
                    "delta": -1,
                    "new_passed": False,
                    "failed_metrics": ["action_decision_correctness_passed"],
                },
                {
                    "case_id": "TC-002",
                    "risk_id": "pizza_parser.edit",
                    "delta": 1,
                    "new_passed": True,
                    "failed_metrics": [],
                },
            ],
        },
        pr_plan={"gaps": ["pizza_parser: no stable cases"]},
    )

    text = pr_summary.format_pr_summary_markdown(summary)

    assert summary.verdict == "fail"
    assert "- Verdict: `fail`" in text
    assert "- Run ID: `run-1`" in text
    assert "| `pizza_parser.fields` | `TC-001` | `regression` |" in text
    assert "| `pizza_parser.edit` | `TC-002` | `improvement` |" in text
    assert "- pizza_parser: no stable cases" in text


@pytest.mark.parametrize("delta", [0, -1])
def test_candidate_failure_does_not_block_merge(delta, tmp_path, comparison_git):
    rows = [
        _paired_row("stable-pass", "stable", old_passed=True, new_passed=True),
        _paired_row("candidate-fail", "candidate", old_passed=delta == -1, new_passed=False),
    ]
    run, compare = _paired_artifacts(tmp_path, rows)
    compare["binary_ci"] = {"verdict": "REGRESSION" if delta == -1 else "NO SIGNIFICANT DIFFERENCE"}
    summary = pr_summary.build_pr_summary(
        component="pizza_parser", run=run, compare=compare,
    )

    text = pr_summary.format_pr_summary_markdown(summary)
    assert summary.verdict == "pass"
    assert "## Failed stable cases\n\n- none" in text
    assert "`candidate-fail`" in text.split("## Failed candidate cases", 1)[1]


def test_only_candidate_coverage_requires_review(tmp_path, comparison_git):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("candidate-fail", "candidate", old_passed=False, new_passed=False),
    ])
    summary = pr_summary.build_pr_summary(
        component="pizza_parser", run=run, compare=compare,
    )

    assert summary.verdict == "review_required"


def test_mixed_comparison_still_fails_for_a_stable_regression():
    summary = pr_summary.build_pr_summary(
        component="pizza_parser",
        run={"valid": True},
        compare={
            "case_deltas": [
                {"case_id": "stable-fail", "case_status": "stable", "delta": -1, "new_passed": False},
                {"case_id": "candidate-pass", "case_status": "candidate", "delta": 0, "new_passed": True},
            ],
        },
    )

    assert summary.verdict == "fail"


@pytest.mark.parametrize("compare_rows", [[], [{"case_id": "TC-001", "delta": 0, "new_passed": False}]])
def test_run_report_uses_dataset_status_for_candidate(tmp_path, compare_rows):
    component_dir = tmp_path / "pizza_parser"
    component_dir.mkdir()
    dataset_path = component_dir / "dataset.yaml"
    dataset_path.write_text(json.dumps({"test_cases": [{
        "case_id": "TC-001", "component": "pizza_parser", "risk_id": "pizza_parser.fields",
        "case_status": "candidate", "reason": "observe only", "expected": {},
    }]}), encoding="utf-8")
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps([{"test_case_id": "TC-001", "passed": False}]), encoding="utf-8")

    summary = pr_summary.build_pr_summary(
        component="pizza_parser",
        run={"valid": True, "dataset_path": str(dataset_path), "artifacts": {"json_report": str(report_path)}},
        compare={"case_deltas": compare_rows},
    )

    text = pr_summary.format_pr_summary_markdown(summary)
    assert summary.verdict == "review_required"
    assert "## Failed stable cases\n\n- none" in text
    assert "`TC-001`" in text.split("## Failed candidate cases", 1)[1]


def test_main_requires_review_when_comparison_is_empty(tmp_path):
    run_path = tmp_path / "run.json"
    compare_path = tmp_path / "compare.json"
    md_path = tmp_path / "pr_summary.md"
    run_path.write_text(
        json.dumps(
            {
                "run_id": "run-1",
                "component": "pizza_parser",
                "valid": True,
                "invalid_reasons": [],
            }
        ),
        encoding="utf-8",
    )
    compare_path.write_text(
        json.dumps(
            {
                "component": "pizza_parser",
                "ref": "origin/master",
                "binary_ci": {"verdict": "NO SIGNIFICANT DIFFERENCE"},
                "case_deltas": [],
            }
        ),
        encoding="utf-8",
    )

    code = pr_summary.main(
        [
            "--component",
            "pizza_parser",
            "--run",
            str(run_path),
            "--compare",
            str(compare_path),
            "--md-path",
            str(md_path),
        ]
    )

    assert code == 1
    assert "- Verdict: `review_required`" in md_path.read_text(encoding="utf-8")


@pytest.mark.parametrize("change", ["run_id", "git_sha", "dataset", "prompt", "pairs", "base", "dependency"])
def test_stale_or_incompatible_comparison_cannot_pass(tmp_path, change, comparison_git, monkeypatch):
    dependency = tmp_path / "pizza_rules.py"
    dependency.write_text("menu = ['margherita']", encoding="utf-8")
    monkeypatch.setattr(pr_summary, "dependency_hashes", lambda component: {
        str(dependency): file_sha256(dependency),
    })
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("stable-pass", "stable", old_passed=True, new_passed=True),
    ])
    before = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert before.verdict == "pass"

    if change == "dataset":
        path = Path(run["dataset_path"])
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    elif change == "prompt":
        Path(run["prompt_path"]).write_text("different pizza parser prompt", encoding="utf-8")
    elif change == "pairs":
        compare["case_deltas"][0]["paired"] = False
    elif change == "base":
        comparison_git["base"] = "new-base"
    elif change == "dependency":
        dependency.write_text("menu = ['margherita', 'pepperoni']", encoding="utf-8")
    else:
        compare[change] = "outdated"
    after = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert after.verdict == "invalid"
    assert any(reason["reason"] == "inconsistent_evidence" for reason in after.invalid_reasons)


def _paired_row(case_id, case_status, *, old_passed, new_passed):
    return {
        "case_id": case_id, "case_status": case_status, "paired": True,
        "old_passed": old_passed, "new_passed": new_passed, "delta": int(new_passed) - int(old_passed),
    }


def _paired_artifacts(tmp_path, rows):
    dataset_path = tmp_path / "pizza_parser" / "dataset.yaml"
    dataset_path.parent.mkdir()
    dataset_path.write_text(json.dumps({"test_cases": [
        {
            "case_id": row["case_id"], "component": "pizza_parser",
            "risk_id": "pizza_parser.fields", "case_status": row["case_status"],
            "expected": {}, "reason": "Synthetic pizza order",
        } for row in rows
    ]}), encoding="utf-8")
    prompt_path = tmp_path / "pizza_prompt.txt"
    prompt_path.write_text("Parse a pizza order", encoding="utf-8")
    case_ids = [row["case_id"] for row in rows]
    identity = {
        "run_id": "run-1", "component": "pizza_parser", "git_sha": pr_summary.safe_git_sha(),
        "dataset_sha256": file_sha256(dataset_path), "prompt_path": str(prompt_path),
        "prompt_sha256": file_sha256(prompt_path), "filters": {},
        "baseline_ref": "base", "baseline_git_sha": pr_summary.safe_git_sha("base"),
        "dependency_sha256": pr_summary.dependency_hashes("pizza_parser"),
        "selected_cases": case_ids, "processed_cases": case_ids,
    }
    return (
        {**identity, "valid": True, "dataset_path": str(dataset_path)},
        {**identity, "case_deltas": rows},
    )


def test_main_fails_when_run_report_has_failed_stable_case(tmp_path):
    component_dir = tmp_path / "pizza_parser"
    component_dir.mkdir()
    dataset_path = component_dir / "dataset.yaml"
    report_path = tmp_path / "pizza_parser_eval_report.json"
    run_path = tmp_path / "run.json"
    compare_path = tmp_path / "compare.json"
    md_path = tmp_path / "pr_summary.md"
    dataset_path.write_text(
        """
pass_threshold: 0.8
test_cases:
  - case_id: TC-001
    component: pizza_parser
    risk_id: pizza_parser.fields
    case_status: stable
    reason: regression guard
    expected: {}
""".lstrip(),
        encoding="utf-8",
    )
    report_path.write_text(
        json.dumps(
            [
                {
                    "test_case_id": "TC-001",
                    "pizza_size_passed": False,
                    "pizza_kind_passed": True,
                }
            ]
        ),
        encoding="utf-8",
    )
    run_path.write_text(
        json.dumps(
            {
                "run_id": "run-1",
                "component": "pizza_parser",
                "valid": True,
                "dataset_path": str(dataset_path),
                "artifacts": {"json_report": str(report_path)},
                "invalid_reasons": [],
            }
        ),
        encoding="utf-8",
    )
    compare_path.write_text(
        json.dumps(
            {
                "component": "pizza_parser",
                "ref": "origin/master",
                "binary_ci": {"verdict": "NO SIGNIFICANT DIFFERENCE"},
                "case_deltas": [],
            }
        ),
        encoding="utf-8",
    )

    code = pr_summary.main(
        [
            "--component",
            "pizza_parser",
            "--run",
            str(run_path),
            "--compare",
            str(compare_path),
            "--md-path",
            str(md_path),
        ]
    )

    text = md_path.read_text(encoding="utf-8")
    assert code == 1
    assert "- Verdict: `fail`" in text
    assert "| `pizza_parser.fields` | `TC-001` | `unchanged` | pizza_size_passed |" in text


def test_main_returns_one_for_invalid_run_and_writes_invalid_summary(tmp_path):
    run_path = tmp_path / "run.json"
    compare_path = tmp_path / "compare.json"
    md_path = tmp_path / "pr_summary.md"
    run_path.write_text(
        json.dumps(
            {
                "run_id": "run-1",
                "component": "pizza_parser",
                "valid": False,
                "invalid_reasons": [
                    {
                        "reason": "partial_run",
                        "case_id": "TC-002",
                        "message": "selected case was not processed",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    compare_path.write_text(
        json.dumps(
            {
                "component": "pizza_parser",
                "ref": "origin/master",
                "binary_ci": {"verdict": "NO SIGNIFICANT DIFFERENCE"},
                "case_deltas": [],
            }
        ),
        encoding="utf-8",
    )

    code = pr_summary.main(
        [
            "--component",
            "pizza_parser",
            "--run",
            str(run_path),
            "--compare",
            str(compare_path),
            "--md-path",
            str(md_path),
        ]
    )

    text = md_path.read_text(encoding="utf-8")
    assert code == 1
    assert "- Verdict: `invalid`" in text
    assert "`partial_run`: case `TC-002`; selected case was not processed" in text


@pytest.mark.parametrize(
    ("verdict", "expected"),
    [
        ("REGRESSION", "fail"),
        ("NO SIGNIFICANT DIFFERENCE", "pass"),
        ("SIGNIFICANT IMPROVEMENT", "pass"),
        ("INSUFFICIENT DATA", "pass"),
        ("UNRECOGNIZED", "review_required"),
    ],
)
def test_stable_only_comparison_verdict(verdict, expected, tmp_path, comparison_git):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("stable", "stable", old_passed=True, new_passed=True),
    ])
    compare["binary_ci"] = {"verdict": verdict}
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == expected


@pytest.mark.parametrize("name", [
    "pizza_parser/metrics.py", "pizza_parser/evaluator.py", "pizza_parser/compare.py",
    "pizza_parser/runner.py", "pizza_parser/llm_judge.py", "shared/bootstrap.py",
    "shared/compare_utils.py", "shared/run_artifact.py", "registry.py", "config.yaml",
])
def test_changed_eval_implementation_invalidates_comparison(tmp_path, comparison_git, monkeypatch, name):
    monkeypatch.chdir(tmp_path)
    implementation = Path("tests/offline") / name
    implementation.parent.mkdir(parents=True)
    implementation.write_text("original")
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("pass", "stable", old_passed=True, new_passed=True),
    ])
    def verdict():
        return pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare).verdict

    assert verdict() == "pass"
    implementation.write_text("changed")
    assert verdict() == "invalid"
    implementation.unlink()
    assert verdict() == "invalid"


def test_explicit_missing_plan_is_an_error(tmp_path, comparison_git, capsys):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("pass", "stable", old_passed=True, new_passed=True),
    ])
    for name, data in [("run", run), ("compare", compare)]:
        (tmp_path / name).write_text(json.dumps(data))
    args = ["--component", "pizza_parser", "--run", str(tmp_path / "run"),
            "--compare", str(tmp_path / "compare"), "--md-path", str(tmp_path / "summary.md")]
    assert pr_summary.main(args + ["--pr-plan", str(tmp_path / "missing.json")]) == 2
    assert "missing.json" in capsys.readouterr().err


def test_pr_plan_from_another_revision_cannot_supply_evidence(tmp_path, comparison_git):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("pass", "stable", old_passed=True, new_passed=True),
    ])
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare,
                                          pr_plan={"ref": "elsewhere", "gaps": []})
    assert summary.verdict != "pass"


def test_component_verdict_separates_other_components_gaps(tmp_path, comparison_git, monkeypatch):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("pass", "stable", old_passed=True, new_passed=True),
    ])
    gap = "other: no stable cases"
    plan = {"ref": "base", "baseline_git_sha": comparison_git["base"],
            "gaps": [gap], "component_gaps": {"other": [gap]},
            "impacted_components": ["pizza_parser", "other"], "coverage": []}
    planner = Mock()
    planner.return_value.to_dict.return_value = plan
    monkeypatch.setattr(pr_summary, "build_pr_plan", planner)
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare, pr_plan=plan)
    assert summary.verdict == "pass"
    assert gap in pr_summary.format_pr_summary_markdown(summary)
    plan["component_gaps"] = {"pizza_parser": [gap]}
    assert pr_summary.build_pr_summary(
        component="pizza_parser", run=run, compare=compare, pr_plan=plan,
    ).verdict == "review_required"


@pytest.mark.parametrize("bad", [{"component_gaps": None}, {"gaps": 42}, {"component_gaps": {"order": "oops"}}])
def test_malformed_plan_is_input_error(tmp_path, comparison_git, bad, capsys):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("pass", "stable", old_passed=True, new_passed=True),
    ])
    for name, data in [("run", run), ("compare", compare), ("plan", bad)]:
        (tmp_path / name).write_text(json.dumps(data))
    args = ["--component", "pizza_parser", "--run", str(tmp_path / "run"),
            "--compare", str(tmp_path / "compare"), "--pr-plan", str(tmp_path / "plan"),
            "--md-path", str(tmp_path / "summary.md")]
    assert pr_summary.main(args) == 2
    assert "plan" in capsys.readouterr().err.lower()


def test_plan_detects_new_component_after_comparison(tmp_path, comparison_git, monkeypatch):
    from tests.offline import pr_plan

    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("pass", "stable", old_passed=True, new_passed=True),
    ])
    current = pr_plan.build_pr_plan(ref="base", paths=[]).to_dict()
    current["baseline_git_sha"] = comparison_git["base"]
    saved = current.copy()
    planner = Mock()
    planner.return_value.to_dict.return_value = current
    monkeypatch.setattr(pr_summary, "build_pr_plan", planner)

    def summary():
        return pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare, pr_plan=saved)
    assert summary().verdict == "pass"
    current["impacted_components"] = ["other"]
    assert summary().verdict == "review_required"
