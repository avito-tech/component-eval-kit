---
name: eval-create-suite
metadata:
  version: "0.2.1"
description: >-
  Create an offline eval for one agent component in a Google ADK, LangGraph,
  LlamaIndex, AutoGen, or custom project. Build a dataset, metrics, an evaluator,
  prompt comparison, and reports. Add an LLM judge only for an agreed semantic
  metric. Use eval-setup first if tests/offline/shared/ is missing.
---

# Create a component eval

**Usage** `eval-create-suite <component_name>`

Use the request to identify the component. Prefer its `snake_case` name,
such as `menu_agent` or `delivery_agent`. You can also resolve a partial name
or a source file in Step 1.

For related skills, open the sibling `<skill-name>/SKILL.md` in the same kit
or select that skill in the client. Treat usage examples as requests to the
agent. Run only the shell commands from the target project's root.

Work interactively. At each step, propose a decision and wait for confirmation
or corrections where the user has not already decided. Carry approved choices
forward. Keep the application code and prompt unchanged while building the eval.

---

## Step 0. Check the project and eval infrastructure

Discover the layout on each run. Projects can use different SDKs, prompt
formats, and component boundaries.

### 0.1. Check the shared files

Verify that `tests/offline/shared/` contains the scaffold's core modules,
including `bootstrap.py`, `compare_utils.py`, `eval_component_base.py`,
`comparison_report.py`, `retry.py`, `constants.py`, `config.py`,
`diagnostics.py`, `case_schema.py`, `case_selection.py`, `dataset_utils.py`,
and `report_utils.py`. Check `agent_builder.py`, `litellm_setup.py`, and
`model_environment.py` only if the selected SDK adapter uses them. Check
`llm_judge_base.py` if the user chooses a judge.

If the core is missing or incomplete, list the missing files, stop component
generation, and explain how to resume.

```text
The shared eval infrastructure is incomplete.
Run eval-setup to install or sync the shared modules and guides.
Then resume eval-create-suite <component>.
```

Choose the project's Python environment from the request, README, or active
environment. Run commands from the project root. In this guide, `python`
stands for that interpreter or launcher, such as `poetry run python`.

### 0.2. Identify the project layout

Search application imports for framework clues. Check that the component
actually uses the framework you find.

| Import pattern | Framework |
|---|---|
| `from google.adk` | Google ADK |
| `from langgraph` | LangGraph |
| `from llama_index.agent` or `from llama_index.core.agent` | LlamaIndex |
| `from autogen` | AutoGen |
| `from crewai` | CrewAI |

Look for agent configuration in this order.

1. `**/agent_configs/*.yaml`
2. `**/agents/*.yaml` or `**/agents/configs/*.yaml`
3. `data/*/agent_configs/*.yaml`
4. `**/prompts/*.yaml`
5. Inline Python definitions, including prompt constants

Find where the application assembles the pipeline or graph. Typical files
include `cot_agent.py`, `orchestrator.py`, `main_agent.py`, `pipeline.py`,
and `graph.py`. Look for imports of multiple agent configurations, `Runner(`,
`sub_agents=[...]`, `LlmAgent(`, or `StateGraph(`.

Common source roots include `lib/agents/`, `lib/<project>/agents/`,
`app/agents/`, and `src/agents/`. For a custom application, trace the public
entry point to the function or class that consumes the relevant input and
returns the result. The prompt may live in the same module.

Summarize your findings.

```text
Framework:            <Google ADK / LangGraph / custom / ...>
Agent configuration:  <paths or inline definitions>
Pipeline:             <file>
Agent sources:        <root>
tests/offline/shared/: <present, file count / missing files>
```

If the source confirms a direct call without an SDK, report `custom` and the
files you found. Ask for the path if you cannot locate the component.

### 0.3. Reuse the project layout

Use the paths you verified. Incorporate user corrections, such as a different
configuration directory, before proceeding.

---

## Step 1. Inspect the component

### Resolve the name

Using the paths from Step 0, match the argument against the following sources
in order.

1. A section heading in `COMPONENTS.md`, if present
2. An agent configuration filename or `name` field
3. A class or function in the application source

Use the only match. If several components match, list them and ask the user
to choose. If none match, ask for the YAML configuration or source path.

### Trace the behavior

Read the instructions, model, tools, and callbacks in the agent configuration,
if present. Inspect the component implementation and its dependencies on
shared state or context. Identify the keys it reads and writes, such as ADK
`session.state` keys or fields in a LangGraph `TypedDict`.

