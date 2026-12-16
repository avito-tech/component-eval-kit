"""
File-based impact mapping for offline eval planning.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from tests.offline.registry import COMPONENTS


@dataclass(frozen=True)
class FileImpact:
    path: str
    components: tuple[str, ...]
    reason: str


def changed_files(ref: str) -> list[str]:
    paths: set[str] = set()
    for args in (
        ["diff", "--no-renames", "--name-only", "-z", "--end-of-options", ref, "--"],
        ["ls-files", "--others", "--exclude-standard", "-z"],
    ):
        result = subprocess.run(["git", *args], capture_output=True, check=False, text=True)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or f"git {args[0]} failed for ref {ref!r}")
        paths.update(filter(None, result.stdout.split("\0")))
    return sorted(paths)


def impacted_components(paths: Iterable[str | Path]) -> list[FileImpact]:
    impacts = [impact_for_path(str(path)) for path in paths]
    return [impact for impact in impacts if impact.components]


def impacted_component_names(paths: Iterable[str | Path]) -> tuple[str, ...]:
    components: set[str] = set()
    for impact in impacted_components(paths):
        components.update(impact.components)
    return tuple(component for component in COMPONENTS if component in components)


def impact_for_path(path: str) -> FileImpact:
    normalized = path.replace("\\", "/")

    source = Path(normalized)
    shared_code = (
        source.suffix == ".py" and not source.name.startswith("test_")
        and (source.parent == Path("tests/offline") or normalized.startswith("tests/offline/shared/"))
    )
    if shared_code or normalized in {"COMPONENTS.md", "tests/offline/config.yaml"}:
        return FileImpact(
            path=path,
            components=tuple(COMPONENTS),
            reason="shared offline eval contract",
        )

    direct = _direct_component(normalized)
    prompt_owners = {
        component for component, entry in COMPONENTS.items()
        if getattr(entry, "prompt_path", None) == normalized
    }
    dependency_owners = {
        component for component, entry in COMPONENTS.items()
        if normalized in getattr(entry, "dependency_paths", ())
    }
    registered_owners = prompt_owners | dependency_owners
    if registered_owners:
        if direct is not None:
            registered_owners.add(direct)
        return FileImpact(
            path=path,
            components=tuple(component for component in COMPONENTS if component in registered_owners),
            reason="registered prompt path" if prompt_owners else "registered dependency path",
        )
    if direct is not None:
        return FileImpact(
            path=path,
            components=(direct,),
            reason=f"component-specific file for {direct}",
        )

    return FileImpact(path=path, components=(), reason="no offline eval mapping")


def recommended_evaluator_commands(components: Sequence[str]) -> tuple[str, ...]:
    return tuple(
        f"python -m tests.offline.run --component {component} --case-status stable"
        for component in components
    )


def _direct_component(path: str) -> str | None:
    parts = path.split("/")
    if len(parts) >= 3 and parts[0] == "tests" and parts[1] == "offline":
        component = parts[2]
        if component in COMPONENTS:
            return component
    return None
