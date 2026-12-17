---
name: eval-map-components
metadata:
  version: "0.2.0"
description: >-
  Create, update, or audit COMPONENTS.md, the architecture map for an agent service.
  Discover the framework and project layout, document agents, plugins, callbacks,
  handlers, clients, and middleware, and map runtime risks to the risk_id namespace
  used by offline evals. Choose init, add, update, audit, or remove based on the
  request and the current document.
---

# Update COMPONENTS.md

**Usage** `eval-map-components [<component_name>] [--mode=init|add|update|audit|remove]`

Maintain the service's architecture map. Help a new developer trace a request
through the system and see what each component receives, produces, and can get
wrong. Include test coverage and the state shared between components, such as
`session.state` in an agent system or request context in an HTTP service.

The component heading `### <component_id>` defines a namespace for offline evals.
For example, the risks of `menu_agent` have IDs starting with `menu_agent.`.
The runtime risks also inform tests and monitoring.

**Scope.** Write only `COMPONENTS.md` and, if requested, a sibling
`COMPONENTS_AUDIT_TODO.md`. Leave code, configuration, datasets, and metrics
untouched. Use `eval-document-metrics` for the separate handoff in Step 4.6.

Work interactively. Where a decision remains open, propose an option and wait
for the user's choice. Reuse decisions already supplied in the request.

## Modes and arguments

Look for an optional component name (snake_case, CamelCase, or
filename) and an optional `--mode=init|add|update|audit|remove`. An explicit
mode takes precedence. Otherwise, use the rules in Step 1.

| Mode | When to use it | Result | Review |
| --- | --- | --- | --- |
| `init` | There is no component map yet | Full scan, diagram, shared state, component sections, and summaries | Review each component |
| `add` | A named component has no section | New section and updated summaries | Review the proposed addition |
| `update` | A named component has a section | Field-by-field changes, including risks and coverage | Choose changes |
| `audit` | An existing document, no component specified | Report of discrepancies between code and documentation | Read first, then choose changes |
| `remove` | The user requests removal of a named section | Remove the section and its references | Confirm the removal |

Use this skill when documenting a new project, adding a component before
writing tests or monitoring, changing a prompt, tool, callback, or dependency,
or retiring a component. An audit can also help before a release or every two
to four weeks. For a typo, a direct edit usually suffices. Component-specific
guides, metric definitions, and product specifications have their own owners.

## Step 0. Discover the project

Follow the [project discovery procedure](references/discovery.md) to trace entry points,
component boundaries, shared state and related skills. Retain the profile.

## Step 1. Inspect the document and select a mode

### 1.1. Read the current map

If `COMPONENTS.md` exists, identify the following items.

- The component sections, each headed `### <component_id>`. Recognize numbered
  headings such as `### 2a. Name` when reading legacy documents.
- The shared-state table, summary tables, and fenced flow diagram.
- The existing checks or coverage section, if present.

Reserve level-three headings for components. The audit treats **every** such
heading as a component and stops its section at the next level-two or
level-three heading.

### 1.2. Choose the mode

Use the explicit mode when supplied. If the requested operation conflicts
with the document, explain the conflict and resolve it before editing.

- For a missing or empty map, start with `init`. If the file contains only
  introductory material, preserve it and check how the user wants it integrated.
- For an existing map, including a single-component map, default to `audit`
  when no name is given.
- With a name, choose `update` if a matching section exists and `add` otherwise.
- If a component appears to be missing from the code, report it as a possible
  stale section. Use `remove` only for an approved removal.

### 1.3. Resolve the component

For `add`, `update`, and `remove`, match the name against section headings,
paths in the profile, and class or function names. If several components match,
show the candidates and ask the user to choose one. Keep the existing eval
directory name as the ID for a component that already has an eval.

### 1.4. Summarize the selection

```text
Mode: <mode>
COMPONENTS.md: <missing / N sections>
Component: <name or —>
Sources: <paths from discovery>
```

Confirm any unresolved choice.

## Step 2. Collect component facts

Use the profile from Step 0 for each mode except `remove`.

### 2.1. Classify the component

| Category | Evidence |
| --- | --- |
| Pipeline agent | Agent definition and a call or registration in the pipeline |
| Other pipeline component | A tool, retrieval client, preprocessor, or other non-agent stage |
| Runner plugin | Registration in `runner_plugins` or the framework equivalent |
| Model callback | A hook bound to `before_model` or `after_model` |
| Agent callback | A hook bound to `before_agent` or `after_agent` |
| Handler | HTTP or RPC entry point |
| Service | Business logic |
| Repository | Database access |
| External client | HTTP or gRPC calls to other services |
| Worker, cron job, or consumer | Background processing |
| Middleware | Transport-level interception |

