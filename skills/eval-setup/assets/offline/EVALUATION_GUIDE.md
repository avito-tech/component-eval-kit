# Evaluate prompts and maintain datasets

This guide covers the case schema, how to run an offline evaluation and how
to compare two prompts with a paired bootstrap confidence interval (CI).

Check your project for the current configuration.

- The project documentation lists components and commands.
- `tests/offline/<component>/dataset.yaml` contains the cases and `pass_threshold`.
- `tests/offline/<component>/METRICS.md` defines the component's metrics and risks.

See [when to update a dataset](DATASET_UPDATE_METHODOLOGY.md) before changing
expected results.

---

## Work with the skills

The interactive skills guide you through the commands below, check for edge
cases and keep a log when you tune a prompt. Ask your agent to use the named
skill with the arguments shown below.

| Skill | When to use it | What it does |
|---|---|---|
| `eval-create-suite <component>` | Set up an eval for a new component | Creates metrics, an evaluator, a comparison adapter and 3–5 debugging cases in `tests/offline/<component>/`. Adds a judge for an agreed semantic metric. |
| `eval-curate-dataset <component>` | Populate, refresh or extend a dataset, or promote reviewed cases | Reads dialogues from a local file or traces from Opik, filters candidates and helps define expected results. Promotion uses existing cases. |
| `eval-tune-prompt [<jira-url-or-id> \| <component>]` | Tune a prompt over multiple iterations | Reads an optional Jira issue, runs paired comparisons, groups regressions by metric and risk, and records iterations in `<component>/tuning_logs/<TASK>.md`. |

For a new project, use `eval-setup` to install the shared tools.
Use `eval-map-components` for the component map and `eval-document-metrics` for
metric definitions and risk coverage.

---

## 1. Dataset structure

Each component has a `tests/offline/<component>/dataset.yaml` file. The
following example shows the shared fields and a sample input and expected
output for a fictional order parser.

```yaml
pass_threshold: 0.8

test_cases:
  - case_id: TC-001
    component: order_parser
    risk_id: order_parser.wrong_size
    case_status: stable     # stable or candidate
    reason: "An explicit size must override the default pizza size."
    added: "2026-04-22"     # Date added, in ISO 8601 format
    source:                 # Optional. Include only known, safe provenance.
      type: opik
      trace_id: "<trace_id>"
      span_id: "<span_id>"
    user_message: "Add one large pepperoni."
    expected:
      kind: pepperoni
      size: large
      qty: 1
```

Use a unique `case_id` within the dataset. The component name must match the
directory, and `risk_id` must identify a risk in that component's `METRICS.md`.
Each case needs a nonempty `reason` and an `expected` mapping. The adapter defines
its keys and the input fields, such as `dialog` or `rag_documents`.

Omit `source` when you don't have safe provenance. When present it must include
a nonempty `type`. The top-level legacy fields `id` and `type` (formerly
`stable` or `rotating`) are rejected. Use `case_id` and `case_status`.

### Case status

| Status | Meaning | Role in a pull request (PR) |
|---|---|---|
| `stable` | A reviewer or the team has accepted the expected result as correct. | Included in regression checks. A failure can block a PR. |
| `candidate` | Useful for calibration or monitoring drift. The expected result still needs review. | Run it for investigation. The PR summary lists candidate failures separately. They do not block a PR on their own. |

New cases start as `candidate`. Check the expected result against the intended
behavior, even when the current model passes. Use
`eval-curate-dataset <component> --mode=promote --case-id=TC-001,TC-002` with
the IDs you reviewed. Promotion changes case status. It does not imply the
current prompt passes those cases. Remove obsolete cases with a reviewable
dataset diff.

### Dataset size and pass threshold

Use [dataset sizing](DATASET_SIZING.md) to choose a sample size for the
component's priority, the smallest drop you need to detect and your decision
rule. Count cases in the subset that actually informs the decision.

