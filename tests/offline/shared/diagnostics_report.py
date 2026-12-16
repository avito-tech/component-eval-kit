"""Summarize offline eval JSONL diagnostics."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from tests.offline.shared.config import diagnostics_path_default


def _load_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSONL line") from exc
    return events


def _last_run_id(events: list[dict[str, Any]]) -> str | None:
    for event in reversed(events):
        run_id = event.get("run_id")
        if run_id:
            return str(run_id)
    return None


def _filter_run(events: list[dict[str, Any]], run_id: str | None) -> list[dict[str, Any]]:
    if run_id is None:
        return events
    return [event for event in events if event.get("run_id") == run_id]


def _minute_bucket(timestamp: str | None) -> str | None:
    if not timestamp:
        return None
    normalized = timestamp.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    return dt.replace(second=0, microsecond=0).isoformat()


def _sum_int(values: list[Any]) -> int:
    total = 0
    for value in values:
        if isinstance(value, int):
            total += value
    return total


def print_report(events: list[dict[str, Any]]) -> None:
    snapshots = [e for e in events if e.get("event_type") == "run_snapshot"]
    finished = [e for e in events if e.get("event_type") == "run_finished"]
    llm_calls = [e for e in events if e.get("event_type") == "llm_call"]
    retry_errors = [e for e in events if e.get("event_type") == "retry_error"]
    invalidations = [e for e in events if e.get("event_type") == "run_invalidated"]

    print("Offline Eval Diagnostics Report")
    print("=" * 40)

    if snapshots:
        last = snapshots[-1]
        print(f"run_id:      {last.get('run_id')}")
        print(f"component:   {last.get('component')}")
        print(f"model:       {last.get('model')}")
        print(f"dataset:     {last.get('dataset_path')}")
        print(f"concurrency: {last.get('concurrency')}")
        if finished:
            last_finished = finished[-1]
            print(f"status:      {last_finished.get('status')}")
            print(f"valid:       {last_finished.get('valid')}")
            print(f"results:     {last_finished.get('results_count')}")
        print()

    print(f"events:       {len(events)}")
    print(f"llm_calls:    {len(llm_calls)}")
    print(f"retry_errors: {len(retry_errors)}")
    print(f"invalidated:  {bool(invalidations)}")
    print()

    status_counts = Counter(e.get("status") for e in llm_calls)
    if status_counts:
        print("LLM call statuses:")
        for status, count in status_counts.most_common():
            print(f"  {status}: {count}")
        print()

    error_counts = Counter(e.get("error_type") for e in retry_errors if e.get("error_type"))
    if error_counts:
        print("Retry error types:")
        for error_type, count in error_counts.most_common():
            print(f"  {error_type}: {count}")
        print()

    per_case: dict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "errors": 0, "tokens": 0}
    )
    for event in llm_calls:
        key = (event.get("case_id") or "-", event.get("call_type") or "-")
        per_case[key]["calls"] += 1
        if event.get("status") == "error":
            per_case[key]["errors"] += 1
        token_count = event.get("total_tokens") or event.get("prompt_tokens")
        if isinstance(token_count, int):
            per_case[key]["tokens"] += token_count

    if per_case:
        print("Per-case LLM calls:")
        rows = sorted(
            per_case.items(),
            key=lambda item: (item[1]["calls"], item[1]["tokens"]),
            reverse=True,
        )
        for (case_id, call_type), values in rows:
            print(
                f"  {case_id} {call_type}: "
                f"calls={values['calls']}, errors={values['errors']}, tokens={values['tokens']}"
            )
        print()

    terminal_errors = [e for e in retry_errors if not e.get("will_retry")]
    if terminal_errors:
        print("Terminal retry errors:")
        for event in terminal_errors:
            case_id = event.get("case_id") or "-"
            call_type = event.get("call_type") or "-"
            error_type = event.get("error_type") or "-"
            message = (event.get("error_message") or "").replace("\n", " ")[:160]
            print(f"  {case_id} {call_type} {error_type}: {message}")
        print()

    if invalidations:
        print("Run invalidation reasons:")
        for event in invalidations:
            case_id = event.get("case_id") or "-"
            call_type = event.get("call_type") or "-"
            error_type = event.get("error_type") or "-"
            message = (event.get("message") or "").replace("\n", " ")[:160]
            print(f"  {case_id} {call_type} {error_type}: {message}")
        print()

    per_minute: dict[str, dict[str, list[Any]]] = defaultdict(lambda: defaultdict(list))
    for event in llm_calls:
        bucket = _minute_bucket(event.get("timestamp"))
        if bucket is None:
            continue
        per_minute[bucket]["calls"].append(1)
        per_minute[bucket]["tokens"].append(
            event.get("total_tokens") or event.get("prompt_tokens")
        )

    if per_minute:
        max_rpm = 0
        max_tpm = 0
        for bucket_values in per_minute.values():
            max_rpm = max(max_rpm, len(bucket_values["calls"]))
            max_tpm = max(max_tpm, _sum_int(bucket_values["tokens"]))
        print(f"max_rpm: {max_rpm}")
        print(f"max_tokens_per_minute: {max_tpm}")
        print()

        print("Per-minute buckets:")
        for bucket in sorted(per_minute):
            calls = len(per_minute[bucket]["calls"])
            tokens = _sum_int(per_minute[bucket]["tokens"])
            print(f"  {bucket}: rpm={calls}, tokens={tokens}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarise offline eval diagnostics JSONL.")
    parser.add_argument(
        "--path",
        type=Path,
        default=Path(diagnostics_path_default()),
        help="Path to eval_run_diagnostics.jsonl.",
    )
    parser.add_argument(
        "--run-id",
        help="Summarise a specific run_id. Defaults to the latest run in the file.",
    )
    parser.add_argument(
        "--all-runs",
        action="store_true",
        help="Summarise all events in the file instead of filtering to one run.",
    )
    args = parser.parse_args()
    events = _load_events(args.path)
    if not args.all_runs:
        events = _filter_run(events, args.run_id or _last_run_id(events))
    print_report(events)


if __name__ == "__main__":
    main()
