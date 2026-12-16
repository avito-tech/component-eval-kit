from dataclasses import dataclass
from typing import Any, Mapping

from local_model import DEFAULT_MODEL, DEFAULT_MODEL_PORT, LocalModel, ModelPlanError, Plan
from tests.offline.shared.diagnostics import (
    elapsed_ms,
    log_llm_call,
    register_llm_call_start,
    timing_start,
)


@dataclass(frozen=True)
class Observation:
    plan: Plan | str | None
    finish_reason: str | None


def run_plan(case: Mapping[str, Any], instruction: str | None = None) -> Observation:
    """Use the production interpreter and record whether a completion was returned."""
    started_at, started_perf = timing_start()
    finish_reason = None

    def observe_plan(content: str | None, reason: str) -> None:
        nonlocal finish_reason
        finish_reason = reason

    interpreter = LocalModel(
        DEFAULT_MODEL,
        DEFAULT_MODEL_PORT,
        allow_fallback=False,
        prompt=instruction,
        observe_plan=observe_plan,
    )
    register_llm_call_start()
    try:
        plan = interpreter(case['user_message'], question=case.get('question'))
    except ModelPlanError:
        log_llm_call(
            started_at=started_at,
            latency_ms=elapsed_ms(started_perf),
            status='invalid_completion',
            model=DEFAULT_MODEL,
        )
        return Observation(None, finish_reason)
    except Exception as error:
        log_llm_call(
            started_at=started_at,
            latency_ms=elapsed_ms(started_perf),
            status='error',
            model=DEFAULT_MODEL,
            error=error,
        )
        raise

    log_llm_call(
        started_at=started_at,
        latency_ms=elapsed_ms(started_perf),
        status='ok' if finish_reason else 'no_model_completion',
        model=DEFAULT_MODEL,
    )
    return Observation(plan, finish_reason)