Choose `pass_threshold` between 0 and 1 according to the consequences of
failure. For example, a guardrail might require more than 0.8 and a generative
component might use 0.7. The shared loader defaults to 1.0 if the field is
absent. Check each component's dataset for the actual threshold and case count.

---

## 2. Run an evaluation

The evaluator sends the selected inputs through the component, computes
metrics and saves a report. For structured output, check the schema and the
expected fields first. Add an LLM judge only for a risk that needs semantic
evaluation.

### Commands

Run shell examples from the project root using the Python environment that
has the project's dependencies. Use `poetry run python` if appropriate.
Set `COMPONENT` to a name from `tests/offline/registry.py` and `CASE_ID` to
a case in its dataset. For Pizza Counter, use `COMPONENT=local_model` and
`CASE_ID=LM-001`.

```bash
# Check the datasets and their risk coverage
python -m tests.offline.dataset_lint
python -m tests.offline.metrics_audit

# Run one component through its own CLI, if it provides one
python -m "tests.offline.$COMPONENT.evaluator"

# Run all registered components
python -m tests.offline.run_all

# Run all stable cases for one component
python -m tests.offline.run --component "$COMPONENT" --case-status stable

# Inspect one case
python -m tests.offline.run --component "$COMPONENT" --case-id "$CASE_ID"
```

`run` saves the evaluator's report for the selection. Its success requires a
valid, nonempty run whose pass rate meets `pass_threshold`. An unfiltered run
includes both statuses, so select `stable` explicitly for a regression check.

`run_all` and `compare` write a manifest to `tests/offline/results/run.json`
with run status, selection and report paths. A successful `run_all` means the
component runs were valid. Inspect their reports for quality results. A
comparison also records a SHA-256 digest of the dataset. Use only complete,
valid runs for PR decisions.

### Implementation

- **Concurrency.** The default is five concurrent cases. Adapters can use
  `DEFAULT_CONCURRENCY` from `shared/constants.py`.
- **Retries.** For transient errors, an adapter can use `with_retry()` from
  `shared/retry.py`. The default is three attempts with an initial delay of
  five seconds. Set project defaults in `tests/offline/config.yaml`.
- **LLM judge.** For selected semantic metrics the adapter calls `call_judge()`
  from `shared/llm_judge_base.py`. If a required verdict is missing, record
  the reason and mark the run invalid for PR decisions. For call limits, the
  adapter must register model calls explicitly with `register_llm_call_start()`.
- **Base class.** A component evaluator inherits from `EvalComponentBase` in
  `shared/eval_component_base.py`, implements `_run_evaluation()` and
  `print_report()`, and can expose a CLI via `run_component_cli(...)`.

### Metrics

Each `METRICS.md` needs a `## Component risks` section. Map each metric to
the risks it covers. For numbered risks, use references such as `#1` and
`#2` in the coverage table and keep the explicit `risk_id` for dataset links.
For example, to catch an order accepted with the wrong size, compare the
pizza size in the resulting cart with the expected size.

---

## 3. Compare prompts with a paired bootstrap CI

### When to use it

Compare wording changes when the component's behavior should stay the same
and the existing labels still provide a valid reference. Estimate whether the
new prompt improves quality or causes a regression.

