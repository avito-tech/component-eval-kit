"""
Audit the minimal COMPONENTS.md structure required by offline-eval tooling.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Sequence

Severity = Literal["error", "warning"]

DEFAULT_COMPONENTS_PATH = Path("COMPONENTS.md")
REQUIRED_BLOCKS = (
    "Type",
    "Files",
    "Runtime",
    "Purpose",
    "Input",
    "Output",
    "Dependencies",
    "Runtime contract",
    "Runtime risks",
    "Offline eval status",
)

SECTION_RE = re.compile(r"^###\s+(.+?)\s*$", re.MULTILINE)
SECTION_BOUNDARY_RE = re.compile(r"^#{2,3}\s+.+?$", re.MULTILINE)
BLOCK_RE_TEMPLATE = r"^\*\*{block}:\*\*"


@dataclass(frozen=True)
class ComponentSection:
    component: str
    body: str
    source_line: int
    runtime_risks: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "component": self.component,
            "source_line": self.source_line,
            "runtime_risks": list(self.runtime_risks),
        }


@dataclass(frozen=True)
class ComponentFinding:
    severity: Severity
    component: str | None
    file_path: str
    field: str
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ComponentsAuditResult:
    components: tuple[ComponentSection, ...]
    findings: tuple[ComponentFinding, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "components": [component.to_dict() for component in self.components],
            "findings": [finding.to_dict() for finding in self.findings],
        }


def audit_components(
    path: Path = DEFAULT_COMPONENTS_PATH,
    *,
    required_components: Sequence[str] | None = None,
) -> ComponentsAuditResult:
    try:
        text = path.read_text()
    except OSError as exc:
        return ComponentsAuditResult(
            components=(),
            findings=(
                ComponentFinding(
                    severity="error",
                    component=None,
                    file_path=str(path),
                    field="path",
                    code="components_read_failed",
                    message=str(exc),
                ),
            ),
        )

    sections = _parse_sections(text)
    findings: list[ComponentFinding] = []
    audited_components: list[ComponentSection] = []

    for component in sections if required_components is None else required_components:
        section = sections.get(component)
        if section is None:
            findings.append(
                ComponentFinding(
                    severity="error",
                    component=component,
                    file_path=str(path),
                    field="section",
                    code="missing_component_section",
                    message=f"COMPONENTS.md must define section ### {component}",
                )
            )
            continue

        audited_components.append(section)
        for block in REQUIRED_BLOCKS:
            if not _has_block(section.body, block):
                findings.append(
                    ComponentFinding(
                        severity="error",
                        component=component,
                        file_path=str(path),
                        field=block,
                        code="missing_required_block",
                        message=f"component {component} must define **{block}:**",
                    )
                )

        if _has_block(section.body, "Runtime risks") and not section.runtime_risks:
            findings.append(
                ComponentFinding(
                    severity="warning",
                    component=component,
                    file_path=str(path),
                    field="Runtime risks",
                    code="empty_runtime_risks",
                    message=f"component {component} has Runtime risks block without bullet risks",
                )
            )

    return ComponentsAuditResult(
        components=tuple(audited_components),
        findings=tuple(findings),
    )


def has_errors(result: ComponentsAuditResult) -> bool:
    return any(finding.severity == "error" for finding in result.findings)


def _parse_sections(text: str) -> dict[str, ComponentSection]:
    matches = list(SECTION_RE.finditer(text))
    sections: dict[str, ComponentSection] = {}
    for match in matches:
        component = match.group(1).strip()
        start = match.end()
        next_boundary = SECTION_BOUNDARY_RE.search(text, start)
        end = next_boundary.start() if next_boundary is not None else len(text)
        body = text[start:end]
        sections[component] = ComponentSection(
            component=component,
            body=body,
            source_line=text.count("\n", 0, match.start()) + 1,
            runtime_risks=tuple(_extract_runtime_risks(body)),
        )
    return sections


def _has_block(section_body: str, block: str) -> bool:
    pattern = BLOCK_RE_TEMPLATE.format(block=re.escape(block))
    return re.search(pattern, section_body, re.MULTILINE) is not None


def _extract_runtime_risks(section_body: str) -> list[str]:
    marker = re.search(r"^\*\*Runtime risks:\*\*\s*$", section_body, re.MULTILINE)
    if marker is None:
        return []

    tail = section_body[marker.end() :]
    next_block = re.search(r"^\*\*.+?:\*\*", tail, re.MULTILINE)
    if next_block is not None:
        tail = tail[: next_block.start()]

    risks: list[str] = []
    for line in tail.splitlines():
        stripped = line.strip()
        if stripped.startswith("- "):
            risks.append(stripped[2:].strip())
    return risks


def _format_human(result: ComponentsAuditResult) -> str:
    lines = ["components audit:"]
    if result.components:
        lines.append("components:")
        for component in result.components:
            lines.append(
                f"- {component.component}: line={component.source_line}, "
                f"runtime_risks={len(component.runtime_risks)}"
            )
    else:
        lines.append("components: none")

    if result.findings:
        lines.append("findings:")
        for finding in result.findings:
            name = finding.component or "-"
            lines.append(
                f"- {finding.severity} {finding.code} component={name} "
                f"field={finding.field}: {finding.message}"
            )
    else:
        lines.append("findings: none")
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit COMPONENTS.md structure.")
    parser.add_argument("path", nargs="?", type=Path, default=DEFAULT_COMPONENTS_PATH)
    parser.add_argument("--json", action="store_true", help="Print audit result as JSON.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    result = audit_components(args.path)
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(_format_human(result))
    return 1 if has_errors(result) else 0


if __name__ == "__main__":
    sys.exit(main())
