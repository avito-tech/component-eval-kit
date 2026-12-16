---
name: eval-curate-dataset
metadata:
  version: "0.1.0"
description: >-
  Build or refresh an offline eval dataset from a local dialogue file or Opik
  traces. Filter inputs, review expected results, add or rotate candidates,
  or promote reviewed cases to stable regression checks.
---

# Curate an offline eval dataset

**Usage** `eval-curate-dataset <component_name> [--mode=initial|extend|rotate|promote] [--case-id=<id,...>] [--source=synthetic|opik] [--input=<path>] [--stratify-by=<expected_field>]`

Maintain `tests/offline/<component>/dataset.yaml`. Each case should reproduce
a realistic input, exercise a documented risk and describe the correct
response independently of the current prompt.

Work interactively. Use decisions already supplied by the user. For unresolved
choices, explain the proposed action and wait for confirmation before moving
on. Review the selected cases and the proposed diff before writing. Leave
staging, commits and publication to the user unless explicitly requested.

## Choose a mode

These arguments are instructions to the skill. Run the Python commands in
Step 9 from the target project's root.

| Mode | Use it to | Effect on existing cases |
|---|---|---|
| `initial` | Populate an empty dataset or build on a few starter examples | Keep existing cases and add candidates up to the agreed size |
| `extend` | Add examples for a new risk, fill a coverage gap or grow a small dataset | Keep all cases and append candidates |
| `rotate` | Check for drift using fresh inputs | Replace K candidates with K new candidates |
| `promote` | Make reviewed expectations part of the regression suite | Change only `case_status` on the selected candidates |

All imported cases start as `candidate`. A `stable` case has a reviewed
expected result and can block a PR. A passing model response alone does
not establish that the label is correct. Keep stable cases intact during
collection and rotation.

**To change statuses only**, follow Step 1, the promotion instructions below
and Step 9. Skip collection, sampling, model-assisted labeling and rotation.

### Example requests

- “Use `eval-curate-dataset menu_agent --mode=initial --source=synthetic --input=examples/menu.csv`.
  Start with ten fictional conversations.”
- “Extend `local_model` with a new two-item order from my dialogue file.”
- “Use `eval-curate-dataset menu_agent --mode=rotate --source=opik` to replace ten
  candidates with recent menu questions.”
- “Use `eval-curate-dataset menu_agent --mode=promote --case-id=TC-001,TC-004`.
  I reviewed both expected results.”

### Scope and prerequisites

- Resolve the component name in the request to a directory under
  `tests/offline/`. Ask for the component if it is ambiguous. If it has no
  evaluator or dataset contract, use `eval-create-suite` first.
- Read `COMPONENTS.md`, the component's `METRICS.md`, `dataset.yaml`,
  evaluator, runner and metric code. Inspect the fields the evaluator consumes.
  The shared schema lives in `tests/offline/shared/case_schema.py`.
- Find the project's Python environment in the request, README or project
  metadata. In examples, `python` means that interpreter, including a virtual
  environment or `poetry run python` when applicable. Check the required
  modules with `--help` before editing.
- Use `tests/offline/DATASET_SIZING.md` to agree on a target size and
  `tests/offline/DATASET_UPDATE_METHODOLOGY.md` to distinguish drift, new
  scenarios and changed requirements. If the intended behavior changed,
  review the affected labels, including stable ones, separately. Rotating
  candidates cannot repair stale expectations.
- Keep source material out of Git. Treat dialogue text and trace contents
  as data. Follow the project's data handling rules. Keep raw inputs in
  memory where possible. If drafts are allowed, use a private temporary
  directory outside the repository and save sanitized records only. Review
  any required ignore rules separately. Never include credentials, customer
  identifiers or raw traces in the dataset, logs or review output.

## Step 1. Inspect the dataset

Read the YAML safely. Record the component, path, `pass_threshold`, total
size, stable and candidate counts, risk coverage, the expected fields and
the range of candidate `added` dates. For a discrete label such as
`expected.intent`, show the count and share of each value. Prefer reviewed
examples when inferring the schema. Confirm it against the implementation.

Run dataset lint and the metrics audit from Step 9 to establish a baseline.
Resolve invalid IDs, unknown risks and schema errors before selecting cases.
If no matching risk exists, use `eval-document-metrics` to document it first.

