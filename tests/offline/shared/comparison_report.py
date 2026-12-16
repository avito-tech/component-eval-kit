"""
Format prompt comparison reports.
"""

from tests.offline.shared.bootstrap import REGRESSION, SIGNIFICANT_IMPROVEMENT, verdict

BOX_WIDTH = 68


def verdict_icon(ci_lower: float, ci_upper: float) -> str:
    v = verdict(ci_lower, ci_upper)
    if v == SIGNIFICANT_IMPROVEMENT:
        return "✅"
    if v == REGRESSION:
        return "❌"
    return "⚠️"


def box_top() -> str:
    return f"┌{'─' * BOX_WIDTH}┐"


def box_bottom() -> str:
    return f"└{'─' * BOX_WIDTH}┘"


def box_line(text: str) -> str:
    return f"│{text:^{BOX_WIDTH}}│"


def box_empty() -> str:
    return f"│{' ' * BOX_WIDTH}│"
