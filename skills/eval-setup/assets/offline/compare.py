"""
Generic offline eval compare wrapper.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from typing import Sequence

from tests.offline.registry import COMPONENTS
from tests.offline.shared.case_selection import CaseSelectionError
from tests.offline.shared.compare_utils import parse_compare_args
from tests.offline.shared.run_artifact import build_run_artifact, new_run_id, write_run_artifact

def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare offline eval component.")
    parser.add_argument("--component", required=True, choices=sorted(COMPONENTS))
    return parse_compare_args(parser.description or "", parser=parser, argv=argv)


async def run_compare(args: argparse.Namespace) -> bool:
    return await COMPONENTS[args.component].compare(args)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        ok = asyncio.run(run_compare(args))
    except CaseSelectionError as exc:
        # A filter may fail in a component adapter before it starts a comparison.
        write_run_artifact(build_run_artifact(
            run_id=new_run_id(),
            component=args.component,
            status="invalid",
            selected_cases=[],
            processed_cases=[],
            invalid_reasons=[{"reason": "invalid_case_selection", "message": str(exc)}],
        ))
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
