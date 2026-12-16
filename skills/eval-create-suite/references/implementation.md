## Step 8. Generate the component files

After the design is approved, create the following files in
`tests/offline/<component>/`. Keep responsibilities separate so evaluation
and comparison run the same code on the same inputs.

### 8.1. `__init__.py`

Create an empty file for the new package.

### 8.2. `runner.py`

Use the entry point, prompt source, and instruction override from Step 0.
The runner must execute the same component logic with the current prompt
and with the text supplied by comparison. Stub external tools that would
perform real actions.

**Direct calls.** Call the same function or class as the application, using
its model configuration and actual return type. When testing the model,
disable any fallback if the interface allows it. Record transport errors
in run diagnostics separately from metric failures.

**SDK adapters.** For agents assembled from YAML, use the verified
configuration path and existing factories. Use `APP_NAME`,
`shared.agent_builder.build_routed_model()`, and SDK environment helpers
only if the project uses them.

Choose a setup based on how the application supplies context.

| Production setup | Eval setup |
|---|---|
| An ADK agent follows another agent and reads `session.state` keys | A. Sequential pipeline |
| A subagent receives control through `transfer_to_agent` and the root handler supplies `state_delta` | B. Orchestrator and subagent |
| A LangGraph `StateGraph` node receives a `TypedDict` through graph edges | A. Sequential pipeline |

**A. Sequential pipeline.** If the menu agent reads the cart and menu from
`session.state`, populate the same keys. Omit an artificial user message
only if the real component receives its entire input through state.

**B. Orchestrator and subagent.** For example, an order router might supply
a delivery agent with the items and chosen address. Initialize the isolated
agent's state according to the router's contract. Provide test handlers for
external tools and reproduce the parent graph's handoff mechanism.

**Isolated handoffs.** Check which tools the project's SDK exposes when the
subagent runs without a parent. If the application provides
`transfer_to_agent` through its graph and the isolated agent lacks it, a
handoff can fail with `Tool 'transfer_to_agent' not found`. Register a stub
under the exact name the model calls. For an adapter that exposes functions
by name, the stub and tool list could look like this.

```python
def transfer_to_agent(agent_name: str) -> dict:
    """Acknowledge a handoff without invoking another agent."""
    return {"status": "transferred", "agent_name": agent_name}


# In the isolated agent factory, alongside the project's delivery stub
tools = [_stub_quote_delivery, transfer_to_agent]
```

Verify that the SDK registers the expected name only once. The evaluator
records the event separately. A printed tool name and a real invocation
must produce different observations (Step 8.4).

### 8.3. `metrics.py`

- Define a result dataclass containing the metric values and a `test_case_id`
  equal to the input `case_id`. The bundled comparison helper pairs OLD and
  NEW results by this ID.
- Store `passed` as a Boolean dataclass field. The JSON writer uses
  `dataclasses.asdict()`, which omits computed properties. Set `passed=True`
  only when every required check for that case succeeds.
- Compute the deterministic checks in `evaluate()`, using focused helpers
  for individual metrics.
- If a required judge verdict is unavailable, record the reason, keep the
  case from passing, and call
  `mark_run_invalid(reason="missing_judge_verdict", case_id=case_id)`
  from `shared/diagnostics.py` or the project's equivalent. Keep deterministic
  results available for diagnosis. The run cannot support a PR decision.

**Optional check for prohibited wording.** If the prompt explicitly forbids
certain phrases, a deterministic `no_banned_phrases` metric can catch them.

```python
BANNED_PHRASES = [
    "delivery in 10 minutes",
    "guaranteed arrival in 10 minutes",
]


def _check_banned_phrases(text: str) -> bool:
    text_lower = text.lower()
    return not any(phrase.lower() in text_lower for phrase in BANNED_PHRASES)
```

Use the actual phrases from the prompt. If a promise is forbidden only
before an estimate has been calculated, apply the check to cases with that
precondition. This is also useful for subagents that must hand off a request
instead of sending a particular reply. Check the handoff itself separately.

### 8.4. `evaluator.py`

- Run one case through the real interface in `_run_single_case()` or an
  equivalent helper. Apply deterministic checks and any agreed LLM judge.
