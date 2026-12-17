"""Render an interactive offline eval report for one component.

The report summarizes pass rates, failures, metrics and case types. It also
provides a filterable table of results. Example usage in a component module:

    from tests.offline.shared.html_report import render_report

    render_report(
        name="pizza_cart",
        title="Pizza cart checks",
        metric_labels={
            "size_passed": "Pizza size",
            "quantity_passed": "Item count",
        },
        eval_json_path=Path(...),
        dataset_path=Path(...),
        out_path=Path(...),
        dialog_key="conversation",
        target_field="expected.size",
    )
"""

from __future__ import annotations

import html as html_lib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import yaml

from tests.offline.shared.case_schema import get_case_id
from tests.offline.shared.dataset_utils import dataset_pass_threshold
from tests.offline.shared.html_report_data import dump_report_data


def _passed(case: dict, metric_keys: list[str]) -> bool:
    """Fail if any listed metric is explicitly false."""
    for m in metric_keys:
        v = case.get(m)
        if v is False:
            return False
    return True


def _get_nested(d: dict, key: str, default=None):
    """Look up a dotted path such as 'expected.next_question_topic'."""
    cur: Any = d
    for part in key.split("."):
        if not isinstance(cur, dict):
            return default
        cur = cur.get(part)
        if cur is None:
            return default
    return cur


def _bar_row(
    label: str,
    value: int,
    total: int,
    bad_if_below: float = 0.8,
    title: str = "",
) -> str:
    pct = (value / total * 100) if total > 0 else 0
    bad = " bad" if pct < bad_if_below * 100 else ""
    label_esc = html_lib.escape(str(label))
    title_attr = f' title="{html_lib.escape(title)}"' if title else ""
    return f"""
      <div class="bar-row"{title_attr}>
        <div class="bar-label">{label_esc}</div>
        <div class="bar-track"><div class="bar-fill{bad}" style="width:{pct:.1f}%"></div></div>
        <div class="bar-value">{value}/{total} ({pct:.1f}%)</div>
      </div>"""


