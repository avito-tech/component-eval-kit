"""Record offline eval run metadata and LLM calls as JSONL."""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import hashlib
import json
import os
import re
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any, Iterator

from tests.offline.shared.config import (
    diagnostics_include_content_default,
    diagnostics_path_default,
    effective_config_snapshot,
)
from tests.offline.shared.config import max_llm_calls_per_case as configured_max_llm_calls_per_case

_write_lock = Lock()
_run_id: str | None = None
_run_component: str | None = None
_invalid_reasons: list[dict[str, Any]] = []
_case_call_counts: dict[tuple[str | None, str | None, str | None], int] = {}

_ctx_component: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "offline_eval_component", default=None
)
_ctx_case_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "offline_eval_case_id", default=None
)
_ctx_call_type: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "offline_eval_call_type", default=None
)
_ctx_attempt: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "offline_eval_attempt", default=None
)
_ctx_model: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "offline_eval_model", default=None
)


def diagnostics_enabled() -> bool:
    return os.getenv("OFFLINE_EVAL_DISABLE_DIAGNOSTICS", "").lower() not in {
        "1",
        "true",
        "yes",
    }


def diagnostics_path() -> Path:
    return Path(os.getenv("OFFLINE_EVAL_DIAGNOSTICS_PATH", diagnostics_path_default()))


def diagnostics_include_content() -> bool:
    raw = os.getenv("OFFLINE_EVAL_DIAGNOSTICS_INCLUDE_CONTENT")
    if raw is None:
        return diagnostics_include_content_default()
    return raw.lower() in {
        "1",
        "true",
        "yes",
    }


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _safe_git_sha() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            check=False,
            text=True,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _file_sha256(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def _write_event(event: dict[str, Any]) -> None:
    if not diagnostics_enabled():
        return
    path = diagnostics_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _write_lock:
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False, sort_keys=True))
            f.write("\n")


def configure_run(
    *,
    component: str,
    dataset_path: Path | None = None,
    model: str | None = None,
    endpoint: str | None = None,
    concurrency: int | None = None,
) -> str:
    """Initialize run metadata and record a run_snapshot event."""
    global _case_call_counts, _invalid_reasons, _run_component, _run_id
    _run_component = component
    _run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"
    _invalid_reasons = []
    _case_call_counts = {}

    event: dict[str, Any] = {
        "event_type": "run_snapshot",
        "timestamp": utc_now_iso(),
        "run_id": _run_id,
        "component": component,
        "model": model,
        "endpoint": endpoint or os.getenv("SERVICE_LLM_GATEWAY_URL"),
        "concurrency": concurrency,
        "git_sha": _safe_git_sha(),
        "config": effective_config_snapshot(),
    }
    if dataset_path is not None:
        event["dataset_path"] = str(dataset_path)
        event["dataset_sha256"] = _file_sha256(dataset_path)

    non_secret_env = {}
    for name in (
        "SERVICE_LLM_GATEWAY_URL",
        "OFFLINE_EVAL_DIAGNOSTICS_PATH",
        "OFFLINE_EVAL_MAX_LLM_CALLS_PER_CASE",
        "OFFLINE_EVAL_MAX_RETRIES",
        "OFFLINE_EVAL_RETRY_BASE_DELAY_SECONDS",
    ):
        value = os.getenv(name)
        if value:
            non_secret_env[name] = value
    event["env"] = non_secret_env

    _write_event(event)
    return _run_id


def is_invalidating_error(error_type: str | None) -> bool:
    return error_type in {
        "gateway_429",
        "gateway_auth_500",
        "gateway_5xx",
        "gateway_connection",
        "llm_call_limit",
    }


class OfflineEvalLlmCallLimitError(Exception):
    """A case exceeded the configured LLM call limit."""


def max_llm_calls_per_case() -> int | None:
    return configured_max_llm_calls_per_case()


def register_llm_call_start() -> None:
    limit = max_llm_calls_per_case()
    if limit is None:
        return

    key = (_run_id, _ctx_case_id.get(), _ctx_call_type.get())
    _case_call_counts[key] = _case_call_counts.get(key, 0) + 1
    count = _case_call_counts[key]
    if count > limit:
        raise OfflineEvalLlmCallLimitError(
            f"Offline eval LLM call guard exceeded: case_id={key[1]}, "
            f"call_type={key[2]}, limit={limit}, actual={count}"
        )


