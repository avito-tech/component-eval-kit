import asyncio
from pathlib import Path
from typing import Any, Mapping, Sequence

from local_model import DEFAULT_MODEL
from tests.offline.local_model.metrics import MetricResult, evaluate
from tests.offline.local_model.report import print_report
from tests.offline.local_model.runner import run_plan
from tests.offline.shared.case_selection import CaseSelection, select_cases
from tests.offline.shared.config import consecutive_failure_limit
from tests.offline.shared.constants import DEFAULT_CONCURRENCY, RESULTS_DIR
from tests.offline.shared.dataset_utils import load_dataset
from tests.offline.shared.diagnostics import configure_run
from tests.offline.shared.eval_component_base import EvalComponentBase, run_component_cli
from tests.offline.shared.retry import AsyncCircuitBreaker, with_retry

COMPONENT = 'local_model'
DATASET_PATH = Path('tests/offline/local_model/dataset.yaml')


async def run_cases(
    cases: Sequence[Mapping[str, Any]],
    *,
    instruction: str | None = None,
    call_type: str = 'model',
    concurrency: int = DEFAULT_CONCURRENCY,
) -> list[MetricResult]:
    slots = asyncio.Semaphore(concurrency)
    breaker = AsyncCircuitBreaker(consecutive_failure_limit())

    async def run_case(case: Mapping[str, Any]) -> MetricResult:
        async with slots:
            output = await with_retry(
                lambda: asyncio.to_thread(run_plan, case, instruction),
                f'{call_type} {case["case_id"]}',
                component=COMPONENT,
                case_id=case['case_id'],
                call_type=call_type,
                model=DEFAULT_MODEL,
                breaker=breaker,
            )
        return evaluate(case, output)

    return await asyncio.gather(*(run_case(case) for case in cases))


class LocalModelEval(EvalComponentBase):
    name = COMPONENT
    report_path = RESULTS_DIR / 'local_model_eval_report.json'

    def __init__(self, selection: CaseSelection | None = None):
        self.selection = selection or CaseSelection()

    async def _run_evaluation(self) -> tuple[list[MetricResult], float]:
        dataset, threshold = load_dataset(DATASET_PATH)
        cases = select_cases(dataset['test_cases'], self.selection)
        configure_run(
            component=COMPONENT,
            dataset_path=DATASET_PATH,
            model=DEFAULT_MODEL,
            concurrency=DEFAULT_CONCURRENCY,
        )
        return await run_cases(cases), threshold

    def print_report(self, results: list[MetricResult]) -> None:
        print_report(results)


if __name__ == '__main__':
    run_component_cli(LocalModelEval())