def render_report(
    *,
    name: str,
    title: str,
    metric_labels: dict[str, str],
    eval_json_path: Path,
    dataset_path: Path,
    out_path: Path,
    dialog_key: str = "conversation",
    target_field: str | None = None,
    description_html: str = "",
    metric_descriptions: dict[str, str] | None = None,
    actual_call_fields: dict[str, str] | None = None,
    actual_field_renderer: Callable[[dict], str] | None = None,
) -> None:
    """Write an HTML report using the evaluated cases and their dataset.

    Supply the component name, display title and a mapping from metric keys
    to display labels. The evaluator JSON must contain a list of case records.
    dialog_key selects the turn list. A dotted target_field adds grouping
    by an expected value, such as expected.next_question_topic.

    description_html overrides the default metric table. metric_descriptions
    provides table entries and chart tooltips. actual_call_fields maps result
    keys to labels for the expected and actual values. The default supports
    transfer_calls. actual_field_renderer can render custom HTML in place
    of response_text.
    """
    metric_keys = list(metric_labels.keys())
    metric_descriptions = metric_descriptions or {}
    eval_cases = json.loads(eval_json_path.read_text())
    dataset = yaml.safe_load(dataset_path.read_text())
    pass_threshold = dataset_pass_threshold(dataset)
    by_id = {get_case_id(c): c for c in dataset.get("test_cases", [])}

    enriched: list[dict] = []
    for case in eval_cases:
        ds = by_id.get(case["test_case_id"], {})
        dialog = ds.get(dialog_key, [])
        last_user = ""
        for msg in reversed(dialog):
            if msg.get("role") in ("user", "buyer"):
                last_user = msg.get("content", "") or msg.get("text", "")
                break
        expected_target_value = _get_nested(ds, target_field) if target_field else None
        passed = _passed(case, metric_keys)
        failed_metrics = [m for m in metric_keys if case.get(m) is False]
        enriched.append(
            {
                **case,
                "_expected_target": expected_target_value,
                "_dataset_type": ds.get("case_status", ""),
                "_dialog": dialog,
                "_last_user": last_user,
                "_expected_full": ds.get("expected", {}),
                "_flag_review": ds.get("_flag_review", False),
                "_passed": passed,
                "_failed_metrics": failed_metrics,
            }
        )

    total = len(enriched)
    passed_count = sum(1 for c in enriched if c["_passed"])
    failed_count = total - passed_count
    rate = passed_count / total * 100 if total else 0

    # Summary
    threshold_status = "" if rate / 100 >= pass_threshold else " · below threshold"
    summary_html = f"""
    <section class="card">
      <h2>Summary</h2>
      <div class="big-metric">{passed_count}/{total}</div>
      <div class="muted">pass rate {rate:.1f}% · failed {failed_count} · threshold {pass_threshold * 100:.0f}%{threshold_status}</div>
    </section>"""

    # Failure classes
    fc_counter: Counter[str] = Counter()
    for c in enriched:
        for m in c["_failed_metrics"]:
            fc_counter[metric_labels[m]] += 1
    fc_rows = (
        "".join(
            f"<tr><td>{html_lib.escape(label)}</td><td>{n}</td>"
            f"<td>{n / total * 100:.1f}%</td></tr>"
            for label, n in fc_counter.most_common()
        )
        or "<tr><td colspan='3' class='muted'>—</td></tr>"
    )
    failure_classes_html = f"""
    <section class="card">
      <h2>Failure Classes</h2>
      <table class="compact"><thead><tr><th>Check</th><th>Fails</th><th>Rate</th></tr></thead><tbody>{fc_rows}</tbody></table>
    </section>"""

    # Group by the target field or case type.
    split_field = "_expected_target" if target_field else "case_type"
    split_label = "Expected target" if target_field else "Case type"
    by_split: Counter[str] = Counter()
    pass_by_split: Counter[str] = Counter()
    for c in enriched:
        key = c.get(split_field) if split_field == "case_type" else c.get(split_field)
        key = key or "(none)"
        by_split[key] += 1
        if c["_passed"]:
            pass_by_split[key] += 1
    split_bars = "".join(
        _bar_row(k, pass_by_split.get(k, 0), by_split[k])
        for k in sorted(by_split, key=lambda x: -by_split[x])
    )
    dataset_split_html = f"""
    <section class="card">
      <h2>By {html_lib.escape(split_label)}</h2>
      <div class="muted">Cases grouped by dataset {html_lib.escape(split_label.lower())}.</div>
      {split_bars}
    </section>"""

    # Show metric descriptions as tooltips.
    metric_bars = []
    for m, label in metric_labels.items():
        applicable = sum(1 for c in enriched if c.get(m) is not None)
        ok = sum(1 for c in enriched if c.get(m) is True)
        metric_bars.append(_bar_row(label, ok, applicable, title=metric_descriptions.get(m, "")))
    metric_pass_html = f"""
    <section class="card">
      <h2>Metric Pass Rate</h2>
      <div class="muted">Hover over a bar to see the metric description.</div>
      {"".join(metric_bars)}
    </section>"""

    # Always include the case type breakdown.
    by_ct: Counter[str] = Counter()
    pass_by_ct: Counter[str] = Counter()
    for c in enriched:
        ct = c.get("case_type") or "(none)"
        by_ct[ct] += 1
        if c["_passed"]:
            pass_by_ct[ct] += 1
    ct_bars = "".join(
        _bar_row(ct, pass_by_ct.get(ct, 0), by_ct[ct])
        for ct in sorted(by_ct, key=lambda x: -by_ct[x])
    )
    case_type_html = f"""
    <section class="card">
      <h2>By Case Type</h2>
      <div class="muted">Cases grouped by dataset case_type.</div>
      {ct_bars}
    </section>"""

    # Target options
    target_counter: Counter[str] = Counter()
    for c in enriched:
        target_counter[c.get(split_field) or "(none)"] += 1
    target_options = ['<option value="all">All</option>']
    for t, n in sorted(target_counter.items()):
        target_options.append(
            f'<option value="{html_lib.escape(str(t))}">{html_lib.escape(str(t))} ({n})</option>'
        )

    # Metric options
    metric_fail_counts: Counter[str] = Counter()
    for c in enriched:
        for m in c["_failed_metrics"]:
            metric_fail_counts[m] += 1
    metric_options = ['<option value="all">All metrics</option>']
    for m_key, m_label in metric_labels.items():
        n = metric_fail_counts.get(m_key, 0)
        metric_options.append(
            f'<option value="{html_lib.escape(m_key)}">Failed: {html_lib.escape(m_label)} ({n})</option>'
        )

    # Build the default description from metric labels and descriptions.
    if not description_html:
        desc_rows = "".join(
            f"<tr><td><strong>{html_lib.escape(label)}</strong></td>"
            f"<td>{html_lib.escape(metric_descriptions.get(key, '—'))}</td></tr>"
            for key, label in metric_labels.items()
        )
        description_html = f"""
        <p class="note">This chart counts a case as failed if any listed metric is false.
        It ignores missing values and metrics set to null.</p>
        <h3>Metrics</h3>
        <table class="compact"><tbody>{desc_rows}</tbody></table>"""

    target_filter_label = "expected target" if target_field else "case_type"
    actual_call_fields = actual_call_fields or (
        {"transfer_calls": "transfer"} if target_field else {}
    )

    template_values = {
        "__TITLE__": html_lib.escape(title),
        "__SOURCE__": html_lib.escape(eval_json_path.name),
        "__DATASET_PATH__": html_lib.escape(str(dataset_path)),
        "__GENERATED__": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "__DESCRIPTION__": description_html,
        "__SUMMARY__": summary_html,
        "__FAILURE_CLASSES__": failure_classes_html,
        "__DATASET_SPLIT__": dataset_split_html,
        "__METRIC_PASS__": metric_pass_html,
        "__CASE_TYPE__": case_type_html,
        "__TOTAL__": str(total),
        "__FAILED__": str(failed_count),
        "__PASSED__": str(passed_count),
        "__TARGET_FILTER_LABEL__": html_lib.escape(target_filter_label),
        "__TARGET_OPTIONS__": "".join(target_options),
        "__METRIC_OPTIONS__": "".join(metric_options),
        "__REPORT_JSON__": dump_report_data(
            {
                "rows": enriched,
                "metricLabels": metric_labels,
                "metrics": metric_keys,
                "actualFields": actual_call_fields,
                "hasTarget": bool(target_field),
            }
        ),
    }
    html_out = re.sub(r"__[A-Z_]+__", lambda match: template_values[match[0]], PAGE_TEMPLATE)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_out, encoding="utf-8")
    print(f"Written {out_path} ({len(html_out)} chars, {total} cases)")