### 2.2. Collect section fields

Each section needs the ten labels in the [component templates](references/templates.md). Include the type,
files, runtime, purpose in one or two sentences, input and its source, output
and its consumers, dependencies, runtime contract, runtime risks, and offline
eval status. Distinguish offline evals from unit and integration tests.

For an **agent**, also record the framework, tools, callbacks, and shared-state
keys it reads and writes. Include a short prompt excerpt when useful (up to 200
characters) and link to its source.

**Control flow (F1).** For a subagent in a system using `transfer_to_agent`,
trace how control moves between turns. Check flags such as
`disallow_transfer_to_parent`, the routing code, and instructions such as
`transfer_to_agent(orchestrator)`. A transfer restriction alone does not establish
which agent receives the next turn.

| Observed behavior | What to document |
| --- | --- |
| The orchestrator regains control after each response | Pass-through and the return mechanism |
| The subagent retains control across turns | Sticky and the triggers for returning control, such as collecting all required fields or receiving an unrelated question |
| No agent transfers in this pipeline | Omit the field |

For a **plugin or middleware**, record its hooks, active or disabled status
from actual registration, and any detection patterns it uses. For a **handler**,
record the HTTP method and path or RPC endpoint, request and response models,
and services called. For **services, repositories, and clients**, include
public methods, other services, databases, and external APIs.

#### Components from external packages

For a dependency that affects behavior, such as a callback that changes state
or handles errors, inspect more than the class docstring.

1. Find the package name and version in the manifest and lockfile.
2. Locate that version in the project environment or the source repository
   referenced by its metadata.
3. Inspect the exported class and its call sites. Record events, metrics,
   and state changes you can verify. When only a public interface is available,
   link to its documentation and identify what could not be verified.

For public packages, consult the official package documentation if needed.
A short description usually suffices for low-level logging, metrics, and ORM
dependencies that have no bearing on the component's behavior.

### 2.3. Identify risks

#### Connect risks to offline evals

A section headed `### menu_agent` defines the prefix for IDs such as
`menu_agent.missing_size`. Describe each failure and its user-visible or
operational consequence in `COMPONENTS.md`. The component's `METRICS.md` owns
the stable IDs, metric types, thresholds, and coverage. Dataset cases refer
to each risk by `risk_id`.

If a risk ID appears in the map, match it exactly to `METRICS.md` and verify
the `<component_id>.` prefix. For an implemented eval, link to
`tests/offline/<component>/METRICS.md` in **Offline eval status**. Otherwise
record partial coverage or none, as supported by the evidence.

#### Select runtime failures (F2)

Include failures that can occur while processing a real request or background
job. Use the code, prompt, and docstrings to check plausible failure modes.

| Component | Examples |
| --- | --- |
| Agent or plugin | Hallucinated content, malformed output, missed invariants, cascading errors, tool calls returned as strings |
| Handler | Invalid input, authorization errors, injection, data exposure |
| External client | Timeouts, rate limits, mishandled server errors, excessive retries |
| Worker or consumer | Duplicate processing, dropped messages, retries without idempotency |
| Service or repository | Races, inconsistent state, silent failures |

Put design constraints in an optional **Design constraints** block if they help
readers understand the component. Examples include a rebuild required to add a
subagent or an API that lacks batch support. Avoid speculative configuration
mistakes and process instructions in the runtime risk list.

#### Check existing mitigations (F3)

Read the active prompt, including any YAML `instruction` field, and trace the
validation, routing, and fallback code. Check each potential risk against
explicit rules, required tool calls, and error handling.

- **Prevented.** If the implementation rules out the failure on all relevant
  paths, omit that specific risk. Check whether a different failure remains.
- **Partially mitigated.** Describe the remaining failure and its consequence.
  A model can disregard a prompt instruction. Keep the risk when only the
  instruction stands between the model and the failure.
- **Unmitigated.** Keep the risk as described.

During an audit, flag changes in both directions. A new deterministic check may
remove a risk. Removing a check or weakening a prompt may reintroduce one.
Propose the corresponding documentation change and check risk coverage through
`eval-document-metrics` after the change is accepted.

For example, consider a hypothetical pizza bot with five possible failures.