- Use `run_cases()` for batches. Limit concurrency with `DEFAULT_CONCURRENCY`
  and use the project's retry policy. Keep one result per selected case.
- Implement `<Component>Eval(EvalComponentBase)` from
  `shared/eval_component_base.py`. Set `name` and `report_path`. Accept
  `selection: CaseSelection | None = None` at construction so the evaluator
  works both with CLI filters and without arguments.
- Implement `async def _run_evaluation(self)`. Load the dataset and threshold
  with `load_dataset()`, apply `select_cases(dataset["test_cases"], selection)`,
  call `configure_run(...)`, build the component, and run the batch. Return
  `(results, pass_threshold)`. An existing `run_evaluation()` helper can do
  this work.
- Implement `print_report(self, results)`. Inherit `run()`, `save_report()`,
  and `all_passed()`. Use `run_component_cli` from the same base module for
  the direct evaluator entry point.

```python
if __name__ == "__main__":
    run_component_cli(ExampleEval())
```

**Observe tool calls and outputs.** For a direct call, evaluate the returned
value. For an SDK pipeline, use the installed SDK's event API. For example,
an ADK event's `is_final_response()` can identify final text or structured
output.

In setup B, handing a request back to the orchestrator can be the expected
outcome. Check for transfers before leaving the event loop, even if the
event has no final response text. Track `did_escalate` using the signals
available in the project's SDK.

1. Inspect `event.get_function_calls()` for `call.name == "transfer_to_agent"`
   and check `call.args.get("agent_name")` against the intended destination.
2. Check `event.actions.transfer_to_agent` when the SDK exposes the actual
   transfer action. Distinguish a requested call from an executed transfer
   when the contract requires execution.
3. Record text such as `transfer_to_agent(...)` in a customer reply
   separately. Printed text alone cannot establish that the handoff occurred.

Test the detector with both a real transfer event and plain text containing
the same tool name. Verify the metric against the recorded events.

### 8.5. `llm_judge.py` (only if selected)

Implement the system prompt, user template, and Pydantic verdict from Step 7.
Use `call_judge()` from `shared/llm_judge_base.py` for each
`evaluate_<metric>()`. For example, the following function assumes that
`Verdict` and both prompt constants are defined in this module.

```python
from tests.offline.shared.llm_judge_base import call_judge


async def evaluate_semantic_match(case_input, generated, expected, model: str) -> Verdict:
    user_prompt = _JUDGE_USER_TEMPLATE.format(
        case_input=case_input, generated=generated, expected=expected
    )
    return await call_judge(
        model=model,
        system_prompt=_JUDGE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_format=Verdict,
        max_tokens=128,
    )
```

Adjust the token budget to the verdict. Implement a component helper such
as `enrich_with_llm_metric()` to attach the verdict to `MetricResult` and
finalize `passed`. Handle a
missing required verdict as specified in Step 8.3, including when a diagnostic
comparison deliberately skips a required judge.

### 8.6. `report.py`

Implement `print_report(results)` with case IDs, pass or fail labels, and
readable indicators for individual metrics. Show invalidity reasons where
applicable.

### 8.7. `comparison_report.py`

Implement `print_comparison_report(n_cases, results_old, results_new, binary_ci)`
to summarize paired results and the bootstrap confidence interval. Reuse
`box_top`, `box_line`, `box_bottom`, and `verdict_icon` from
`shared.comparison_report` where useful.

### 8.8. `compare.py`

Expose an async `run_compare_for_args(args) -> bool` adapter for the shared
`python -m tests.offline.compare` CLI. Inspect the local signature of
`shared.compare_utils.run_comparison_flow()`, especially in older projects.

- Define `PROMPT_PATH` relative to the repository root. Supply a
  `parse_prompt(content)` function that extracts the instruction from YAML,
  a Python constant, or plain text. Use the same parser for Git and the
  working copy.
- Pass the dataset path, model, ref, bootstrap count, judge setting,
  concurrency, `selection_from_compare_args(args)`, and report callback.
