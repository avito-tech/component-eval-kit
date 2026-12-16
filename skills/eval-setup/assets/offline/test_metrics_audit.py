from pathlib import Path

import yaml

from tests.offline.metrics_audit import audit_metrics, has_errors, main


def _write_component(
    root: Path,
    component: str,
    *,
    metrics_risks: list[str],
    dataset_cases: list[dict],
) -> None:
    component_dir = root / component
    component_dir.mkdir(parents=True)
    component_dir.joinpath("METRICS.md").write_text(
        "\n".join(
            [
                f"# {component} metrics",
                "",
                "## Component risks",
                "",
                "| risk_id | Risk | Impact |",
                "|---|---|---|",
                *[
                    f"| `{risk_id}` | {risk_id.rsplit('.', 1)[-1]} | consequence |"
                    for risk_id in metrics_risks
                ],
            ]
        )
    )
    component_dir.joinpath("dataset.yaml").write_text(
        yaml.safe_dump(
            {
                "pass_threshold": 0.8,
                "test_cases": dataset_cases,
            },
            sort_keys=False,
        )
    )


def _case(case_id: str, risk_id: str, case_status: str = "stable") -> dict:
    return {
        "case_id": case_id,
        "component": risk_id.split(".", 1)[0],
        "risk_id": risk_id,
        "case_status": case_status,
        "reason": "reviewed expected behavior",
        "expected": {"ok": True},
    }


def test_audit_metrics_counts_stable_and_candidate_coverage(tmp_path):
    _write_component(
        tmp_path,
        "clarifier",
        metrics_risks=["clarifier.gather", "clarifier.escape"],
        dataset_cases=[
            _case("TC-001", "clarifier.gather", "stable"),
            _case("TC-002", "clarifier.gather", "candidate"),
            _case("TC-003", "clarifier.escape", "stable"),
        ],
    )

    result = audit_metrics(tmp_path)

    assert not has_errors(result)
    by_risk = {risk.risk_id: risk for risk in result.risks}
    assert by_risk["clarifier.gather"].stable_cases == 1
    assert by_risk["clarifier.gather"].candidate_cases == 1
    assert by_risk["clarifier.escape"].total_cases == 1


def test_audit_metrics_reports_unknown_dataset_risk_id(tmp_path):
    _write_component(
        tmp_path,
        "clarifier",
        metrics_risks=["clarifier.gather"],
        dataset_cases=[_case("TC-001", "clarifier.unknown", "stable")],
    )

    result = audit_metrics(tmp_path)

    assert has_errors(result)
    assert result.findings[0].code == "unknown_risk_id"
    assert result.findings[0].risk_id == "clarifier.unknown"
    assert result.findings[0].case_id == "TC-001"


def test_audit_metrics_warns_about_risk_without_dataset_coverage(tmp_path):
    _write_component(
        tmp_path,
        "clarifier",
        metrics_risks=["clarifier.gather", "clarifier.uncovered"],
        dataset_cases=[_case("TC-001", "clarifier.gather", "stable")],
    )

    result = audit_metrics(tmp_path)

    assert not has_errors(result)
    warnings = [finding for finding in result.findings if finding.severity == "warning"]
    assert warnings[0].code == "risk_without_dataset_coverage"
    assert warnings[0].risk_id == "clarifier.uncovered"


def test_main_outputs_json_and_non_zero_for_unknown_risk(tmp_path, capsys):
    _write_component(
        tmp_path,
        "clarifier",
        metrics_risks=["clarifier.gather"],
        dataset_cases=[_case("TC-001", "clarifier.unknown", "stable")],
    )

    exit_code = main([str(tmp_path), "--json"])
    out = capsys.readouterr().out

    assert exit_code == 1
    assert '"code": "unknown_risk_id"' in out
    assert '"risk_id": "clarifier.unknown"' in out


def test_main_returns_zero_for_covered_risks(tmp_path, capsys):
    _write_component(
        tmp_path,
        "clarifier",
        metrics_risks=["clarifier.gather"],
        dataset_cases=[_case("TC-001", "clarifier.gather", "stable")],
    )

    exit_code = main([str(tmp_path)])
    out = capsys.readouterr().out

    assert exit_code == 0
    assert "clarifier.gather: stable=1, candidate=0, total=1" in out
    assert "findings: none" in out


def test_linked_unit_test_is_separate_from_dataset_counts(tmp_path):
    _write_component(tmp_path, "order", metrics_risks=["order.truncated"], dataset_cases=[])
    metrics = tmp_path / "order/METRICS.md"
    metrics.write_text(metrics.read_text().replace("consequence", "[Unit test](test_truncated.py)"))
    test = metrics.with_name("test_truncated.py")
    for content in ("", "def test_something_else(): pass"):
        test.write_text(content)
        assert audit_metrics(tmp_path).findings
    test.write_text("def test_truncated(): assert 1")
    result = audit_metrics(tmp_path)
    assert not result.findings
    assert result.risks[0].total_cases == 0
    assert result.risks[0].unit_test == "test_truncated.py"
