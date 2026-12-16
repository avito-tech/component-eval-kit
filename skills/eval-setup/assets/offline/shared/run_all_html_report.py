"""HTML summary of an offline eval run across components."""

from __future__ import annotations

import html
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence


def _get(obj: Any, attr: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(attr, default)
    return getattr(obj, attr, default)


def _component_name(run: Any) -> str:
    component = _get(run, "component")
    return str(getattr(component, "name", component))


def _link(path: Path | None, base_dir: Path, label: str) -> str:
    if path is None:
        return ""
    try:
        href = os.path.relpath(path, base_dir)
    except ValueError:
        href = str(path)
    return f'<a href="{html.escape(href)}">{html.escape(label)}</a>'


def _format_percent(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.1f}%"


def _format_error_types(summary: dict[str, Any] | None) -> str:
    if not summary:
        return "-"
    error_types = summary.get("infra_error_types") or {}
    if not error_types:
        return "-"
    return ", ".join(f"{key}={value}" for key, value in sorted(error_types.items()))


def _format_processed(summary: dict[str, Any] | None, results_count: int) -> str:
    if not summary:
        return str(results_count)
    processed = summary.get("processed")
    total = summary.get("total")
    if processed is None:
        return str(results_count)
    if total is None:
        return str(processed)
    return f"{processed}/{total}"


def render_run_all_html_report(
    *,
    runs: Sequence[Any],
    out_path: Path,
    diagnostics_path: Path | None = None,
) -> None:
    """Save the run_all summary alongside the component reports."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    base_dir = out_path.parent

    rows = []
    total_infra_cases = 0
    completed_components = 0
    for run in runs:
        name = _component_name(run)
        component = _get(run, "component")
        error = _get(run, "error")
        summary = _get(run, "summary")
        results_count = _get(run, "results_count", 0)
        pass_rate = _get(run, "pass_rate")
        json_path = _get(run, "json_path") or getattr(component, "report_path", None)
        html_path = _get(run, "html_path") or getattr(component, "html_report_path", None)
        infra_cases = (summary or {}).get("infra_failed_cases") or 0
        valid = (summary or {}).get("valid")
        if valid is None and not error:
            valid = True
        partial = (summary or {}).get("partial")
        if partial is None:
            partial = False
        total_infra_cases += infra_cases
        if not error:
            completed_components += 1

        status = "error" if error else "ok"
        top_cases = ", ".join((summary or {}).get("top_llm_call_cases") or []) or "-"
        reports = " · ".join(
            link
            for link in (
                _link(json_path, base_dir, "JSON") if json_path else "",
                _link(html_path, base_dir, "HTML") if html_path else "",
            )
            if link
        )
        error_text = str(error)[:180] if error else ""

        rows.append(
            "<tr>"
            f"<td><strong>{html.escape(name)}</strong></td>"
            f"<td><span class='status {status}'>{html.escape(status)}</span></td>"
            f"<td>{html.escape(_format_percent(pass_rate))}</td>"
            f"<td>{html.escape(_format_processed(summary, results_count))}</td>"
            f"<td>{html.escape(str(valid))}</td>"
            f"<td>{html.escape(str(partial))}</td>"
            f"<td>{infra_cases}</td>"
            f"<td>{html.escape(_format_error_types(summary))}</td>"
            f"<td>{html.escape(top_cases)}</td>"
            f"<td>{reports}</td>"
            f"<td>{html.escape(error_text)}</td>"
            "</tr>"
        )

    diagnostics_link = (
        _link(diagnostics_path, base_dir, "eval_run_diagnostics.jsonl")
        if diagnostics_path is not None
        else "-"
    )

    html_text = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Offline Eval Run All Report</title>
  <style>
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: #202124;
      background: #f6f7f9;
    }}
    main {{
      max-width: 1280px;
      margin: 0 auto;
      padding: 32px 24px 48px;
    }}
    h1 {{
      margin: 0 0 8px;
      font-size: 28px;
      font-weight: 700;
    }}
    .muted {{
      color: #68707d;
      font-size: 14px;
    }}
    .summary {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
      margin: 24px 0;
    }}
    .card {{
      background: #fff;
      border: 1px solid #e1e5ea;
      border-radius: 8px;
      padding: 16px;
    }}
    .metric {{
      font-size: 26px;
      font-weight: 700;
      margin-bottom: 4px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      background: #fff;
      border: 1px solid #e1e5ea;
      border-radius: 8px;
      overflow: hidden;
    }}
    th, td {{
      padding: 10px 12px;
      border-bottom: 1px solid #edf0f3;
      text-align: left;
      vertical-align: top;
      font-size: 14px;
    }}
    th {{
      background: #fafbfc;
      color: #555e6d;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: .04em;
    }}
    tr:last-child td {{
      border-bottom: 0;
    }}
    a {{
      color: #1a73e8;
      text-decoration: none;
    }}
    a:hover {{
      text-decoration: underline;
    }}
    .status {{
      display: inline-block;
      min-width: 42px;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      text-align: center;
    }}
    .status.ok {{
      background: #e7f4ea;
      color: #137333;
    }}
    .status.error {{
      background: #fce8e6;
      color: #a50e0e;
    }}
  </style>
</head>
<body>
<main>
  <h1>Offline Eval Run All Report</h1>
  <div class="muted">Generated {html.escape(generated_at)}</div>
  <section class="summary">
    <div class="card">
      <div class="metric">{completed_components}/{len(runs)}</div>
      <div class="muted">components completed without exceptions</div>
    </div>
    <div class="card">
      <div class="metric">{total_infra_cases}</div>
      <div class="muted">cases with infrastructure errors</div>
    </div>
    <div class="card">
      <div class="metric">JSONL</div>
      <div class="muted">{diagnostics_link}</div>
    </div>
  </section>
  <table>
    <thead>
      <tr>
        <th>Component</th>
        <th>Status</th>
        <th>Pass rate</th>
        <th>Cases</th>
        <th>Valid</th>
        <th>Partial</th>
        <th>Infra cases</th>
        <th>Infra errors</th>
        <th>Top LLM calls</th>
        <th>Reports</th>
        <th>Error</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows)}
    </tbody>
  </table>
</main>
</body>
</html>
"""
    out_path.write_text(html_text, encoding="utf-8")
