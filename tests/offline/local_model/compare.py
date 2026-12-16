import ast

from local_model import DEFAULT_MODEL
from tests.offline.local_model.comparison_report import print_comparison_report
from tests.offline.local_model.evaluator import COMPONENT, DATASET_PATH, run_cases
from tests.offline.shared.compare_utils import run_comparison_flow, selection_from_compare_args

PROMPT_PATH = 'local_model.py'


def parse_prompt(content: str) -> str:
    for node in ast.parse(content).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == 'PROMPT' for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, str):
                return value
            break
    raise ValueError('Expected a string literal assigned to PROMPT in local_model.py')


async def build_and_run(old_instruction, new_instruction, cases, skip_llm_judge, concurrency):
    old_results = await run_cases(
        cases, instruction=old_instruction, call_type='model_old', concurrency=concurrency,
    )
    new_results = await run_cases(
        cases, instruction=new_instruction, call_type='model_new', concurrency=concurrency,
    )
    return old_results, new_results


async def run_compare_for_args(args) -> bool:
    return await run_comparison_flow(
        component=COMPONENT,
        prompt_path=PROMPT_PATH,
        dataset_path=DATASET_PATH,
        ref=args.ref,
        n_bootstrap=args.n_bootstrap,
        skip_llm_judge=args.skip_llm_judge,
        concurrency=args.concurrency,
        build_and_run=build_and_run,
        print_report=print_comparison_report,
        selection=selection_from_compare_args(args),
        model=DEFAULT_MODEL,
        parse_prompt=parse_prompt,
    )
