"""
Generic offline eval run wrapper.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from typing import Sequence

from tests.offline.registry import COMPONENTS
from tests.offline.shared.case_selection import (
    CaseSelection,
    CaseSelectionError,
    parse_filter_values,
)
from tests.offline.shared.eval_component_base import EvalComponentBase


def build_component(component: str, selection: CaseSelection) -> EvalComponentBase:
    try:
        factory = COMPONENTS[component].evaluator
    except KeyError as exc:
        available = ", ".join(sorted(COMPONENTS))
        raise ValueError(f"unknown component {component!r}; available: {available}") from exc
    return factory(selection=selection)


async def run_component(component: EvalComponentBase) -> tuple[list, bool]:
    results = await component.run()
    component.print_report(results)
    component.save_report(results)
    return results, component.all_passed(results)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run offline eval component.")
    parser.add_argument("--component", required=True, choices=sorted(COMPONENTS))
    parser.add_argument(
        "--case-id",
        action="append",
        help="Run only the selected case_id. Can be repeated or passed as CSV.",
    )
    parser.add_argument(
        "--risk-id",
        action="append",
        help="Run only cases with selected risk_id. Can be repeated or passed as CSV.",
    )
    parser.add_argument(
        "--case-status",
        action="append",
        help="Run only cases with case_status stable/candidate. Can be repeated or passed as CSV.",
    )
    return parser.parse_args(argv)


def selection_from_args(args: argparse.Namespace) -> CaseSelection:
    return CaseSelection(
        case_ids=parse_filter_values(args.case_id),
        risk_ids=parse_filter_values(args.risk_id),
        case_statuses=parse_filter_values(args.case_status),
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        component = build_component(args.component, selection_from_args(args))
        _, passed = asyncio.run(run_component(component))
    except CaseSelectionError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
