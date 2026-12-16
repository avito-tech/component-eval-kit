from pathlib import Path

from tests.offline.components_audit import audit_components, has_errors, main


def _component_section(component: str, *, omit_block: str | None = None) -> str:
    blocks = {
        "Type": "agent",
        "Files": "`app/order/agent.py`",
        "Runtime": "Google ADK",
        "Purpose": "Routes buyer messages.",
        "Input": "User message.",
        "Output": "Tool-call or text.",
        "Dependencies": "`load_cart`.",
        "Runtime contract": "\n- must route explicitly",
        "Runtime risks": "\n- wrong route",
        "Offline eval status": "implemented",
    }
    lines = [f"### {component}", ""]
    for block, value in blocks.items():
        if block == omit_block:
            continue
        lines.append(f"**{block}:** {value}")
        lines.append("")
    return "\n".join(lines)


def _write_components(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "COMPONENTS.md"
    path.write_text(content)
    return path


def test_audit_components_accepts_required_sections(tmp_path):
    path = _write_components(
        tmp_path,
        "\n---\n".join(
            _component_section(component) for component in ("orchestrator", "order_intake")
        ),
    )

    result = audit_components(path, required_components=("orchestrator", "order_intake"))

    assert not has_errors(result)
    assert [component.component for component in result.components] == [
        "orchestrator",
        "order_intake",
    ]
    assert result.components[0].runtime_risks == ("wrong route",)


def test_audit_components_reports_missing_component_section(tmp_path):
    path = _write_components(tmp_path, _component_section("orchestrator"))

    result = audit_components(path, required_components=("orchestrator", "order_intake"))

    assert has_errors(result)
    finding = result.findings[0]
    assert finding.code == "missing_component_section"
    assert finding.component == "order_intake"
    assert finding.field == "section"


def test_audit_components_reports_missing_required_block(tmp_path):
    path = _write_components(
        tmp_path,
        _component_section("orchestrator", omit_block="Runtime contract"),
    )

    result = audit_components(path, required_components=("orchestrator",))

    assert has_errors(result)
    assert result.findings[0].code == "missing_required_block"
    assert result.findings[0].field == "Runtime contract"


def test_audit_components_warns_on_empty_runtime_risks(tmp_path):
    section = _component_section("orchestrator").replace(
        "**Runtime risks:** \n- wrong route",
        "**Runtime risks:**",
    )
    path = _write_components(tmp_path, section)

    result = audit_components(path, required_components=("orchestrator",))

    assert not has_errors(result)
    assert result.findings[0].severity == "warning"
    assert result.findings[0].code == "empty_runtime_risks"


def test_main_outputs_json_and_non_zero_for_errors(tmp_path, capsys):
    path = _write_components(tmp_path, _component_section("sample", omit_block="Input"))

    exit_code = main([str(path), "--json"])
    out = capsys.readouterr().out

    assert exit_code == 1
    assert '"code": "missing_required_block"' in out
    assert '"component": "sample"' in out


def test_main_returns_zero_for_valid_components(tmp_path, capsys):
    path = _write_components(
        tmp_path,
        "\n---\n".join(
            _component_section(component)
            for component in (
                "orchestrator",
                "order_intake",
                "info_agent",
                "orchestrator_flow",
                "send_to_kitchen",
                "runner",
            )
        ),
    )

    exit_code = main([str(path)])
    out = capsys.readouterr().out

    assert exit_code == 0
    assert "findings: none" in out


def test_audit_components_accepts_english_labels(tmp_path):
    section = """### order_intake

**Type:** agent
**Files:** `order.py`
**Runtime:** Python
**Purpose:** Parse orders.
**Input:** Message.
**Output:** Order.
**Dependencies:** None.
**Runtime contract:** Preserve quantity.
**Runtime risks:**
- Wrong quantity.
**Offline eval status:** implemented
"""
    result = audit_components(_write_components(tmp_path, section), required_components=["order_intake"])
    assert not result.findings
    assert result.components[0].runtime_risks == ("Wrong quantity.",)
