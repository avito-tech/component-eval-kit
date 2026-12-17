---
name: eval-tune-prompt
metadata:
  version: "0.2.0"
description: >-
  Tune an agent prompt against an existing offline eval. Optionally read a
  Jira issue, compare two prompt versions with paired bootstrap confidence
  intervals, diagnose regressions using METRICS.md, and keep a tuning log
  for each task. Works with Google ADK, LangGraph, LlamaIndex, AutoGen,
  and custom agents.
---

# Tune a prompt with offline evaluation

**Usage** `eval-tune-prompt [<jira-url-or-id> | <component_name>]`

Test one prompt change at a time. Tie each proposed edit to a failed case,
a component risk, or a measurable goal. Show the evidence for keeping or
reverting the change.

Work interactively. At each step, propose a decision and ask for confirmation
if the user has not already made it. Reuse explicit choices.

Interpret the request as follows.

- For a Jira URL or issue key, include Step 0B.
- For a component name such as `menu_agent`, skip Step 0B.
- If the argument is empty, ask which component or issue to work on.

Start with Step 0A for every task. If you need the issue to identify the
component, finish the component-specific checks after Step 0B.

## Artifacts

Use the prompt path from the project profile. Store task logs and reports
under `tests/offline/<component>/`.

| File | When to update it | Contents |
|---|---|---|
| Prompt file | Each agreed edit | Only the intended prompt change |
| `tuning_logs/<TASK>.md` | Every iteration | Decisions, evidence and next steps |
| `reports/final_eval.json` | Finalization | Standalone evaluation of NEW |
| `reports/final_compare.txt` | Finalization | Console output from the paired comparison |
| `reports/final_compare.json` | Finalization | Machine-readable comparison and case results |
| `reports/final_pr_summary.md` | Finalization | PR verdict, failures and gaps |

Keep `reports/iter_*` and `tests/offline/results/` local. Reports can include
inputs, model output, file paths and diagnostics. Review the log and final
artifacts for sensitive content before proposing them for a PR. Use synthetic
or approved sanitized examples. Keep anything unsuitable for sharing local.
Do not stage, commit, push or edit an issue without an explicit request.

---

## Step 0A. Discover the project

### 0A.1. Identify the framework

Check Python imports and confirm which ones the selected component uses.

| Import or pattern | Framework |
|---|---|
| `from google.adk` or `import google.adk` | Google ADK |
| `from langgraph` | LangGraph |
| `llama_index.agent` or `llama_index.core.agent` | LlamaIndex |
| `from autogen` or `import autogen` | AutoGen |
| `from crewai` | CrewAI |
| `from openai` with a project-specific agent loop | Custom |

If none match, read the implementation. A custom component with a working
offline eval is supported.

### 0A.2. Locate the prompt and choose the Python command

Read `tests/offline/registry.py` and the component's evaluator and comparison
adapter. Identify the path and the symbol or key the adapter reads for OLD
and NEW. Verify any path supplied by the user against that code. Use
`COMPONENTS.md` and the component source as pointers. For example, Pizza
Counter reads the `PROMPT` string in `local_model.py`. Other projects may
read `instruction` or `prompt` from a YAML file.

If the adapter leaves the path unclear, look for likely files.

```text
**/agent_configs/*.yaml
**/agents/*.yaml
**/agents/*.yml
**/agents/configs/*.yaml
data/*/agent_configs/*.yaml
**/prompts/*.yaml
**/config*/agents/*.yaml
```

Look for `instruction`, `prompt`, `tools`, `agent_class`, `model` or
`sub_agents`. Other paths such as `src/order_prompt.yaml` are possible.
Resolve ambiguity with the user and verify that the adapter reads the
selected prompt before editing.

Use the Python command specified by the user, documented by the project,
or available in the active environment. Run the following from the
repository root in Bash or Zsh. Keep the command in an array. For Poetry,
use `eval_python=(poetry run python)` if that is how this project runs.

```bash
eval_python=(python)
"${eval_python[@]}" -m tests.offline.run --help
"${eval_python[@]}" -m tests.offline.compare --help
```

Verify that both commands support the component and the filters you need.
If the component lacks an offline eval, use `eval-create-suite` first.

### 0A.3. Confirm the profile

```text
Project discovery
Framework       custom
Component       local_model
Prompt          local_model.py, symbol PROMPT
Python          python
COMPONENTS.md   present
```

Resolve any open choices. Save the verified repository-relative path in
`prompt_file` and the registered component name in `component`. Use these
variables throughout. The following assignments illustrate Pizza Counter.