- Supply an async `build_and_run(old_instruction, new_instruction, cases, skip_llm_judge, concurrency)`
  callback. Run both instructions on the same selected cases. Return
  `(results_old, results_new)` in dataset order. Check that each side has
  exactly one result per case with the expected `test_case_id` and Boolean
  `passed`.
- Let the comparison helper configure and finish the run. Calling
  `configure_run()` again inside the callback resets diagnostic state.

Follow an existing project's CLI contract if it uses separate entry points.

### 8.9. `dataset.yaml`

Use the approved `pass_threshold` and cases from Step 5. Validate the cases
against the schema. Confirm that each `risk_id` uses the component namespace.

### 8.10. `METRICS.md`

After generating `metrics.py`, `evaluator.py`, `dataset.yaml`, and any
`llm_judge.py`, invoke `eval-document-metrics <component> --mode=init` for a new
document. For an existing document, follow the audit path from Step 4.

Have the skill perform the following checks and edits.

- Read the code and dataset to identify implementations, thresholds, and
  execution order.
- Import the numbered risks from `COMPONENTS.md` and preserve their IDs in
  the `## Component risks` section.
- Document each metric's implementation, meaning, range, pass rule, value,
  and covered risks.
- Summarize metric roles, the case-level `passed` rule, and the dataset
  threshold. Reconcile these with the approved design from Step 4.

Use `eval-document-metrics` for corrections. Verify the dataset against the
resulting risk definitions, replacing `NAME` with the component ID.

```sh
python -m tests.offline.dataset_lint tests/offline/NAME/dataset.yaml
python -m tests.offline.metrics_audit
```

Check the parsed risks and coverage as well as the exit status. Report
untested risks and cases still awaiting review.

---

## Step 9. Register the component

### 9.1. Connect the CLI and PR planner

In the bundled `tests/offline/registry.py`, add **one entry** for `run`,
`run_all`, `compare`, and PR planning. The evaluator factory must work with
no arguments and accept `selection=`. The comparison handler must be async,
take parsed CLI arguments, and return a Boolean.

Keep adapter imports with the other imports at the top of the module.

```python
from tests.offline.example.compare import PROMPT_PATH, run_compare_for_args
from tests.offline.example.evaluator import ExampleEval
```

Add the registration after the declaration of `COMPONENTS`.

```python
COMPONENTS["example"] = Component(ExampleEval, run_compare_for_args, prompt_path=PROMPT_PATH)
```

Pass the same `PROMPT_PATH` to `run_comparison_flow()` so the PR planner
can identify changes to that file. If other application files affect the
result, declare their repository-relative paths in `dependency_paths`.
For an adapter that imports rules from `language.py`, add
`dependency_paths=("language.py",)` to the registration.

If the project's older `Component` dataclass lacks these fields, use the
current scaffold contract, `prompt_path: str | None = None` and
`dependency_paths: tuple[str, ...] = ()`. Check each declared path with
`build_pr_plan(ref="path-check", paths=[path])` from `tests.offline.pr_plan`.
Confirm the component appears in `impacted_components`. A candidate-only
dataset should produce a coverage gap until reviewed cases are promoted.

Keep top-level CLI and registry imports out of the component. If an older
project uses separate registries, trace how each command finds its handlers.
Update every applicable registry and preserve existing entries.

Verify registration with the following commands. Replace `NAME` and `REF`
with the component ID and an existing Git ref containing the prompt file.

```sh
python -m tests.offline.run --component NAME
python -m tests.offline.run_all --component NAME
python -m tests.offline.compare --component NAME --ref REF
```

For an actual comparison, the parsed prompts must differ. If there is no
baseline yet or the prompts are identical, check the CLI with `--help` and
test the adapter with two sample instructions in isolation. Record the
comparison as pending or skipped. Do not edit the application prompt or
create a commit just to run this check.

After a comparison, check the current `tests/offline/results/run.json` for
validity and processed IDs. Confirm the matching `compare.json` has both
OLD and NEW results for the selected cases. A single pair can verify wiring,
but it is insufficient for a bootstrap conclusion.

### 9.2. Identify the project documentation

Locate the project's documentation for the prompt source, run and compare
commands, and component directory. Update it in Step 10.

---
