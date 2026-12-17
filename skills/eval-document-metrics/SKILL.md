---
name: eval-document-metrics
metadata:
  version: "0.2.1"
description: >-
  Create, update or audit the METRICS.md file for one component. Use this skill
  when component risks, metric implementations, thresholds or dataset coverage
  change. Check risk IDs and stable versus candidate coverage against
  COMPONENTS.md, the evaluator and dataset.yaml. Supports init, add-metric,
  update, audit and remove-metric.
---

# Maintain METRICS.md

**Usage** `eval-document-metrics <component_name> [<metric_name>] [--mode=init|add-metric|update|audit|remove-metric]`

Document one component's metrics, how they determine a pass and which
failures they detect. `eval-tune-prompt` uses the **Component risks**
section to classify regressions. Each dataset case refers to a risk by
`risk_id`. Its `case_status` distinguishes a reviewed regression check
(`stable`) from an exploratory case (`candidate`).

Work on **one named component** per invocation. You may edit only
`tests/offline/<component>/METRICS.md` and, if requested, an adjacent
`METRICS_AUDIT_TODO.md`. Leave code, prompts, `COMPONENTS.md` and
`dataset.yaml` unchanged. Report problems outside this scope to the user.

Use decisions the user has already made. Show the proposed changes before
writing and confirm any unresolved choices that affect metric semantics,
thresholds, risk mappings or removals. A request for an audit alone is
read-only.

## Arguments and modes

- `<component_name>` is required. Use the directory name under `tests/offline/`
  in snake_case, such as `menu_agent`, `order_agent` or `local_model`.
- `<metric_name>` is optional. Use the name from the code, such as
  `intent_matches` or `reasoning_quality`.
- `--mode=init|add-metric|update|audit|remove-metric` overrides automatic selection.
  If a requested mode conflicts with the files or arguments, explain why
  and resolve the conflict before writing.

| Mode | When to select it | Result |
|---|---|---|
| `init` | `METRICS.md` is missing | Draft the document from component risks and implemented checks. Review each section. |
| `add-metric` | The named metric exists in code and has no section yet | Add the section, its role, the risks it covers and its effect on `passed`. |
| `update` | The named metric already has a section | Show field-level changes to its implementation, meaning, threshold and coverage. |
| `update` without a metric | The user or `eval-map-components` requests a risk sync | Import the current risks from `COMPONENTS.md` and preserve existing IDs and numbers. |
| `audit` | The file exists and no metric or mode was supplied | Report mismatches and offer selective fixes. |
| `remove-metric` | The user requests removal of a named metric | Remove the section and its references after checking the implementation and confirming the change. |

If a documented metric disappears from the code, flag it as stale in the
audit. Check for a rename or a move before proposing removal.

## When to use this skill

- `eval-create-suite` has created the evaluator, metrics and dataset.
- `eval-map-components` has changed the component's runtime risks.
- A metric was added, removed or changed in `metrics.py` or `llm_judge.py`.
- A threshold, judge criterion or dataset coverage statement needs updating.
- The team wants a periodic audit, for example every two to four weeks
  or before a release.

A typo may only need a direct edit. Changing the judge prompt or calibrating
thresholds in code requires separate implementation work. After that work,
check that the evaluation criteria and thresholds here still match.

## Step 0. Check the component

1. Confirm that `tests/offline/<component>/` exists. If it is missing, stop,
   report the exact path and suggest checking the name or starting with
   `eval-create-suite <component>`.
2. Locate `metrics.py`, `evaluator.py` and `dataset.yaml`. Check for an
   optional `llm_judge.py` and the current `METRICS.md`. If the project
   stores the implementation elsewhere, follow imports and verify the
   equivalent files.
3. If both metric and evaluator implementations are missing, stop and
   report the missing prerequisites. If other inputs are missing, identify
   what you can verify and leave unverified details open. Never invent
   thresholds or implemented checks.
4. Choose the mode from the table above. For `remove-metric`, focus on the
   named metric, its callers and references.

## Step 1. Collect evidence