```bash
component=local_model
prompt_file=local_model.py
component_dir="tests/offline/$component"
reports="$component_dir/reports"
results=tests/offline/results
```

## Step 0B. Read a Jira issue if supplied

If an issue was supplied, follow the [issue and coverage checks](references/jira.md)
to extract the goal, confirm it and identify missing cases.

## Step 1. Identify the task and inspect the working tree

### 1.1. Choose a log

Use the component from the issue or the argument. Ask if it is still unknown.
Use the Jira key as `task` when available. Otherwise, follow these steps.

1. Check `git symbolic-ref --quiet --short HEAD` for a key such as `PIZZA-1`
   in `feature/PIZZA-1-menu`. Record a detached HEAD if applicable.
2. For work without Jira, resume an open freeform log only if the component,
   goal and base match. For a new task, use a name such as
   `2026-04-17-freeform.md`.
3. If several logs could match or no name is clear, ask which log to use.

Use a safe filename stem such as `task=PIZZA-1` and keep the log inside
`tuning_logs/`.

### 1.2. Inspect the prompt and revision

Read the working prompt at the key or symbol verified in Step 0A. Check for
unstaged, staged and untracked changes.

```bash
git status --short
git diff -- "$prompt_file"
git diff --cached -- "$prompt_file"
```

Set `base` to the agreed Git reference or local tree object ID. If the user
did not specify one, identify the available project base branch and resolve
any ambiguity. The demo uses `base=HEAD` in a clone with a committed prompt.
A repository without a first commit needs an existing local tree containing
the baseline prompt or another usable revision.

```bash
git rev-parse --verify --end-of-options "$base"
git show "${base}:${prompt_file}"
```

Compare the parsed prompt text from the base (OLD) with the working copy
(NEW). The generic comparison uses the current evaluator, dependencies and
dataset for both prompts. Do not switch branches or change the index to
read OLD. Note other edits that could affect the experiment.

Read the last iteration from `$component_dir/tuning_logs/$task.md` if it
exists. Check the original goal, base and all previous “Do not repeat”
entries. Choose the next unused iteration number, starting at 1. Avoid
overwriting reports from other tasks that used the same number.

### 1.3. Summarize the starting point

```text
Component       menu_agent
Prompt          prompts/menu.yaml, key instruction
State           uncommitted changes (+8 -3)
Task            PIZZA-1, tuning_logs/PIZZA-1.md
Branch          feature/PIZZA-1-menu
Base            master
Last iteration  #2, 2026-04-16, inconclusive CI, 5 regressions
Do not repeat   Removing the request context led to hallucinations.
```

Confirm any unresolved parameters, including the base, before running.

---

## Step 2. State the hypothesis

### 2.1. If the prompt has changed

Summarize what was added, removed or reworded. Use the user's edited prompt
as NEW. Identify the cases and metrics you expect to improve and the behavior
that should stay unchanged.

### 2.2. If OLD and NEW are identical

Ask what the user wants to change or propose a specific edit based on the
goal, the previous log entry and known unsuccessful attempts. Apply the
agreed edit to the prompt alone. Keep the pre-edit text so you can reverse
this change without discarding other work. Confirm the adapter now sees a
difference. An identical prompt causes the comparison to be skipped.

### 2.3. Classify the change

See `tests/offline/DATASET_UPDATE_METHODOLOGY.md`.

| Scenario | Evidence | Action |
|---|---|---|
| 2. Wording change | The intended behavior and expected outputs still apply | Continue to Step 3 |
| 3. Semantic change | The decision rule or output format changed and expected outputs are stale | Pause tuning and review the dataset |

For Scenario 3, explain why the old labels no longer measure the intended
behavior. Follow the methodology to review affected expectations, including
stable cases, and revisit metrics if needed. Use the `eval-curate-dataset`
labeling workflow for the review and to add new examples. Rotating
candidates alone cannot update outdated expectations in stable cases.
Resume comparison only when both prompts can be scored against the agreed
contract. Never copy unreviewed output from NEW into the expected fields.

---

## Step 3. Plan the checks

Set `iteration` to the number chosen in Step 1. The examples below use 3.
Generate a plan from the diff. This writes reports and leaves source files
unchanged.

```bash
iteration=3
prefix="$reports/iter_$iteration"
mkdir -p "$reports"
"${eval_python[@]}" -m tests.offline.pr_plan --ref "$base" \
  --json-path "${prefix}_pr_plan.json" \
  --md-path "${prefix}_pr_plan.md"
```

