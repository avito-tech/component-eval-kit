from pathlib import Path

import pytest
import yaml

from tests.offline.dataset_lint import has_errors, lint_dataset, lint_datasets, main
from tests.offline.shared.dataset_utils import load_dataset


def _valid_case(**overrides):
    case = {
        "case_id": "TC-001",
        "component": "clarifier",
        "risk_id": "clarifier.gather",
        "case_status": "stable",
        "reason": "Stable regression case with reviewed expected behavior.",
        "expected": {"expected_action": "continue"},
    }
    case.update(overrides)
    return case


def _write_dataset(tmp_path: Path, component: str, cases: list[dict], *, threshold=0.8) -> Path:
    dataset_dir = tmp_path / component
    dataset_dir.mkdir(exist_ok=True)
    dataset_path = dataset_dir / "dataset.yaml"
    dataset_path.write_text(
        yaml.safe_dump(
            {"pass_threshold": threshold, "test_cases": cases},
            allow_unicode=True,
            sort_keys=False,
        )
    )
    return dataset_path


def _write_metrics(tmp_path: Path, component: str, risk_ids: list[str]) -> Path:
    component_dir = tmp_path / component
    component_dir.mkdir(exist_ok=True)
    metrics_path = component_dir / "METRICS.md"
    metrics_path.write_text(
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
                    for risk_id in risk_ids
                ],
            ]
        )
    )
    return metrics_path


def _codes(path: Path) -> set[str]:
    return {finding.code for finding in lint_dataset(path)}


def _fields(path: Path) -> set[str]:
    return {finding.field for finding in lint_dataset(path)}


def test_lint_dataset_accepts_valid_case_without_source(tmp_path):
    dataset_path = _write_dataset(tmp_path, "clarifier", [_valid_case()])

    findings = lint_dataset(dataset_path)

    assert findings == []
    assert not has_errors(findings)


def test_lint_dataset_rejects_legacy_id_and_type(tmp_path):
    dataset_path = _write_dataset(
        tmp_path,
        "clarifier",
        [_valid_case(id="TC-legacy", type="stable")],
    )

    findings = lint_dataset(dataset_path)

    assert has_errors(findings)
    assert _codes(dataset_path) == {"legacy_field_not_allowed"}
    assert _fields(dataset_path) == {"id", "type"}


@pytest.mark.parametrize(
    ("field", "expected_code"),
    [
        ("risk_id", "missing_required_field"),
        ("reason", "missing_required_field"),
    ],
)
def test_lint_dataset_rejects_missing_required_fields(tmp_path, field, expected_code):
    case = _valid_case()
    case.pop(field)
    dataset_path = _write_dataset(tmp_path, "clarifier", [case])

    findings = lint_dataset(dataset_path)

    assert has_errors(findings)
    assert expected_code in _codes(dataset_path)
    assert field in _fields(dataset_path)


def test_lint_dataset_rejects_invalid_case_status(tmp_path):
    dataset_path = _write_dataset(
        tmp_path,
        "clarifier",
        [_valid_case(case_status="rotating")],
    )

    findings = lint_dataset(dataset_path)

    assert has_errors(findings)
    assert "invalid_case_status" in _codes(dataset_path)
    assert "case_status" in _fields(dataset_path)


def test_lint_dataset_rejects_duplicate_case_id(tmp_path):
    dataset_path = _write_dataset(
        tmp_path,
        "clarifier",
        [
            _valid_case(case_id="TC-001"),
            _valid_case(case_id="TC-001", reason="Another reviewed expected behavior."),
        ],
    )

    findings = lint_dataset(dataset_path)

    assert has_errors(findings)
    assert "duplicate_case_id" in _codes(dataset_path)


def test_lint_dataset_rejects_component_mismatch(tmp_path):
    dataset_path = _write_dataset(
        tmp_path,
        "clarifier",
        [_valid_case(component="info_agent", risk_id="info_agent.answer_property")],
    )

    findings = lint_dataset(dataset_path)

    assert has_errors(findings)
    assert "component_mismatch" in _codes(dataset_path)


def test_lint_dataset_rejects_risk_namespace_mismatch(tmp_path):
    dataset_path = _write_dataset(
        tmp_path,
        "clarifier",
        [_valid_case(risk_id="info_agent.answer_property")],
    )

    findings = lint_dataset(dataset_path)

    assert has_errors(findings)
    assert "risk_namespace_mismatch" in _codes(dataset_path)


def test_lint_dataset_rejects_unknown_risk_id_when_metrics_exist(tmp_path):
    _write_metrics(tmp_path, "clarifier", ["clarifier.gather"])
    dataset_path = _write_dataset(
        tmp_path,
        "clarifier",
        [_valid_case(risk_id="clarifier.unknown")],
    )

    findings = lint_dataset(dataset_path)

    assert has_errors(findings)
    assert "unknown_risk_id" in _codes(dataset_path)
    assert "risk_id" in _fields(dataset_path)


def test_lint_dataset_validates_source_when_present(tmp_path):
    dataset_path = _write_dataset(
        tmp_path,
        "clarifier",
        [_valid_case(source={"trace_id": "trace-without-type"})],
    )

    findings = lint_dataset(dataset_path)

    assert has_errors(findings)
    assert "invalid_source" in _codes(dataset_path)
    assert "source.type" in _fields(dataset_path)


def test_lint_datasets_combines_multiple_paths(tmp_path):
    valid = _write_dataset(tmp_path, "clarifier", [_valid_case()])
    invalid = _write_dataset(
        tmp_path,
        "info_agent",
        [
            _valid_case(
                case_id="TC-002",
                component="info_agent",
                risk_id="info_agent.answer_property",
                case_status="archived",
            )
        ],
    )

    findings = lint_datasets([valid, invalid])

    assert has_errors(findings)
    assert "invalid_case_status" in {finding.code for finding in findings}


def test_main_prints_json_and_returns_non_zero_for_errors(tmp_path, capsys):
    dataset_path = _write_dataset(
        tmp_path,
        "clarifier",
        [_valid_case(id="TC-legacy")],
    )

    exit_code = main([str(dataset_path), "--json"])
    out = capsys.readouterr().out

    assert exit_code == 1
    assert '"code": "legacy_field_not_allowed"' in out
    assert '"severity": "error"' in out
    assert '"component": "clarifier"' in out
    assert '"dataset_path":' in out
    assert '"case_id": "TC-001"' in out
    assert '"field": "id"' in out


def test_main_returns_zero_for_valid_dataset(tmp_path, capsys):
    dataset_path = _write_dataset(tmp_path, "clarifier", [_valid_case()])

    exit_code = main([str(dataset_path)])
    out = capsys.readouterr().out

    assert exit_code == 0
    assert out.strip() == "dataset lint: OK"


@pytest.mark.parametrize("threshold", [False, True, None, "invalid", "0.75", -0.1, 1.1, float("nan")])
def test_dataset_rejects_invalid_pass_threshold(tmp_path, threshold):
    path = _write_dataset(tmp_path, "clarifier", [_valid_case()], threshold=threshold)
    assert "invalid_pass_threshold" in _codes(path)
    with pytest.raises(ValueError, match="pass_threshold"):
        load_dataset(path)


@pytest.mark.parametrize("threshold", [0, 0.75, 1])
def test_dataset_accepts_numeric_pass_threshold(tmp_path, threshold):
    path = _write_dataset(tmp_path, "clarifier", [_valid_case()], threshold=threshold)
    assert not has_errors(lint_dataset(path))
    assert load_dataset(path)[1] == threshold
