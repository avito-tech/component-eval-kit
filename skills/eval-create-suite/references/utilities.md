## Reference

### Component examples

Inspect other component packages under `tests/offline/`, excluding `shared/`.
Look for `runner.py`, `metrics.py`, `evaluator.py`, optional `llm_judge.py`,
`dataset.yaml`, `report.py`, and `compare.py`. Prefer an example with the same
output type, such as text, tool invocation, or classification.

For the first component after scaffolding, use the patterns in Step 8 or a
reference project explicitly provided by the user.

### When to extract a reusable validator

If a classification verdict is also needed for dataset preparation, production
baseline checks, or post-deployment analysis, consider a separate module
`tests/offline/<component>/<thing>_validator.py`. For example, one validator
can decide whether a question is about the pizza menu during both dataset
preparation and evaluation.

- `validate_<thing>()` validates a single case through `call_judge()`.
- `attach_<thing>_validation()` attaches results to a batch of items using
  an `asyncio` semaphore to limit concurrency.

This lets scripts share a validator without importing each other's build
logic. Keep eval-only verdicts in the component's judge module.

### Shared utilities

Paths in this section are relative to `tests/offline/`.

**Evaluation and judging**

- `shared/eval_component_base.py` provides `EvalComponentBase` and
  `run_component_cli()` for the evaluator lifecycle and CLI.
- `shared/base_evaluator.py` defines the `EvalComponent` protocol for type
  hints. Subclass `EvalComponentBase` for the implementation.
- `shared/llm_judge_base.py` wraps `litellm.acompletion` in `call_judge()`
  with a Pydantic response format. Reuse it for `evaluate_<metric>()`.

**Prompt comparison and PR checks**

- `shared/bootstrap.py` provides `bootstrap_ci()` and `verdict()`.
- `shared/compare_utils.py` provides `run_comparison_flow()`,
  `parse_compare_args()`, and `selection_from_compare_args()`.
- `shared/comparison_report.py` contains `box_top()`, `box_line()`,
  `box_bottom()`, and `verdict_icon()`.
- `compare.py` accepts `--component`, `--case-id`, `--risk-id`, and
  `--case-status`. Completed comparisons write `results/compare.json`.
- `pr_plan.py` reads the diff and writes a plan with recommended checks and
  coverage gaps.
- `pr_summary.py` summarizes the plan and run or comparison artifacts in
  Markdown.

**Runtime configuration, retries, and diagnostics**

- `shared/config.py` supplies defaults and reads optional `config.yaml`
  settings and supported environment overrides for concurrency, retries,
  call limits, and diagnostics.
- `shared/constants.py` exposes `RESULTS_DIR`, `DEFAULT_CONCURRENCY`,
  `MAX_RETRIES`, and `RETRY_BASE_DELAY`.
- `shared/retry.py` provides `with_retry()` and `AsyncCircuitBreaker`.
- `shared/diagnostics.py` provides `configure_run()`, `llm_call_context()`,
  `mark_run_invalid()`, and `finish_run()`.
- `shared/diagnostics_summary.py` aggregates infrastructure errors and
  model call statistics.

Use `DEFAULT_CONCURRENCY` in the evaluator. Configure the run once and
supply case and call-type context for diagnostics. The per-case limit
counts calls for which the adapter invokes `register_llm_call_start()`.
The shared `call_judge()` helper does not register these calls on its own.

**Datasets and reporting**

- `shared/dataset_utils.py` loads cases and the pass threshold with
  `load_dataset()`.
- `shared/case_schema.py` validates case metadata, `expected`, and optional
  `source`.
- `shared/case_selection.py` selects cases by `case_id`, `risk_id`, and
  `case_status`.
- `shared/report_utils.py` writes dataclass results with `save_report_json()`.
- `shared/run_artifact.py` writes `results/run.json` for workflows that
  produce a run manifest.
- `shared/html_report.py` and `shared/run_all_html_report.py` provide
  component and aggregate HTML reporting.
- `run.py` accepts `--component`, `--case-id`, `--risk-id`, and `--case-status`.

Write runtime artifacts under `tests/offline/results/`.

```python
from tests.offline.shared.constants import RESULTS_DIR

report_path = RESULTS_DIR / "<component>_eval_report.json"
html_report_path = RESULTS_DIR / "<component>_eval_report.html"
```

For optional component HTML output, add `generate_html_report.py` and
override `save_html_report(...)`. Provide the metrics section using
`METRIC_LABELS`, `METRIC_DESCRIPTIONS`, and `DESCRIPTION_HTML`. Add a case
class summary where the dataset defines classes.

**Optional SDK and model adapters**

Some projects provide `shared/agent_builder.py` with `build_routed_model()`,
`shared/litellm_setup.py` with `setup_litellm_for_eval()`, or
`shared/model_environment.py` with `offline_llm_environment()`. Reuse them
when they configure the agent and judge in that project. A direct-call
adapter uses the application's own client and settings.

**Data collection**

Use an approved project script or configured Opik client for trace
extraction. A project may provide `shared/opik_client.py`.
Use `shared/pii_masking.py` and `mask_pii()` for contact information and
long numeric identifiers. Check names, addresses, and project-specific
fields before saving any real examples. Review the sanitized data before
including it in a repository.

### Further reading

- `COMPONENTS.md` at the project root describes inputs, outputs, and risks.
  Maintain it through `eval-map-components`.
- `tests/offline/EVALUATION_GUIDE.md` explains dataset structure and paired
  bootstrap comparisons.
- `tests/offline/DATASET_SIZING.md` explains how to estimate sample size.
- `tests/offline/DATASET_UPDATE_METHODOLOGY.md` covers four dataset update
  scenarios.
- Existing `tests/offline/<component>/METRICS.md` files show how the
  project documents metrics for similar output types.

The `eval-setup` skill installs the three shared guides.
