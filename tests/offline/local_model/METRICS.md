# Local model metrics

## What the eval checks

[Pizza Counter's local model](../../../local_model.py) turns a message into
a cart edit plan or a request for information. The [runner](runner.py) disables
the fallback that the chat uses after a model error. Four deterministic checks
in [metrics.py](metrics.py) compare the decoded response with the
[expected result](dataset.yaml). This eval stops before the application
changes the cart or saves an order.

## Component risks

| # | Risk | Impact |
|---|---|---|
| #1 | `local_model.wrong_action` — wrong operation | The bot adds an item the user asked to remove, or vice versa. |
| #2 | `local_model.wrong_fields` — wrong pizza details | The plan changes the type, size or quantity the user requested. |
| #3 | `local_model.dropped_edit` — missing item | The plan omits one of the pizzas in a multi-item order. |
| #4 | `local_model.wrong_intent` — wrong intent | The bot treats a menu question as an order or misses an order. |
| #5 | `local_model.invalid_completion` — unusable response | A connection error or an invalid completion prevents the model from returning a usable plan. [Unit test](test_invalid_completion.py) |

The five synthetic cases are all `stable`. `LM-002` targets #1, `LM-001`
and `TC-001` target #2, `LM-004` targets #3 and `LM-003` targets #4.
There are no `candidate` cases. For #5, a separate unit test feeds the
runner truncated and malformed completions. It verifies that the eval
rejects both without using the chat fallback. This test contributes no
cases to the model's pass rate. Run it with `python -m pytest -q
tests/offline/local_model/test_invalid_completion.py`.

`LM-004` expects both pizzas, even though the baseline prompt asks for
only the first item. The [prompt comparison](../../../docs/pizza-counter.md#compare-a-prompt-edit)
uses this case to check whether a prompt change preserves the full order.

## Deterministic metrics

The JSON report appends `_passed` to each metric name. For example,
`completion_valid_passed` records the result of `completion_valid`.

### 1. completion_valid

**Implementation** — `run_plan` captures the model's finish reason through a
callback. `evaluate` checks it alongside the decoded result.

**Purpose** — Verify that the model finished normally and returned a usable result.

**Range** — `bool`.

**Pass condition** — `finish_reason == "stop"` and `plan is not None`.

**What it catches** — Truncated or undecodable completions and requests
handled without a model response. The runner logs transport errors and
raises them for the evaluator's retry logic.

**Covers** — #5.

### 2. intent_matches

**Implementation** — `evaluate` maps a nonempty `Plan` to `edit` and an empty
one to `unclear`. It keeps string intents such as `menu` unchanged.

**Purpose** — Check that the bot routes the message correctly.

**Range** — `bool`.

**Pass condition** — The intent equals `expected.intent`.

**What it catches** — A menu question classified as a cart edit, for example.

**Covers** — #4.

### 3. actions_match

**Implementation** — `evaluate` compares the ordered lists of `action` values
in the actual edits and `expected.edits`.

**Purpose** — Check the operation for each item.

**Range** — `bool`.

**Pass condition** — Both lists have the same length and match at every position.

**What it catches** — Reversed operations, missing edits and extra edits.

**Covers** — #1, #3.

### 4. pizza_fields_match

**Implementation** — `evaluate` uses `pizza_fields` to extract a
`(kind, size, qty)` tuple for each actual and expected edit.

**Purpose** — Check the pizza details in each operation.

**Range** — `bool`.

**Pass condition** — The ordered lists of tuples match exactly, including their length.

**What it catches** — An incorrect size, type or quantity even when the action
is correct. Missing and extra items also fail this check. Comparing `target`
and `old_qty` would require additional expectations and checks.

**Covers** — #2, #3.

## Combining metrics

| Metric | Role | What it catches | Risks |
|---|---|---|---|
| `completion_valid` | Response validation | Missing or unusable completion | #5 |
| `intent_matches` | Routing | Incorrect intent | #4 |
| `actions_match` | Operations | Wrong, missing or extra actions | #1, #3 |
| `pizza_fields_match` | Order details | Incorrect fields, missing or extra items | #2, #3 |

1. **Case.** `passed` is `True` only when `completion_valid`, `intent_matches`,
   `actions_match` and `pizza_fields_match` are all `True`.
2. **Eval run.** [The dataset](dataset.yaml) sets `pass_threshold = 0.75`.
   A valid run over the full demo needs at least four passes out of five.
   For a filtered run the [evaluator](../shared/eval_component_base.py)
   applies the same threshold to the selected cases.
3. **PR comparison.** The [PR summary](../pr_summary.py) requires a valid
   pair for every stable case. The new prompt must pass at least 75% of
   stable cases. A statistically significant drop on those cases also
   blocks the PR. Review any individual regressions listed in the summary,
   even when the comparison passes.
