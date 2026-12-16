import argparse
import json
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from tests.offline.registry import COMPONENTS, Component
from tests.offline import run, run_all
from tests.offline.run import build_component, selection_from_args
from tests.offline.run_all import _select_components
from tests.offline.shared.case_selection import CaseSelectionError
from tests.offline.shared.eval_component_base import EvalComponentBase


def test_build_component_constructs_component_with_selection(monkeypatch):
    def factory(**kwargs):
        return SimpleNamespace(name="sample", **kwargs)

    monkeypatch.setitem(COMPONENTS, "sample", Component(factory, None))
    component = build_component(
        "sample",
        selection_from_args(
            argparse.Namespace(
                case_id=["OF-001"],
                risk_id=None,
                case_status=["stable"],
            )
        ),
    )

    assert component.name == "sample"
    assert component.selection.case_ids == frozenset({"OF-001"})
    assert component.selection.case_statuses == frozenset({"stable"})


def test_build_component_rejects_unknown_component():
    with pytest.raises(ValueError, match="unknown component"):
        build_component("unknown", selection_from_args(_args()))


def test_selection_from_args_rejects_invalid_case_status():
    with pytest.raises(CaseSelectionError):
        selection_from_args(_args(case_status=["rotating"]))


def test_empty_registry_produces_no_report(tmp_path, monkeypatch, capsys):
    from tests.offline.run_all import main
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["run_all"])
    monkeypatch.setattr("tests.offline.run_all.COMPONENTS", {})
    assert main() == 1
    assert "No offline eval components registered" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())


def test_run_all_selects_registered_component(monkeypatch):
    monkeypatch.setitem(COMPONENTS, "sample", Component(lambda: "sample", None))
    assert _select_components(["sample"]) == ["sample"]


def test_run_returns_nonzero_with_no_results(monkeypatch, tmp_path):
    class Empty(EvalComponentBase):
        name = "pizza"
        report_path = tmp_path / "pizza_eval_report.json"

        async def _run_evaluation(self):
            return [], 0.8

        def print_report(self, results):
            pass

    monkeypatch.setitem(COMPONENTS, "pizza", Component(lambda **kwargs: Empty(), None))
    assert run.main(["--component", "pizza", "--case-status", "stable"]) == 1
    assert json.loads(Empty.report_path.read_text()) == []


def test_run_all_returns_nonzero_and_writes_invalid_artifact(monkeypatch, tmp_path):
    class Broken(EvalComponentBase):
        name = "pizza"
        report_path = tmp_path / "pizza_eval_report.json"

        async def _run_evaluation(self):
            raise RuntimeError("synthetic evaluator failure")

        def print_report(self, results):
            pass

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run_all, "COMPONENTS", {"pizza": Component(Broken, None)})
    monkeypatch.setattr("sys.argv", ["run_all"])
    assert run_all.main() == 1
    artifact = json.loads((tmp_path / "tests/offline/results/run.json").read_text())
    assert artifact["valid"] is False
    assert artifact["processed_cases"] == []


def test_run_all_records_factory_error_and_runs_other_components(monkeypatch, tmp_path):
    @dataclass
    class PizzaResult:
        test_case_id: str
        passed: bool

    class Working(EvalComponentBase):
        name = "pizza"
        report_path = tmp_path / "pizza_eval_report.json"

        async def _run_evaluation(self):
            return [PizzaResult("PZ-001", True)], 1.0

        def print_report(self, results):
            pass

    def broken_factory():
        raise RuntimeError("synthetic initializer failure")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run_all, "COMPONENTS", {
        "broken": Component(broken_factory, None), "pizza": Component(Working, None),
    })
    monkeypatch.setattr("sys.argv", ["run_all"])
    assert run_all.main() == 1
    artifact = json.loads((tmp_path / "tests/offline/results/run.json").read_text())
    assert artifact["valid"] is False
    assert artifact["processed_cases"] == ["pizza"]
    assert artifact["invalid_reasons"][0]["reason"] == "component_error"
    assert Working.report_path.exists()


def _args(**overrides):
    values = {
        "case_id": None,
        "risk_id": None,
        "case_status": None,
    }
    values.update(overrides)
    return argparse.Namespace(**values)