Check the impacted components, recommended commands and stable coverage.
For individual `risk_id` gaps, inspect `METRICS.md` and run
`"${eval_python[@]}" -m tests.offline.metrics_audit --json`. Decide whether
to add a missing regression case with `eval-curate-dataset` before measuring
the change. Refresh the plan after any dataset update.

The planner includes untracked files unless Git ignores them. It uses
the registry to map prompts and dependencies to components. If a changed
prompt has no owner in the plan, verify the adapter and the registry
before proceeding. Regenerate the plan if the affected components change.

## Steps 4–6. Evaluate and compare the prompts

Follow the [evaluation and comparison procedure](references/evaluation.md) to evaluate NEW,
verify the run, compare paired cases and interpret the confidence interval.
Review failed stable cases even when the average improves.

## Step 7. Diagnose regressions by metric and risk

### 7a. Break down the metrics

Use the metric names, denominators and passing rules from the current
component. This synthetic example shows counts of passes. The delta is a
count, and cases may fail several metrics.

```text
Metric              OLD       NEW       Delta   Pass to fail
domain_match        128/140   125/140      -3   TC-034, TC-089, TC-112
format_valid        139/140   137/140      -2   TC-055, TC-089
ask_user_match      125/140   125/140       0   -
reasoning_quality   122/140   118/140      -4   TC-012, TC-034, TC-055, TC-101

Several regressions on one case: TC-034, TC-055, TC-089
```

Investigate overlapping failures first. A single change may explain several
metric regressions. Count unique failed cases separately from metric failures.

### 7b. Classify each failure

Read the **Component risks** section of
`tests/offline/<component>/METRICS.md`. Link each case to its `risk_id`.
Add the risk number where the document provides one. The following
categories and numbers illustrate a fictional menu agent.

| Metric | Category | Evidence | Example risk |
|---|---|---|---|
| `format_valid` | `format_break` | Output was valid and is now malformed | #6 Invalid format |
| `domain_match` | `domain_shift` | NEW routes a previously correct query to the wrong domain | #1 Misclassification |
| `ask_user_match` | `over_ask` | NEW asks an unnecessary question | #4 Clarification |
| `ask_user_match` | `under_ask` | NEW omits a required question | #4 Clarification |
| `reasoning_quality` | `hallucination` | NEW introduces facts absent from the conversation and retrieved sources | #3 Unsupported facts |
| `reasoning_quality` | `fact_loss` | NEW omits an essential fact | #2 Missing facts |
| `reasoning_quality` | `contradiction` | Fields in the output conflict | #7 Contradictions |
| `reasoning_quality` | `judge_overstrict` | Output meets the rubric but the judge rejects it | Review judge calibration |
| Any | `infra_invalid_run` | Terminal gateway error, call limit, open circuit or incomplete selection | Rerun after recovery |

Adapt this table to the component. An order agent might check `tool_called`
and `tool_call_count`. Pizza Counter checks `completion_valid`,
`intent_matches`, `actions_match` and `pizza_fields_match`. Read actual
metric fields even when `failed_metrics` is empty.

Keep infrastructure failures separate from prompt, judge and dataset
defects. Record them in the tuning log and follow Step 5 for invalid runs.
For older documents missing a risk section, use descriptive categories,
flag missing risk mappings and suggest `eval-document-metrics`. Do not invent risk
IDs or copy another component's numbering.

### 7c. Review each regression

Show the user a concise case comparison from the paired JSON and the
standalone NEW run. Include only fields the adapter captured. Distinguish
evidence from hypotheses.

```text
TC-034   domain_match and reasoning_quality
Input       Can I order pizza without cheese?
Expected    IN_DOMAIN
OLD         IN_DOMAIN, extracted the request correctly
NEW         OUT_OF_DOMAIN
NEW reason  “Removing cheese changes the recipe, so this is outside the menu.”
Judge OLD   correct=true
Judge NEW   correct=false, classification conflicts with the expected domain
Category    domain_shift (#1)
Hypothesis  The new wording excludes supported topping changes.

Keep this classification or revise it?
```

Collect the agreed classifications. Use the same approach for improvements.

### 7d. Check every issue example

For each example from Step 0B, report whether it improved, stayed fixed,
regressed, still fails, or was absent from the selection. Highlight
unresolved examples even if the CI is positive.

```text
PIZZA-1     Four examples
TC-088      No cheese       fail → pass
TC-093      Double cheese   fail → pass
TC-117      Thin crust      fail → pass
TC-129      No onions       fail → fail

TC-129 still fails. Investigate it before finalizing.
```

---

## Step 8. Recommend the next edit

### 8.1. Summarize the evidence

