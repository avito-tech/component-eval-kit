"""Offline eval runtime settings.

Environment variables override tests/offline/config.yaml for local runs and CI.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path("tests/offline/config.yaml")

_DEFAULTS: dict[str, Any] = {
    "defaults": {"concurrency": 5},
    "diagnostics": {
        "path": "tests/offline/results/eval_run_diagnostics.jsonl",
        "include_content": False,
    },
    "retry": {
        "max_retries": 3,
        "base_delay_seconds": 5,
        "consecutive_failure_limit": 2,
    },
    "guard": {"max_llm_calls_per_case": 16},

}


def _load_raw_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        return dict(_DEFAULTS)
    with CONFIG_PATH.open(encoding="utf-8") as f:
        loaded = yaml.safe_load(f) or {}
    if not isinstance(loaded, dict):
        return dict(_DEFAULTS)
    return loaded


def _section(name: str) -> dict[str, Any]:
    raw = _load_raw_config()
    defaults = _DEFAULTS.get(name, {})
    value = raw.get(name, {})
    if not isinstance(value, dict):
        value = {}
    return {**defaults, **value}


def _positive_int(value: Any, default: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def _non_negative_float(value: Any, default: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed >= 0 else default


def _bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).lower() in {"1", "true", "yes"}


def default_concurrency() -> int:
    return _positive_int(_section("defaults").get("concurrency"), 5)


def llm_gateway_rpm_limit() -> int | None:
    raw = os.getenv("OFFLINE_EVAL_LLM_GATEWAY_RPM")
    if raw is None:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if value > 0 else None


def diagnostics_path_default() -> str:
    value = _section("diagnostics").get("path")
    return str(value or "tests/offline/results/eval_run_diagnostics.jsonl")


def diagnostics_include_content_default() -> bool:
    return _bool(_section("diagnostics").get("include_content"), False)


def retry_max_retries() -> int:
    configured = _positive_int(_section("retry").get("max_retries"), 3)
    return _positive_int(os.getenv("OFFLINE_EVAL_MAX_RETRIES"), configured)


def retry_base_delay_seconds() -> float:
    configured = _non_negative_float(_section("retry").get("base_delay_seconds"), 5.0)
    return _non_negative_float(
        os.getenv("OFFLINE_EVAL_RETRY_BASE_DELAY_SECONDS"),
        configured,
    )


def consecutive_failure_limit() -> int:
    return _positive_int(_section("retry").get("consecutive_failure_limit"), 2)


def max_llm_calls_per_case() -> int | None:
    configured = _positive_int(_section("guard").get("max_llm_calls_per_case"), 16)
    raw = os.getenv("OFFLINE_EVAL_MAX_LLM_CALLS_PER_CASE")
    if raw is None:
        return configured
    try:
        value = int(raw)
    except ValueError:
        return configured
    return value if value > 0 else None


def effective_config_snapshot() -> dict[str, Any]:
    """Return effective runtime settings without secrets for diagnostics."""
    return {
        "config_path": str(CONFIG_PATH),
        "concurrency": default_concurrency(),
        "llm_gateway_rpm": llm_gateway_rpm_limit(),
        "diagnostics_path": os.getenv(
            "OFFLINE_EVAL_DIAGNOSTICS_PATH",
            diagnostics_path_default(),
        ),
        "diagnostics_include_content": _bool(
            os.getenv("OFFLINE_EVAL_DIAGNOSTICS_INCLUDE_CONTENT"),
            diagnostics_include_content_default(),
        ),
        "max_llm_calls_per_case": max_llm_calls_per_case(),
        "max_retries": retry_max_retries(),
        "retry_base_delay_seconds": retry_base_delay_seconds(),
        "consecutive_failure_limit": consecutive_failure_limit(),
    }