def mark_run_invalid(
    *,
    reason: str,
    case_id: str | None = None,
    call_type: str | None = None,
    error_type: str | None = None,
    message: str | None = None,
) -> None:
    detail = {
        "timestamp": utc_now_iso(),
        "reason": reason,
        "case_id": case_id,
        "call_type": call_type,
        "error_type": error_type,
        "message": message,
    }
    _invalid_reasons.append(detail)
    _write_event(
        {
            "event_type": "run_invalidated",
            "run_id": _run_id,
            "component": _ctx_component.get() or _run_component,
            **detail,
        }
    )


def run_invalid_reasons() -> list[dict[str, Any]]:
    return list(_invalid_reasons)


def finish_run(
    *,
    status: str,
    results_count: int | None = None,
    pass_threshold: float | None = None,
    error: BaseException | None = None,
) -> bool:
    global _invalid_reasons, _run_component, _run_id
    if _run_id is None and _run_component is None:
        return status == "ok"

    invalid_reasons = run_invalid_reasons()
    valid = not invalid_reasons and status == "ok"
    event: dict[str, Any] = {
        "event_type": "run_finished",
        "timestamp": utc_now_iso(),
        "run_id": _run_id,
        "component": _run_component,
        "status": status,
        "valid": valid,
        "invalid_reasons": invalid_reasons,
        "results_count": results_count,
        "pass_threshold": pass_threshold,
    }
    if error is not None:
        error_type, _ = classify_error(error)
        event["error_type"] = error_type
        event["error_message"] = str(error)[:1000]
    _write_event(event)
    _run_id = None
    _run_component = None
    _invalid_reasons = []
    return valid


@contextlib.contextmanager
def llm_call_context(
    *,
    component: str | None = None,
    case_id: str | None = None,
    call_type: str | None = None,
    attempt: int | None = None,
    model: str | None = None,
) -> Iterator[None]:
    component_token = _ctx_component.set(component)
    case_id_token = _ctx_case_id.set(case_id)
    call_type_token = _ctx_call_type.set(call_type)
    attempt_token = _ctx_attempt.set(attempt)
    model_token = _ctx_model.set(model)
    try:
        yield
    finally:
        _ctx_model.reset(model_token)
        _ctx_attempt.reset(attempt_token)
        _ctx_call_type.reset(call_type_token)
        _ctx_case_id.reset(case_id_token)
        _ctx_component.reset(component_token)