### 1.1. Deterministic metrics

Read `metrics.py`. Identify metric functions such as `calculate_<name>()`,
checks computed inline in `evaluate()` and the fields of the result object.
Trace the `passed` field or property back to the exact expression that
combines the checks. Record constants such as `THRESHOLD_DOMAIN = 0.75`.

Distinguish reported metrics from helper functions and diagnostic fields.
For example, `pizza_fields()` extracts a tuple while `pizza_fields_match`
reports whether the tuples match.

### 1.2. Judge metrics

If the component uses an LLM judge, read `llm_judge.py` and the evaluator.
Identify the following details.

- The judge entry point for each metric, such as `evaluate_<metric>()`.
- The verdict schema, for example `correct: bool` and `explanation: str`.
- The system prompt's criteria for a positive or negative verdict and
  the inputs that the user prompt template supplies. Quote the relevant
  criteria exactly where safe. Keep private examples and credentials out
  of the document.
- The `call_judge` settings, including `model`, `max_tokens` and
  `response_format`.
- Whether the verdict is required, how errors are reported and what makes
  the run invalid.

A missing required verdict must prevent a case from passing and invalidate
the run for a PR decision. In the bundled scaffold, check for
`mark_run_invalid(...)` in the error path or an equivalent mechanism. If
the implementation silently drops a required check, report the discrepancy.
Document actual behavior and record the necessary code fix separately.

### 1.3. Evaluator

Read `evaluator.py` and follow the call path for a single case, for example
through `_run_single_case()` or `run_cases()`. Check the order of operations,
the checks that must pass, any optional metrics and error handling. Follow
imports to the code that computes `passed` and applies the run threshold.

Keep the per-case result, the aggregate pass rate and the PR verdict
separate. The PR summary applies the dataset threshold to stable cases only.
A significant paired bootstrap drop on stable cases also blocks the PR.
Individual regressions appear as warnings when the comparison passes.

### 1.4. Dataset

Read `dataset.yaml` and check these fields.

- `pass_threshold` determines the required pass rate. If the field is absent,
  verify the loader's default and label it as a default.
- Each case's `expected` mapping supplies the fields used by the checks,
  for example `expected.intent` and `expected.edits`.
- Each `risk_id` must exist in the component's risk table and start with
  `<component_name>.`.
- Count `stable` and `candidate` cases by `risk_id`. Report risks without
  targeted cases even if a general check runs on every example.
- The optional `source` field records provenance. It must not affect scoring.

New, unreviewed cases start as `candidate`. Reviewed cases can be promoted
to `stable` through `eval-curate-dataset <component> --mode=promote` after
their expected results have been checked. A dataset with only stable cases is valid. Record the actual
distribution without changing statuses in this skill.

### 1.5. Component map

Find `### <component_name>` in the project's `COMPONENTS.md`. Read its
**Runtime risks** list, any explicit IDs, the **Offline eval status** and any
existing metric summary. Check them against the evaluator and dataset.

If the component map or section is missing, flag the gap and recommend
`eval-map-components --mode=init` for a missing file or
`eval-map-components <component> --mode=add` for a missing section.
For this audit, use the code, dataset and confirmed risks as evidence.
Mark any proposed risks that need review.

### 1.6. Summarize the component

```text
Component: <name>
metrics.py:     <N> checks, <K> threshold constants
llm_judge.py:   <M> judge metrics or absent
evaluator.py:   <metric_1>, <metric_2>, ... in execution order
dataset.yaml:   pass_threshold=<X>, expected fields=<list>
                <R> risk IDs, <S> stable and <C> candidate cases
COMPONENTS.md:  <R> runtime risks or section missing
METRICS.md:     present or missing

Deterministic metrics: <m1>, <m2>
Judge metrics: <j1>
Risks: <risk_id_1>, <risk_id_2>, ...
```

## Step 2. Prepare changes for the selected mode

### `init`

