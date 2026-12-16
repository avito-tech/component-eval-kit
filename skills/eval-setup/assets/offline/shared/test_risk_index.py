from tests.offline.shared.risk_index import build_risk_index, parse_metrics_risks


def test_parse_metrics_risks_reads_numbered_risk_section(tmp_path):
    metrics = tmp_path / "METRICS.md"
    metrics.write_text(
        "\n".join(
            [
                "# Metrics order_intake",
                "",
                "## Component risks",
                "",
                "1. **Cart not loaded** — The bot asks for the size again.",
                "2. **Item missing from cart** — incomplete order.",
                "",
                "## M1. metric",
            ]
        )
    )

    risks = parse_metrics_risks(metrics, component="order_intake")

    assert [risk.risk_id for risk in risks] == ["order_intake.risk_1", "order_intake.risk_2"]
    assert risks[0].title == "Cart not loaded"
    assert risks[0].description == "The bot asks for the size again."
    assert risks[0].legacy_number == 1
    assert risks[0].source_line == 5


def test_parse_metrics_risks_reads_table_risk_section(tmp_path):
    metrics = tmp_path / "METRICS.md"
    metrics.write_text(
        "\n".join(
            [
                "# Metrics menu_lookup",
                "",
                "## Component risks",
                "",
                "| # | Risk | Impact |",
                "|---|------|-------------|",
                "| #1 | **Invented attributes** — incorrect expectations | bad |",
                (
                    "| #2 | **Text reply without a tool call** — "
                    "the handler misses the question | bad |"
                ),
                "",
                "## M1. metric",
            ]
        )
    )

    risks = parse_metrics_risks(metrics, component="menu_lookup")

    assert [risk.risk_id for risk in risks] == ["menu_lookup.risk_1", "menu_lookup.risk_2"]
    assert risks[0].title == "Invented attributes"
    assert risks[1].description == "the handler misses the question"


def test_parse_metrics_risks_reads_explicit_risk_id_table(tmp_path):
    metrics = tmp_path / "METRICS.md"
    metrics.write_text(
        "\n".join(
            [
                "# Metrics order_intake",
                "",
                "## Component risks",
                "",
                "| risk_id | Risk | Impact |",
                "|---|---|---|",
                "| `order_intake.gather` | Size selection | Ambiguous size |",
                "| `order_intake.escape` | Order handoff | The kitchen missed the order |",
                "",
                "## M1. metric",
            ]
        )
    )

    risks = parse_metrics_risks(metrics, component="order_intake")

    assert [risk.risk_id for risk in risks] == ["order_intake.gather", "order_intake.escape"]
    assert risks[0].title == "Size selection"
    assert risks[0].description == "Ambiguous size"
    assert risks[0].legacy_number is None


def test_parse_metrics_risks_prefers_explicit_component_risk_id(tmp_path):
    metrics = tmp_path / "METRICS.md"
    metrics.write_text(
        "\n".join(
            [
                "# Metrics orchestrator",
                "",
                "## Component risks",
                "",
                "1. `orchestrator.route_target` — **Incorrect target or action** — wrong route.",
                "2. **Self-response** (`other_component.risk`) — direct text.",
                "",
                "## M1. metric",
            ]
        )
    )

    risks = parse_metrics_risks(metrics, component="orchestrator")

    assert risks[0].risk_id == "orchestrator.route_target"
    assert risks[0].title == "orchestrator.route_target"
    assert risks[0].description == "Incorrect target or action — wrong route."
    assert risks[1].risk_id == "orchestrator.risk_2"


def test_parse_metrics_risks_uses_path_parent_as_component(tmp_path):
    component_dir = tmp_path / "orchestrator_flow"
    component_dir.mkdir()
    metrics = component_dir / "METRICS.md"
    metrics.write_text(
        "\n".join(
            [
                "# Metrics",
                "## Component risks",
                "1. **Sticky loop** — repeated routing.",
            ]
        )
    )

    risks = parse_metrics_risks(metrics)

    assert risks[0].component == "orchestrator_flow"
    assert risks[0].risk_id == "orchestrator_flow.risk_1"


def test_build_risk_index_combines_components(tmp_path):
    order_intake = tmp_path / "order_intake" / "METRICS.md"
    menu_lookup = tmp_path / "menu_lookup" / "METRICS.md"
    order_intake.parent.mkdir()
    menu_lookup.parent.mkdir()
    order_intake.write_text("## Component risks\n1. **Empty cart** — missing item.")
    menu_lookup.write_text("## Component risks\n1. `menu_lookup.price_hallucination` — price.")

    index = build_risk_index([order_intake, menu_lookup])

    assert set(index) == {"order_intake.risk_1", "menu_lookup.price_hallucination"}
    assert index["order_intake.risk_1"].component == "order_intake"


def test_parse_metrics_risks_english_section_stops_at_next_heading(tmp_path):
    metrics = tmp_path / "METRICS.md"
    metrics.write_text(
        "## Component risks\n"
        "| risk_id | Risk | Impact |\n"
        "|---|---|---|\n"
        "| `order.quantity` | Wrong quantity | Extra items |\n"
        "## Checks\n"
        "1. Count lines.\n"
    )
    risks = parse_metrics_risks(metrics, component="order")
    assert [risk.risk_id for risk in risks] == ["order.quantity"]
