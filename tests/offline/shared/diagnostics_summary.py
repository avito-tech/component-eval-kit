"""Aggregate JSONL diagnostics for run_all and CLI reports."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from tests.offline.shared.dataset_utils import load_dataset

INFRA_ERROR_TYPES = {
    "gateway_429",
    "gateway_auth_500",
    "gateway_5xx",
    "gateway_connection",
    "llm_call_limit",
}


def load_jsonl_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    events: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return events


def latest_run_events(events: list[dict[str, Any]], component_name: str) -> list[dict[str, Any]]:
    run_id = None
    for event in reversed(events):
        if event.get("event_type") == "run_finished" and event.get("component") == component_name:
            run_id = event.get("run_id")
            break
    if run_id is None:
        return []
    return [event for event in events if event.get("run_id") == run_id]


def _dataset_total(events: list[dict[str, Any]]) -> int | None:
    snapshots = [event for event in events if event.get("event_type") == "run_snapshot"]
    if not snapshots:
        return None
    dataset_path = snapshots[-1].get("dataset_path")
    if not dataset_path:
        return None
    try:
        dataset, _ = load_dataset(Path(str(dataset_path)))
    except Exception:
        return None
    cases = dataset.get("test_cases", [])
    return len(cases) if isinstance(cases, list) else None


def summarize_component_run(events: list[dict[str, Any]]) -> dict[str, Any]:
    finished = [event for event in events if event.get("event_type") == "run_finished"]
    last_finished = finished[-1] if finished else {}
    invalid_reasons = last_finished.get("invalid_reasons") or []
    retry_errors = [event for event in events if event.get("event_type") == "retry_error"]
    llm_calls = [event for event in events if event.get("event_type") == "llm_call"]

    infra_error_types = Counter(
        reason.get("error_type")
        for reason in invalid_reasons
        if isinstance(reason, dict) and reason.get("error_type")
    )
    infra_failed_cases = {
        reason.get("case_id")
        for reason in invalid_reasons
        if isinstance(reason, dict) and reason.get("case_id")
    }
    invalid_reason_keys = {
        (reason.get("case_id"), reason.get("call_type"), reason.get("error_type"))
        for reason in invalid_reasons
        if isinstance(reason, dict)
    }

    terminal_retry_errors = [event for event in retry_errors if not event.get("will_retry")]
    for event in terminal_retry_errors:
        error_type = event.get("error_type")
        case_id = event.get("case_id")
        reason_key = (case_id, event.get("call_type"), error_type)
        if reason_key in invalid_reason_keys:
            continue
        if error_type in INFRA_ERROR_TYPES:
            infra_error_types[error_type] += 1
        if error_type in INFRA_ERROR_TYPES and case_id:
            infra_failed_cases.add(case_id)

    per_case_calls = Counter(event.get("case_id") for event in llm_calls if event.get("case_id"))
    top_llm_call_cases = [f"{case_id}:{count}" for case_id, count in per_case_calls.most_common(3)]

    processed = last_finished.get("results_count")
    total = _dataset_total(events)
    partial = bool(total is not None and isinstance(processed, int) and processed < total)

    return {
        "valid": last_finished.get("valid"),
        "processed": processed,
        "total": total,
        "partial": partial,
        "infra_failed_cases": len(infra_failed_cases),
        "infra_error_types": dict(infra_error_types),
        "top_llm_call_cases": top_llm_call_cases,
    }