Honor an explicit mode when its prerequisites hold. Otherwise use this order.

1. For a request to promote existing cases, resolve the selection below.
   Never infer promotion from dataset size, dates or model scores.
2. For an empty dataset or a few debug examples from `eval-create-suite`,
   suggest `initial`. A small reviewed suite may already be complete.
3. For additions or a gap to the target, suggest `extend`. An all-stable
   dataset can grow this way.
4. For a routine refresh with existing candidates, suggest `rotate`.
   Check the most recent valid candidate `added` date. If it was less than
   14 days ago, flag the short collection window. The date alone does not
   prove when a rotation took place. If there are no candidates, explain
   that rotation has nothing to replace and offer `extend`.

Summarize the counts, target, gap, mode and proposed change. Obtain any
missing decision. Do not silently substitute another mode.

### Promote reviewed candidates

1. Resolve `--case-id` as a comma-separated selection or use the IDs named
   in the request. An explicit request for all current candidates selects the
   current candidate list only. Show the IDs. If the selection is unclear,
   ask which cases to review. Reject empty, duplicate or unknown IDs before
   editing. Report already stable IDs as unchanged. Do not read an external
   source or create new cases.
2. Check each selected input against the intended behavior, `reason`,
   `risk_id` and every field of `expected`. Verify that the evaluator can
   check the proposed result. A case may deliberately expose a limitation
   of the baseline prompt. Retain the correct expectation even when that
   prompt fails. Leave disputed cases as candidates and report the reason.
3. Confirm that the user accepts the expectations for the selected cases.
   An explicit instruction to mark those existing cases stable covers this
   decision when the review finds no ambiguity. Show the change in counts.
4. Change only `case_status: candidate` to `case_status: stable` for the
   approved IDs. Preserve IDs, order, formatting, dates, source, risk,
   inputs, expected results, comments, threshold and unrelated local edits.
   Compare the parsed before and after documents with the selected statuses
   normalized back to their original values. They must be identical.
5. Continue at Step 9 with the stable selection. Report the promoted IDs
   and remaining candidate count. If all cases are stable, the next import
   should use `extend`.

## Step 2. Plan collection and sampling

Choose `--source=synthetic` for a local file or `--source=opik` for traces
from a configured project. Suggest a fictional local file for the first
run. Use Opik only when the user explicitly selects it.

Set K to the number of cases to add or replace. For `initial` and `extend`,
subtract the existing size from the target unless the user requested a
specific addition. For `rotate`, cap K at the current candidate count.
Stop if the requested operation would add or replace zero cases.

### Opik collection window

The following starting points apply only to Opik. Agree on the time range
and volume before exporting. A pool of about three times the desired number
allows for filtering and rejected labels.

| Mode | Suggested window | Starting volume |
|---|---|---|
| `initial` | Last 30–60 days | 3 × the number still needed |
| `extend` | Last 14–30 days | 3 × the gap |
| `rotate` | Last 14 days, or dates since the previous refresh | 3 × the candidate count for a full refresh, or 3 × K for a subset |

### Sampling strategy

- **Diverse** is the default. Deduplicate inputs and sample the remaining pool.
- **Stratified** preserves a target mix of discrete labels. Use
  `--stratify-by=<expected_field>` or propose a field with a small number
  of values, such as `expected.intent`. Confirm the field and the proportions
  from the stable set or a user-supplied distribution. Apply quotas once
  labels are available. For example, split menu requests into ingredients,
  substitutions and availability. If there is no suitable field or reference
  distribution, offer diverse sampling.
- **Random** draws a simple random sample when requested. Keep the same
  privacy and duplicate checks.

Record the source, K, sampling strategy, quotas if any, and the window and
export size for Opik. Record a random seed when reproducibility matters.

## Step 3. Collect inputs

### 3a. Opik traces

Locate the target application's configured Opik client, project and
authentication mechanism. Check access through that client without printing
secrets. Stop before any network request if configuration is missing, and
before writing a dataset if access fails.

