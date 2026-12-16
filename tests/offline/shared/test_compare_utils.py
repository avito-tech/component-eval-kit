import json
from dataclasses import dataclass

from tests.offline.shared.compare_html_report import render_compare_html_report
from tests.offline.shared.compare_utils import (
    build_compare_payload,
    default_compare_html_path,
    parse_compare_args,
    selection_from_compare_args,
    write_compare_json,
)


def test_parse_compare_args_accepts_case_selection_filters(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        [
            "compare.py",
            "--ref",
            "origin/master",
            "--case-id",
            "case-1,case-2",
            "--risk-id",
            "clarifier.gather",
            "--case-status",
            "stable",
        ],
    )

    args = parse_compare_args("test compare")
    selection = selection_from_compare_args(args)

    assert args.ref == "origin/master"
    assert selection.case_ids == frozenset({"case-1", "case-2"})
    assert selection.risk_ids == frozenset({"clarifier.gather"})
    assert selection.case_statuses == frozenset({"stable"})


def test_parse_compare_args_uses_empty_selection_by_default(monkeypatch):
    monkeypatch.setattr("sys.argv", ["compare.py"])

    selection = selection_from_compare_args(parse_compare_args("test compare"))

    assert selection.case_ids is None
    assert selection.risk_ids is None
    assert selection.case_statuses is None


def test_build_compare_payload_contains_case_deltas_and_failed_metrics():
    payload = build_compare_payload(
        component="clarifier",
        ref="origin/master",
        selected_cases=[
            {
                "case_id": "case-1",
                "risk_id": "clarifier.gather",
                "case_status": "stable",
            },
            {
                "case_id": "case-2",
                "risk_id": "clarifier.escape",
                "case_status": "stable",
            },
            {
                "case_id": "case-3",
                "risk_id": "clarifier.summary",
                "case_status": "candidate",
            },
        ],
        results_old=[
            _Result("case-1", passed=False, m1_passed=False),
            _Result("case-2", passed=True, m1_passed=True),
        ],
        results_new=[
            _Result("case-1", passed=True, m1_passed=True),
            _Result("case-2", passed=False, m1_passed=False),
        ],
        binary_ci=(0.0, -1.0, 1.0),
    )

    assert payload["component"] == "clarifier"
    assert payload["selected_cases"] == ["case-1", "case-2", "case-3"]
    assert payload["processed_cases"] == ["case-1", "case-2"]
    assert payload["summary"] == {
        "stable_cases": 2,
        "regressions": 1,
        "improvements": 1,
        "unchanged_failures": 0,
    }
    assert payload["binary_ci"]["verdict"] == "NO SIGNIFICANT DIFFERENCE"
    case_1, case_2, case_3 = payload["case_deltas"]
    assert case_1["case_id"] == "case-1"
    assert case_1["risk_id"] == "clarifier.gather"
    assert case_1["case_status"] == "stable"
    assert case_1["paired"] is True
    assert case_1["old_passed"] is False
    assert case_1["new_passed"] is True
    assert case_1["delta"] == 1
    assert case_1["old_failed_metrics"] == ["m1_passed"]
    assert case_1["new_failed_metrics"] == []
    assert case_1["old_result"]["m1_passed"] is False
    assert case_1["new_result"]["m1_passed"] is True

    assert case_2["case_id"] == "case-2"
    assert case_2["delta"] == -1
    assert case_2["failed_metrics"] == ["m1_passed"]

    assert case_3["case_id"] == "case-3"
    assert case_3["paired"] is False
    assert case_3["old_result"] is None
    assert case_3["new_result"] is None


def test_write_compare_json_writes_payload(tmp_path):
    path = write_compare_json(
        component="orchestrator",
        ref="HEAD~1",
        selected_cases=[
            {
                "case_id": "case-1",
                "risk_id": "orchestrator.route",
                "case_status": "stable",
            }
        ],
        results_old=[_Result("case-1", passed=True, m1_passed=True)],
        results_new=[_Result("case-1", passed=True, m1_passed=True)],
        binary_ci=(0.0, 0.0, 0.0),
        path=tmp_path / "compare.json",
    )

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["component"] == "orchestrator"
    assert data["ref"] == "HEAD~1"
    assert data["case_deltas"][0]["case_id"] == "case-1"


