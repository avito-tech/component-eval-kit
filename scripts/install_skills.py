"""Install Component Eval Kit skills in a project or check an existing installation."""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile


SOURCE = Path(__file__).resolve().parents[1] / "skills"
DESTINATIONS = {"agents": ".agents/skills", "claude": ".claude/skills"}
MANIFEST = ".component-eval-kit.json"


SKILLS = (
    "eval-setup", "eval-map-components", "eval-create-suite",
    "eval-document-metrics", "eval-curate-dataset", "eval-tune-prompt",
)
TEMPLATE = "eval-setup/scripts/template.json"


def bundle():
    files = {}
    for name in SKILLS:
        folder = SOURCE / name
        if folder.is_symlink() or not (folder / "SKILL.md").is_file():
            raise ValueError(f"Invalid skill directory: {folder}")
        for path in sorted(folder.rglob("*")):
            if any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(folder).parts):
                continue
            if path.is_symlink():
                raise ValueError(f"Unexpected link in skill: {path}")
            if (path.suffix in {".md", ".py"} or path == SOURCE / TEMPLATE) and path.is_file():
                files[path.relative_to(SOURCE).as_posix()] = path.read_bytes()
    if TEMPLATE not in files:
        raise ValueError(f"Missing {TEMPLATE}")
    template = json.loads(files[TEMPLATE])
    release = template["release"]
    required = {"eval-setup/scripts/install.py", "eval-setup/scripts/test_install.py"}
    required.update(f"eval-setup/assets/offline/{path}" for path in template["files"])
    for name in SKILLS:
        text = files[f"{name}/SKILL.md"].decode("utf-8")
        header, _, body = text.removeprefix("---\n").partition("\n---\n")
        if not body or f"name: {name}" not in header.splitlines() or f'  version: "{release}"' not in header.splitlines():
            raise ValueError(f"Unexpected skill name or version in {name}/SKILL.md")
        required.update(f"{name}/{path}" for path in re.findall(r"\]\((references/[^)]+)\)", body))
    missing = required - files.keys()
    if missing:
        raise ValueError("Incomplete bundle: " + ", ".join(sorted(missing)))
    return release, files


def current(path):
    if path.resolve() != path or path.is_symlink():
        raise ValueError(f"Refusing to install through a link: {path}")
    parent = path.parent
    while not parent.exists():
        parent = parent.parent
    if not parent.is_dir():
        raise ValueError(f"Expected a directory: {parent}")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"Expected a file: {path}")
    return path.read_bytes()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        os.chmod(tmp.name, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def install(target, agent, check):
    root = target.resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Expected a project directory: {target}")
    release, files = bundle()
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    manifest = (json.dumps({"version": 1, "release": release, "sha256": hashes}, indent=2, sort_keys=True) + "\n").encode()
    destinations = list(DESTINATIONS.values()) if agent == "all" else [DESTINATIONS[agent]]
    writes = {}
    conflicts = []
    for destination in destinations:
        directory = root / destination
        record = directory / MANIFEST
        previous = current(record)
        state = json.loads(previous) if previous is not None else {"version": 1, "sha256": {}}
        if not isinstance(state, dict) or state.get("version") != 1 or not isinstance(state.get("sha256"), dict):
            raise ValueError(f"Invalid installation manifest: {record}")
        prior = state["sha256"]
        for name, data in files.items():
            path = directory / name
            existing = current(path)
            if existing == data:
                continue
            if existing is not None and hashlib.sha256(existing).hexdigest() != prior.get(name):
                conflicts.append(path.relative_to(root))
            else:
                writes[path] = data
        for retired in sorted(prior.keys() - files.keys()):
            print(f"Retired from kit, retained locally: {destination}/{retired}")
        if previous != manifest:
            writes[record] = manifest

    # Inspect every destination before changing either installation.
    if conflicts:
        for conflict in conflicts:
            print(f"Local change or unmanaged file: {conflict}")
        print("Review the conflicts and move local changes aside before retrying.")
        return 1 if check else 2
    if not writes:
        print("Skills are up to date.")
        return 0
    if check:
        for path in writes:
            print(f"Missing or outdated: {path.relative_to(root)}")
        return 1
    for path, data in writes.items():
        write(path, data)
    print(f"Installed skills {release} in " + ", ".join(destinations))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, type=Path, help="Existing project directory")
    parser.add_argument("--agent", required=True, choices=[*DESTINATIONS, "all"],
                        help="agents for .agents/skills, claude for .claude/skills, all for both")
    parser.add_argument("--check", action="store_true", help="Report differences without writing")
    args = parser.parse_args()
    try:
        raise SystemExit(install(args.target, args.agent, args.check))
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        parser.exit(2, f"{error}\n")
