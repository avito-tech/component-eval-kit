## Reference

### Runners, registry, and audits in `tests/offline/`

| File | Responsibility |
|---|---|
| `registry.py` | Associate component names with evaluators, comparison handlers, prompts, and dependencies. |
| `run.py` | Run a component with optional filters on case ID, risk ID, and status. |
| `compare.py` | Compare prompt revisions on the same cases and write `compare.json`. |
| `run_all.py` | Run registered components and record `run.json`. |
| `pr_plan.py` | Map changed files to components and write `pr_plan.json` and `pr_plan.md`. |
| `pr_summary.py` | Produce a review summary from matching run and comparison artifacts and an optional PR plan. |
| `dataset_lint.py` | Check case schema, `risk_id`, `case_status`, and optional `source`. |
| `components_audit.py` | Audit `COMPONENTS.md` structure without modifying it. |
| `metrics_audit.py` | Audit risk coverage across `METRICS.md` and the dataset. |

The PR plan recommends `python -m tests.offline.run --component <component> --case-status stable`
for affected components with stable coverage. It reports a gap for a component
without stable cases. The PR summary lists candidate failures separately.
They inform review and do not block a PR on their own.

### Shared modules in `tests/offline/shared/`

| File | Responsibility |
|---|---|
| `bootstrap.py` | `bootstrap_ci` and `verdict` for paired comparisons |
| `case_schema.py` | Case fields, including `case_id`, `component`, `risk_id`, `case_status`, `expected`, `reason`, and optional `source` |
| `case_selection.py` | Shared filters for case IDs, risk IDs, and statuses |
| `change_impact.py` | Map changed files to affected components |
| `compare_utils.py` | `run_comparison_flow` and `parse_compare_args` |
| `comparison_report.py`, `compare_html_report.py` | Text and HTML comparison reports |
| `config.py` | Optional `tests/offline/config.yaml` and environment overrides |
| `constants.py` | `RESULTS_DIR`, `DEFAULT_CONCURRENCY`, `MAX_RETRIES`, `RETRY_BASE_DELAY` |
| `diagnostics.py` | JSONL events, run lifecycle, and limits on calls explicitly registered by adapters |
| `diagnostics_report.py`, `diagnostics_summary.py` | Format diagnostics, aggregate infrastructure errors, and summarize model calls |
| `eval_component_base.py` | `EvalComponentBase` and `run_component_cli` |
| `base_evaluator.py` | `EvalComponent` protocol |
| `html_report.py`, `html_report_data.py` | Shared HTML report blocks and data |
| `llm_judge_base.py` | `call_judge()` via LiteLLM |
| `retry.py` | `with_retry()` |
| `dataset_utils.py` | `load_dataset()` |
| `report_utils.py` | `save_report_json()` |
| `risk_index.py` | Index risks from `METRICS.md` and compute dataset coverage |
| `run_all_html_report.py` | Combined HTML report |
| `run_artifact.py` | Run validity, hashes, case selection, and artifact paths |
| `pii_masking.py` | `mask_pii()` |

A reference project may also have `agent_builder.py`, `litellm_setup.py`,
`memory_tools.py`, `model_environment.py`, or `opik_client.py`. Inspect
their dependencies separately before including an integration.

### Reference tracking

For a reference project, record the resolved revision on init and review
it on subsequent runs. Use a portable source identifier or credential-free
URL in `tests/offline/.scaffold-source`. Avoid machine-specific paths.

```yaml
source: <reference-name>
source_url: <reference-repository-url>
commit: <resolved-commit-sha>
ref: <selected-ref>
fetched: "2026-04-22T14:30:00+03:00"
mode: git
skipped: []
adapted: []
```

Use `mode: path` for a local checkout. For each skipped or adapted file,
record the path and reason. Compare the recorded commit with the requested
revision and review changes before updating it. The bundled installer
maintains its own `.scaffold-template.json`.
