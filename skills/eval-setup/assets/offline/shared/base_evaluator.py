"""Common interface for offline eval components."""

from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class EvalComponent(Protocol):
    name: str  # "order", "menu_search", ...
    report_path: Path  # JSON report destination
    pass_threshold: float  # minimum pass rate in [0.0, 1.0]

    async def run(self) -> list:
        """Evaluate the selected cases and return metric results."""
        ...

    def print_report(self, results: list) -> None:
        """Print a human-readable report to stdout."""
        ...

    def save_report(self, results: list) -> None:
        """Write the JSON report to self.report_path."""
        ...

    def all_passed(self, results: list) -> bool:
        """Return whether the run meets its pass criteria for the CLI exit code."""
        ...