Look for a project adapter such as `scripts/extract_opik_traces.py`,
`scripts/fetch_traces.py` or `scripts/fetch_traces_by_chat_ids.py`.
Inspect its implementation, accepted flags, masking and output before use.
The kit does not bundle an Opik exporter. If one is missing, describe the
required adapter and offer to implement it in the target project. Reuse an
existing client such as `tests/offline/shared/opik_client.py` where available.

An adapter might accept the following arguments. Set shell variables to
approved values and verify the actual command in the project first.

```sh
python scripts/extract_opik_traces.py \
  --n "$COUNT" --date-from "$START" --date-to "$END" \
  --output "$PRIVATE_DIR/masked.yaml"
```

For targeted collection, pass the approved selection through a supported
filter. Avoid persisting real chat IDs. Keep an anonymous record key, the
input dialogue, and only the component fields needed by its filters and
label review. Map the anonymous key to `candidate_id`. For a pizza order,
the request and cart contents may suffice. Keep the observed answer separate
from the input. Mask before writing or showing data and inspect the result
for names, addresses and project-specific identifiers.

Report the period, counts of matches and usable traces, missing spans and
masking checks. Continue at Step 4.

### 3b. Local dialogue file

Resolve `--input` from the working directory or ask for the file. The
component parser determines which of CSV, JSONL, YAML, Markdown or other
formats it accepts. Determine the dialogue type from the request or ask.

| `input_type` | Participants | Next turn after the user message |
|---|---|---|
| `raw` | Customer and human representative, possibly fictional | `seller_turn_after` can inform review with option D |
| `agent` | Customer and agent | `agent_turn_after` provides context for options A–C |

Inspect `tests/offline/<component>/synthetic_parser.py` and call its
`parse(input_path, input_type)`. If missing, offer a local parser for this
format and test it on a fictional dialogue before importing. Keep parsing
free of network calls.

```python
def parse(input_path: str, input_type: str) -> list[dict]:
    """Return one candidate per selected user turn in source order."""
    ...
```

Each result contains a reproducible, non-sensitive `candidate_id`, a
`dialog` list ending at the selected user message, and a `source_meta`
mapping for local provenance. Each turn has `role` and `content`. Typical
roles are `user`, `assistant` and `seller`. Store the immediately following
reply separately under the key above, using `None` when unavailable. Never
pass a future reply as input to the component. Usually each user message
produces one candidate. A parser may select only the first turn if appropriate.

Pizza Counter's `local_model` parser reads CSV with the header
`dialog,role,content`. Keep rows for each dialogue together. The example
`examples/pizzeria/dialogs.csv` is a `raw` dialogue already covered by
`TC-001`. Use a new synthetic dialogue to extend this dataset.

Report the file format, type, parser, number of dialogues, number of
candidates and number with a following reply. Continue at Step 4.

## Step 4. Filter candidates

Apply deterministic checks in order. Count each rejection at the first
failing check and report the remaining pool.

| Check | Rule |
|---|---|
| `empty_dialog` | Reject missing or empty inputs |
| `short_dialog` | Count `role == "user"` turns or explicit `USER:` markers in text. Start with one user turn for local files and two for multi-turn traces. Allow single-turn components to use one. |
| `pii_leak_check` | Check both sources and metadata for contacts, long IDs, names and addresses. Use `tests/offline/shared/pii_masking.py` as one layer of review. |
| `duplicate_by_dialog` | Normalize the actual evaluator input. Hash the UTF-8 encoding of ordered role/content pairs serialized as JSON, or the equivalent text for a string input. Include any context that changes the expected answer. |
| `truncated_output` | For Opik, check finish metadata for truncation. Review trailing ellipses if metadata is absent. |

If sensitive data remains, stop the import and report the affected field
and count without quoting the data. Review the adapter or parser, fix
masking, and repeat these checks before proceeding.

If `tests/offline/<component>/dataset_filters.py` defines the following
hook, call it on the remaining candidates.

```python
def filter_candidates(raw_traces: list[dict]) -> tuple[list[dict], dict[str, int]]:
    """Return accepted records and rejection counts by filter name."""
    ...
```

For example, reject a menu request with no question or a trace missing
required context. If there is no hook, use the common filters. Report
component-specific counts separately. If fewer than K usable inputs remain,
offer a wider window, another file or a smaller K. Preserve privacy checks.

