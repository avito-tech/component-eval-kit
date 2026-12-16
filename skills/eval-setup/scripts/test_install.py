"""Integration checks for the packaged template and its component registration contract."""

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import pytest


SKILL = Path(__file__).resolve().parents[1]


def run(root, *args, status=0):
    result = subprocess.run(
        args, cwd=root, text=True, capture_output=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "LITELLM_LOCAL_MODEL_COST_MAP": "True"},
    )
    assert result.returncode == status, result.stdout + result.stderr
    return result.stdout


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "pizzeria"
    root.mkdir()
    run(root, "git", "init", "-q")
    (root / "app.py").write_text("def order(): return 'margherita'\n")
    return root


def install(root, mode, skill=SKILL, status=0):
    return run(root, sys.executable, skill / "scripts/install.py", "--target", root,
               "--mode", mode, status=status)


ADAPTER = """
from dataclasses import dataclass
from pathlib import Path

from tests.offline.shared.compare_utils import run_comparison_flow, selection_from_compare_args
from tests.offline.shared.dataset_utils import load_dataset
from tests.offline.shared.case_selection import CaseSelection, select_cases
from tests.offline.shared.eval_component_base import EvalComponentBase

DATASET = Path(__file__).with_name("dataset.yaml")

@dataclass
class Result:
    test_case_id: str
    passed: bool

def evaluate(prompt, cases):
    return [Result(c["case_id"], prompt == c["expected"]["instruction"]) for c in cases]

class OrderEval(EvalComponentBase):
    name = "order"
    report_path = Path("tests/offline/results/order.json")
    def __init__(self, selection=None):
        self.selection = selection or CaseSelection()
    async def _run_evaluation(self):
        dataset, threshold = load_dataset(DATASET)
        cases = select_cases(dataset["test_cases"], self.selection)
        return evaluate(Path("prompt.txt").read_text().strip(), cases), threshold
    def print_report(self, results):
        print([r.test_case_id for r in results])

async def compare(args):
    async def evaluate_pair(old, new, cases, skip_judge, concurrency):
        return evaluate(old, cases), evaluate(new, cases)
    return await run_comparison_flow(
        "order", "prompt.txt", DATASET, args.ref, args.n_bootstrap, args.skip_llm_judge,
        args.concurrency, evaluate_pair, print, selection_from_compare_args(args),
        model="fixture", parse_prompt=str.strip,
    )
"""


def test_init_register_run_compare_sync(project):
    install(project, "init")
    assert '"litellm' in (project / "pyproject.toml").read_text()
    offline = project / "tests/offline"
    results = offline / "results"
    cli = [sys.executable, "-m"]
    assert "No offline eval components" in run(project, *cli, "tests.offline.run_all", status=1)
    assert not (results / "run.json").exists()
    order = offline / "order"
    order.mkdir()
    (order / "adapter.py").write_text(ADAPTER)
    (order / "METRICS.md").write_text(
        "## Component risks\n\n"
        "| risk_id | Risk | Impact |\n"
        "|---|---|---|\n"
        "| `order.wrong_order` | Wrong order | Incorrect result |\n",
        encoding="utf-8",
    )
    (order / "dataset.yaml").write_text(json.dumps({"test_cases": [
        {
            "case_id": case_id, "component": "order", "case_status": case_status,
            "expected": {"instruction": "new"}, "risk_id": "order.wrong_order", "reason": "order content",
        }
        for case_id, case_status in [("P01", "stable"), ("P02", "candidate")]
    ]}))
    registry = offline / "registry.py"
    with registry.open("a") as out:
        out.write('\nfrom tests.offline.order.adapter import OrderEval, compare\n'
                  'COMPONENTS["order"] = Component(OrderEval, compare, prompt_path="prompt.txt")\n')
    registered = registry.read_bytes()
    prompt = project / "prompt.txt"
    prompt.write_text("old\n")
    run(project, "git", "add", ".")
    baseline = run(project, "git", "write-tree").strip()
    prompt.write_text("new\n")

    run(project, *cli, "tests.offline.pr_plan", "--ref", baseline)
    plan = json.loads((results / "pr_plan.json").read_text())
    assert plan["changed_files"] == ["prompt.txt"]
    assert plan["impacted_components"] == ["order"]
    assert plan["coverage"][0]["stable_cases"] == 1
    _, *recommended_args = shlex.split(plan["recommended_commands"][0])
    run(project, sys.executable, *recommended_args)
    assert json.loads((results / "order.json").read_text()) == [{"test_case_id": "P01", "passed": True}]

    assert "P01" in run(project, *cli, "tests.offline.run", "--component", "order", "--case-id", "P01")
    assert json.loads((results / "order.json").read_text()) == [{"test_case_id": "P01", "passed": True}]
    assert "P01" in run(project, *cli, "tests.offline.run_all")
    assert (results / "run_all_report.html").is_file()
    run(project, *cli, "tests.offline.compare", "--component", "order", "--case-id", "P01",
        "--ref", baseline, "--n-bootstrap", "10")
    comparison = json.loads((results / "compare.json").read_text())
    delta, = comparison["case_deltas"]
    assert (delta["case_id"], delta["old_passed"], delta["new_passed"]) == ("P01", False, True)
    assert comparison["binary_ci"]["lo"] is None
    assert comparison["binary_ci"]["hi"] is None
    artifact = json.loads((results / "run.json").read_text())
    events = [json.loads(line) for line in (results / "eval_run_diagnostics.jsonl").read_text().splitlines()]
    assert [event["event_type"] for event in events if event["run_id"] == artifact["run_id"]] == [
        "run_snapshot",
        "run_finished",
    ]
    install(project, "sync")
    assert registry.read_bytes() == registered
    assert (order / "adapter.py").read_text() == ADAPTER
    assert install(project, "check") == ""


def test_template_update_and_conflict(project, tmp_path):
    skill = tmp_path / "skill"
    shutil.copytree(SKILL, skill)
    requirements = project / "requirements.txt"
    requirements.write_text("pytest\n")
    install(project, "init", skill)
    assert requirements.read_text() == "pytest\n"
    assert not (project / "pyproject.toml").exists()
    guide = "EVALUATION_GUIDE.md"
    template = skill / "assets/offline"
    target = project / "tests/offline"
    (template / guide).write_text("updated guide\n")
    assert guide in install(project, "check", skill, status=1)
    install(project, "sync", skill)
    assert (target / guide).read_text() == "updated guide\n"
    (target / guide).write_text("local guide\n")
    (template / guide).write_text("another upstream edit\n")
    (template / "new_file.md").write_text("new\n")
    install(project, "sync", skill, status=2)
    assert (target / guide).read_text() == "local guide\n"
    assert not (target / "new_file.md").exists()


@pytest.mark.parametrize("name", ["tests/offline/run.py", "tests/offline/shared/bootstrap.py"])
def test_check_and_restore_missing_managed_file(project, name):
    install(project, "init")
    path = project / name
    original = path.read_bytes()
    path.unlink()
    assert name in install(project, "check", status=1)
    assert not path.exists()
    install(project, "sync")
    assert path.read_bytes() == original
    assert install(project, "check") == ""