1. Use the [document template](#document-template). In **What the eval
   checks**, describe the component, its output, the scope of the evaluation
   and the roles of the deterministic checks and any judge.
2. Import the runtime risks from `COMPONENTS.md`. Number the rows from
   `#1` and include each explicit `risk_id` in the **Risk** cell. Without
   a component map, ask for the relevant risks that the available evidence
   leaves unclear. Three to eight is a useful starting range when applicable.
3. Write a section for each metric from Steps 1.1 and 1.2. Give the
   implementation, purpose, range, pass condition, failure modes and risk
   references. Use the code for thresholds. Treat matches based on wording
   alone as suggestions for review.
4. In **Combining metrics**, include the roles table, the exact case-level
   pass rule and the run threshold. Describe any additional PR checks that
   affect interpretation.
5. Review the draft with the user and resolve open questions before saving.

### `add-metric`

1. Locate the named check in the code, including inline checks and any
   judge wrapper. If no implementation exists, explain what is missing
   and stop.
2. Draft the new section using the [metric templates](#metric-templates).
   Append it to **Deterministic metrics** or **Judge metrics** as appropriate.
3. Add a row to the roles table. Update the pass rule only if the metric
   participates in it. Label diagnostic metrics explicitly.
4. Show the diff and confirm open choices.

### `update` without a metric name

Sync the **Component risks** table with the component's **Runtime risks** in
`COMPONENTS.md` using the [matching rules](#preserve-risk-identity). Keep
the IDs and numbers of existing risks. Show changes to wording, additions,
removals and affected references.

```text
Component risks
  Unchanged: #1, #2, #4
  Reworded:  #3
  Added:     #7, menu lookup failure
  Removed:   #5, weak reasoning for rare categories
  Review:    reasoning_quality still refers to #5
```

Check each proposed removal against the dataset and metric sections. If
any reference would break, flag it and resolve the mapping before removing
the risk. Hand dataset changes to `eval-curate-dataset`.

### `update` with a metric name

Read the existing section and reconstruct the metric from Steps 1.1–1.3.
Compare implementation, purpose, threshold and covered risks field by
field. Apply the requested changes and update the summary and pass rule.

### `audit`

Compare the evidence from Step 1 with `METRICS.md`. Use these categories
to separate documentation fixes from code and dataset issues.

| Finding | Evidence | Suggested action |
|---|---|---|
| `MISSING` | An implemented metric has no section. | Draft it as in `add-metric`. |
| `STALE` | A documented check has no implementation. | Verify a rename or intentional removal before changing the section. |
| `DRIFT-THRESHOLD` | A metric threshold differs from the code. | Show both values and update the documented condition. |
| `DRIFT-COVERAGE` | A metric refers to an unknown risk number. | Restore the correct risk or fix the reference. |
| `DRIFT-RISKS` | The component map and risk table disagree. | Run a risk sync after checking which risks changed. |
| `DRIFT-RISK-ID` | A case points to an unknown ID or a risk has no targeted case. | Correct the documented ID if warranted. Otherwise report the dataset issue or coverage gap. |
| `DRIFT-CASE-STATUS` | A status is invalid or documented coverage differs from the dataset. | Refer invalid statuses to the dataset owner. Update coverage counts from verified cases. |
| `DRIFT-PASS-THRESHOLD` | The reported pass rate threshold differs from the dataset or loader. | Show both values and document the active one. |
| `DRIFT-JUDGE-CRITERIA` | The judge's criteria or error handling differ from the document. | Show the mismatch and flag any missing required checks. |
| `DEAD CODE` | An implemented metric has no caller after tracing the call path. | Ask the owner whether to connect or remove it. Leave code unchanged. |

Report the evidence and proposed changes separately. Include file paths,
function names and case IDs where they help the reviewer.

```text
Audit of tests/offline/<component>/METRICS.md on <date>

Documentation changes
[MISSING] <metric_name> in <path> has no section.
          Add the section and its role.
[DRIFT-THRESHOLD] <metric_name> has <X> in the document and <Y> in code.
                  Document <Y>.

Outside this skill
[DEAD CODE] <name> in metrics.py has no caller.
[DRIFT-RISK-ID] <risk_id> has no targeted dataset case.

[OK] <metric_1>, <metric_2>, ...
Totals: <N> missing, <M> mismatches, <K> stale, <L> unused checks
```

Offer the following choices when the user has requested corrections.

- `a` — Apply all agreed documentation fixes.
- `s` — Review individual findings and choose which ones to apply.
- `m` — Add only missing metric sections.
- `q` — Finish with the report and leave the files unchanged.

If requested, record unresolved findings in `METRICS_AUDIT_TODO.md`.
Include the evidence and the decision needed from the owner. Never change
the document to make an invalid dataset value appear valid.

### `remove-metric`

1. Show the metric section and verify that removal is intentional.
2. Preview removal of its section, role and any pass conditions.
3. Check for remaining references and identify risks that would lose their
   only check. Preserve risk IDs and their numbers.
4. Confirm any unresolved removal decision before writing. This mode removes
   one metric and leaves the component document in place.

## Step 3. Reconcile the document

For every mode that writes changes, update the document as a whole.

1. Match the roles table to the current metrics. Include each metric's
   name, role, failure modes and covered risks.
2. Rebuild the numbered pass rule from the implementation. Identify
   required checks, optional diagnostics, invalid runs and the aggregate
   threshold.
3. Verify that every `#N` reference leads to a risk in **Component risks**.
   Include unresolved links in the findings.
4. Save the agreed changes together in one edit.

## Step 4. Validate

Check the document manually.

- Tables have consistent column counts and all code fences are closed.
- The same snake_case metric names appear in headings, the roles table and
  any pass conditions that reference them.
- Risk numbers and IDs are unique. Numbering starts at `#1` for a new file.
  A gap after a removal is valid. Every metric reference resolves.
- `pass_threshold` matches the dataset or the verified loader default.
- Every dataset `risk_id` resolves to the intended risk. Every `case_status`
  is `stable` or `candidate`. Document gaps in targeted coverage.
- Each judge metric has explicit criteria and a description of what
  happens if the judge is unavailable.

From the project root, run both checks with the project's Python environment.
Activate its virtual environment, use the interpreter's absolute path or
prefix the commands with `poetry run` in a Poetry project.

```bash
python -m tests.offline.metrics_audit
python -m tests.offline.dataset_lint
```

Both commands scan all components by default. Separate findings for the
requested component from unrelated findings. Verify the expected risk IDs
and counts in the audit output even when the command succeeds. It reports
uncovered risks as warnings. Dataset lint checks schema and references.
For failures best simulated in a unit test, link the test from the risk row
using the label `Unit test` and target `test_<risk_name>.py`. Use a matching top-level test function
and replace dots inside the risk name with underscores. Verify it with pytest.
Keep the dataset count at zero when coverage comes only from the linked test.
Neither command verifies the prose, the scoring logic or the judge prompt.

## Templates

### Document template

Use English for new documents. Keep the exact heading `## Component risks`
so the risk parser can find the table. Use the actual component prefix
in each ID. Replace all placeholders and omit unused sections.

```markdown
# <Component name> metrics

## What the eval checks

<Describe the component's output, evaluation scope and checks in two or three sentences.>

## Component risks

| # | Risk | Impact |
|---|---|---|
| #1 | `<component>.<risk_name>` — <failure mode> | <user-visible consequence> |
| #2 | `<component>.<another_risk>` — <failure mode> | <consequence> |

<Summarize stable and candidate coverage and any gaps by risk.>

## Deterministic metrics

<Insert one section per deterministic metric.>

## Judge metrics

<Include only if the component uses a judge.>

## Combining metrics

| Metric | Role | What it catches | Risks |
|---|---|---|---|
| `<metric_1>` | Main check | <failure mode> | #1 |
| `<metric_2>` | Semantic check | <failure modes> | #1, #2 |

1. A case passes when <exact condition for each required check>.
2. The run requires `pass_threshold = <value>` over <selected cases>.
3. <Describe any additional validity requirements and PR checks.>
```

### Metric templates

For a deterministic check, use a section like this one.

```markdown
### 1. <metric_name>

**Implementation** — <Which fields are extracted and how they are compared.>

**Purpose** — <What this check measures.>

**Range** — <Boolean or numeric range.>

**Pass condition** — <Exact match or threshold expression.>

**What it catches** — <Concrete failure modes.>

**Covers** — #1.
```

For a judge metric, document the criteria from the implementation. Adapt the
verdict fields to the actual schema.

```markdown
### 2. <metric_name>

**Implementation** — The judge in `tests/offline/<component>/llm_judge.py`
receives <inputs> and evaluates <output>.

**Purpose** — <Question the judge answers.>

**Range** — Boolean (`correct` is `true` or `false`).

**Evaluation criteria**

- `correct = true` — <positive criteria from the system prompt>
- `correct = false` — <negative criteria from the system prompt>

**Pass condition** — <How the verdict affects the case.>

**What it catches** — <Failures that deterministic checks miss.>

**Limitations** — The verdict can vary between runs. Timeouts or invalid
JSON can prevent a verdict. If a required verdict is missing, the case
cannot pass and the run is invalid for PR decisions.

**Covers** — #1, #2.
```

Example of a risk row and a corresponding metric row in separate tables.

```markdown
| #2 | `local_model.wrong_fields` — wrong pizza details | The plan changes the type, size or quantity. |

| `pizza_fields_match` | Order details | Incorrect fields, missing or extra items | #2, #3 |
```

## Reference

### Preserve risk identity

When synchronizing `COMPONENTS.md` and `METRICS.md`, match risks in this order.

1. Match identical explicit `risk_id` values even when the wording changed.
   Never combine two different explicit IDs based on similar wording.
2. For unmatched risks where at least one side lacks an ID, tokenize the
   descriptions. A Jaccard similarity of at least 0.5 (shared tokens divided
   by all distinct tokens) suggests a possible match. Confirm ambiguous
   matches by meaning, especially after translation.
3. For a match, preserve the existing `#N` and the ID used by the dataset.
   If only the component map provides an ID, check existing references
   before adopting it. A numbered row without an explicit ID may already
   be referenced as `<component>.risk_<N>`.
4. Give each new risk a number above the current maximum. Carry over its
   explicit ID or agree on a unique ID in the component namespace.
5. Flag removals and list the affected metrics and cases. Keep the numbers
   of all surviving risks.

### Related skills and examples

- `eval-create-suite` proposes metrics in Step 4 and calls
  `eval-document-metrics <component> --mode=init` after generating the component
  files in Step 8.10.
- `eval-map-components` owns `COMPONENTS.md` and delegates risk changes to
  `eval-document-metrics <component> --mode=update` after saving the component map.
- `eval-tune-prompt` reads **Component risks** and the case results'
  `risk_id` values when classifying regressions.
- `eval-curate-dataset` owns dataset changes. Run a metrics audit after adding,
  replacing or promoting cases.
- If another component has similar outputs, read its `METRICS.md` for an
  example. In the Pizza Counter demo, `local_model.wrong_fields` maps to
  `pizza_fields_match`. A tool-calling agent might check the tool name and
  the size argument separately.

### Style

Write in English. Use bold field labels, snake_case metric names and
`#N` risk numbers. Put file names and paths in backticks and give paths
relative to the project root. Copy threshold literals from the code,
for example `0.75`. Preserve all identifiers when translating prose.

## Finishing checklist

- [ ] The requested draft, update or read-only audit is complete.
- [ ] The roles table, required checks and `passed` rule agree with the code.
- [ ] Existing risk identities are preserved and references resolve.
- [ ] The documented coverage matches the dataset, including gaps.
- [ ] Both checks in Step 4 ran in the project environment, or the report
      explains the blocker and which checks remain unverified.
- [ ] Any agreed follow-up items are in `METRICS_AUDIT_TODO.md`.
- [ ] For `init`, ask the eval owner to review whether the metrics cover
      the important risks.

Report the number of sections added, updated and removed, the validation
results, any follow-up items and open questions for the eval owner.
