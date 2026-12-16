# When to update an offline eval dataset

Offline datasets help catch regressions in LLM components. They need attention
as users change how they ask questions, engineers revise prompts and new
components appear. Decide whether the inputs, the expected behavior or only
the wording of a prompt has changed before editing any cases.

This guide covers four common scenarios. Look up project-specific details in
the following files.

- `README.md` and `COMPONENTS.md` describe the project and its components.
- `tests/offline/<component>/dataset.yaml` contains the cases and threshold.
- `tests/offline/<component>/METRICS.md` documents the metrics and risks.

Ask your agent to use the skills named in each scenario. The skill examples
show the arguments to pass to the agent. Run shell commands from the project
root after replacing angle-bracket placeholders.

---

## Choose a scenario

| # | Scenario | Trigger | What changes | Skills |
|---|---|---|---|---|
| 1 | **Drift** | New wording, categories or patterns of use | Candidate cases | `eval-curate-dataset --mode=rotate` |
| 2 | **Prompt wording** | Instructions are rephrased, requirements stay the same | Prompt only | `eval-tune-prompt` |
| 3 | **Changed requirements** | The component must behave differently | Prompt or component, expected results and possibly metrics | `eval-curate-dataset` for labeling, then `eval-tune-prompt` when comparable |
| 4 | **New component** | No previous eval exists | Metrics, dataset and evaluator | `eval-create-suite`, then `eval-curate-dataset --mode=initial` |

---

## Scenario 1. Drift

### What happened?

Users phrase requests differently, new service categories appear or behavior
changes. The dataset may no longer reflect production inputs, even though
the prompt stayed the same.

### How to detect it

Sample recent production traces at a frequency that reflects how quickly your
product changes. Measure the current prompt on the existing cases and then
on a refreshed candidate set. A drop in the score is a signal to investigate.
Check for sampling or labeling differences before attributing it to drift.

### Workflow

```text
New wording or categories
        |
        v
1. Collect and sanitize recent production traces from Opik.
        |
        v
2. Review their labels and replace selected candidate cases.
        |
        v
3. Run the current prompt on the refreshed dataset.
        |
        v
Did the score drop?
   |                         |
   No                        Yes
   |                         |
   v                         v
Keep monitoring.          Inspect failed cases and sample composition.
                          Adapt the prompt if needed. If requirements
                          changed, follow scenario 3.
```

### What changes?

- Selected candidates are replaced by cases derived from recent traces.
- Stable cases and the prompt stay unchanged during the check.

### How to run it

```text
eval-curate-dataset <component> --mode=rotate --source=opik
```

The skill guides you through collecting traces, filtering for quality, labeling
expected results and replacing old cases with `case_status: candidate`. If
all cases are stable, use `--mode=extend` to add new candidates first.

Opik requires a project-specific exporter. Mask sensitive data and review the
selected fields before writing any cases. Keep raw production traces and
credentials out of the repository.

---

## Scenario 2. Prompt wording

### What happened?

An engineer changed the wording or order of instructions. The component still
has the same responsibilities, so the existing expected results remain valid.
The question is whether the revised prompt improves quality or introduces
regressions.

### How to evaluate it