1. It asks for a size already in the cart.
2. It drops a pizza from an order with several items.
3. It ignores an explicit request to remove an item.
4. It repeats a size question after the user says “I don't know.”
5. It sends an order to the kitchen before confirmation.

Suppose the prompt tells the model to honor removals, the application intercepts
“I don't know” and displays the size options, and checkout requires an explicit
confirmation on every path. The code prevents failures 4 and 5. Failure 3 still
depends on the model following the instruction. Document the three remaining risks.

```markdown
**Runtime risks:**

- The bot asks for a size already in the cart, adding an unnecessary turn.
- The plan drops an item from a multi-pizza request, leaving the order incomplete.
- The model misses a removal request, leaving an unwanted item in the cart.
```

### 2.4. Review the facts

```text
Component: <name>
Category: <category>
Sources: <paths>
Purpose: <summary>
Input and output: <contract>
Runtime risks: <failures and consequences>
Offline eval status: <coverage and evidence>
```

Resolve open questions before writing the section.

## Step 3. Prepare the changes for the selected mode

### `init`

1. Run Step 2 for each component in the profile.
2. Start the file with a title and a short description of the service.
3. Draw the pipeline or request flow from the actual entry point. Review it
   before adding the shared-state table, if applicable.
4. Group component sections by category. Review each section using the
   component templates.
5. Review the summary tables and add an overview of existing checks when
   components have tests or evals.
6. Assemble the document for Step 4.

### `add`

1. Collect the facts for one component.
2. Choose a logical position, such as immediately after the previous pipeline
   stage, among the other plugins, or next to similar handlers.
3. Show the proposed section and resolve any questions.
4. Update category summaries, new or changed state keys, and the overview of
   existing checks.
5. Revise the diagram if the request path changed.

### `update`

Repeat Step 2, compare each field with the existing section, and apply the
selected changes. Show a short diff like this one.

```text
Changes for <component_id>

Input
  - <old value>
  + <new value>

Tools
  + <tool_name>

Offline eval status
  - None
  + Implemented (<path>)

[a] Apply all    [s] Review individually    [q] Cancel
```

### `audit`

Run Step 2 for every documented component. Compare the result with discovery
to find missing and stale sections. Check imports, local calls, registration,
configuration, entry points, and dynamic loading before identifying potentially
unused code. An absent import alone is inconclusive.

Separate **documentation changes** from **code suggestions**. The first group
contains edits this skill can apply to `COMPONENTS.md`. The second group
contains owner decisions, such as whether to retire an unused class, enable a
callback, or register a plugin. Offer to record these as follow-up items.
Do not change source files, configuration, or registrations during this audit.

#### Sample report

```text
COMPONENTS.md audit — <date>

Documentation changes

[MISSING] <component_a> — <category and path>
  Add a section and record the observed status (active, disabled, or legacy).

[DRIFT] <component_b> — <field> changed from <X> to <Y>
  Update the field and the affected summaries.

[STALE] <component_c> — <documented path>
  Check for a move or rename before proposing removal.

Owner decisions

[POSSIBLY UNUSED] <symbol> — <path>
  Record the evidence and ask the owner whether to retain, connect, or retire it.

[OK] <component_d> — no discrepancies

Total: N missing, M changed, K stale, L potentially unused

[a] Apply the proposed documentation changes and record code suggestions in the TODO file.
[s] Review each finding individually.
[m] Add only missing components and record the other findings in the TODO file.
[q] Leave COMPONENTS.md unchanged and save findings in the TODO file.
```

For a read-only audit, return the report and stop without writing either file.
Otherwise, apply the user's chosen action.

- **`[a]`** Apply the approved missing, changed, and stale documentation items
  in one edit. Record potential dead code with its path, symbol, and proposed
  follow-up. Make any proposed section removals explicit before applying them.
- **`[s]`** Ask about each finding. For potentially unused code, offer to
  describe it under `## Legacy components` if its status is verified, record a
  TODO, or skip it.
- **`[m]`** Add missing sections only. This can help on the first pass through
  an outdated map.
- **`[q]`** If the user selects the save-for-later option shown above, save the
  findings without editing the map. A request to cancel or stop without saving
  leaves both files unchanged.

#### Managing the optional TODO file

Read any existing `COMPONENTS_AUDIT_TODO.md` on subsequent audits. Group
unchecked tasks by potentially unused code, other code suggestions, and deferred
documentation changes. Include the path, symbol, evidence, and suggested action.
Match existing entries by path and symbol to avoid duplicates. Preserve
unrelated entries and their completion state.

