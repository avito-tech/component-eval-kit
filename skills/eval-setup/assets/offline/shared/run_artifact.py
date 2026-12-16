"""
Run artifact helpers for offline eval.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from tests.offline.shared.case_schema import get_case_id
from tests.offline.shared.case_selection import CaseSelection
from tests.offline.shared.constants import RESULTS_DIR
from tests.offline.shared.dataset_utils import load_dataset

RUN_ARTIFACT_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class RunArtifact:
    schema_version: int
    run_id: str
    component: str
    status: str
    valid: bool
    created_at: str
    git_sha: str | None
    dataset_path: str | None
    dataset_sha256: str | None
    filters: Mapping[str, list[str]]
    selected_cases: list[str]
    processed_cases: list[str]
    invalid_reasons: list[Mapping[str, Any]]
    artifacts: Mapping[str, str]
    model: str | None = None
    concurrency: int | None = None
    pass_threshold: float | None = None
    prompt_path: str | None = None
    prompt_sha256: str | None = None
    baseline_ref: str | None = None
    baseline_git_sha: str | None = None
    dependency_sha256: Mapping[str, str | None] | None = None


def build_run_artifact(
    *,
    run_id: str,
    component: str,
    status: str,
    selected_cases: Sequence[str],
    processed_cases: Sequence[str],
    dataset_path: Path | None = None,
    selection: CaseSelection | None = None,
    invalid_reasons: Sequence[Mapping[str, Any]] | None = None,
    artifacts: Mapping[str, Path | str] | None = None,
    model: str | None = None,
    concurrency: int | None = None,
    pass_threshold: float | None = None,
    git_sha: str | None = None,
    dataset_sha256: str | None = None,
    prompt_path: str | None = None,
    prompt_sha256: str | None = None,
    baseline_ref: str | None = None,
    baseline_git_sha: str | None = None,
    dependency_sha256: Mapping[str, str | None] | None = None,
    created_at: str | None = None,
) -> RunArtifact:
    """
    Build a machine-readable run passport.

    A run is valid only when status is "ok", there are no invalid reasons, and every
    selected case has a processed result.
    """
    selected_case_ids = list(selected_cases)
    processed_case_ids = list(processed_cases)
    all_invalid_reasons: list[Mapping[str, Any]] = [dict(reason) for reason in (invalid_reasons or [])]
    if not selected_case_ids and status == "ok":
        all_invalid_reasons.append({"reason": "empty_selection", "message": "no cases selected"})
    all_invalid_reasons.extend(
        _partial_run_reasons(
            selected_cases=selected_case_ids,
            processed_cases=processed_case_ids,
        )
    )
    valid = status == "ok" and not all_invalid_reasons

    return RunArtifact(
        schema_version=RUN_ARTIFACT_SCHEMA_VERSION,
        run_id=run_id,
        component=component,
        status=status,
        valid=valid,
        created_at=created_at or utc_now_iso(),
        git_sha=git_sha if git_sha is not None else safe_git_sha(),
        dataset_path=str(dataset_path) if dataset_path is not None else None,
        dataset_sha256=(
            dataset_sha256
            if dataset_sha256 is not None or dataset_path is None
            else file_sha256(dataset_path)
        ),
        filters=filters_from_selection(selection),
        selected_cases=selected_case_ids,
        processed_cases=processed_case_ids,
        invalid_reasons=all_invalid_reasons,
        artifacts=_normalize_artifacts(artifacts or {}),
        model=model,
        concurrency=concurrency,
        pass_threshold=pass_threshold,
        prompt_path=prompt_path,
        prompt_sha256=prompt_sha256,
        baseline_ref=baseline_ref,
        baseline_git_sha=baseline_git_sha,
        dependency_sha256=dependency_sha256,
    )


def write_run_artifact(
    artifact: RunArtifact,
    path: Path | None = None,
) -> Path:
    out_path = path or default_run_artifact_path()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(asdict(artifact), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return out_path


def write_evaluator_run_artifact(
    *,
    component: str,
    dataset_path: Path,
    selection: CaseSelection | None,
    results: Sequence[Any],
    report_path: Path,
    html_report_path: Path | None = None,
    pass_threshold: float | None = None,
    model: str | None = None,
    concurrency: int | None = None,
    status: str = "ok",
    path: Path | None = None,
) -> Path:
    dataset, _ = load_dataset(dataset_path)
    selected_cases = select_cases_for_artifact(dataset["test_cases"], selection)
    artifact = build_run_artifact(
        run_id=new_run_id(),
        component=component,
        status=status,
        dataset_path=dataset_path,
        selection=selection,
        selected_cases=[get_case_id(tc) for tc in selected_cases],
        processed_cases=[result.test_case_id for result in results],
        artifacts=_report_artifacts(report_path=report_path, html_report_path=html_report_path),
        model=model,
        concurrency=concurrency,
        pass_threshold=pass_threshold,
    )
    return write_run_artifact(artifact, path)


def write_compare_run_artifact(
    *,
    component: str,
    dataset_path: Path,
    selection: CaseSelection | None,
    selected_cases: Sequence[Mapping[str, Any]],
    results: Sequence[Any],
    artifacts: Mapping[str, Path | str] | None = None,
    model: str | None = None,
    concurrency: int | None = None,
    status: str = "ok",
    invalid_reasons: Sequence[Mapping[str, Any]] | None = None,
    path: Path | None = None,
    run_id: str | None = None,
    processed_case_ids: Sequence[str] | None = None,
    git_sha: str | None = None,
    dataset_sha256: str | None = None,
    prompt_path: str | None = None,
    prompt_sha256: str | None = None,
    baseline_ref: str | None = None,
    baseline_git_sha: str | None = None,
    dependency_sha256: Mapping[str, str | None] | None = None,
) -> Path:
    artifact = build_run_artifact(
        run_id=run_id if run_id is not None else new_run_id(),
        component=component,
        status=status,
        dataset_path=dataset_path,
        selection=selection,
        selected_cases=[get_case_id(tc) for tc in selected_cases],
        processed_cases=(
            processed_case_ids if processed_case_ids is not None
            else [result.test_case_id for result in results]
        ),
        invalid_reasons=invalid_reasons,
        artifacts=artifacts or {},
        model=model,
        concurrency=concurrency,
        git_sha=git_sha,
        dataset_sha256=dataset_sha256,
        prompt_path=prompt_path,
        prompt_sha256=prompt_sha256,
        baseline_ref=baseline_ref,
        baseline_git_sha=baseline_git_sha,
        dependency_sha256=dependency_sha256,
    )
    return write_run_artifact(artifact, path)


def write_run_all_artifact(
    *,
    components: Sequence[str],
    processed_components: Sequence[str],
    artifacts: Mapping[str, Path | str],
    status: str = "ok",
    invalid_reasons: Sequence[Mapping[str, Any]] | None = None,
    path: Path | None = None,
) -> Path:
    artifact = build_run_artifact(
        run_id=new_run_id(),
        component="run_all",
        status=status,
        selected_cases=list(components),
        processed_cases=list(processed_components),
        invalid_reasons=invalid_reasons,
        artifacts=artifacts,
    )
    return write_run_artifact(artifact, path)


def default_run_artifact_path(results_dir: Path = RESULTS_DIR) -> Path:
    return results_dir / "run.json"


def new_run_id() -> str:
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"


def filters_from_selection(selection: CaseSelection | None) -> dict[str, list[str]]:
    selection = selection or CaseSelection()
    filters: dict[str, list[str]] = {}
    if selection.case_ids:
        filters["case_id"] = sorted(selection.case_ids)
    if selection.risk_ids:
        filters["risk_id"] = sorted(selection.risk_ids)
    if selection.case_statuses:
        filters["case_status"] = sorted(selection.case_statuses)
    return filters


def file_sha256(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def dependency_hashes(component: str) -> dict[str, str | None]:
    # Registry entries may import compare_utils during module initialization.
    from tests.offline.registry import COMPONENTS

    entry = COMPONENTS.get(component)
    paths = set(getattr(entry, "dependency_paths", ()))
    root = Path("tests/offline")
    # Capture the actual file set too. Adding or removing an adapter invalidates old results.
    for folder in (root, root / "shared", root / component):
        sources = folder.glob("*.py") if folder == root else folder.rglob("*.py")
        paths.update(p.as_posix() for p in sources if not p.name.startswith("test_") and p.is_file())
    config = root / "config.yaml"
    if config.is_file():
        paths.add(config.as_posix())
    return {path: file_sha256(Path(path)) for path in sorted(paths)}


def safe_git_sha(ref: str = "HEAD") -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "--end-of-options", ref],
            capture_output=True,
            check=False,
            text=True,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _partial_run_reasons(
    *,
    selected_cases: Sequence[str],
    processed_cases: Sequence[str],
) -> list[dict[str, Any]]:
    processed = set(processed_cases)
    reasons: list[dict[str, Any]] = []
    for case_id in selected_cases:
        if case_id not in processed:
            reasons.append(
                {
                    "reason": "partial_run",
                    "case_id": case_id,
                    "message": "selected case was not processed",
                }
            )
    return reasons


def _normalize_artifacts(artifacts: Mapping[str, Path | str]) -> dict[str, str]:
    return {name: str(path) for name, path in artifacts.items() if str(path)}


def _report_artifacts(
    *,
    report_path: Path,
    html_report_path: Path | None,
) -> dict[str, Path]:
    artifacts = {"json_report": report_path}
    if html_report_path is not None:
        artifacts["html_report"] = html_report_path
    return artifacts


def select_cases_for_artifact(
    raw_cases: Sequence[Mapping[str, Any]],
    selection: CaseSelection | None,
) -> list[Mapping[str, Any]]:
    from tests.offline.shared.case_selection import select_cases

    return select_cases(raw_cases, selection or CaseSelection())
