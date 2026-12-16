import argparse
import json

import pytest

from tests.offline import compare
from tests.offline.registry import Component
from tests.offline.shared.case_selection import CaseSelectionError


def test_parse_args_accepts_component_and_compare_filters(monkeypatch):
    monkeypatch.setitem(compare.COMPONENTS, "sample", None)
    args = compare.parse_args(
        [
            "--component",
            "sample",
            "--ref",
            "origin/master",
            "--case-id",
            "TC-001",
            "--case-status",
            "stable",
            "--n-bootstrap",
            "100",
        ]
    )

    assert args.component == "sample"
    assert args.ref == "origin/master"
    assert args.case_id == ["TC-001"]
    assert args.case_status == ["stable"]
    assert args.n_bootstrap == 100


@pytest.mark.asyncio
async def test_run_compare_dispatches_to_component_runner(monkeypatch):
    calls = []

    async def fake_runner(args):
        calls.append(args.component)
        return True

    monkeypatch.setitem(compare.COMPONENTS, "sample", Component(lambda: None, fake_runner))
    ok = await compare.run_compare(argparse.Namespace(component="sample"))

    assert ok is True
    assert calls == ["sample"]


def test_main_returns_two_for_case_selection_error(monkeypatch, capsys, tmp_path):
    async def fake_runner(args):
        raise CaseSelectionError(())

    monkeypatch.setitem(compare.COMPONENTS, "sample", Component(lambda: None, fake_runner))
    monkeypatch.chdir(tmp_path)

    code = compare.main(["--component", "sample"])

    captured = capsys.readouterr()
    assert code == 2
    assert "[ERROR]" in captured.err
    run = json.loads((tmp_path / "tests/offline/results/run.json").read_text())
    assert run["valid"] is False
    assert run["invalid_reasons"][0]["reason"] == "invalid_case_selection"
