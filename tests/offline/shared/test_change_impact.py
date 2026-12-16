import subprocess
from types import SimpleNamespace

import pytest

from tests.offline.shared.change_impact import (
    FileImpact,
    changed_files,
    impact_for_path,
    impacted_component_names,
    impacted_components,
    recommended_evaluator_commands,
)


@pytest.fixture(autouse=True)
def register_examples(monkeypatch):
    from tests.offline.shared import change_impact
    monkeypatch.setattr(change_impact, "COMPONENTS", {"example": None, "example_flow": None})


def test_component_eval_directory_maps_to_component():
    impact = impact_for_path("tests/offline/example/METRICS.md")

    assert impact == FileImpact(
        path="tests/offline/example/METRICS.md",
        components=("example",),
        reason="component-specific file for example",
    )


def test_shared_eval_contract_maps_to_all_eval_components():
    assert impact_for_path("tests/offline/shared/case_schema.py").components == (
        "example",
        "example_flow",
    )


def test_unmapped_file_has_empty_components():
    impact = impact_for_path("README.md")

    assert impact.components == ()
    assert impact.reason == "no offline eval mapping"


def test_registered_dependency_maps_to_its_eval_component(monkeypatch):
    from tests.offline.shared import change_impact

    monkeypatch.setattr(
        change_impact, "COMPONENTS",
        {"example": SimpleNamespace(dependency_paths=("language.py",)), "example_flow": None},
    )

    assert impact_for_path("language.py") == FileImpact(
        path="language.py",
        components=("example",),
        reason="registered dependency path",
    )


def test_registered_dependency_can_also_be_another_components_prompt(monkeypatch):
    from tests.offline.shared import change_impact

    monkeypatch.setattr(
        change_impact, "COMPONENTS",
        {
            "example": SimpleNamespace(dependency_paths=("language.py",)),
            "example_flow": SimpleNamespace(prompt_path="language.py"),
        },
    )

    assert impact_for_path("language.py").components == ("example", "example_flow")


def test_impacted_component_names_are_ordered_and_deduplicated():
    components = impacted_component_names(
        [
            "tests/offline/example_flow/METRICS.md",
            "tests/offline/example/dataset.yaml",
            "tests/offline/example/dataset.yaml",
        ]
    )

    assert components == ("example", "example_flow")


def test_impacted_components_filters_unmapped_files():
    impacts = impacted_components(["README.md", "tests/offline/example/METRICS.md"])

    assert [impact.path for impact in impacts] == ["tests/offline/example/METRICS.md"]


def test_recommended_evaluator_commands_use_stable_subset():
    assert recommended_evaluator_commands(("example", "example_flow")) == (
        "python -m tests.offline.run --component example --case-status stable",
        "python -m tests.offline.run --component example_flow --case-status stable",
    )


def test_changed_files_includes_untracked_but_not_ignored_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    (tmp_path / ".gitignore").write_text("*.tmp\n")
    subprocess.run(["git", "add", ".gitignore"], check=True)
    base = subprocess.check_output(["git", "write-tree"], text=True).strip()
    (tmp_path / "ignored.tmp").touch()
    (tmp_path / "new file.py").touch()
    (tmp_path / ".gitignore").write_text("*.tmp\n*.log\n")
    assert sorted(changed_files(base)) == [".gitignore", "new file.py"]


@pytest.mark.parametrize("name", ["bootstrap.py", "compare_utils.py", "run_artifact.py"])
def test_shared_eval_code_affects_all_components(name):
    assert impact_for_path("tests/offline/shared/" + name).components == ("example", "example_flow")


def test_changed_files_raises_on_git_error(monkeypatch):
    def fake_run(args, capture_output, check, text):
        return subprocess.CompletedProcess(args=args, returncode=1, stderr="bad ref")

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="bad ref"):
        changed_files("missing-ref")
