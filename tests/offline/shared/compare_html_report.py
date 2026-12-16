"""HTML report for offline compare runs."""

from __future__ import annotations

import html
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from tests.offline.shared.html_report_data import dump_report_data


def render_compare_html_report(
    *,
    compare_json_path: Path,
    out_path: Path,
) -> Path:
    payload = json.loads(compare_json_path.read_text(encoding="utf-8"))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    base_dir = out_path.parent

    component = str(payload.get("component") or "unknown")
    ref = str(payload.get("ref") or "unknown")
    filters = payload.get("filters") or {}
    summary = payload.get("summary") or {}
    binary_ci = payload.get("binary_ci") or {}
    case_deltas = payload.get("case_deltas") or []
    selected_cases = payload.get("selected_cases") or []
    processed_cases = payload.get("processed_cases") or []
    paired_cases = [row for row in case_deltas if row.get("paired")]
    old_passed = sum(row.get("old_passed") is True for row in paired_cases)
    new_passed = sum(row.get("new_passed") is True for row in paired_cases)
    paired_count = len(paired_cases)

    compare_json_link = _link(compare_json_path, base_dir, "compare.json")
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    title = f"{component} Compare Report"
    verdict = str(binary_ci.get("verdict") or "unknown")
    mean = _format_number(_first_value(binary_ci, "mean", "mean_delta"))
    lo = _first_value(binary_ci, "lo", "ci_low")
    hi = _first_value(binary_ci, "hi", "ci_high")
    comparison_detail = [f"mean {mean}"] if mean != "-" else []
    if lo is not None and hi is not None:
        comparison_detail.append(f"CI [{_format_number(lo)}, {_format_number(hi)}]")
    comparison_detail_html = compare_json_link
    if comparison_detail:
        comparison_detail_html = f'{", ".join(comparison_detail)} · {compare_json_link}'
    pass_rate_old = _format_percent(old_passed, paired_count)
    pass_rate_new = _format_percent(new_passed, paired_count)
    delta_pp = _format_signed_percent_points(new_passed - old_passed, paired_count)
    filter_text = _format_filters(filters)
    old_metric_rates = _metric_pass_rate_html(
        title="Metric Pass Rate OLD",
        stats=_metric_pass_rates(case_deltas, "old_result"),
    )
    new_metric_rates = _metric_pass_rate_html(
        title="Metric Pass Rate NEW",
        stats=_metric_pass_rates(case_deltas, "new_result"),
    )
    report_json = dump_report_data(
        {
            "rows": case_deltas,
            "risks": _unique_values(case_deltas, "risk_id"),
            "statuses": _unique_values(case_deltas, "case_status"),
            "metrics": _unique_failed_metrics(case_deltas),
        }
    )
    stable_cases = html.escape(str(summary.get("stable_cases", 0)))
    regressions = html.escape(str(summary.get("regressions", 0)))
    improvements = html.escape(str(summary.get("improvements", 0)))
    unchanged_failures = html.escape(str(summary.get("unchanged_failures", 0)))

    html_text = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>
    :root {{
      --bg: #f7f7f5; --panel: #fff; --text: #1f2328; --muted: #687076;
      --line: #d9dee3; --ok: #16794c; --fail: #b42318; --warn: #a15c00;
      --accent: #235789; --soft: #f2f4f5;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: var(--bg); color: var(--text); font: 14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    header {{ padding: 22px 32px 16px; border-bottom: 1px solid var(--line); background: var(--panel); position: sticky; top: 0; z-index: 3; }}
    h1 {{ margin: 0 0 4px; font-size: 24px; }}
    h2 {{ margin: 0 0 12px; font-size: 18px; }}
    main {{ padding: 24px 32px 48px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; }}
    .grid.two {{ grid-template-columns: repeat(2, minmax(0, 1fr)); margin-top: 16px; }}
    .card {{ background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 16px; }}
    .big-metric {{ font-size: 30px; font-weight: 750; font-variant-numeric: tabular-nums; }}
    .muted {{ color: var(--muted); font-size: 12px; }}
    .bar-row {{ display: grid; grid-template-columns: minmax(180px, 260px) 1fr 120px; gap: 8px; align-items: center; margin: 7px 0; }}
    .bar-track {{ height: 8px; border-radius: 4px; background: #edf0f2; overflow: hidden; }}
    .bar-fill {{ height: 100%; background: var(--accent); }}
    .bar-fill.bad {{ background: var(--fail); }}
    .bar-value {{ text-align: right; font-variant-numeric: tabular-nums; color: var(--muted); }}
    .controls {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 16px 0; }}
    button {{ appearance: none; border: 1px solid var(--line); background: var(--panel); border-radius: 6px; padding: 8px 10px; cursor: pointer; color: var(--text); }}
    button.active {{ border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }}
    input, select {{ min-width: 200px; border: 1px solid var(--line); border-radius: 6px; padding: 9px 10px; font: inherit; background: var(--panel); }}
    table {{ width: 100%; border-collapse: collapse; }}
    table.cases {{ background: var(--panel); border: 1px solid var(--line); }}
    .cases th, .cases td {{ vertical-align: top; border-top: 1px solid var(--line); padding: 10px; text-align: left; }}
    .cases th {{ position: sticky; top: 78px; background: #fbfbfa; z-index: 2; }}
    .case-id {{ font-weight: 750; }}
    .status.ok {{ color: var(--ok); font-weight: 750; }}
    .status.fail {{ color: var(--fail); font-weight: 750; }}
    .status.warn {{ color: var(--warn); font-weight: 750; }}
    .pill {{ display: inline-block; border: 1px solid var(--line); border-radius: 999px; padding: 2px 8px; background: #fbfbfa; margin: 0 4px 4px 0; white-space: nowrap; font-size: 12px; }}
    .pill.fail {{ border-color: #f1c7c3; background: #fff5f4; color: var(--fail); }}
    .pill.ok {{ border-color: #c5e3d3; background: #f2fbf6; color: var(--ok); }}
    .pill.warn {{ border-color: #f1d6a3; background: #fff7eb; color: var(--warn); }}
    .text-cell {{ min-width: 280px; max-width: 560px; }}
    pre {{ white-space: pre-wrap; margin: 6px 0 0; max-width: 680px; max-height: 340px; overflow: auto; background: var(--soft); border: 1px solid var(--line); padding: 8px; border-radius: 6px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }}
    details {{ margin-top: 8px; }}
    summary {{ cursor: pointer; color: var(--accent); }}
    .hidden {{ display: none; }}
    .note {{ margin: 0 0 12px; max-width: 980px; color: var(--muted); }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    @media (max-width: 1100px) {{ .grid, .grid.two {{ grid-template-columns: 1fr; }} .bar-row {{ grid-template-columns: 1fr; }} .bar-value {{ text-align: left; }} .cases th {{ top: 120px; }} }}
  </style>
</head>
<body>
  <header>
    <h1>{html.escape(title)}</h1>
    <div class="muted">Component: {html.escape(component)} · Ref: {html.escape(ref)} · Filters: {html.escape(filter_text)} · Generated: {html.escape(generated_at)}</div>
  </header>
  <main>
    <section class="grid">
      <section class="card">
        <h2>Bootstrap</h2>
        <div class="big-metric">{html.escape(verdict)}</div>
        <div class="muted">{comparison_detail_html}</div>
      </section>
      <section class="card">
        <h2>Old</h2>
        <div class="big-metric">{pass_rate_old}</div>
        <div class="muted">pass rate · {old_passed}/{paired_count}</div>
      </section>
      <section class="card">
        <h2>New</h2>
        <div class="big-metric">{pass_rate_new}</div>
        <div class="muted">pass rate · {new_passed}/{paired_count}</div>
      </section>
      <section class="card">
        <h2>Delta</h2>
        <div class="big-metric">{delta_pp}</div>
        <div class="muted">pass-rate delta</div>
      </section>
      <section class="card">
        <h2>Cases</h2>
        <div class="big-metric">{len(processed_cases)}/{len(selected_cases)}</div>
        <div class="muted">processed / selected · stable {stable_cases}</div>
      </section>
      <section class="card">
        <h2>Changes</h2>
        <div class="big-metric">{regressions} / {improvements}</div>
        <div class="muted">regressions / improvements · unchanged failures {unchanged_failures}</div>
      </section>
    </section>

    <section class="grid two">
      {old_metric_rates}
      {new_metric_rates}
    </section>

    <section class="card" style="margin-top:16px">
      <h2>Cases</h2>
      <p class="note">Filters run in your browser. Expand a case to inspect its input, expected result, context and both outputs.</p>
      <div class="controls">
        <button data-filter="all" class="active">All <strong>{len(case_deltas)}</strong></button>
        <button data-filter="regression">Regressions <strong>{regressions}</strong></button>
        <button data-filter="improvement">Improvements <strong>{improvements}</strong></button>
        <button data-filter="unchanged">Unchanged <strong>{_count_delta(case_deltas, 0)}</strong></button>
        <select id="riskFilter"></select>
        <select id="statusFilter"></select>
        <select id="metricFilter"></select>
        <input id="search" placeholder="Search id, text, risk, expected, result..." />
      </div>
      <table class="cases">
        <thead>
          <tr>
            <th style="width:110px">Case</th>
            <th style="width:110px">Delta</th>
            <th style="width:160px">Old → New</th>
            <th style="width:240px">Risk / Expected</th>
            <th>Dialog</th>
            <th>Old / New result</th>
            <th style="width:260px">Failed metrics</th>
          </tr>
        </thead>
        <tbody id="caseRows"></tbody>
      </table>
    </section>
  </main>
<script type="application/json" id="reportData">{report_json}</script>
<script>
const {{rows, risks, statuses, metrics}} =
  JSON.parse(document.getElementById('reportData').textContent);
let deltaFilter = 'all';

function esc(s) {{
  return String(s ?? '').replace(/[&<>"']/g, ch => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[ch]));
}}
function pill(text, cls='') {{ return `<span class="pill ${{cls}}">${{esc(text)}}</span>`; }}
function boolLabel(v) {{ return v === true ? 'PASS' : (v === false ? 'FAIL' : '—'); }}
function boolCls(v) {{ return v === true ? 'ok' : (v === false ? 'fail' : 'warn'); }}
function deltaName(r) {{
  if (r.delta === -1) return 'regression';
  if (r.delta === 1) return 'improvement';
  if (r.delta === 0) return 'unchanged';
  return 'unpaired';
}}
function dialogHtml(d) {{
  if (!d || !d.length) return '<span class="muted">empty</span>';
  return '<pre>' + esc(d.map(t => `${{(t.role || '').toUpperCase()}}: ${{t.content || t.text || ''}}`).join('\\n')) + '</pre>';
}}
function responseText(result) {{
  if (!result) return '';
  return result.response_text || result.actual_response || '';
}}
function failedMetrics(r) {{
  const values = new Set([...(r.old_failed_metrics || []), ...(r.new_failed_metrics || [])]);
  return Array.from(values).sort();
}}
function failedPills(items, cls='fail') {{
  return items && items.length ? items.map(m => pill(m, cls)).join('') : pill('none', 'ok');
}}
function optionHtml(values, allLabel) {{
  return [`<option value="all">${{esc(allLabel)}}</option>`].concat(values.map(v => `<option value="${{esc(v)}}">${{esc(v)}}</option>`)).join('');
}}
function rowHtml(r) {{
  const delta = deltaName(r);
  const deltaCls = delta === 'regression' ? 'fail' : (delta === 'improvement' ? 'ok' : '');
  const oldResponse = responseText(r.old_result);
  const newResponse = responseText(r.new_result);
  return `<tr data-delta="${{esc(delta)}}" data-risk="${{esc(r.risk_id || '')}}" data-status="${{esc(r.case_status || '')}}" data-metrics="${{esc(failedMetrics(r).join(' '))}}" data-search="${{esc(JSON.stringify(r).toLowerCase())}}">
    <td>
      <div class="case-id">${{esc(r.case_id)}}</div>
      <div class="muted">${{esc(r.case_type || '')}} · ${{esc(r.case_status || '')}}</div>
    </td>
    <td><span class="status ${{deltaCls || 'warn'}}">${{esc(delta)}}</span></td>
    <td>
      ${{pill('old ' + boolLabel(r.old_passed), boolCls(r.old_passed))}}
      ${{pill('new ' + boolLabel(r.new_passed), boolCls(r.new_passed))}}
    </td>
    <td>
      <div>${{pill(r.risk_id || '(none)')}}</div>
      <details><summary>Expected</summary><pre>${{esc(JSON.stringify(r.expected || {{}}, null, 2))}}</pre></details>
    </td>
    <td class="text-cell">
      <pre>${{esc(r.last_user || '')}}</pre>
      <details><summary>Full dialog</summary>${{dialogHtml(r.conversation)}}</details>
      ${{(r.context ?? r.ad_context) ? `<details><summary>Case context</summary><pre>${{esc(r.context ?? r.ad_context)}}</pre></details>` : ''}}
    </td>
    <td class="text-cell">
      <details open><summary>Old response</summary><pre>${{esc(oldResponse || '(empty)')}}</pre></details>
      <details open><summary>New response</summary><pre>${{esc(newResponse || '(empty)')}}</pre></details>
      <details><summary>Old result JSON</summary><pre>${{esc(JSON.stringify(r.old_result || {{}}, null, 2))}}</pre></details>
      <details><summary>New result JSON</summary><pre>${{esc(JSON.stringify(r.new_result || {{}}, null, 2))}}</pre></details>
    </td>
    <td>
      <div class="muted">old</div>${{failedPills(r.old_failed_metrics || [])}}
      <div class="muted" style="margin-top:8px">new</div>${{failedPills(r.new_failed_metrics || [])}}
    </td>
  </tr>`;
}}
function applyFilters() {{
  const q = document.getElementById('search').value.trim().toLowerCase();
  const risk = document.getElementById('riskFilter').value;
  const status = document.getElementById('statusFilter').value;
  const metric = document.getElementById('metricFilter').value;
  const tbody = document.getElementById('caseRows');
  tbody.innerHTML = rows.map(rowHtml).join('');
  for (const tr of tbody.querySelectorAll('tr')) {{
    const okDelta = deltaFilter === 'all' || tr.dataset.delta === deltaFilter;
    const okRisk = risk === 'all' || tr.dataset.risk === risk;
    const okStatus = status === 'all' || tr.dataset.status === status;
    const okMetric = metric === 'all' || tr.dataset.metrics.split(' ').includes(metric);
    const okSearch = !q || tr.dataset.search.includes(q);
    tr.classList.toggle('hidden', !(okDelta && okRisk && okStatus && okMetric && okSearch));
  }}
}}
document.getElementById('riskFilter').innerHTML = optionHtml(risks, 'All risks');
document.getElementById('statusFilter').innerHTML = optionHtml(statuses, 'All statuses');
document.getElementById('metricFilter').innerHTML = optionHtml(metrics, 'All failed metrics');
document.querySelectorAll('button[data-filter]').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('button[data-filter]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    deltaFilter = btn.dataset.filter;
    applyFilters();
  }});
}});
document.getElementById('search').addEventListener('input', applyFilters);
document.getElementById('riskFilter').addEventListener('change', applyFilters);
document.getElementById('statusFilter').addEventListener('change', applyFilters);
document.getElementById('metricFilter').addEventListener('change', applyFilters);
applyFilters();
</script>
</body></html>
"""
    out_path.write_text(html_text, encoding="utf-8")
    return out_path


def _unique_values(rows: list[Mapping[str, Any]], key: str) -> list[str]:
    return sorted({str(row.get(key) or "") for row in rows if row.get(key)})


def _unique_failed_metrics(rows: list[Mapping[str, Any]]) -> list[str]:
    values: set[str] = set()
    for row in rows:
        values.update(str(item) for item in row.get("old_failed_metrics") or [])
        values.update(str(item) for item in row.get("new_failed_metrics") or [])
    return sorted(values)


def _count_delta(rows: list[Mapping[str, Any]], delta: int) -> int:
    return sum(row.get("delta") == delta for row in rows)


def _metric_pass_rates(
    rows: list[Mapping[str, Any]],
    result_key: str,
) -> list[dict[str, int | str]]:
    metric_names = sorted(
        {key for row in rows for key in _result_metric_values(row.get(result_key)).keys()}
    )
    stats: list[dict[str, int | str]] = []
    for metric_name in metric_names:
        passed = 0
        applicable = 0
        for row in rows:
            value = _result_metric_values(row.get(result_key)).get(metric_name)
            if value is None:
                continue
            applicable += 1
            if value is True:
                passed += 1
        stats.append({"name": metric_name, "passed": passed, "applicable": applicable})
    return stats


def _result_metric_values(result: Any) -> dict[str, Any]:
    if not isinstance(result, Mapping):
        return {}
    return {key: value for key, value in result.items() if key.endswith("_passed")}


def _metric_pass_rate_html(
    *,
    title: str,
    stats: list[dict[str, int | str]],
) -> str:
    if not stats:
        rows = '<div class="muted">No metric data</div>'
    else:
        rows = "".join(
            _metric_bar_row(
                label=str(item["name"]),
                passed=int(item["passed"]),
                applicable=int(item["applicable"]),
            )
            for item in stats
        )
    return f"""
      <section class="card">
        <h2>{html.escape(title)}</h2>
        {rows}
      </section>"""


def _metric_bar_row(
    *,
    label: str,
    passed: int,
    applicable: int,
) -> str:
    pct = (passed / applicable * 100) if applicable > 0 else 0.0
    bad = " bad" if applicable > 0 and pct < 80 else ""
    return f"""
        <div class="bar-row">
          <div class="bar-label">{html.escape(label)}</div>
          <div class="bar-track"><div class="bar-fill{bad}" style="width:{pct:.1f}%"></div></div>
          <div class="bar-value">{passed}/{applicable} ({pct:.1f}%)</div>
        </div>"""


def _format_filters(filters: Any) -> str:
    if not isinstance(filters, Mapping) or not filters:
        return "none"
    parts = []
    for key, value in sorted(filters.items()):
        if isinstance(value, list):
            parts.append(f"{key}={','.join(str(item) for item in value)}")
        else:
            parts.append(f"{key}={value}")
    return "; ".join(parts)


def _format_number(value: Any) -> str:
    if isinstance(value, int | float):
        return f"{value:.3f}"
    return "-"


def _format_percent(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return "-"
    return f"{numerator / denominator * 100:.1f}%"


def _format_signed_percent_points(delta: int, denominator: int) -> str:
    if denominator == 0:
        return "-"
    return f"{delta / denominator * 100:+.1f} pp"


def _first_value(data: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in data:
            return data[key]
    return None


def _link(path: Path, base_dir: Path, label: str) -> str:
    try:
        href = os.path.relpath(path, base_dir)
    except ValueError:
        href = str(path)
    return f'<a href="{html.escape(href)}">{html.escape(label)}</a>'
