import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.offline.shared import compare_utils
from tests.offline.shared.case_selection import CaseSelection, CaseSelectionError
from tests.offline.shared.diagnostics import mark_run_invalid
from tests.offline.shared.run_artifact import default_run_artifact_path


@pytest.fixture
def comparison_args(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(compare_utils, "read_prompt_versions", lambda *args: ("before", "after"))
    dataset = Path("pizza_parser/dataset.yaml")
    dataset.parent.mkdir()
    dataset.write_text(json.dumps({"test_cases": [{
        "case_id": "PZ-001", "component": "pizza_parser", "risk_id": "pizza_parser.fields",
        "case_status": "candidate", "expected": {}, "reason": "Synthetic pizza order",
    }]}), encoding="utf-8")
    Path("prompt.txt").write_text("Parse a pizza order", encoding="utf-8")

    def print_report(*args):
        pytest.fail("A single pair has no confidence interval to print")

    return {
        "component": "pizza_parser", "prompt_path": "prompt.txt",
        "dataset_path": dataset, "ref": "HEAD", "n_bootstrap": 100,
        "skip_llm_judge": True, "concurrency": 1, "parse_prompt": str,
        "print_report": print_report,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["valid", "diagnostic", "unpaired"])
async def test_comparison_records_pairs_and_diagnostic_validity(comparison_args, outcome):
    async def evaluate(*args):
        if outcome == "diagnostic":
            mark_run_invalid(reason="synthetic_model_failure")
        previous = [] if outcome == "unpaired" else [SimpleNamespace(test_case_id="PZ-001", passed=False)]
        return previous, [SimpleNamespace(test_case_id="PZ-001", passed=True)]

    ok = await compare_utils.run_comparison_flow(**comparison_args, build_and_run=evaluate)
    run = json.loads(default_run_artifact_path().read_text())
    compare = json.loads(compare_utils.DEFAULT_COMPARE_JSON_PATH.read_text())
    assert ok == run["valid"] == (outcome == "valid")
    assert run["run_id"] == compare["run_id"]
    assert run["dataset_sha256"] == compare["dataset_sha256"]
    assert run["processed_cases"] == compare["processed_cases"]
    assert compare["binary_ci"] == {
        "mean": None if outcome == "unpaired" else 1.0,
        "lo": None, "hi": None, "verdict": "INSUFFICIENT DATA",
    }
    if outcome == "diagnostic":
        assert run["invalid_reasons"][0]["reason"] == "synthetic_model_failure"
    if outcome == "unpaired":
        assert run["processed_cases"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["unchanged_prompt", "empty_selection", "unknown_case"])
async def test_skipped_or_failed_comparison_supersedes_previous_run(comparison_args, monkeypatch, failure):
    run_path = default_run_artifact_path()
    run_path.parent.mkdir(parents=True)
    run_path.write_text('{"run_id": "old-run", "valid": true}')

    async def evaluate(*args):
        pytest.fail("Model evaluation should not start")

    selection = None
    if failure == "empty_selection":
        selection = CaseSelection(case_statuses=frozenset({"stable"}))
    elif failure == "unknown_case":
        selection = CaseSelection(case_ids=frozenset({"nonexistent"}))
    else:
        monkeypatch.setattr(compare_utils, "read_prompt_versions", lambda *args: ("same", "same"))

    if failure == "unknown_case":
        with pytest.raises(CaseSelectionError):
            await compare_utils.run_comparison_flow(
                **comparison_args, build_and_run=evaluate, selection=selection,
            )
    else:
        assert not await compare_utils.run_comparison_flow(
            **comparison_args, build_and_run=evaluate, selection=selection,
        )

    run = json.loads(run_path.read_text())
    assert run["valid"] is False
    assert run["run_id"] != "old-run"
    if failure != "unknown_case":
        assert run["invalid_reasons"][0]["reason"] == failure
