"""Project-owned registrations. Add one Component per evaluated component."""

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from tests.offline.local_model.compare import PROMPT_PATH, run_compare_for_args
from tests.offline.local_model.evaluator import LocalModelEval


@dataclass(frozen=True)
class Component:
    evaluator: Callable[..., Any]
    compare: Callable[[Any], Awaitable[bool]]
    prompt_path: str | None = None
    dependency_paths: tuple[str, ...] = ()


COMPONENTS: dict[str, Component] = {}

COMPONENTS['local_model'] = Component(
    LocalModelEval,
    run_compare_for_args,
    prompt_path=PROMPT_PATH,
    dependency_paths=('language.py',),
)
