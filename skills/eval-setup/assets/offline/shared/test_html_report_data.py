import json
from html.parser import HTMLParser

import yaml

from tests.offline.shared.compare_html_report import render_compare_html_report
from tests.offline.shared.html_report import render_report


class ReportDataParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.collecting = False
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            attrs = dict(attrs)
            self.collecting = (
                attrs.get("type") == "application/json" and attrs.get("id") == "reportData"
            )

    def handle_endtag(self, tag):
        if tag == "script":
            self.collecting = False

    def handle_data(self, data):
        if self.collecting:
            self.chunks.append(data)


def report_data(html):
    parser = ReportDataParser()
    parser.feed(html)
    encoded = "".join(parser.chunks)
    assert all(char not in encoded for char in "<>&")
    return json.loads(encoded)


def test_eval_report_preserves_text_and_placeholder_names(tmp_path):
    message = 'Pizza < 15 minutes & drink > "lemonade" 🍕 __METRIC_KEYS_JSON__ __REPORT_JSON__'
    eval_path = tmp_path / "eval.json"
    eval_path.write_text(json.dumps([{"test_case_id": "PIZZA-001", "response_text": message}]))
    dataset_path = tmp_path / "dataset.yaml"
    dataset_path.write_text(
        yaml.safe_dump(
            {
                "test_cases": [
                    {
                        "case_id": "PIZZA-001",
                        "conversation": [{"role": "user", "content": message}],
                    }
                ]
            }
        )
    )
    out_path = tmp_path / "eval.html"
    render_report(
        name="pizza",
        title="Pizza __TOTAL__",
        metric_labels={"size_passed": "Size < 30 cm"},
        eval_json_path=eval_path,
        dataset_path=dataset_path,
        out_path=out_path,
    )
    html = out_path.read_text(encoding="utf-8")
    data = report_data(html)
    assert "threshold 100%" in html
    assert '<html lang="en">' in html
    assert "<title>Pizza __TOTAL__</title>" in html
    assert data["rows"][0]["response_text"] == message
    assert data["rows"][0]["_last_user"] == message
    assert data["metricLabels"] == {"size_passed": "Size < 30 cm"}


def test_compare_report_embeds_data_and_omits_missing_interval(tmp_path):
    case = {
        "case_id": "PIZZA-001",
        "case_status": "candidate",
        "risk_id": "order.size",
        "last_user": "Pizza < 30 cm & drink",
        "paired": True,
        "old_passed": False,
        "new_passed": True,
        "old_failed_metrics": ["size_passed"],
    }
    compare_path = tmp_path / "compare.json"
    compare_path.write_text(
        json.dumps(
            {
                "component": "pizza",
                "binary_ci": {
                    "verdict": "INSUFFICIENT DATA",
                    "mean": 1.0,
                    "lo": None,
                    "hi": None,
                },
                "case_deltas": [case],
            }
        )
    )
    out_path = tmp_path / "compare.html"
    render_compare_html_report(compare_json_path=compare_path, out_path=out_path)
    html = out_path.read_text(encoding="utf-8")
    data = report_data(html)
    assert "INSUFFICIENT DATA" in html
    assert "mean 1.000" in html
    assert "CI [" not in html
    assert data == {
        "rows": [case],
        "risks": ["order.size"],
        "statuses": ["candidate"],
        "metrics": ["size_passed"],
    }
