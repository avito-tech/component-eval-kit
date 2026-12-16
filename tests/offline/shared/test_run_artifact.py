import json
from pathlib import Path

from tests.offline.shared.case_selection import CaseSelection
from tests.offline.shared.run_artifact import (
    build_run_artifact,
    default_run_artifact_path,
    file_sha256,
    filters_from_selection,
    new_run_id,
    write_compare_run_artifact,
    write_evaluator_run_artifact,
    write_run_all_artifact,
    write_run_artifact,
)


def test_filters_from_selection_returns_sorted_filter_values():
    selection = CaseSelection(
        case_ids=frozenset({"case-2", "case-1"}),
        risk_ids=frozenset({"clarifier.summary", "clarifier.gather"}),
        case_statuses=frozenset({"stable"}),
    )

    assert filters_from_selection(selection) == {
        "case_id": ["case-1", "case-2"],
        "risk_id": ["clarifier.gather", "clarifier.summary"],
        "case_status": ["stable"],
    }


def test_build_run_artifact_contains_dataset_hash_filters_and_artifacts(tmp_path):
    dataset_path = tmp_path / "dataset.yaml"
    dataset_path.write_text("test_cases: []\n", encoding="utf-8")
    selection = CaseSelection(case_ids=frozenset({"case-1"}))

    artifact = build_run_artifact(
        run_id="run-1",
        component="clarifier",
        status="ok",
        dataset_path=dataset_path,
        selection=selection,
        selected_cases=["case-1"],
        processed_cases=["case-1"],
        artifacts={"report": Path("tests/offline/results/report.json")},
        model="model-a",
        concurrency=3,
        pass_threshold=0.8,
        git_sha="abc123",
        created_at="2026-06-08T00:00:00.000Z",
    )

    assert artifact.schema_version == 1
    assert artifact.valid is True
    assert artifact.git_sha == "abc123"
    assert artifact.dataset_path == str(dataset_path)
    assert artifact.dataset_sha256 == file_sha256(dataset_path)
    assert artifact.filters == {"case_id": ["case-1"]}
    assert artifact.selected_cases == ["case-1"]
    assert artifact.processed_cases == ["case-1"]
    assert artifact.invalid_reasons == []
    assert artifact.artifacts == {"report": "tests/offline/results/report.json"}
    assert artifact.model == "model-a"
    assert artifact.concurrency == 3
    assert artifact.pass_threshold == 0.8


def test_build_run_artifact_marks_partial_run_invalid():
    artifact = build_run_artifact(
        run_id="run-1",
        component="clarifier",
        status="ok",
        selected_cases=["case-1", "case-2"],
        processed_cases=["case-1"],
        git_sha="abc123",
        created_at="2026-06-08T00:00:00.000Z",
    )

    assert artifact.valid is False
    assert artifact.invalid_reasons == [
        {
            "reason": "partial_run",
            "case_id": "case-2",
            "message": "selected case was not processed",
        }
    ]


def test_build_run_artifact_marks_error_status_invalid():
    artifact = build_run_artifact(
        run_id="run-1",
        component="clarifier",
        status="error",
        selected_cases=["case-1"],
        processed_cases=["case-1"],
        invalid_reasons=[{"reason": "gateway_connection", "case_id": "case-1"}],
        git_sha="abc123",
        created_at="2026-06-08T00:00:00.000Z",
    )

    assert artifact.valid is False
    assert artifact.invalid_reasons == [{"reason": "gateway_connection", "case_id": "case-1"}]


def test_write_run_artifact_writes_pretty_json(tmp_path):
    artifact = build_run_artifact(
        run_id="run-1",
        component="orchestrator_flow",
        status="ok",
        selected_cases=["OF-001"],
        processed_cases=["OF-001"],
        git_sha="abc123",
        created_at="2026-06-08T00:00:00.000Z",
    )
    out_path = tmp_path / "run.json"

    written = write_run_artifact(artifact, out_path)

    assert written == out_path
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["run_id"] == "run-1"
    assert data["component"] == "orchestrator_flow"
    assert data["valid"] is True