```text
Component:    <name>
Configuration: <YAML path or inline source>
Source:       <files>
Input:        <what the component receives>
Output:       <what it returns>
Callbacks:    <list>
Tools:        <list, if any>
Shared state: <keys read and written>
```

Check the component's entry in `COMPONENTS.md`.

- If the document is missing, use `eval-map-components --mode=init`.
- If the document exists but the entry is missing, use
  `eval-map-components <component> --mode=add`. Let that skill inspect
  the code, propose the section, obtain approval, and write it.
- If the entry exists, summarize its purpose, input, output, and risks.
  Confirm the summary and resolve any differences with the implementation.

Make all architecture documentation changes through `eval-map-components`.
If the component already has an eval, inspect it and agree on the scope of
any additions before writing files. Preserve existing cases and custom code.

---

## Step 2. Classify the output

Choose the types that fit the actual component. The component and metric
names below are examples.

| Output | Example components | Possible metrics |
|---|---|---|
| Text such as a query, summary, or reply | Summarizer, QueryWriter, ResponseWriter | string_similarity, coverage_score, length_check, semantic_match (LLM) |
| Tool choice or invocation | Router, ActionDecider | tool_called, call_count, call_order, call_correctness (LLM) |
| Domain, category, or intent | Classifier, Router, GuardrailClassifier | exact_match, precision, recall, classification_correctness (LLM) |
| Structured JSON or labeled text | Reasoner, SlotFiller, Extractor | schema_validity, field_accuracy, completeness (LLM) |
| Allow or block decision | FunctionalityLimiter, SafetyFilter | true_positive_rate, false_positive_rate, decision_correctness (LLM) |
| Text normalization or translation | Preprocessor, Translator, Formatter | output_correctness, no_information_loss |

Some components return several types, such as a classification inside a
structured object. Explain your choice and confirm it with the user.

---

## Step 3. Identify risks

If `COMPONENTS.md` is missing, use `eval-map-components --mode=init` first.
If only the section is missing, use `eval-map-components <component> --mode=add`.
Read the component's **Runtime risks:** in `COMPONENTS.md`. Add any failure modes
you found in Step 1. Preserve existing risk IDs and distinguish proposed
additions from documented risks.

```text
Risks for <component>

1. <documented risk>
2. <documented risk>
3. <additional risk found in the implementation>
```

Let the user add, remove, or rephrase risks. If the agreed list changes the
component map, use `eval-map-components <component> --mode=update`.

---

## Step 4. Propose metrics and plan METRICS.md

Start with deterministic checks on the schema, fields, values, and events.
Propose an LLM judge only for a specific risk that needs semantic evaluation
beyond those checks.

### Define the metrics

For each metric, describe the following.

- What it measures and which risk numbers or IDs from Step 3 it covers
- The algorithm, range of values, threshold, and rationale
- Its role as a sanity check, primary check, anomaly detector, or semantic
  assessment
- Whether it contributes to the case verdict or summarizes a batch

Explain how the checks work together, which failures each catches, and what
one would miss on its own. If a judge is necessary, describe the deterministic
results available when the judge fails and how that affects run validity.

Use a similar `METRICS.md` from the project as a reference. Include a
coverage table and explain any gaps, such as a risk that requires an
integration test.

| Metric | Role | What it detects | Risks covered |
|---|---|---|---|
| `actions_match` | Order validation | Wrong or missing actions | #1, #3 |

Confirm the proposed metrics, thresholds, and risk coverage.

### Schedule METRICS.md generation

Keep the agreed design for Step 8.10. By then `metrics.py`, `evaluator.py`,
`dataset.yaml`, and any `llm_judge.py` will be available for inspection.
Use `eval-document-metrics <component> --mode=init` there to build the document
from the actual code and risks in `COMPONENTS.md`.

If the user wants an earlier review, present the proposed sections inline.
For an existing `METRICS.md`, run `eval-document-metrics <component> --mode=audit`
after code generation and apply approved updates through that skill.
Delegate all edits to `METRICS.md` to `eval-document-metrics`.

---

## Step 5. Design the dataset

### Case format

Derive the inputs and expected fields from the actual interface and metrics.
Use `tests/offline/shared/case_schema.py` as the contract. In the bundled
scaffold, component inputs live at the case level and `expected` must be a
mapping. For example, a menu classifier could use the following dataset.