Run the old prompt from Git and the new prompt from the working tree against
the same cases in one invocation. Compute a bootstrap confidence interval (CI)
for the paired differences. See [section 3 of the evaluation guide](EVALUATION_GUIDE.md#3-compare-prompts-with-a-paired-bootstrap-ci).

### Workflow

```text
Reworded prompt, same expected behavior
        |
        v
Run both versions and calculate a paired bootstrap CI.
        |
        v
Where is the interval relative to zero?
   |                       |                       |
Above zero             Includes zero           Below zero
   |                       |                       |
   v                       v                       v
Improvement            Inconclusive            Regression
Check for individual   Review cases.           Revert or revise
regressions.           Consider more data.     the prompt.
```

### What changes?

Consider accepting an improved prompt once you have reviewed regressions.
Keep the dataset and expected results **unchanged** throughout the comparison.
With only one pair, inspect the observed difference. You need more pairs for
a statistical conclusion.

### How to run it

For a single comparison without an iteration log, set `COMPONENT` to the
registered component name and `BASE` to a Git ref containing the old prompt.
For example, use `COMPONENT=local_model` and `BASE=HEAD` for an uncommitted
Pizza Counter prompt edit.

```bash
python -m tests.offline.compare --component "$COMPONENT" --ref "$BASE"
```

For a PR check, add `--case-status stable` when reviewed cases are available.

For repeated edits, a breakdown of regressions or a link to a Jira issue, use
the tuning skill.

```text
eval-tune-prompt [<jira-url-or-id> | <component>]
```

The skill reads the issue if supplied, runs a baseline and comparison, groups
regressions by metric and by **risk from METRICS.md**, and appends each
iteration to `tests/offline/<component>/tuning_logs/<TASK>.md`.

---

## Scenario 3. Changed requirements

### What happened?

The component must produce a different output format, apply different decision
logic or meet new requirements. A regression against an obsolete expected
result can be the intended change. Pause comparisons until you have a valid
reference for the behavior you want.

### How to update the dataset

Run the existing inputs through the updated component. Review the new outputs
against the revised requirements, using absolute metrics where appropriate.

**Absolute metrics** evaluate an output without comparing it with a stored
expected result. They can check whether an answer invents entities, reflects
the user's intent or contains prohibited words. Define and calibrate these
checks for each component. They should remain useful across wording changes.

If the same validator is needed for baseline checks and relabeling, put it in
`tests/offline/<component>/<thing>_validator.py`.

### Workflow

```text
Changed requirements or output format
        |
        v
Identify affected labels, including stable cases.
        |
        v
Run the updated component on existing inputs.
        |
        v
Do the absolute metrics still reflect the requirements?
   |                         |
   Yes                       No
   |                         |
   |                         v
   |                     1. Define the new quality criteria.
   |                     2. Design new metrics.
   |                     3. Calibrate them.
   |                         |
   +-------------------------+
        |
        v
Check the new outputs and review proposed labels.
        |
        v
Update the dataset with accepted expected results.
```

### What changes?

- The prompt or the component implementation.
- Affected fields in the `expected` mapping, such as `query`, `tool_call` or
  `must_have_tokens`.
- Metrics and thresholds if the existing checks no longer match the contract.

### How to run it

1. **Review and update expected results.** Use the labeling workflow in
   `eval-curate-dataset <component>`. Choose a proposal from the current prompt
   (option A), a component-specific LLM validator (option B) or manual
   labeling (option C). For raw synthetic dialogues, option D can use the
   next seller reply when the adapter supports it. Treat model outputs as
   proposals and check them against the new requirements. Rotation only
   replaces candidates. Review and update stale stable labels separately
   with the component owner. Promotion changes the status of reviewed cases
   and cannot correct an obsolete label.
2. **Verify the new behavior.** Check the revised dataset and rerun the
   evaluator. When both prompts can be evaluated against the same valid
   contract, use `eval-tune-prompt` for a paired comparison. If the
   old version cannot produce a comparable output, establish a new baseline
   and document the change in requirements.

If you expect to relabel cases often, consider creating a validator for
option B. Follow the component validator pattern in `eval-create-suite`, for
example `domain_validator.py`. Use `eval-document-metrics` to document any revised
metrics or thresholds.

---

## Scenario 4. New component

### What happened?

The system has a new component with no dataset, metrics or evaluator.

### Workflow

```text
New component
        |
        v
1. Define what correct behavior looks like.
        |
        v
2. Design deterministic checks first.
   Add a judge for an agreed semantic metric if needed.
        |
        v
3. Collect dialogues from a local file or traces from Opik.
   Specify the expected results.
        |
        v
4. Calibrate the dataset. Run the eval and investigate false
   passes and false failures. Adjust thresholds and required
   tokens (must_have_tokens) where justified.
```

### What gets created?

Under `tests/offline/<component>/`, the component typically provides the
following files.

- `evaluator.py` subclasses `EvalComponentBase` and implements
  `_run_evaluation()` and `print_report()`.
- `metrics.py` contains deterministic checks and `MetricResult`.
- `llm_judge.py` uses `call_judge()` from `shared/llm_judge_base.py` if a
  semantic metric requires a judge.
- `report.py` formats the results.
- `runner.py` prepares and invokes the component for the evaluation.
- `dataset.yaml` contains inputs, the `expected` mapping, `case_id`,
  `component`, `case_status`, `risk_id`, `reason` and optional `source`.
- `METRICS.md` describes the metrics and includes a required
  `## Component risks` section.
- `compare.py` connects the component to the paired prompt comparison.

Reuse `eval_component_base`, `compare_utils`, `bootstrap` and `retry` from
`tests/offline/shared/`. Use `llm_judge_base` for semantic metrics and the
project's configured adapter for Opik imports.

### How to run it

1. **`eval-create-suite <component>`** discovers the component, classifies
   its output, analyzes risks and proposes metrics. It creates `METRICS.md`,
   generates the eval files and 3–5 debugging cases, registers the component
   and updates `README.md` and `COMPONENTS.md`.
2. **`eval-curate-dataset <component> --mode=initial`** helps choose a data
   source and label expected results. Start with a local file of synthetic
   dialogues. Select Opik explicitly if you need real wording and have a
   configured project and adapter. New cases receive `case_status: candidate`.
   After reviewing their expected results, use
   `eval-curate-dataset <component> --mode=promote --case-id=TC-001,TC-002`
   with the reviewed IDs to mark those cases `stable`.

---

## When a reviewer needs to decide

| Situation | Why manual review matters |
|---|---|
| Ambiguous intent | The LLM judge may also be uncertain. |
| New domain or category | Existing metrics were calibrated on familiar domains. |
| Conflicting metrics | One check passes while another fails. |
| Changed business rules | Existing metrics may still encode the previous rules. |

Flag ambiguous proposals for review and let a person decide. Use the
case review step of `eval-curate-dataset` to flag disputed cases.

---

## Related documents

| Document | What it covers |
|---|---|
| [Dataset sizing](DATASET_SIZING.md) | Precision of a pass rate estimate and power of a threshold check |
| [Evaluation guide](EVALUATION_GUIDE.md) | Paired bootstrap CI, dataset structure and evaluation commands |
| `<component>/METRICS.md` | Component metrics, thresholds and risks |
| `README.md` | Project overview, commands and paths |

### Related skills

- `eval-create-suite` creates an eval for a new component (scenario 4).
- `eval-curate-dataset` adds or rotates cases, helps label them and promotes reviewed cases (scenarios 1, 3 and 4).
- `eval-tune-prompt` compares prompt versions (scenario 2 and verification in scenario 3).
