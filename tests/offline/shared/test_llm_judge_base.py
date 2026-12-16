from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from tests.offline.shared.llm_judge_base import (
    AsyncRequestRateLimiter,
    call_judge,
    gateway_call_stats,
    reset_gateway_call_stats,
    reset_gateway_rate_limiter_for_tests,
)


class _Verdict(BaseModel):
    label: str


def _response(content: str):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.mark.asyncio
async def test_call_judge_retries_once_after_invalid_json(monkeypatch):
    reset_gateway_call_stats()
    reset_gateway_rate_limiter_for_tests()
    monkeypatch.delenv("OFFLINE_EVAL_LLM_GATEWAY_RPM", raising=False)
    calls = []

    async def _acompletion(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            return _response('{"label": "truncated"')
        return _response('{"label": "ok"}')

    monkeypatch.setattr(
        "tests.offline.shared.llm_judge_base.litellm.acompletion",
        _acompletion,
    )

    verdict = await call_judge(
        model="fake/model",
        system_prompt="system",
        user_prompt="user",
        response_format=_Verdict,
        max_tokens=512,
    )

    assert verdict.label == "ok"
    assert len(calls) == 2
    stats = gateway_call_stats()
    assert stats.gateway_calls == 2
    assert stats.repair_calls == 1
    assert calls[0]["max_tokens"] == 512
    assert calls[1]["max_tokens"] == 512
    assert calls[1]["messages"][-1]["role"] == "user"
    assert "minimal" in calls[1]["messages"][-1]["content"]
    assert "Do not continue" in calls[1]["messages"][-1]["content"]
    assert "no extra keys" in calls[1]["messages"][-1]["content"]


@pytest.mark.asyncio
async def test_call_judge_raises_when_retry_is_invalid_too(monkeypatch):
    reset_gateway_call_stats()
    reset_gateway_rate_limiter_for_tests()
    monkeypatch.delenv("OFFLINE_EVAL_LLM_GATEWAY_RPM", raising=False)

    async def _acompletion(**kwargs):
        return _response('{"label": "still-truncated"')

    monkeypatch.setattr(
        "tests.offline.shared.llm_judge_base.litellm.acompletion",
        _acompletion,
    )

    with pytest.raises(ValueError):
        await call_judge(
            model="fake/model",
            system_prompt="system",
            user_prompt="user",
            response_format=_Verdict,
            max_tokens=512,
        )

    stats = gateway_call_stats()
    assert stats.gateway_calls == 2
    assert stats.repair_calls == 1


@pytest.mark.asyncio
async def test_request_rate_limiter_serializes_fast_calls():
    now = 100.0
    sleeps = []

    def _clock():
        return now

    async def _sleep(seconds):
        nonlocal now
        sleeps.append(seconds)
        now += seconds

    limiter = AsyncRequestRateLimiter(rpm=120, clock=_clock, sleeper=_sleep)

    wait_1 = await limiter.acquire()
    wait_2 = await limiter.acquire()
    wait_3 = await limiter.acquire()

    assert wait_1 == 0
    assert wait_2 == 500
    assert wait_3 == 500
    assert sleeps == [0.5, 0.5]
