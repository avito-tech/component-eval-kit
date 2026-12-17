import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from tests.offline import pr_summary
from tests.offline.shared.bootstrap import bootstrap_ci, verdict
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

    assert summary.verdict == "review_required"
    assert "- Verdict: `review_required`" in text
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
    assert "Warning" not in text
    assert "`candidate-fail`" in text.split("## Failed candidate cases", 1)[1]


def test_only_candidate_coverage_requires_review(tmp_path, comparison_git):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("candidate-fail", "candidate", old_passed=False, new_passed=False),
    ])
    summary = pr_summary.build_pr_summary(
        component="pizza_parser", run=run, compare=compare,
    )

    assert summary.verdict == "review_required"


def test_unpaired_stable_regression_requires_review():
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

    assert summary.verdict == "review_required"
    assert "Cannot verify failed case against a stable pair: stable-fail" in summary.gaps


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
    assert "Warning" not in text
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


def _paired_artifacts(tmp_path, rows, **dataset_options):
    dataset_path = tmp_path / "pizza_parser" / "dataset.yaml"
    dataset_path.parent.mkdir()
    dataset_path.write_text(json.dumps({**dataset_options, "test_cases": [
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


def test_main_requires_review_when_report_has_failure_without_pairs(tmp_path):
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
    assert "- Verdict: `review_required`" in text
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
        ("REGRESSION", "pass"),
        ("NO SIGNIFICANT DIFFERENCE", "pass"),
        ("SIGNIFICANT IMPROVEMENT", "pass"),
        ("INSUFFICIENT DATA", "pass"),
        ("UNRECOGNIZED", "review_required"),
    ],
)
def test_single_pair_has_insufficient_data_regardless_of_saved_verdict(verdict, expected, tmp_path, comparison_git):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("stable", "stable", old_passed=True, new_passed=True),
    ])
    compare["binary_ci"] = {"verdict": verdict}
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == expected
    assert summary.stable_bootstrap == "INSUFFICIENT DATA"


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


@pytest.mark.parametrize(
    ("threshold", "expected"),
    [(0.75, "pass"), (0.76, "fail"), (0.5, "pass"), (None, "fail"), (-0.1, "invalid"), (1.1, "invalid")],
)
def test_stable_threshold_excludes_candidates_and_lists_existing_failures(
    tmp_path, comparison_git, threshold, expected,
):
    rows = [
        _paired_row("ok", "stable", old_passed=True, new_passed=True),
        _paired_row("fixed", "stable", old_passed=False, new_passed=True),
        _paired_row("also-ok", "stable", old_passed=True, new_passed=True),
        _paired_row("known", "stable", old_passed=False, new_passed=False),
        _paired_row("candidate", "candidate", old_passed=True, new_passed=False),
    ]
    options = {} if threshold is None else {"pass_threshold": threshold}
    run, compare = _paired_artifacts(tmp_path, rows, **options)
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == expected
    text = pr_summary.format_pr_summary_markdown(summary)
    assert "Stable cases passed: 3/4" in text
    assert "known" in text.split("## Failed stable cases")[1].split("## Failed candidate cases")[0]


def test_candidate_pass_cannot_rescue_stable_rate(tmp_path, comparison_git):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("ok", "stable", old_passed=True, new_passed=True),
        _paired_row("known", "stable", old_passed=False, new_passed=False),
        _paired_row("candidate", "candidate", old_passed=True, new_passed=True),
    ], pass_threshold=0.6)
    assert pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare).verdict == "fail"


def test_individual_regression_warns_at_threshold(tmp_path, comparison_git):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("fixed", "stable", old_passed=False, new_passed=True),
        _paired_row("broken", "stable", old_passed=True, new_passed=False),
    ], pass_threshold=0.5)
    compare["binary_ci"] = {"verdict": "NO SIGNIFICANT DIFFERENCE"}
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == "pass"
    text = pr_summary.format_pr_summary_markdown(summary)
    assert "Warning" in text
    assert "`broken`" in text.split("## Regressions")[1].split("## Improvements")[0]


def test_eight_fixes_one_regression_passes_with_warning(tmp_path, comparison_git, capsys):
    flags = [(True, True)] * 88 + [(False, True)] * 8 + [(True, False)] + [(False, False)] * 3
    rows = [_paired_row(f"case-{i}", "stable", old_passed=a, new_passed=b)
            for i, (a, b) in enumerate(flags)]
    run, compare = _paired_artifacts(tmp_path, rows, pass_threshold=0.75)
    for name, data in [("run", run), ("compare", compare)]:
        (tmp_path / name).write_text(json.dumps(data))
    args = ["--component", "pizza_parser", "--run", str(tmp_path / "run"),
            "--compare", str(tmp_path / "compare"), "--md-path", str(tmp_path / "summary.md")]
    assert pr_summary.main(args) == 0
    text = (tmp_path / "summary.md").read_text()
    assert "Stable cases passed: 96/100" in text
    assert "SIGNIFICANT IMPROVEMENT" in text
    assert "Warning" in capsys.readouterr().out
    assert "`case-96`" in text