def test_write_evaluator_run_artifact_writes_selected_and_processed_cases(tmp_path):
    dataset_dir = tmp_path / "orchestrator_flow"
    dataset_dir.mkdir()
    dataset_path = dataset_dir / "dataset.yaml"
    dataset_path.write_text(
        """
pass_threshold: 1.0
test_cases:
- case_id: case-1
  component: orchestrator_flow
  risk_id: orchestrator_flow.risk
  case_status: stable
  expected: {}
  reason: reviewed
- case_id: case-2
  component: orchestrator_flow
  risk_id: orchestrator_flow.risk
  case_status: candidate
  expected: {}
  reason: observed
""",
        encoding="utf-8",
    )

    class Result:
        test_case_id = "case-1"

    out_path = write_evaluator_run_artifact(
        component="orchestrator_flow",
        dataset_path=dataset_path,
        selection=CaseSelection(case_statuses=frozenset({"stable"})),
        results=[Result()],
        report_path=Path("tests/offline/results/report.json"),
        html_report_path=Path("tests/offline/results/report.html"),
        pass_threshold=1.0,
        path=tmp_path / "run.json",
    )

    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["component"] == "orchestrator_flow"
    assert data["filters"] == {"case_status": ["stable"]}
    assert data["selected_cases"] == ["case-1"]
    assert data["processed_cases"] == ["case-1"]
    assert data["valid"] is True
    assert data["artifacts"] == {
        "html_report": "tests/offline/results/report.html",
        "json_report": "tests/offline/results/report.json",
    }


def test_write_compare_run_artifact_marks_dropped_pairs_invalid(tmp_path):
    dataset_path = tmp_path / "dataset.yaml"
    dataset_path.write_text("test_cases: []\n", encoding="utf-8")

    class Result:
        test_case_id = "case-1"

    selected_cases = [
        {
            "case_id": "case-1",
            "component": "clarifier",
            "risk_id": "clarifier.gather",
            "case_status": "stable",
            "expected": {},
            "reason": "reviewed",
        },
        {
            "case_id": "case-2",
            "component": "clarifier",
            "risk_id": "clarifier.gather",
            "case_status": "stable",
            "expected": {},
            "reason": "reviewed",
        },
    ]

    out_path = write_compare_run_artifact(
        component="clarifier",
        dataset_path=dataset_path,
        selection=CaseSelection(risk_ids=frozenset({"clarifier.gather"})),
        selected_cases=selected_cases,
        results=[Result()],
        model="model-a",
        concurrency=1,
        path=tmp_path / "run.json",
    )

    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["component"] == "clarifier"
    assert data["filters"] == {"risk_id": ["clarifier.gather"]}
    assert data["selected_cases"] == ["case-1", "case-2"]
    assert data["processed_cases"] == ["case-1"]
    assert data["valid"] is False
    assert data["invalid_reasons"] == [
        {
            "reason": "partial_run",
            "case_id": "case-2",
            "message": "selected case was not processed",
        }
    ]
    assert data["model"] == "model-a"
    assert data["concurrency"] == 1


def test_write_compare_run_artifact_includes_compare_artifacts(tmp_path):
    dataset_path = tmp_path / "dataset.yaml"
    dataset_path.write_text("test_cases: []\n", encoding="utf-8")

    class Result:
        test_case_id = "case-1"

    out_path = write_compare_run_artifact(
        component="clarifier",
        dataset_path=dataset_path,
        selection=CaseSelection(case_statuses=frozenset({"stable"})),
        selected_cases=[
            {
                "case_id": "case-1",
                "component": "clarifier",
                "risk_id": "clarifier.gather",
                "case_status": "stable",
                "expected": {},
                "reason": "reviewed",
            }
        ],
        results=[Result()],
        artifacts={
            "compare_json": Path("tests/offline/results/compare.json"),
            "compare_html_report": Path("tests/offline/results/clarifier_compare_report.html"),
        },
        path=tmp_path / "run.json",
    )

    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["artifacts"] == {
        "compare_html_report": "tests/offline/results/clarifier_compare_report.html",
        "compare_json": "tests/offline/results/compare.json",
    }


def test_write_run_all_artifact_marks_failed_component_invalid(tmp_path):
    out_path = write_run_all_artifact(
        components=["orchestrator_flow", "clarifier"],
        processed_components=["orchestrator_flow"],
        artifacts={"html_report": Path("tests/offline/results/run_all_report.html")},
        path=tmp_path / "run.json",
    )

    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["component"] == "run_all"
    assert data["selected_cases"] == ["orchestrator_flow", "clarifier"]
    assert data["processed_cases"] == ["orchestrator_flow"]
    assert data["valid"] is False
    assert data["invalid_reasons"] == [
        {
            "reason": "partial_run",
            "case_id": "clarifier",
            "message": "selected case was not processed",
        }
    ]
    assert data["artifacts"] == {
        "html_report": "tests/offline/results/run_all_report.html",
    }


def test_default_run_artifact_path_points_to_results_run_json():
    assert default_run_artifact_path(Path("custom/results")) == Path("custom/results/run.json")


def test_new_run_id_has_timestamp_and_random_suffix():
    run_id = new_run_id()

    timestamp, suffix = run_id.split("-", 1)
    assert len(timestamp) == 15
    assert timestamp.endswith(tuple(str(i) for i in range(10)))
    assert len(suffix) == 8