```markdown
## Potentially unused code

- [ ] `path/to/module.py` — `ExamplePlugin` has no registration in the active pipeline. Confirm whether any deployment still enables it.
```

The user decides whether to commit this file. Once every task is resolved and
a fresh audit finds nothing else, offer to retire the file.

### `remove`

1. Show the section and any references affected by removal. Check for moves and
   renames before confirming removal.
2. Remove the approved section, summary rows, and mentions in the overview
   of existing checks. Remove the component from the state table and keep
   keys still used by other components.
3. Preserve the IDs of all remaining components. Renumber only legacy
   presentation numbers where necessary.
4. Update the diagram if the component was part of the pipeline.
5. Report any remaining eval files or registry entries to the owner.

## Step 4. Synchronize the document

### 4.1. Diagram

Refresh the diagram when components, connections, or shared-state keys in the
request path change. Check the direction of each edge against the call sites.

### 4.2. Shared-state table

For every key, trace reads and writes in the implementation. If neither remains,
propose removing the entry. Flag unexplained readers or writers for review.

### 4.3. Summary tables

Check that section details and summaries agree on active or disabled status,
offline eval coverage, test coverage, priority, and rationale.

### 4.4. Existing checks

Verify the actual tests, registered evals, and comparison support. If Step 0.8
found a component creation skill such as `eval-create-suite`, link to it for
components without evals. Use a valid local link or the project's documented
invocation.

### 4.5. Write and audit the map

Apply the approved changes to `COMPONENTS.md` in one edit, preserving unrelated
work. Write the map **before** handing off risk changes so `eval-document-metrics`
reads the new version from disk.

Use the project's Python environment for all checks. Prefer the interpreter
specified by the user, then the documented project command, such as
`poetry run python` for a Poetry project. If the eval tooling is installed,
run this from the repository root.

```sh
python -m tests.offline.components_audit COMPONENTS.md
```

Check the reported component count and risk counts as well as the findings.
The command checks document structure. Verify the architecture against the
source code separately. If the project has no audit module yet, check the
required fields manually and report that limitation.

### 4.6. Synchronize risks through `eval-document-metrics`

If **Runtime risks** changed for a component with an existing
`tests/offline/<component>/METRICS.md` and the user authorized synchronization,
use `eval-document-metrics <component> --mode=update` without a metric name.
Otherwise, identify the pending handoff. Verify that the metrics skill
completes the following steps.

1. Read the updated risks from `COMPONENTS.md`.
2. Match them by meaning to the existing risks in `METRICS.md`. Preserve IDs
   for risks whose meaning has stayed the same.
3. Give each new risk an ID of the form `<component_id>.<risk_name>`.
4. Flag removed risks still referenced by metrics or dataset cases.
5. Run the project checks after synchronization.

```sh
python -m tests.offline.metrics_audit
python -m tests.offline.dataset_lint
```

Skip this handoff when the component has no metrics file, when the whole
component section was removed, or when the audit left runtime risks unchanged.
The `remove-metric` mode removes an individual metric. Removing an entire eval
requires a separate decision about its files and registration.

## Step 5. Verify the result

1. Check Markdown table column counts and paired code fences.
2. Verify file paths and links against files in the repository.
3. Ensure every component has one unique `### <component_id>` heading.
   Retain legacy numbering only when reading old sections outside the eval.
4. Check internal links against actual component anchors.
5. For each dependency called from a handler or service, find its section or
   identify it explicitly as external.
6. Match each evaluated component's ID to the namespace in `METRICS.md` and
   the dataset.
7. Check the structural audit for missing blocks and empty risk lists.
8. If risks changed for an evaluated component, check the metrics audit and
   dataset lint results after synchronization.

Report any unresolved discrepancy with the affected file and a proposed fix.
Only add a TODO if the user requested it.

## Templates

Read the [component templates, diagram examples and writing conventions](references/templates.md)
when preparing or auditing a section. Preserve the field labels and risk format.

## Finishing checklist

- [ ] The discovery profile reflects the user's project and any corrections.
- [ ] Approved changes are saved, or the requested read-only audit is complete.
- [ ] Checks passed or the remaining issues are documented.
- [ ] The summary tables and diagram match the component sections.
- [ ] After `init`, recommend a domain expert review of each section.
- [ ] After `audit`, identify any deferred stale sections and suggest tracking them.

Report how many sections were added, updated, and removed, which summary
tables changed, which checks ran, and what remains unresolved.
