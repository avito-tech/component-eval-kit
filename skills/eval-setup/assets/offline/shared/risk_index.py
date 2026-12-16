"""
Helpers for reading component risk taxonomy from METRICS.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

RISK_ID_RE = re.compile(r"\b[a-z][a-z0-9_]*\.[a-z][a-z0-9_.]*\b")
RISK_SECTION_RE = re.compile(r"^##\s+Component risks\s*$")
NEXT_SECTION_RE = re.compile(r"^##\s+")
NUMBERED_RISK_RE = re.compile(r"^\s*(\d+)\.\s+(.+?)\s*$")
TABLE_RISK_RE = re.compile(r"^\|\s*#?(\d+)\s*\|\s*(.+?)\s*\|")
EXPLICIT_RISK_TABLE_RE = re.compile(
    r"^\|\s*`?([a-z][a-z0-9_]*\.[a-z][a-z0-9_.]*)`?\s*\|\s*(.+?)\s*\|"
)


@dataclass(frozen=True)
class RiskRecord:
    component: str
    risk_id: str
    title: str
    description: str
    source_path: str
    source_line: int
    legacy_number: int | None = None


def parse_metrics_risks(path: Path, *, component: str | None = None) -> list[RiskRecord]:
    component_name = component or path.parent.name
    lines = path.read_text().splitlines()
    risks: list[RiskRecord] = []
    in_risk_section = False

    for index, line in enumerate(lines, start=1):
        if RISK_SECTION_RE.match(line):
            in_risk_section = True
            continue
        if in_risk_section and NEXT_SECTION_RE.match(line):
            break
        if not in_risk_section:
            continue

        record = _parse_risk_line(
            line,
            component=component_name,
            source_path=str(path),
            source_line=index,
        )
        if record is not None:
            risks.append(record)

    return risks


def build_risk_index(paths: Iterable[Path]) -> dict[str, RiskRecord]:
    index: dict[str, RiskRecord] = {}
    for path in paths:
        for risk in parse_metrics_risks(path):
            index[risk.risk_id] = risk
    return index


def _parse_risk_line(
    line: str,
    *,
    component: str,
    source_path: str,
    source_line: int,
) -> RiskRecord | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("|---"):
        return None

    explicit_table_match = EXPLICIT_RISK_TABLE_RE.match(stripped)
    if explicit_table_match:
        risk_id = explicit_table_match.group(1)
        if not risk_id.startswith(f"{component}."):
            return None
        title = _strip_markdown(explicit_table_match.group(2))
        cells = _table_cells(stripped)
        description = _strip_markdown(cells[2]) if len(cells) > 2 else ""
        return RiskRecord(
            component=component,
            risk_id=risk_id,
            title=title,
            description=description,
            source_path=source_path,
            source_line=source_line,
            legacy_number=None,
        )

    table_match = TABLE_RISK_RE.match(stripped)
    if table_match:
        number = int(table_match.group(1))
        risk_text = table_match.group(2).strip()
        return _risk_from_text(
            risk_text,
            component=component,
            source_path=source_path,
            source_line=source_line,
            legacy_number=number,
        )

    numbered_match = NUMBERED_RISK_RE.match(stripped)
    if numbered_match:
        number = int(numbered_match.group(1))
        risk_text = numbered_match.group(2).strip()
        return _risk_from_text(
            risk_text,
            component=component,
            source_path=source_path,
            source_line=source_line,
            legacy_number=number,
        )

    return None


def _risk_from_text(
    risk_text: str,
    *,
    component: str,
    source_path: str,
    source_line: int,
    legacy_number: int,
) -> RiskRecord:
    explicit_risk_id = _extract_explicit_risk_id(risk_text, component=component)
    title, description = _split_title_description(risk_text)
    return RiskRecord(
        component=component,
        risk_id=explicit_risk_id or f"{component}.risk_{legacy_number}",
        title=title,
        description=description,
        source_path=source_path,
        source_line=source_line,
        legacy_number=legacy_number,
    )


def _extract_explicit_risk_id(risk_text: str, *, component: str) -> str | None:
    for match in RISK_ID_RE.finditer(risk_text):
        value = match.group(0)
        if value.startswith(f"{component}."):
            return value
    return None


def _split_title_description(risk_text: str) -> tuple[str, str]:
    text = _strip_markdown(risk_text)
    for separator in (" — ", " – ", " - "):
        if separator in text:
            title, description = text.split(separator, 1)
            return title.strip(), description.strip()
    return text.strip(), ""


def _strip_markdown(value: str) -> str:
    value = re.sub(r"`([^`]+)`", r"\1", value)
    value = re.sub(r"\*\*([^*]+)\*\*", r"\1", value)
    return value.strip()


def _table_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]
