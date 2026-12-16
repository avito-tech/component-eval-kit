"""Install the public kit into isolated projects, just as a user would."""

from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
SKILLS = {
    "eval-setup", "eval-map-components", "eval-create-suite",
    "eval-document-metrics", "eval-curate-dataset", "eval-tune-prompt",
}


def run(target, agent="all", *options, kit=ROOT, status=0):
    command = [sys.executable, kit / "scripts/install_skills.py", "--target", target,
               "--agent", agent, *options]
    result = subprocess.run(command, cwd=target.parent, capture_output=True, text=True)
    assert result.returncode == status, result.stdout + result.stderr
    return result.stdout + result.stderr


def test_skill_format():
    assert {p.name for p in (ROOT / "skills").iterdir() if p.is_dir()} == SKILLS
    for name in SKILLS:
        skill = ROOT / "skills" / name / "SKILL.md"
        preamble, header, body = skill.read_text(encoding="utf-8").split("---\n", 2)
        assert not preamble and body.strip()
        info = yaml.safe_load(header)
        assert info["name"] == name
        assert 0 < len(info["description"].strip()) <= 1024
        assert info.keys() <= {"name", "description", "metadata", "license", "compatibility", "allowed-tools"}


@pytest.mark.parametrize("agent,roots", [
    ("agents", [".agents"]), ("claude", [".claude"]), ("all", [".agents", ".claude"]),
])
def test_install_and_check(tmp_path, agent, roots):
    project = tmp_path / "example project"
    project.mkdir()
    run(project, agent, "--check", status=1)
    assert not list(project.iterdir())
    run(project, agent)
    assert sorted(p.name for p in project.iterdir()) == roots
    for base in roots:
        dest = project / base / "skills"
        assert {p.parent.name for p in dest.glob("*/SKILL.md")} == SKILLS
        assert not list(dest.rglob("__pycache__"))
        for path in (ROOT / "skills").rglob("*"):
            if path.suffix in {".md", ".py"}:
                assert (dest / path.relative_to(ROOT / "skills")).read_bytes() == path.read_bytes()
    before = {p: p.stat().st_mtime_ns for p in project.rglob("*")}
    run(project, agent)
    run(project, agent, "--check")
    assert before == {p: p.stat().st_mtime_ns for p in project.rglob("*")}


def test_installed_setup_works_outside_kit(tmp_path):
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    run(tmp_path, "claude")
    script = tmp_path / ".claude/skills/eval-setup/scripts/install.py"
    for mode in ("init", "check"):
        subprocess.run([sys.executable, script, "--mode", mode], cwd=tmp_path, check=True)
    assert (tmp_path / "tests/offline/run.py").is_file()
    assert (tmp_path / "tests/offline/.scaffold-template.json").is_file()


def test_preserve_local_edits_before_writing_either_tree(tmp_path):
    run(tmp_path, "claude")
    skill = tmp_path / ".claude/skills/eval-map-components/SKILL.md"
    skill.write_bytes(b"edited")
    run(tmp_path, "all", "--check", status=1)
    assert skill.name in run(tmp_path, "all", status=2)
    assert skill.read_bytes() == b"edited"
    assert not (tmp_path / ".agents").exists()


def test_update_from_new_release_keeps_other_skills(tmp_path):
    project = tmp_path / "project"
    other = project / ".agents/skills/unrelated/SKILL.md"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"other")
    kit = tmp_path / "kit"
    for folder in ("skills", "scripts"):
        shutil.copytree(ROOT / folder, kit / folder)
    run(project, "agents", kit=kit)
    relative = Path("skills/eval-setup/SKILL.md")
    updated = (kit / relative).read_bytes() + b"\nNew release.\n"
    (kit / relative).write_bytes(updated)
    run(project, "agents", "--check", kit=kit, status=1)
    assert (project / ".agents" / relative).read_bytes() != updated
    run(project, "agents", kit=kit)
    assert (project / ".agents" / relative).read_bytes() == updated
    assert other.read_bytes() == b"other"


def test_reject_unmanaged_collision(tmp_path):
    existing = tmp_path / ".agents/skills/eval-setup/SKILL.md"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"mine")
    run(tmp_path, "agents", status=2)
    assert existing.read_bytes() == b"mine"


def test_refuse_redirected_destination(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (project / ".claude").symlink_to(outside, target_is_directory=True)
    run(project, "all", status=2)
    assert not list(outside.iterdir())
    assert not (project / ".agents").exists()


def test_restore_missing_file_after_conflict_review(tmp_path):
    run(tmp_path, "agents")
    source = Path("skills/eval-tune-prompt/SKILL.md")
    installed = tmp_path / ".agents" / source
    installed.rename(tmp_path / "saved-version.md")
    run(tmp_path, "agents", "--check", status=1)
    run(tmp_path, "agents")
    assert installed.read_bytes() == (ROOT / source).read_bytes()


def test_file_blocking_second_destination_prevents_all_writes(tmp_path):
    (tmp_path / ".claude").write_bytes(b"existing file")
    run(tmp_path, "all", status=2)
    assert not (tmp_path / ".agents").exists()
    assert (tmp_path / ".claude").read_bytes() == b"existing file"


@pytest.mark.parametrize("missing", [
    "eval-document-metrics", "eval-tune-prompt/references/evaluation.md",
    "eval-setup/assets/offline/shared/bootstrap.py",
])
def test_incomplete_release_never_installs(tmp_path, missing):
    kit = tmp_path / "kit"
    project = tmp_path / "project"
    project.mkdir()
    for folder in ("skills", "scripts"):
        shutil.copytree(ROOT / folder, kit / folder)
    (kit / "skills" / missing).rename(tmp_path / "omitted")
    for args in [(), ("--check",)]:
        run(project, "all", *args, kit=kit, status=2)
        assert not list(project.iterdir())


def test_release_versions_and_template_inventory_match():
    import json
    import re

    setup = ROOT / "skills/eval-setup"
    template = json.loads((setup / "scripts/template.json").read_text())
    project = (ROOT / "pyproject.toml").read_text()
    version = re.search(r'^version = "([^"]+)"$', project, re.MULTILINE)
    assert version and version[1] == template["release"]
    for name in SKILLS:
        skill = ROOT / "skills" / name / "SKILL.md"
        header = yaml.safe_load(skill.read_text(encoding="utf-8").split("---\n", 2)[1])
        assert header["metadata"]["version"] == template["release"]
    source = setup / "assets/offline"
    assert sorted(p.relative_to(source).as_posix() for p in source.rglob("*")
                  if p.suffix in {".md", ".py"} and not any(x.startswith(".") for x in p.relative_to(source).parts)
                  ) == template["files"]
    installed = json.loads((ROOT / "tests/offline/.scaffold-template.json").read_text())
    assert installed["release"] == template["release"]
    for name in template["files"]:
        if name != "registry.py":
            assert (ROOT / "tests/offline" / name).read_bytes() == (source / name).read_bytes()