Count unique cases and list overlaps. For example, an iteration might
have these primary classifications.

```text
Regressions      5
  format_break   2   TC-055, TC-089
  domain_shift   2   TC-034, TC-112
  hallucination  1   TC-012

Improvements     3
  domain_match   3   TC-088, TC-093, TC-117 from the issue
```

### 8.2. Match suggestions to failure patterns

Use these heuristics to propose tests for the next iteration.

- At least two `format_break` cases. Specify required fields and add a valid example.
- At least two `hallucination` cases. Limit factual claims to the conversation and retrieved sources.
- At least two `fact_loss` cases. Name the essential parameters the model must preserve.
- At least three `judge_overstrict` cases in this iteration. Pause prompt edits and review the judge and rubric using `eval-create-suite`.
- If the target metric improves while the CI includes zero, document any trade-offs and quantify the remaining failures. Treat this as a lead to investigate.
- If an issue remains unresolved or stable cases fail, prioritize those cases before finalization.

### 8.3. Offer two or three concrete options

Tie each option to cases and explain the expected effect.

1. Add “Requests to remove cheese or replace a topping are pizza orders.
   Check the menu to see which changes are available.” Test TC-034 and TC-112.
2. Restore “Use one or two lines in Notes to describe special requests.”
   Test TC-055 and TC-089.
3. Retain the request context. Removing it led to hallucinations in iteration 2.

## Step 9. Append to the tuning log

Record each attempt in `tests/offline/<component>/tuning_logs/<TASK>.md`
using the [tuning log format](references/tuning-log.md). Keep earlier entries
and include any failed or skipped checks.

## Step 10. Choose the next action

```text
Iteration <N> recorded in tuning_logs/<TASK>.md.

[c] Continue with another change, starting at Step 2.
[f] Finalize the current iteration using Step 11.
[r] Reverse this iteration's edit and return to Step 2.
```

For a reversal, show the exact change to undo. Reverse only the agreed
edit, preserving user changes, the index and unrelated work. If edits
overlap and the intended result is unclear, resolve the conflict with the
user before making changes.

Offer finalization for the latest iteration only. Require valid, current
standalone and paired results. Rerun stale or invalid checks, and cover
the full stable set for a PR decision. Review individual regressions, even
on a passing summary. Do not recommend finalization with unresolved issue
examples, a stable rate below the threshold or a significant regression.
An inconclusive interval can be acceptable when the target improves,
trade-offs are understood and the PR checks pass. Avoid claiming a proven
improvement from an inconclusive interval.

## Step 11. Finalize the chosen iteration

For the selected iteration, follow the [finalization checks](references/finalization.md).
Verify the PR evidence and exclusions, then propose the change set.
Leave staging and commits to the user unless explicitly requested.

## Edge cases

| Situation | Action |
|---|---|
| No component eval | Start with `eval-create-suite` |
| Expected outputs no longer match the intended behavior | Pause at Step 2.3 and follow Scenario 3 |
| Uncommitted changes elsewhere | Preserve them and note potential effects on the comparison |
| Issue examples missing from the dataset | Offer to add sanitized equivalents with `eval-curate-dataset` |
| Three or more consecutive inconclusive intervals | Consult `tests/offline/DATASET_SIZING.md` for the effect size of interest |
| `judge_overstrict` accounts for at least 30% of regressions across the last three or more iterations | Pause and review the component judge, for example `llm_judge.py`. See Step 8.2 for the single-iteration rule |
| Adapter or model unavailable | Report the error, check the selected provider and identify model-dependent checks |
| Project base branch unavailable | Use an agreed local revision or ask for a usable base |
| OLD and NEW identical or no selected pairs | Record the skipped run and resolve the cause before comparing |

## Reference

Use the project's existing Python modules. This skill edits prompt text,
logs and reports. It does not implement new evaluators.

| Module | Purpose |
|---|---|
| `tests.offline.run` | Evaluate NEW |
| `tests.offline.pr_plan` | Identify affected components and recommended checks |
| `tests.offline.metrics_audit` | Inspect coverage by risk |
| `tests.offline.compare` | Compare paired outputs and write `compare.json` and `run.json` |
| `tests.offline.pr_summary` | Check the saved evidence and generate the PR verdict |

Use `COMPONENTS.md` for the component map, `METRICS.md` for risks and
scoring, and `dataset.yaml` for expectations, statuses and case IDs.
Read `tests/offline/EVALUATION_GUIDE.md` for the bootstrap procedure and
`tests/offline/DATASET_UPDATE_METHODOLOGY.md` for the four change scenarios.