PAGE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>__TITLE__</title>
  <style>
    :root {
      --bg: #f7f7f5; --panel: #fff; --text: #1f2328; --muted: #687076;
      --line: #d9dee3; --ok: #16794c; --fail: #b42318; --warn: #a15c00;
      --accent: #235789; --soft: #f2f4f5;
    }
    * { box-sizing: border-box; }
    body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
    header { padding: 22px 32px 16px; border-bottom: 1px solid var(--line); background: var(--panel); position: sticky; top: 0; z-index: 3; }
    h1 { margin: 0 0 4px; font-size: 24px; }
    h2 { margin: 0 0 12px; font-size: 18px; }
    h3 { margin: 18px 0 8px; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
    main { padding: 24px 32px 48px; }
    .grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
    .grid.two { grid-template-columns: repeat(2, minmax(0, 1fr)); margin-top: 16px; }
    .card { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 16px; }
    .big-metric { font-size: 34px; font-weight: 750; font-variant-numeric: tabular-nums; }
    .muted { color: var(--muted); font-size: 12px; }
    .bar-row { display: grid; grid-template-columns: 220px 1fr 120px; gap: 8px; align-items: center; margin: 7px 0; }
    .bar-track { height: 8px; border-radius: 4px; background: #edf0f2; overflow: hidden; }
    .bar-fill { height: 100%; background: var(--accent); }
    .bar-fill.bad { background: var(--fail); }
    .bar-value { text-align: right; font-variant-numeric: tabular-nums; color: var(--muted); }
    .controls { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 16px 0; }
    button { appearance: none; border: 1px solid var(--line); background: var(--panel); border-radius: 6px; padding: 8px 10px; cursor: pointer; color: var(--text); }
    button.active { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
    input, select { min-width: 220px; border: 1px solid var(--line); border-radius: 6px; padding: 9px 10px; font: inherit; background: var(--panel); }
    table { width: 100%; border-collapse: collapse; }
    .compact td, .compact th { border-top: 1px solid var(--line); padding: 7px 0; text-align: left; vertical-align: top; }
    table.cases { background: var(--panel); border: 1px solid var(--line); }
    .cases th, .cases td { vertical-align: top; border-top: 1px solid var(--line); padding: 10px; text-align: left; }
    .cases th { position: sticky; top: 78px; background: #fbfbfa; z-index: 2; }
    .case-id { font-weight: 750; }
    .status.ok { color: var(--ok); font-weight: 750; }
    .status.fail { color: var(--fail); font-weight: 750; }
    .pill { display: inline-block; border: 1px solid var(--line); border-radius: 999px; padding: 2px 8px; background: #fbfbfa; margin: 0 4px 4px 0; white-space: nowrap; font-size: 12px; }
    .pill.fail { border-color: #f1c7c3; background: #fff5f4; color: var(--fail); }
    .pill.ok { border-color: #c5e3d3; background: #f2fbf6; color: var(--ok); }
    .pill.warn { border-color: #f1d6a3; background: #fff7eb; color: var(--warn); }
    .ea-label { font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); margin-top: 6px; }
    .ea-label:first-child { margin-top: 0; }
    .text-cell { min-width: 280px; max-width: 520px; }
    .cases td:nth-child(3) { max-width: 260px; }
    .cases td:nth-child(3) > div { display: flex; flex-wrap: wrap; gap: 2px; }
    .cases td:nth-child(3) .ea-label { display: block; }
    pre { white-space: pre-wrap; margin: 6px 0 0; max-width: 620px; max-height: 320px; overflow: auto; background: var(--soft); border: 1px solid var(--line); padding: 8px; border-radius: 6px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
    details { margin-top: 8px; }
    summary { cursor: pointer; color: var(--accent); }
    .hidden { display: none; }
    .note { margin: 0 0 12px; max-width: 980px; color: var(--muted); }
    @media (max-width: 1100px) { .grid, .grid.two { grid-template-columns: 1fr; } .bar-row { grid-template-columns: 1fr; } .bar-value { text-align: left; } .cases th { top: 120px; } }
  </style>
</head>
<body>
  <header>
    <h1>__TITLE__</h1>
    <div class="muted">Source: __SOURCE__ · Dataset: __DATASET_PATH__ · Generated: __GENERATED__</div>
  </header>
  <main>
    <section class="card" style="margin-bottom:16px">
      <h2>How to read this report</h2>
      __DESCRIPTION__
    </section>

    <section class="grid">
      __SUMMARY__
      __FAILURE_CLASSES__
      __DATASET_SPLIT__
    </section>

    <section class="grid two">
      __METRIC_PASS__
      __CASE_TYPE__
    </section>

    <section class="card" style="margin-top:16px">
      <h2>Cases</h2>
      <p class="note">Filters run in your browser. Expand a case to view the dialogue and expected result.</p>
      <div class="controls">
        <button data-filter="all" class="active">All <strong>__TOTAL__</strong></button>
        <button data-filter="fail">Failed <strong>__FAILED__</strong></button>
        <button data-filter="pass">Passed <strong>__PASSED__</strong></button>
        <select id="targetFilter" title="filter by __TARGET_FILTER_LABEL__">
          __TARGET_OPTIONS__
        </select>
        <select id="metricFilter">
          __METRIC_OPTIONS__
        </select>
        <input id="search" placeholder="Search id, text, target, reason..." />
      </div>
      <table class="cases">
        <thead>
          <tr>
            <th style="width:90px">Case</th>
            <th style="width:90px">Status</th>
            <th style="width:240px">Expected → Actual</th>
            <th>Last user / Dialog</th>
            <th>Actual response + checks</th>
            <th style="width:240px">Failed Checks</th>
          </tr>
        </thead>
        <tbody id="caseRows"></tbody>
      </table>
    </section>
  </main>
<script type="application/json" id="reportData">__REPORT_JSON__</script>
<script>
const {rows, metricLabels, metrics, actualFields, hasTarget} =
  JSON.parse(document.getElementById('reportData').textContent);
let statusFilter = 'all';

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}
function failedChecks(r) { return metrics.filter(m => r[m] === false); }
function passed(r) { return r._passed === true; }
function pill(text, cls='') { return `<span class="pill ${cls}">${esc(text)}</span>`; }
function dialogHtml(d) {
  if (!d || !d.length) return '<span class="muted">empty</span>';
  return '<pre>' + esc(d.map(t => `${(t.role || '').toUpperCase()}: ${t.content || t.text || ''}`).join('\\n')) + '</pre>';
}
function fmtValue(v) {
  if (v === true) return '✓';
  if (v === false) return '✗';
  if (v === null || v === undefined) return '—';
  if (Array.isArray(v)) return v.length ? `[${v.length}]` : '[0]';
  if (typeof v === 'number') return String(v);
  if (typeof v === 'object') return '{…}';
  const s = String(v);
  return s.length > 24 ? s.slice(0, 22) + '…' : s;
}
function valueCls(v) {
  if (v === true) return 'ok';
  if (v === false) return '';
  if (Array.isArray(v) && v.length) return 'ok';
  if (Array.isArray(v) && !v.length) return '';
  return '';
}
function expectedActualHtml(r) {
  const parts = [];
  if (hasTarget) {
    const expected = r._expected_target == null ? '(none)' : String(r._expected_target);
    parts.push(`<div class="ea-label">expected</div><div>${pill(expected)}</div>`);
    if (Array.isArray(r.transfer_calls)) {
      const calls = r.transfer_calls;
      const actualAll = calls.length ? calls.join(' + ') : 'none';
      const firstTransfer = calls.length ? calls[0] : null;
      let cls = '';
      if (firstTransfer !== null && expected !== '(none)') {
        cls = firstTransfer === expected ? 'ok' : 'warn';
      }
      parts.push(`<div class="ea-label">actual</div><div>${pill(actualAll, cls)}</div>`);
    }
  } else {
    const exp = r._expected_full || {};
    const expKeys = Object.keys(exp);
    if (expKeys.length) {
      const expPills = expKeys.map(k =>
        pill(`${k} ${fmtValue(exp[k])}`, valueCls(exp[k]))
      ).join('');
      parts.push(`<div class="ea-label">expected</div><div>${expPills}</div>`);
    }
  }
  if (!hasTarget) {
    const actKeys = Object.keys(actualFields);
    if (actKeys.length) {
      const actPills = actKeys.map(k => {
        const label = actualFields[k];
        const v = r[k];
        return pill(`${label} ${fmtValue(v)}`, valueCls(v));
      }).join('');
      if (actPills) {
        parts.push(`<div class="ea-label">actual</div><div>${actPills}</div>`);
      }
    }
  }
  return parts.join('');
}
function rowHtml(r) {
  const fails = failedChecks(r);
  const status = passed(r) ? '<span class="status ok">PASS</span>' : '<span class="status fail">FAIL</span>';
  const failPills = fails.length ? fails.map(m => pill(metricLabels[m] || m, 'fail')).join('') : pill('none', 'ok');
  const dataTarget = hasTarget
    ? (r._expected_target == null ? '(none)' : String(r._expected_target))
    : (r.case_type || '(none)');
  const flagPill = r._flag_review ? pill('flag-review', 'warn') : '';
  // Details for checks with explanations. Only metrics marked as "(LLM)" are LLM judges.
  let judgeBlock = '';
  for (const k of Object.keys(r)) {
    if (k.endsWith('_explanation') && r[k]) {
      const passKey = k.replace('_explanation', '_passed');
      const v = r[passKey];
      const cls = v === false ? 'fail' : (v === true ? 'ok' : '');
      const label = metricLabels[passKey] || k.replace('_explanation', '');
      const isLlm = label.includes('(LLM)');
      const statusText = v === false
        ? (isLlm ? 'LLM failed' : 'failed')
        : (v === true ? (isLlm ? 'LLM ok' : 'ok') : 'N/A');
      judgeBlock += `<details open><summary>${esc(label)}</summary>${pill(statusText, cls)}<pre>${esc(r[k])}</pre></details>`;
    }
  }
  return `<tr data-status="${passed(r) ? 'pass' : 'fail'}" data-target="${esc(dataTarget)}" data-fails="${esc(fails.join(' '))}" data-search="${esc(JSON.stringify(r).toLowerCase())}">
    <td>
      <div class="case-id">${esc(r.test_case_id)}</div>
      <div class="muted">${esc(r.case_type || '')} · ${esc(r._dataset_type || '')}</div>
      ${flagPill}
    </td>
    <td>${status}</td>
    <td>${expectedActualHtml(r)}</td>
    <td class="text-cell">
      <pre>${esc(r._last_user || '')}</pre>
      <details><summary>Full dialog</summary>${dialogHtml(r._dialog)}</details>
    </td>
    <td class="text-cell">
      <pre>${esc(r.response_text || '(empty)')}</pre>
      ${judgeBlock}
    </td>
    <td>${failPills}</td>
  </tr>`;
}
function applyFilters() {
  const q = document.getElementById('search').value.trim().toLowerCase();
  const tgt = document.getElementById('targetFilter').value;
  const metric = document.getElementById('metricFilter').value;
  const tbody = document.getElementById('caseRows');
  tbody.innerHTML = rows.map(rowHtml).join('');
  for (const tr of tbody.querySelectorAll('tr')) {
    const okStatus = statusFilter === 'all' || tr.dataset.status === statusFilter;
    const okTarget = tgt === 'all' || tr.dataset.target === tgt;
    const okMetric = metric === 'all' || tr.dataset.fails.split(' ').includes(metric);
    const okSearch = !q || tr.dataset.search.includes(q);
    tr.classList.toggle('hidden', !(okStatus && okTarget && okMetric && okSearch));
  }
}
document.querySelectorAll('button[data-filter]').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('button[data-filter]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    statusFilter = btn.dataset.filter;
    applyFilters();
  });
});
document.getElementById('search').addEventListener('input', applyFilters);
document.getElementById('targetFilter').addEventListener('change', applyFilters);
document.getElementById('metricFilter').addEventListener('change', applyFilters);
applyFilters();
</script>
</body></html>
"""
