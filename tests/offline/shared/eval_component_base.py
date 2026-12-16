"""Base implementation of the EvalComponent protocol.

Each component defines name and report_path, evaluates its selected cases
in _run_evaluation() and formats the results in print_report().
"""

import asyncio
import sys
from abc import ABC, abstractmethod
from pathlib import Path

from tests.offline.shared.diagnostics import finish_run
from tests.offline.shared.report_utils import save_report_json


class EvalComponentBase(ABC):
    """Share run handling, reports and threshold checks across components."""

    name: str
    report_path: Path
    html_report_path: Path | None = None
    pass_threshold: float = 1.0
    run_valid: bool = True

    @abstractmethod
    async def _run_evaluation(self) -> tuple[list, float]:
        """Evaluate selected cases and return (results, pass_threshold)."""

    @abstractmethod
    def print_report(self, results: list) -> None:
        """Print a human-readable report to stdout."""

    async def run(self) -> list:
        try:
            results, self.pass_threshold = await self._run_evaluation()
        except Exception as exc:
            self.run_valid = finish_run(status="error", error=exc)
            raise
        self.run_valid = finish_run(
            status="ok" if results else "empty",
            results_count=len(results),
            pass_threshold=self.pass_threshold,
        )
        return results

    def save_report(self, results: list) -> None:
        save_report_json(results, self.report_path)
        if self.html_report_path is not None:
            self.save_html_report(self.report_path, self.html_report_path)

    def save_html_report(self, eval_json_path: Path, out_path: Path) -> None:
        """Optionally write an HTML report alongside the JSON report."""

    def all_passed(self, results: list) -> bool:
        if not self.run_valid or not results:
            return False
        pass_rate = sum(1 for r in results if r.passed) / len(results)
        return pass_rate >= self.pass_threshold


def run_component_cli(comp: EvalComponentBase) -> None:
    """Run a component CLI, save reports and exit according to its pass criteria."""
    results = asyncio.run(comp.run())
    comp.print_report(results)
    comp.save_report(results)
    sys.exit(0 if comp.all_passed(results) else 1)