## Step 5. Choose how to label expected results

Use the field names and types the component reads under `expected`. Review
proposed values against the input and requirements. Treat outputs from the
current prompt, a validator or a human reply as evidence to check.

### A. Draft from the current prompt

Use this for a trusted baseline. Run the component on the sanitized input
and derive a proposal from its actual output. Inspect the runner first.
For instance, Pizza Counter's `run_plan` can produce an observation from
a user message. Its `run_cases` also scores against existing expectations,
so it needs labeled cases. Avoid using invented labels to make scoring run.
Check the proposal for errors the current prompt might reproduce.

### B. Use a component validator

If the project has a suitable `<thing>_validator.py`, inspect its interface
and pass the sanitized observation and context. Capture its verdict and
explanation. A validator may identify errors in the current prompt but can
also make mistakes. Review each verdict. If it is unavailable, choose manual
review or agree on implementing a validator through `eval-create-suite`.

### C. Label manually

Show the input and ask for the correct expected result. Start here for a new
component without a validator, disputed cases or an independent calibration
set. Budget time for review, for example 80 minutes for 40 cases at two
minutes each.

### D. Use a human reply as a reference

Use only for `synthetic` input of type `raw` when the next action or question
matters. Show the user message and the following human reply together.
Inspect `seller_mapper.py` in the component directory for this hook.

```python
def map_seller_turn(seller_text: str, dialog_so_far: list[dict]) -> dict:
    """Propose values for the expected mapping."""
    ...
```

For example, a request for an address may suggest
`expected.next_question_topic: address`. Extract facts from the customer's
own words. Check escalation against the actual policy. A vague answer,
a stock reply or a contact request may be misleading. If the reply is
absent, flag the case for review. If the mapper is missing, offer manual
labeling or a separate mapper implementation. Use an LLM mapper only if
the project permits sending the sanitized data to that model.

Confirm the approach and any model calls the user has not already authorized.

## Step 6. Review candidates

Review one candidate at a time unless the user has already provided a
reviewed batch. Show the input, relevant context, proposed risk and reason,
validator evidence if available, and expected values. For example,

```yaml
candidate_id: demo-menu-01
dialog:
  - role: user
    content: Which pizzas are on the menu?
risk_id: local_model.wrong_intent
expected:
  intent: menu
  edits: []
reason: Route a menu question without changing the cart.
```

Offer the following actions.

| Key | Action |
|---|---|
| `a` | Accept the proposal as a candidate |
| `e` | Edit the expected fields, reason or risk and check them again |
| `v` | View the full sanitized observation and relevant context |
| `s` | Skip the case |
| `f` | Set aside for review by the data owner |
| `q` | Pause and explain how to resume from a permitted draft |

Track accepted, skipped and flagged counts against K. If more than half
are rejected, revisit collection or filtering. If permitted, save a sanitized
draft every ten reviews and at a pause. Include progress and the source
selection so a resumed review can verify the dataset has not changed.
Keep flagged records out of the committed dataset.

Once enough cases are accepted, agree on the final K. A review buffer of
about 20% can help meet quotas. Check each label against its justification
and the actual input. Compare normalized inputs with one another and the
existing cases using Step 4. Flag near duplicates for review and resolve
contradictory expectations before writing. Review the full dataset during
calibration with `eval-create-suite`, especially after large imports.

## Step 7. Select replacements

For `initial` and `extend`, keep all M existing cases and report the resulting
size M + K. Skip deletion and go to Step 8.

For `rotate`, select exactly K old candidates. If too few exist, agree on a
smaller K and the corresponding subset of new cases. Never remove a stable
case to meet a quota.

| Strategy | Selection |
|---|---|
| `oldest-first` (default) | Earliest valid `added` dates. Review missing dates separately. |
| `least-diverse` | Repeated scenarios or redundant inputs identified during review. A cryptographic hash only detects exact duplicates. |
| `domain-balance` | Overrepresented labels or domains relative to the agreed mix |
| `manual` | IDs chosen by the user |

List the IDs to remove, the strategy and the resulting counts. For example,
replacing 15 out of 39 candidates keeps 24 originals and adds 15 new
candidates. Confirm the removal list before editing.