def _message_text_size(messages: Any) -> int | None:
    if not isinstance(messages, list):
        return None
    total = 0
    for message in messages:
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if isinstance(content, str):
            total += len(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    total += len(part["text"])
    return total


def _estimate_tokens_from_messages(messages: Any) -> int | None:
    text_size = _message_text_size(messages)
    if text_size is None:
        return None
    # Conservative rough estimate without tokenizer dependency.
    return max(1, text_size // 4)


def _extract_usage(response: Any) -> dict[str, Any]:
    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, dict):
        usage = response.get("usage")
    if usage is None:
        return {
            "prompt_tokens": None,
            "completion_tokens": None,
            "total_tokens": None,
            "tokens_estimated": False,
        }

    def get(name: str) -> Any:
        if isinstance(usage, dict):
            return usage.get(name)
        return getattr(usage, name, None)

    return {
        "prompt_tokens": get("prompt_tokens"),
        "completion_tokens": get("completion_tokens"),
        "total_tokens": get("total_tokens"),
        "tokens_estimated": False,
    }


def _get_value(obj: Any, name: str) -> Any:
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


def _extract_response_debug(response: Any) -> dict[str, Any]:
    if not diagnostics_include_content() or response is None:
        return {}
    choices = _get_value(response, "choices")
    if not choices:
        return {}
    first = choices[0]
    message = _get_value(first, "message")
    if message is None:
        return {}

    content = _get_value(message, "content")
    tool_calls = _get_value(message, "tool_calls")
    function_call = _get_value(message, "function_call")
    debug: dict[str, Any] = {}
    if isinstance(content, str):
        debug["response_content"] = content[:2000]
    if tool_calls:
        debug["response_tool_calls"] = str(tool_calls)[:2000]
    if function_call:
        debug["response_function_call"] = str(function_call)[:2000]
    return debug


def classify_error(exc: BaseException) -> tuple[str, bool]:
    """Return (error_type, is_transient) for retry decisions."""
    err = str(exc)
    err_lower = err.lower()

    if (
        "max number of llm calls limit" in err_lower
        or "offline eval llm call guard exceeded" in err_lower
    ):
        return "llm_call_limit", False
    if isinstance(exc, OfflineEvalLlmCallLimitError):
        return "llm_call_limit", False
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return "gateway_timeout", True
    if (
        "json_invalid" in err_lower
        or "invalid json" in err_lower
        or "eof while parsing" in err_lower
        or "truncated" in err_lower
    ):
        return "judge_invalid_json", True
    if "429" in err:
        return "gateway_429", True
    if ("500" in err or "connection reset" in err_lower) and re.search(
        r"\bauth(?:entication|orization)?\b", err_lower
    ):
        return "gateway_auth_500", True
    if any(code in err for code in ("500", "502", "503", "504")):
        return "gateway_5xx", True
    if (
        "timeout" in err_lower
        or "connection error" in err_lower
        or "apiconnectionerror" in err_lower
        or "remote disconnected" in err_lower
        or "read timed out" in err_lower
        or "connection reset" in err_lower
    ):
        return "gateway_connection", True
    return "agent_or_judge_error", False


def log_llm_call(
    *,
    started_at: str,
    latency_ms: int,
    status: str,
    model: str | None,
    messages: Any = None,
    response: Any = None,
    error: BaseException | None = None,
) -> None:
    usage = _extract_usage(response) if response is not None else {}
    estimated_prompt_tokens = _estimate_tokens_from_messages(messages)
    if not usage.get("prompt_tokens") and estimated_prompt_tokens is not None:
        usage = {
            "prompt_tokens": estimated_prompt_tokens,
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "tokens_estimated": True,
        }

    error_type = None
    error_message = None
    if error is not None:
        error_type, is_transient = classify_error(error)
        error_message = str(error)[:1000]
        if is_invalidating_error(error_type) and not is_transient:
            mark_run_invalid(
                reason="llm_call_error",
                case_id=_ctx_case_id.get(),
                call_type=_ctx_call_type.get(),
                error_type=error_type,
                message=error_message,
            )

    context_model = _ctx_model.get()
    event = {
        "event_type": "llm_call",
        "timestamp": started_at,
        "completed_at": utc_now_iso(),
        "run_id": _run_id,
        "component": _ctx_component.get() or _run_component,
        "case_id": _ctx_case_id.get(),
        "call_type": _ctx_call_type.get(),
        "attempt": _ctx_attempt.get(),
        "model": model or context_model,
        "status": status,
        "error_type": error_type,
        "error_message": error_message,
        "latency_ms": latency_ms,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "tokens_estimated": usage.get("tokens_estimated", False),
    }
    if context_model and model and context_model != model:
        event["context_model"] = context_model
    event.update(_extract_response_debug(response))
    _write_event(event)


def log_retry_error(
    *,
    label: str,
    error: BaseException,
    error_type: str,
    is_transient: bool,
    will_retry: bool,
) -> None:
    _write_event(
        {
            "event_type": "retry_error",
            "timestamp": utc_now_iso(),
            "run_id": _run_id,
            "component": _ctx_component.get() or _run_component,
            "case_id": _ctx_case_id.get(),
            "call_type": _ctx_call_type.get(),
            "attempt": _ctx_attempt.get(),
            "model": _ctx_model.get(),
            "label": label,
            "error_type": error_type,
            "is_transient": is_transient,
            "will_retry": will_retry,
            "error_message": str(error)[:1000],
        }
    )
    if not will_retry and is_invalidating_error(error_type):
        mark_run_invalid(
            reason="terminal_retry_error",
            case_id=_ctx_case_id.get(),
            call_type=_ctx_call_type.get(),
            error_type=error_type,
            message=str(error)[:1000],
        )


def timing_start() -> tuple[str, float]:
    return utc_now_iso(), time.perf_counter()


def elapsed_ms(start_perf: float) -> int:
    return int((time.perf_counter() - start_perf) * 1000)
