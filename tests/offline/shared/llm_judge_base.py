"""Call a LiteLLM judge and validate its JSON response with Pydantic.

Example usage:

    class MyVerdict(BaseModel):
        correct: bool
        explanation: str

    verdict = await call_judge(
        model="custom_llm/...",
        system_prompt="...",
        user_prompt="...",
        response_format=MyVerdict,
    )
"""

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypeVar

import litellm
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass
class LlmGatewayCallStats:
    gateway_calls: int = 0
    repair_calls: int = 0
    limiter_wait_ms: float = 0.0
    throttle_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "gateway_calls": self.gateway_calls,
            "repair_calls": self.repair_calls,
            "limiter_wait_ms": round(self.limiter_wait_ms, 3),
            "throttle_count": self.throttle_count,
        }


class AsyncRequestRateLimiter:
    """Small async RPM limiter shared by all LLM judge gateway attempts."""

    def __init__(
        self,
        *,
        rpm: int | None,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._rpm = rpm if rpm and rpm > 0 else None
        self._clock = clock
        self._sleeper = sleeper
        self._lock = asyncio.Lock()
        self._next_at = 0.0

    @property
    def rpm(self) -> int | None:
        return self._rpm

    async def acquire(self) -> float:
        if self._rpm is None:
            return 0.0
        min_interval = 60.0 / self._rpm
        async with self._lock:
            now = self._clock()
            wait_seconds = max(0.0, self._next_at - now)
            if wait_seconds > 0:
                await self._sleeper(wait_seconds)
                now = self._clock()
            self._next_at = max(now, self._next_at) + min_interval
        return wait_seconds * 1000.0


_gateway_stats = LlmGatewayCallStats()
_gateway_limiter: AsyncRequestRateLimiter | None = None
_gateway_limiter_rpm: int | None = None


def reset_gateway_call_stats() -> None:
    global _gateway_stats
    _gateway_stats = LlmGatewayCallStats()


def gateway_call_stats() -> LlmGatewayCallStats:
    return LlmGatewayCallStats(
        gateway_calls=_gateway_stats.gateway_calls,
        repair_calls=_gateway_stats.repair_calls,
        limiter_wait_ms=_gateway_stats.limiter_wait_ms,
        throttle_count=_gateway_stats.throttle_count,
    )


def reset_gateway_rate_limiter_for_tests() -> None:
    global _gateway_limiter, _gateway_limiter_rpm
    _gateway_limiter = None
    _gateway_limiter_rpm = None


async def call_judge(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    response_format: type[T],
    max_tokens: int = 256,
    temperature: float = 0.0,
    enable_thinking: bool = False,
) -> T:
    """Return a validated verdict for the supplied case and judge instructions.

    Use a configured LiteLLM model and a Pydantic response class. The default
    budget allows a short explanation. For models with a thinking mode,
    request that it be disabled by default. Retry invalid JSON once.
    """
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    response = await _acompletion(
        model=model,
        messages=messages,
        response_format=response_format,
        temperature=temperature,
        max_tokens=max_tokens,
        enable_thinking=enable_thinking,
    )
    try:
        return response_format.model_validate_json(_response_content(response))
    except ValueError as exc:
        retry_messages = [
            *messages,
            {
                "role": "user",
                "content": (
                    "The previous answer was truncated or failed JSON or Pydantic validation. "
                    "Do not continue or edit it. Generate a fresh answer. "
                    "Return one minimal JSON object that matches the response schema, "
                    "with no extra keys, Markdown, pretty printing, context quotes "
                    "or explanations outside the JSON."
                    f"\nValidation error: {type(exc).__name__}: {str(exc)[:500]}"
                ),
            },
        ]
        _gateway_stats.repair_calls += 1
        retry_response = await _acompletion(
            model=model,
            messages=retry_messages,
            response_format=response_format,
            temperature=temperature,
            max_tokens=max_tokens,
            enable_thinking=enable_thinking,
        )
        return response_format.model_validate_json(_response_content(retry_response))


async def _acompletion(
    *,
    model: str,
    messages: list[dict[str, str]],
    response_format: type[T],
    temperature: float,
    max_tokens: int,
    enable_thinking: bool,
) -> Any:
    wait_ms = await _gateway_limiter_from_env().acquire()
    _gateway_stats.gateway_calls += 1
    _gateway_stats.limiter_wait_ms += wait_ms
    if wait_ms > 0:
        _gateway_stats.throttle_count += 1
    return await litellm.acompletion(
        model=model,
        messages=messages,
        response_format=response_format,
        temperature=temperature,
        max_tokens=max_tokens,
        extra_body={"chat_template_kwargs": {"enable_thinking": enable_thinking}},
    )


def _response_content(response: Any) -> str:
    content = response.choices[0].message.content
    return content if content is not None else ""


def _gateway_limiter_from_env() -> AsyncRequestRateLimiter:
    global _gateway_limiter, _gateway_limiter_rpm
    rpm = _env_positive_int("OFFLINE_EVAL_LLM_GATEWAY_RPM")
    if _gateway_limiter is None or _gateway_limiter_rpm != rpm:
        _gateway_limiter = AsyncRequestRateLimiter(rpm=rpm)
        _gateway_limiter_rpm = rpm
    return _gateway_limiter


def _env_positive_int(name: str) -> int | None:
    value = os.environ.get(name)
    if value is None or not value.strip():
        return None
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed > 0 else None