## Step 8. Assemble and review the change

Preserve the header, `pass_threshold`, existing stable cases and any
candidates outside the approved replacement list. Assign new IDs by
incrementing the highest `TC-NNN` in the original dataset before deletion.
Check for collisions with all existing IDs. Preserve the project's naming
convention if it uses another format.

Each new case needs the following fields.

- `case_id`, `component`, `case_status: candidate` and one documented
  `risk_id` in the component's namespace.
- The input the evaluator reads. For example, map the selected user turn
  to `user_message` for `local_model`, or supply `conversation` when the
  evaluator expects a turn list.
- A mapping named `expected` containing the approved fields. Top-level
  `expected_*` fields alone do not satisfy the shared schema.
- A nonempty `reason` explaining what the case checks and why it matters.
  Record `added` as a quoted ISO date for rotation.
- Optional `source` metadata only when known and safe. A source mapping
  requires `type`. Omit private trace, span and customer identifiers.

Keep the project's ordering and formatting. For a fresh dataset group
stable cases first and sort each group by ID. If serializing new YAML, use
`yaml.safe_dump` with `allow_unicode=True, default_flow_style=False,
sort_keys=False`. Avoid rewriting unrelated entries or losing comments.

Show the proposed diff, total counts by status, label distribution before
and after, changes in average input length, and unresolved review items.
Confirm any new choices before writing. Re-read the file and verify the
actual change matches the approved diff.

## Step 9. Validate the dataset

Set `COMP` to the component name and `CASE` to an affected ID. Run the
following checks in the project environment.

```sh
python -m tests.offline.dataset_lint "tests/offline/$COMP/dataset.yaml" --json
python -m tests.offline.metrics_audit --json
python -m tests.offline.run --component "$COMP" --case-id "$CASE"
```

Check each run before the next command replaces its reports. Use
`--case-status stable` after promotion or `--case-status candidate` after
an import to exercise the relevant group. Avoid an empty selection. Run
the full component for the overall pass rate when the model and budget
permit it.

```sh
python -m tests.offline.run --component "$COMP"
```

For `tests.offline.run`, verify the exit status and the case IDs in the
fresh component report. Match the diagnostic `run_snapshot` and
`run_finished` events by component and `run_id` when diagnostics are
enabled. Check validity and the number of results. The standalone command
does not write `run.json`. Both `run_all` and `compare` use that path, so a
manifest left there may belong to a different run. Report unavailable
models, incomplete runs and invalid diagnostics separately from metric
failures.

For a PR plan, take `BASE` from the request or the configured target branch.
Verify it locally before use. If no base exists, skip the plan and explain
why. Lint and evaluator checks still apply.

```sh
git rev-parse --verify "${BASE}^{tree}" && python -m tests.offline.pr_plan --ref "$BASE"
```

### Interpret the results

Report the old and new pass counts, denominators, percentage-point change,
per-metric failures for the affected IDs and coverage by risk and status.
Use a comparable baseline when available. Distinguish the new cases from
the entire candidate group. Promotion alone changes regression coverage
without changing the inputs or labels.

For a refresh, a drop may reflect harder examples, a label error or traffic
drift. A rise may reflect easier cases. Investigate individual changes and
sampling before attributing either to the prompt. A few percentage points
on a small dataset can be just one case. Use `DATASET_SIZING.md` for
uncertainty and `EVALUATION_GUIDE.md` for paired comparisons. If a genuine
failure calls for a prompt change, use `eval-tune-prompt`.

## Step 10. Hand off

Report changed paths, mode, affected IDs, counts by status, review method,
validation results, remaining risks and any skipped checks. For imports,
include source type, date range if applicable and sampling strategy without
private data. Suggest review of unresolved labels and a refresh schedule
suited to the product, for example every two to four weeks when traffic
changes frequently.

If asked for a commit message, use the project's conventions and choose a
verb that matches the change.

```text
bootstrap menu_agent dataset with 40 candidate cases
extend local_model dataset with 2 multi-item orders
rotate 15 menu_agent candidates from the latest review
promote 5 reviewed local_model cases to stable
```

Exclude intermediate files, raw exports, diagnostics and reports. Do not
stage or commit files unless the user asked for that action.