def test_default_compare_html_path_includes_component_name():
    assert default_compare_html_path("clarifier") == (
        default_compare_html_path("clarifier").parent / "clarifier_compare_report.html"
    )


def test_render_compare_html_report_writes_summary_and_case_deltas(tmp_path):
    compare_path = tmp_path / "compare.json"
    html_path = tmp_path / "compare_report.html"
    compare_path.write_text(
        json.dumps(
            {
                "component": "clarifier",
                "ref": "origin/master",
                "filters": {"case_status": ["stable"]},
                "generated_at": "2026-06-08T00:00:00.000Z",
                "selected_cases": ["TC-001"],
                "processed_cases": ["TC-001"],
                "summary": {
                    "stable_cases": 1,
                    "regressions": 1,
                    "improvements": 0,
                    "unchanged_failures": 0,
                },
                "binary_ci": {
                    "verdict": "NO SIGNIFICANT DIFFERENCE",
                    "mean": -1.0,
                    "lo": -1.0,
                    "hi": 0.0,
                },
                "case_deltas": [
                    {
                        "case_id": "TC-001",
                        "risk_id": "clarifier.gather",
                        "case_status": "stable",
                        "case_type": "gather",
                        "expected": {"expected_action": "continue"},
                        "conversation": [{"role": "user", "content": "I would like to order"}],
                        "last_user": "I would like to order",
                        "menu_context": "Pizza",
                        "paired": True,
                        "old_passed": True,
                        "new_passed": False,
                        "delta": -1,
                        "old_failed_metrics": [],
                        "new_failed_metrics": ["m1_passed"],
                        "failed_metrics": ["m1_passed"],
                        "old_result": {
                            "test_case_id": "TC-001",
                            "passed": True,
                            "m1_passed": True,
                            "response_text": "What is the address?",
                        },
                        "new_result": {
                            "test_case_id": "TC-001",
                            "passed": False,
                            "m1_passed": False,
                            "response_text": "Hello",
                        },
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    written = render_compare_html_report(compare_json_path=compare_path, out_path=html_path)

    html = written.read_text(encoding="utf-8")
    assert written == html_path
    assert "clarifier Compare Report" in html
    assert "clarifier" in html
    assert "origin/master" in html
    assert "case_status=stable" in html
    assert "mean -1.000, CI [-1.000, 0.000]" in html
    assert "Metric Pass Rate OLD" in html
    assert "Metric Pass Rate NEW" in html
    assert "1/1 (100.0%)" in html
    assert "0/1 (0.0%)" in html
    assert "<h2>Old</h2>" in html
    assert "<h2>New</h2>" in html
    assert "-100.0 pp" in html
    assert "regression" in html
    assert "TC-001" in html
    assert "clarifier.gather" in html
    assert "m1_passed" in html
    assert "Full dialog" in html
    assert "Old result JSON" in html
    assert "New result JSON" in html
    assert "compare.json" in html


@dataclass
class _Result:
    test_case_id: str
    passed: bool
    m1_passed: bool


def test_read_prompt_from_git_and_worktree_with_component_parser(tmp_path, monkeypatch):
    import subprocess
    from tests.offline.shared.compare_utils import read_prompt_versions

    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    path = tmp_path / "prompt.json"
    path.write_text('{"instruction": "before"}')
    subprocess.run(["git", "add", "prompt.json"], check=True)
    tree = subprocess.check_output(["git", "write-tree"], text=True).strip()
    path.write_text('{"instruction": "after"}')
    def parse_prompt(content):
        return json.loads(content)["instruction"]

    assert read_prompt_versions("prompt.json", tree, parse_prompt) == ("before", "after")


def test_compare_rejects_nonpositive_limits_before_running():
    import pytest
    for option in ("--n-bootstrap", "--concurrency"):
        for value in ("0", "-1"):
            with pytest.raises(SystemExit) as exc:
                parse_compare_args("test", argv=[option, value])
            assert exc.value.code == 2
