"""Retry transient LLM gateway failures with exponential backoff.

The circuit breaker raises RateLimitOverwhelmedError when consecutive
cases exhaust their retry budgets.
"""

import asyncio
from dataclasses import dataclass, field, replace
from typing import Awaitable, Callable, TypeVar

from tests.offline.shared.config import (
    consecutive_failure_limit,
    retry_base_delay_seconds,
    retry_max_retries,
)
from tests.offline.shared.diagnostics import classify_error, llm_call_context, log_retry_error

T = TypeVar("T")

# Legacy module-level state for existing sequential evaluators.
_consecutive_failures = 0


@dataclass
class RetryStats:
    retry_calls: int = 0


_retry_stats = RetryStats()


class RateLimitOverwhelmedError(Exception):
    """Consecutive cases exhausted the retry budget."""


@dataclass
class AsyncCircuitBreaker:
    """Per-run async-safe consecutive-failure breaker."""

    failure_limit: int
    _consecutive_failures: int = 0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def record_success(self) -> None:
        async with self._lock:
            self._consecutive_failures = 0

    async def record_failure(self, exc: Exception) -> None:
        async with self._lock:
            self._consecutive_failures += 1
            failures = self._consecutive_failures
        if failures >= self.failure_limit:
            raise RateLimitOverwhelmedError(
                f"{failures} consecutive cases exhausted retry budget — aborting run"
            ) from exc


def reset_circuit_breaker() -> None:
    """Reset the sequential failure counter at the start of a run."""
    global _consecutive_failures
    _consecutive_failures = 0


def reset_retry_stats() -> None:
    global _retry_stats
    _retry_stats = RetryStats()


def retry_stats() -> RetryStats:
    return replace(_retry_stats)


async def with_retry(
    fn: Callable[[], Awaitable[T]],
    label: str,
    *,
    component: str | None = None,
    case_id: str | None = None,
    call_type: str | None = None,
    model: str | None = None,
    breaker: AsyncCircuitBreaker | None = None,
) -> T:
    """Call fn with retries for transient errors, logging attempts under label.

    Return the result on success. Raise RateLimitOverwhelmedError if the
    breaker trips or propagate the last exception if no retry is possible.
    """
    global _consecutive_failures
    max_retries = retry_max_retries()
    retry_base_delay = retry_base_delay_seconds()
    failure_limit = consecutive_failure_limit()
    for attempt in range(max_retries):
        try:
            with llm_call_context(
                component=component,
                case_id=case_id,
                call_type=call_type,
                attempt=attempt + 1,
                model=model,
            ):
                result = await fn()
            if breaker is None:
                _consecutive_failures = 0
            else:
                await breaker.record_success()
            return result
        except Exception as e:
            error_type, is_transient = classify_error(e)
            will_retry = is_transient and attempt < max_retries - 1
            with llm_call_context(
                component=component,
                case_id=case_id,
                call_type=call_type,
                attempt=attempt + 1,
                model=model,
            ):
                log_retry_error(
                    label=label,
                    error=e,
                    error_type=error_type,
                    is_transient=is_transient,
                    will_retry=will_retry,
                )
            if will_retry:
                _retry_stats.retry_calls += 1
                delay = retry_base_delay * (2**attempt)
                print(
                    f"[{label}] transient error ({error_type}), "
                    f"retry {attempt + 1}/{max_retries} in {delay:g}s"
                )
                await asyncio.sleep(delay)
                continue
            # Only exhausted transient failures count towards the breaker limit.
            if is_transient:
                if breaker is None:
                    _consecutive_failures += 1
                    if _consecutive_failures >= failure_limit:
                        raise RateLimitOverwhelmedError(
                            f"{_consecutive_failures} consecutive cases exhausted retry budget — "
                            f"aborting run"
                        ) from e
                else:
                    await breaker.record_failure(e)
            raise
    raise ValueError("The retry budget must allow at least one attempt")