@pytest.mark.parametrize("mixed", [False, True])
def test_significant_drop_blocks_above_threshold(tmp_path, comparison_git, mixed):
    rows = [_paired_row(f"s{i}", "stable", old_passed=True, new_passed=i < 16) for i in range(20)]
    if mixed:
        rows.extend(_paired_row(f"c{i}", "candidate", old_passed=False, new_passed=True) for i in range(20))
    run, compare = _paired_artifacts(tmp_path, rows, pass_threshold=0.75)
    if mixed:
        compare["binary_ci"] = {"verdict": "SIGNIFICANT IMPROVEMENT"}
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == "fail"
    assert "Stable bootstrap: `REGRESSION`" in pr_summary.format_pr_summary_markdown(summary)


def test_one_regression_above_threshold_is_not_significant(tmp_path, comparison_git):
    rows = [_paired_row(f"s{i}", "stable", old_passed=True, new_passed=i < 19) for i in range(20)]
    run, compare = _paired_artifacts(tmp_path, rows, pass_threshold=0.75)
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == "pass"
    assert "NO SIGNIFICANT DIFFERENCE" in pr_summary.format_pr_summary_markdown(summary)


def test_threshold_does_not_waive_missing_stable_pairs(tmp_path, comparison_git):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("ok", "stable", old_passed=True, new_passed=True),
        _paired_row("missing", "stable", old_passed=True, new_passed=True),
    ], pass_threshold=0.5)
    compare["case_deltas"].pop()
    for artifact in (run, compare):
        artifact.update(selected_cases=["ok"], processed_cases=["ok"])
    assert pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare).verdict == "review_required"


@pytest.mark.parametrize(("reported", "compared"), [
    ({"passed": False}, True),
    ({"passed": True}, False),
    ({"pizza_size_passed": False}, True),
    ({"pizza_size_passed": True}, False),
    ({"passed": True, "pizza_size_passed": False}, False),
])
def test_conflicting_report_invalidates_comparison(tmp_path, comparison_git, reported, compared):
    run, compare = _paired_artifacts(tmp_path, [
        _paired_row("ok", "stable", old_passed=True, new_passed=True),
        _paired_row("conflict", "stable", old_passed=True, new_passed=compared),
    ], pass_threshold=0.5)
    report = tmp_path / "report.json"
    report.write_text(json.dumps([{"test_case_id": "conflict", **reported}]))
    run["artifacts"] = {"json_report": str(report)}
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == "invalid"
    assert "disagree" in summary.invalid_reasons[0]["message"]


@pytest.mark.parametrize("mixed", [False, True])
@pytest.mark.parametrize(("size", "passed", "resamples", "expected"), [
    (20, 16, 100, "fail"),
    (14, 11, 500, "pass"),
])
def test_summary_uses_fixed_stable_bootstrap(tmp_path, comparison_git, mixed, size, passed, resamples, expected):
    rows = [_paired_row(f"s{i}", "stable", old_passed=True, new_passed=i < passed) for i in range(size)]
    if mixed:
        rows.append(_paired_row("extra", "candidate", old_passed=True, new_passed=True))
    run, compare = _paired_artifacts(tmp_path, rows, pass_threshold=0.75)
    mean, lo, hi = bootstrap_ci([row["delta"] for row in rows], n_bootstrap=resamples)
    compare["binary_ci"] = {"mean": mean, "lo": lo, "hi": hi, "verdict": verdict(lo, hi)}
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == expected
    assert summary.stable_bootstrap == ("REGRESSION" if expected == "fail" else "NO SIGNIFICANT DIFFERENCE")


def test_saved_verdict_cannot_hide_significant_regression(tmp_path, comparison_git):
    rows = [_paired_row(f"s{i}", "stable", old_passed=True, new_passed=i < 16) for i in range(20)]
    run, compare = _paired_artifacts(tmp_path, rows, pass_threshold=0.75)
    compare["binary_ci"] = {"lo": -0.4, "hi": -0.05, "verdict": "NO SIGNIFICANT DIFFERENCE"}
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == "fail"
    assert summary.stable_bootstrap == "REGRESSION"


@pytest.mark.parametrize("missing", [True, False])
def test_pair_flags_determine_changes_and_warning(tmp_path, comparison_git, missing):
    rows = [
        _paired_row("broken", "stable", old_passed=True, new_passed=False),
        _paired_row("fixed", "stable", old_passed=False, new_passed=True),
    ]
    for row in rows:
        if missing:
            del row["delta"]
        else:
            row["delta"] *= -1
    run, compare = _paired_artifacts(tmp_path, rows, pass_threshold=0.5)
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == "pass"
    assert summary.regression_warning
    assert [(row["case_id"], row["delta"]) for row in summary.regressions] == [("broken", -1)]
    assert [(row["case_id"], row["delta"]) for row in summary.improvements] == [("fixed", 1)]


@pytest.mark.parametrize("threshold", [False, True, None, "invalid"])
def test_invalid_threshold_cannot_pass(tmp_path, comparison_git, threshold):
    rows = [_paired_row(f"s{i}", "stable", old_passed=False, new_passed=False) for i in range(4)]
    run, compare = _paired_artifacts(tmp_path, rows, pass_threshold=threshold)
    summary = pr_summary.build_pr_summary(component="pizza_parser", run=run, compare=compare)
    assert summary.verdict == "invalid"
    assert "pass_threshold" in summary.invalid_reasons[0]["message"]
