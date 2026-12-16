"""Install or reconcile the bundled offline-eval template without external dependencies."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "offline"
STATE = ".scaffold-template.json"
DEPENDENCIES = ["litellm>=1.60", "pydantic>=2", "pyyaml>=6", "pytest>=7", "pytest-asyncio>=0.21"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_file(path, data):
    if path.is_file() and path.read_bytes() == data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        os.chmod(tmp.name, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def safe_path(root, relative):
    path = root / relative
    if not path.resolve().is_relative_to(root) or path.resolve() != path:
        raise ValueError(f"Unexpected symlink or path outside project: {path}")
    if path.exists() and not path.is_file():
        raise ValueError(f"Expected a file: {path}")
    return path


def install(target, mode):
    root = target.resolve()
    git_root = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"], text=True
    ).strip()
    if Path(git_root).resolve() != root:
        raise ValueError("Run at the root of the target Git working tree.")

    offline = root / "tests" / "offline"
    state_path = safe_path(root, Path("tests/offline") / STATE)
    template = json.loads(Path(__file__).with_name("template.json").read_text(encoding="utf-8"))
    payload = {}
    for path in sorted(TEMPLATE.rglob("*")):
        relative = path.relative_to(TEMPLATE)
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Unexpected link in template: {path}")
        if path.is_file() and path.suffix in {".py", ".md"}:
            payload[relative.as_posix()] = path.read_bytes()
    missing = set(template["files"]) - payload.keys()
    if missing:
        raise ValueError("Incomplete offline-eval template: " + ", ".join(sorted(missing)))
    if mode == "init" and offline.exists():
        raise ValueError("tests/offline already exists; use sync for a managed installation.")
    if mode != "init" and not state_path.is_file():
        raise ValueError("No template manifest. Review the existing installation before migrating it.")
    prior = {}
    if mode != "init":
        state = json.loads(state_path.read_text())
        if not isinstance(state, dict) or state.get("version") != 1 or not isinstance(state.get("sha256"), dict):
            raise ValueError("Unsupported template manifest.")
        prior = state["sha256"]
    hashes = {name: digest(data) for name, data in payload.items()}
    writes = {}
    conflicts = []
    for name, data in payload.items():
        path = safe_path(root, Path("tests/offline") / name)
        current = digest(path.read_bytes()) if path.exists() else None
        if name == "registry.py" and mode != "init":
            if current is None:
                writes[path] = data
            continue  # Registrations belong to the target after init.
        if current is None:
            writes[path] = data
            continue
        if current == hashes[name]:
            continue
        if current != prior.get(name):
            if name in prior and prior[name] == hashes[name]:
                print(f"Keep local change: {name}")
                continue
            conflicts.append(name)
        else:
            writes[path] = data
    if conflicts:
        raise ValueError("Template and target both changed; review: " + ", ".join(conflicts))
    for name in sorted(prior.keys() - payload.keys()):
        print(f"Retired from template; retained in target: {name}")

    if mode == "init":
        marker = safe_path(root, Path("tests/__init__.py"))
        if not marker.exists():
            writes[marker] = b""
        metadata = ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "Pipfile")
        if not any((root / name).is_file() for name in metadata):
            name = re.sub(r"[^a-z0-9]+", "-", root.name.lower()).strip("-") or "agent-project"
            writes[safe_path(root, Path("pyproject.toml"))] = (
                f'[project]\nname = "{name}"\nversion = "0.1.0"\nrequires-python = ">=3.10"\n'
                f'dependencies = {json.dumps(DEPENDENCIES)}\n'
            ).encode()
        else:
            print("Check declared eval dependencies in existing project metadata:", ", ".join(DEPENDENCIES))
    record = (json.dumps({"version": 1, "release": template["release"], "sha256": hashes}, indent=2, sort_keys=True) + "\n").encode()
    if not state_path.exists() or state_path.read_bytes() != record:
        writes[state_path] = record
    for path, data in writes.items():
        print(f"{mode}: {path.relative_to(root)}")
    if mode == "init":
        offline.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=offline.parent) as tmp:
            tree = Path(tmp) / "offline"
            for path, data in writes.items():
                if path.is_relative_to(offline):
                    write_file(tree / path.relative_to(offline), data)
                else:
                    write_file(path, data)
            tree.rename(offline)
    elif mode == "sync":
        for path, data in writes.items():
            write_file(path, data)
    return int(mode == "check" and bool(writes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, default=Path.cwd())
    parser.add_argument("--mode", choices=("init", "sync", "check"), required=True)
    args = parser.parse_args()
    try:
        raise SystemExit(install(args.target, args.mode))
    except (OSError, ValueError, TypeError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(2, f"{error}\n")
