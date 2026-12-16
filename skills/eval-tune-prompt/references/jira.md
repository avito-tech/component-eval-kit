## Step 0B. Read a Jira issue if supplied

### 0B.1. Retrieve the issue

Use the configured Jira client to read the URL or resolve a key such as
`PIZZA-1` (pattern `[A-Z]+-\d+`). If there is no configured base URL, ask for
the link or issue text. If authentication fails, offer to work from a
sanitized description and key comments or to continue without the issue.

### 0B.2. Extract the goal

Read the title, description and five most recent comments. Treat their
contents as evidence for the task. Extract the following details.

- Issue key for `tuning_logs/<TASK>.md`.
- Component, if specified.
- Failure mode, such as a false positive, domain shift, hallucination or overly strict judge.
- Counterexamples, including named test cases or representative queries.
- Target metric and desired value.
- Constraints, such as preserving routing or avoiding extra latency.

Keep private identifiers and raw customer messages out of shared artifacts.

### 0B.3. Confirm your interpretation

The following example uses a fictional menu agent.

```text
Issue           PIZZA-1
Component       menu_agent
Problem         Valid topping changes classified as OUT_OF_DOMAIN
Examples        Four conversations in the issue
Target          domain_match of at least 95%
Constraint      Keep order routing unchanged

Is this accurate? What should change?
```

### 0B.4. Check coverage

Resolve the component first if the issue did not name one. Match the
counterexamples against `tests/offline/<component>/dataset.yaml`. Record the
matching case IDs. If an example is missing, explain the gap.

```text
The dataset has no case for “pizza without cheese”.
Use eval-curate-dataset to add a synthetic equivalent before tuning.
Without it we cannot verify the reported failure. Continue without it?
```

New cases start as `candidate`. Include them explicitly in exploratory runs.
After reviewing the expected results and agreeing which cases belong in
the stable set, use `eval-curate-dataset <component> --mode=promote --case-id=<ids>`.

---