If the requirements change, [review affected labels and metrics first](DATASET_UPDATE_METHODOLOGY.md#scenario-3-changed-requirements).

### Why use a paired bootstrap?

Both prompts run on the same inputs. A two-sample z-test for independent
groups would ignore this pairing. Resampling paired differences preserves the
pairing without specifying a distribution for the scores. Treat each pair as
an independent observation. Duplicated or closely related inputs can make an
interval look too precise.

### Method

**Step 1.** Run each selected case through both prompts in one invocation.
The old prompt comes from a Git revision (`HEAD` by default), and the new one
comes from the working tree. The comparison pairs results in memory by
`case_id` and writes reports for the run.

**Step 2.** Compute the paired difference for each case `i`.

```text
delta_i = score_new(i) - score_old(i)
```

**Step 3.** Resample the differences with replacement and calculate the mean
for each sample. This example illustrates the calculation for a nonempty
sample. See `tests/offline/shared/bootstrap.py` for the implementation.

```python
import random

def bootstrap_ci(deltas: list[float], n_bootstrap: int = 10_000, alpha: float = 0.05):
    n = len(deltas)
    rng = random.Random(42)
    boot_means = sorted(
        sum(rng.choices(deltas, k=n)) / n for _ in range(n_bootstrap)
    )
    lo_idx = int(n_bootstrap * alpha / 2)
    hi_idx = int(n_bootstrap * (1 - alpha / 2))
    return sum(deltas) / n, boot_means[lo_idx], boot_means[hi_idx]
```

With a single pair, the report shows the observed change and
`INSUFFICIENT DATA`. A CI needs multiple pairs. Small samples can still give
unreliable intervals. See [dataset sizing](DATASET_SIZING.md) for how sample
size affects pass rate estimates.

**Step 4.** Interpret the interval for the mean difference.

| 95% CI | Verdict | Action |
|---|---|---|
| Entirely above zero | `SIGNIFICANT IMPROVEMENT` | Consider accepting the prompt after checking individual regressions. |
| Includes zero | `NO SIGNIFICANT DIFFERENCE` | Review individual cases. The interval does not establish equivalence. |
| Entirely below zero | `REGRESSION` | Revert or revise the proposed change. |

### Two views of the same results

- **Binary (pass/fail).** The shared comparison uses
  `delta_i = pass_new(i) - pass_old(i)` with values −1, 0 or +1. It measures
  whether more cases pass. This works for any component, including those
  with binary metrics such as `tool_called` or `domain_match`.
- **Continuous (score).** For a metric such as `string_similarity` normalized
  to [0, 1], a component can also compute a CI for
  `delta_i = score_new(i) - score_old(i)`, which ranges from −1 to +1.
  This can reveal improvements even when both versions already pass.
  The component must supply these scores and the additional calculation.

### Example report

This illustration includes an optional score interval.

```text
┌──────────────────────────────────────────────────────────────────┐
│ Prompt comparison for <component_name>                           │
│ Cases: <N>                                                       │
│                                                                  │
│ Pass rate: OLD <X>/<N> (<X%>) → NEW <Y>/<N> (<Y%>)               │
│ Binary CI: mean=<Δ>, 95% CI [<lo>, <hi>]  <icon>                 │
│                                                                  │
│ Mean score: OLD <s_old> → NEW <s_new>                            │
│ Score CI: mean=<Δs>, 95% CI [<lo>, <hi>]  <icon>                 │
│                                                                  │
│ Regressions (pass → fail): <K> cases                             │
│ TC-<ID>: similarity <old> → <new>                                │
│                                                                  │
│ Verdict: <SIGNIFICANT IMPROVEMENT | REGRESSION | ...>            │
└──────────────────────────────────────────────────────────────────┘
```

For formatting helpers, see `box_top`, `box_line`, `box_bottom` and
`verdict_icon` in `shared/comparison_report.py`.

### Commands for a PR

Set `BASE` to a local Git ref containing the baseline prompt. For an
uncommitted prompt edit in a clone, use `BASE=HEAD`. Use the same
`COMPONENT` as in the evaluation above.

```bash
# Plan checks for changed files
python -m tests.offline.pr_plan --ref "$BASE"

# Compare all stable cases when the prompt changed
python -m tests.offline.compare --component "$COMPONENT" --ref "$BASE" --case-status stable

# Options available to the comparison adapter
#   --ref HEAD~1           Use a specific revision
#   --case-id "$CASE_ID"       Select one or more cases
#   --risk-id <risk_id>    Select a risk
#   --case-status stable   Select only reviewed cases
#   --skip-llm-judge       Skip the judge for exploratory runs if supported
#   --concurrency 3        Lower concurrency to stay within rate limits
#   --n-bootstrap 10000    Set the number of resamples
```

Repeat a selection flag or pass comma-separated values for multiple IDs or
statuses. Different filters must all match.

A completed comparison saves `tests/offline/results/compare.json` and an HTML
report. Generate the PR summary while `run.json` and `compare.json` still
refer to the same comparison.

```bash
python -m tests.offline.pr_summary --component "$COMPONENT"
```

`pr_summary.md` uses that pair of artifacts and the PR plan when available.
An explicit `--pr-plan` must point to a readable plan for the comparison
baseline. The summary checks the affected components and their case coverage
against the working tree. A stale plan requires review even if the baseline
commit is unchanged. Review gaps for other components separately before merging,
even if this component passes.

The plan includes untracked files outside Git ignore rules. Shared evaluation
code can affect all registered components. The comparison records hashes of
component and shared Python modules, the registry, offline configuration and
registered dependencies. Editing, adding or deleting these files can invalidate
the saved result. Regenerate the plan and repeat the comparison after changes.
An unrecognized bootstrap verdict requires review. Regenerate the comparison
with the current kit before using the result for a PR.

A candidate-only comparison can help debug a prompt. An automated PR pass
requires paired results for **all** stable cases. The new prompt must meet
the dataset's `pass_threshold` on those cases alone. Set it to a YAML number
between 0 and 1 inclusive. Omitting it defaults to 1.0. The dataset linter
rejects booleans, quoted strings and out-of-range values.

The summary computes each change from `old_passed` and `new_passed` and
runs a paired bootstrap on stable pairs with 10,000 resamples. The
`compare --n-bootstrap` option controls the comparison report only.
The PR check uses its own 95% interval, so adding candidates leaves both
quality checks unchanged. An interval entirely below zero fails the PR
even above the threshold. If the interval touches zero, the drop is
inconclusive. A single pair gives `INSUFFICIENT DATA` for the interval,
and the pass threshold still applies.

Review individual regressions in the CLI warning and the report, including
when the verdict is `pass`. For example, with 100 stable cases, eight fixes
and one new failure can raise the pass rate from 89% to 96%. At a 75%
threshold, that comparison can pass with a warning for the new failure.
Missing stable pairs require review. If the run report and the comparison
disagree on a stable case's new result, the summary returns `invalid`.

`compare` evaluates prompt versions. If only a registered dependency changed,
`pr_plan` includes the affected component. Use the planned `run` command to
check its current implementation. Identical prompts cause the comparison to
be skipped. Discard stale reports from earlier attempts when interpreting
a skipped or failed comparison.

Use `eval-tune-prompt` to manage repeated comparisons, classify
regressions and keep an iteration log.

### Why rerun the baseline?

Run both versions together each time. Model responses and judge results can
vary across runs. Reusing an old score can conflate a change in conditions
with the effect of a prompt edit. Recomputing both also avoids maintaining
a versioned cache of baseline results.

Keep runtime reports local. When finalizing a tuning iteration for review,
the skill can preserve the final reports, including
`tests/offline/<component>/reports/final_*.json`. Review them for sensitive
content before sharing.

---

## 4. Prompt configuration

The adapter supplies a repository-relative prompt path and a
`parse_prompt(content)` function. The comparison uses the same function to
extract the prompt from the Git revision and the working tree.

---

## Related documents

| Document | What it covers |
|---|---|
| [Dataset updates](DATASET_UPDATE_METHODOLOGY.md) | Drift, wording changes, changed requirements and new components |
| [Dataset sizing](DATASET_SIZING.md) | Precision of a pass rate estimate and power of a threshold check |
| `<component>/METRICS.md` | Component metrics and risks |
| Project documentation | Component list, commands and report paths |

### Related skills

- `eval-create-suite` sets up an eval for a new component (scenario 4).
- `eval-curate-dataset` adds, rotates or promotes cases (scenarios 1, 3 and 4).
- `eval-tune-prompt` compares prompt revisions (scenario 2 and verification in scenario 3).