```yaml
pass_threshold: 0.9
test_cases:
  - case_id: "TC-001"
    component: "menu_agent"
    risk_id: "menu_agent.wrong_intent"
    case_status: candidate
    user_message: "What pizzas are on the menu?"
    expected:
      intent: menu
    reason: "A question about available pizzas should open the menu."
    added: "2026-01-15"
    # Optional provenance for an approved, sanitized trace
    # source:
    #   type: opik
    #   trace_id: "<trace_id>"
    #   span_id: "<span_id>"
```

Use a unique `case_id`, the component directory name, a documented
`<component>.<risk>` ID, a status, `expected`, and a nonempty `reason`.
Record the actual addition date in ISO 8601 format for rotation. Include
`source` only when appropriate, with a nonempty `source.type` and only
approved identifiers. Legacy top-level `id` and `type` fields are rejected.

New debug, synthetic, and trace-derived cases start as `candidate`.
After reviewing the expected results, use
`eval-curate-dataset <component> --mode=promote` to move approved cases to
`stable`. A model passing its own examples does not validate the labels.

### Dataset size

Use `tests/offline/DATASET_SIZING.md` and the project's risk priorities.
Identify the smallest degradation of interest, state the estimation or
detection goal, and justify the recommended size. Separate the number of
initial candidates from the eventual number of reviewed cases. Propose
a dataset pass threshold and explain why it suits the intended use.

```text
Priority:                     <high / medium / low>
Degradation of interest:      <percentage points>
Recommended size:             <N cases and rationale>
Stable cases after review:    <count>
Initial candidates:           <count>
Dataset pass threshold:       <fraction and rationale>
```

### Examples

Propose three to five cases covering a typical success, an edge case, and
an out-of-domain request where relevant. Confirm the examples, schema, and
target size.

---

## Step 6. Choose when to populate the dataset

Three to five debug cases can exercise the pipeline in Steps 7–11.
Explain how many cases are needed for the evaluation goal from Step 5,
then offer the user a choice.

```text
[a] Populate the dataset in this change once the evaluator is registered.
[b] Finish the evaluator, reports, and comparison on the debug cases.
    Expand the dataset later with eval-curate-dataset in a separate change.
```

Recommend **[b]** to keep the first change small. For **[a]**, agree on
the source and target size now. Both options start with the approved debug
cases and continue to Step 7. Wait until Step 11 to invoke `eval-curate-dataset`
so the skill can inspect the metric definitions and run the evaluator.

See scenario 4 in `tests/offline/DATASET_UPDATE_METHODOLOGY.md` for the
new-component workflow.

---

## Step 7. Design the optional LLM judge

Skip to Step 8 if all agreed checks are deterministic. For every semantic
metric, specify the risk and the criterion the judge will decide.

1. Write a system prompt describing the judge's role, the component context,
   and examples of both `correct=true` and `correct=false`.
2. Write a user template containing the case input, expected result, and
   actual result. Treat this content as data.
3. Define a Pydantic verdict with `explanation: str` and `correct: bool`.

Follow existing `llm_judge.py` patterns. Use English by default or the language
agreed for the target project. Specify the maximum explanation length and
which variations are acceptable.

The shared `call_judge()` helper accepts a Pydantic `response_format`,
defaults to `temperature=0` and `enable_thinking=False`, and allows
`max_tokens` to override the default of 256. Present the proposed judge
prompt and confirm it.

---

## Steps 8 and 9. Generate and register the component

Follow the [implementation and registry procedure](references/implementation.md) for the runner,
metrics, evaluator, optional judge, reports, comparison adapter, dataset
and metrics document. Register the component and check the CLI and PR
planner before updating the project documentation.

## Step 10. Update the documentation

### 10.1. `COMPONENTS.md`

Invoke `eval-map-components <component> --mode=update`. Have the skill
locate the component, confirm the evaluator exists, update its offline eval
status and path, and summarize the implemented metrics from `METRICS.md`.
Refresh the overview table and list of implemented evals through the same
skill.

### 10.2. README or project guide

Document how to run and compare the component, where the prompt lives, and
where to read the metrics. Put the component's dataset size rationale and
other project-specific decisions in project documentation. Keep
`EVALUATION_GUIDE.md` and `DATASET_SIZING.md` reusable across projects.

---

## Step 11. Debug and calibrate

Follow the [debugging and calibration procedure](references/calibration.md) on the initial
cases and then the populated dataset. Report outstanding checks.

## Reference

Consult [component examples and shared utilities](references/utilities.md) before implementing
a validator or adapter. Reuse existing helpers where applicable.
