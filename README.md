# Component Eval Kit

Component Eval Kit helps you test one component of an LLM agent at a time.
Turn a bug into a regression test and check a fix before you run the full
conversation end to end.

The kit uses **offline evaluation**. You run a component on a predefined
dataset outside live user traffic and compare its outputs with expected
results. You can use local models or external LLM APIs.

Use the Python runners to compare prompt revisions on the same inputs,
identify regressions, and measure changes in quality before merging a pull
request.

Six [Agent Skills](#agent-skills) help your coding agent build and maintain
the evaluation suite in your own repository.

[See an example](#will-the-agent-keep-both-pizzas) · [How component evaluation works](#the-evaluation-workflow) · [Run the demo](#quick-start) · [Use it in your project](#use-it-in-your-project)

## Will the agent keep both pizzas?

A customer sends this message to Pizza Counter, the demo chatbot.

> Add one large pepperoni and one small margherita

Suppose only the pepperoni appears in the cart. Did the model miss the
second pizza, or did the application lose it while updating the cart?

The [component map](COMPONENTS.md) shows where to test. The model turns the
message into a list of cart edits. The [`local_model` eval](tests/offline/local_model/runner.py)
checks that list directly, before the application changes the cart. It
disables the chat's fallback parser so it cannot hide a model error.

| Possible plan for this order | `actions_match` | `pizza_fields_match` |
| --- | --- | --- |
| Add one large pepperoni | Fail | Fail |
| Add one large pepperoni and one **large** margherita | Pass | Fail |
| Add one large pepperoni and one **small** margherita | Pass | Pass |

The [test case `LM-004`](tests/offline/local_model/dataset.yaml) covers the
risk `local_model.dropped_edit`. It expects two additions. The [metrics](tests/offline/local_model/METRICS.md#deterministic-metrics)
check the sequence of operations and the type, size and quantity of each
pizza. If the plan contains both items but the cart shows only one, check
how the application applies those edits.

## Shift left with component evaluation

Shift left means checking behavior earlier, while you can still change the
code or prompt in your working copy. You can run the affected component
locally before you open a pull request or deploy to a test environment.

```text
Edit the code or prompt  ←─────────┐
          ↓                        │
Run the component tests            │
          ↓                        │
Inspect failures and regressions ──┘
```

For Pizza Counter, start with `LM-004` to check that the model keeps both
pizzas. Then [compare the two prompts](#compare-a-prompt-edit) on all five
reviewed cases. Does the model still remove an item when asked? Does it
still recognize a menu question? If either behavior changes, inspect the
failed checks and revise the prompt before review.

Keep the case that exposed the bug in your regression suite. Use integration
and end-to-end tests to check how components work together, and production
monitoring to spot failures your dataset missed.

## The evaluation workflow

1. **Map the decision.** Trace the input and output of one component.
   Record what can go wrong in `COMPONENTS.md`.
2. **Define a passing result.** Link each risk to metrics in `METRICS.md`
   and examples in `dataset.yaml` through a shared `risk_id`. Use deterministic
   checks for structured output. Add an LLM judge when a metric needs a
   semantic judgment.
3. **Review the examples.** New cases start as `candidate`. Check the expected
   behavior and promote accepted cases to `stable`. Audit coverage to find
   risks that still need tests.
4. **Test a change.** The [pull request (PR) plan](tests/offline/pr_plan.py)
   maps changed files to registered components and recommends checks.
   Run those checks after a code change. For a prompt edit, compare the
   old and new prompts on the same cases.
5. **Review the results.** The [PR summary](tests/offline/pr_summary.py)
   flags failed cases, missing comparisons and invalid runs. Use the
   failed metrics to guide the next edit.

For example, four passes out of five would clear the demo's 75% threshold.
If the fifth case is a reviewed order that now drops a pizza, the PR summary
still returns `fail`. A failing `candidate` appears separately and cannot
block a change on its own.

## Quick start

Clone this repository with Git and set up the [Python environment](docs/pizza-counter.md#python-environment)
with Python 3.10 or later. Run these commands from the repository root to
inspect the five synthetic cases and their risk coverage without a model.

```sh
python -m tests.offline.dataset_lint
python -m tests.offline.metrics_audit
```

The audit shows one reviewed case for `local_model.dropped_edit` (`stable=1`).
Open [`LM-004` in the dataset](tests/offline/local_model/dataset.yaml#L41)
to see the order and the expected edits.

The separate [invalid completion test](tests/offline/local_model/test_invalid_completion.py)
checks malformed model responses without calling the model.

### Run the model

The demo uses Bash, `curl`, `shasum`, `llama-server` from llama.cpp and a
2.5 GB model download. The model and chat use ports `11435` and `8765`.

1. Follow the [one-time model setup](docs/pizza-counter.md#one-time-model-setup).
   Start the model and chat in your first terminal.

   ```sh
   ./run-local.sh
   ```

2. In a second terminal, activate the [Python environment](docs/pizza-counter.md#python-environment).
   Start with a single pizza, then try the two-pizza order.

   ```sh
   python -m tests.offline.run --component local_model --case-id LM-001
   python -m tests.offline.run --component local_model --case-id LM-004
   ```

3. Check the terminal for `PASS` or `FAIL` and the individual metric results.
   Open `tests/offline/results/local_model_eval_report.json` to inspect
   the plan from the latest run.

### Compare a prompt edit

The baseline [prompt](local_model.py) tells the model to extract the first
item. In your working copy, make the [two edits in the walkthrough](docs/pizza-counter.md#compare-a-prompt-edit)
so the prompt asks for one edit per item. Leave the changes uncommitted.

```sh
python -m tests.offline.pr_plan --ref HEAD
python -m tests.offline.compare --component local_model --ref HEAD --case-status stable
python -m tests.offline.pr_summary --component local_model
```

Open `tests/offline/results/local_model_compare_report.html` to see both
outputs for each case. Then read `tests/offline/results/pr_summary.md`.
The summary needs paired results for every stable case to return `pass`.

In one local run with Qwen3-4B-Instruct-2507, both prompts passed all five
cases, including `LM-004`. The summary returned `pass`. We saw no regressions
in those examples. To find out whether the new wording helps, add more
multi-item orders with different quantities, sizes and phrasing.

With multiple pairs, the comparison estimates a 95% confidence interval for
the change in pass rate using a [paired bootstrap](tests/offline/EVALUATION_GUIDE.md#3-compare-prompts-with-a-paired-bootstrap-ci).
See [dataset sizing](tests/offline/DATASET_SIZING.md) to plan how many
examples you need.

## Use it in your project

Start with one component and a failure you want to prevent. You can skip the
Pizza Counter download. The [skills](skills/) work with coding agents that
can read local files and run commands. Once the evaluator is in place, you
can run it directly from Python.

### Read the skills directly

Open your Python project in your coding agent. Give it access to this kit
and replace both placeholders in the request.

> Read `<path-to-component-eval-kit>/skills/eval-setup/SKILL.md` and follow
> it to set up offline evaluation in my project. Use `eval-map-components`
> from the same skills directory to trace `<component>` and identify its
> risks. Show me one risk and a proposed test case. Once we agree on the
> expected result, use `eval-create-suite` to build and run the first check.

### Install for automatic discovery

From the kit root, choose the row for your **client** and replace
`../my-project` with an existing project directory. The installer uses only
the Python 3.10+ standard library.

| Client | Install command | Example request in the client |
| --- | --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `python scripts/install_skills.py --target ../my-project --agent agents` | `$eval-setup` |
| [Kimi Code](https://moonshotai.github.io/kimi-code/en/customization/skills) | `python scripts/install_skills.py --target ../my-project --agent agents` | `/skill:eval-setup` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `python scripts/install_skills.py --target ../my-project --agent claude` | `/eval-setup` |

`agents` installs under `.agents/skills/`, `claude` under `.claude/skills/`
and `all` in both. The client determines the location even when you change
models, for example when using [DeepSeek in Claude Code](https://api-docs.deepseek.com/guides/anthropic_api/).
Start a new session in the target project after installation.

<details>
<summary>Check or update an installation</summary>

Run the same command with `--check` to inspect the installed files without
writing. Exit code 0 means current, 1 means missing, changed or conflicting
files and 2 indicates an installation or input error.

Keep the versioned `.component-eval-kit.json` manifest with each installation.
Rerun the install command to restore missing files and update unmodified
ones. The installer compares file hashes and stops on conflicting edits
before updating either location. Save local changes separately before
retrying. Retired files and unrelated skills stay in place.

</details>

## Agent Skills

The kit follows the [Agent Skills specification](https://agentskills.io/specification).
Installing the skills makes their instructions available to your coding
agent. Ask it to run the skills you need.

| Skill | When to use it |
| --- | --- |
| [eval-setup](skills/eval-setup/SKILL.md) | Install, sync or check the shared Python tools under `tests/offline/`. |
| [eval-map-components](skills/eval-map-components/SKILL.md) | Map components and runtime risks in `COMPONENTS.md`. |
| [eval-create-suite](skills/eval-create-suite/SKILL.md) | Create and register an evaluator, metrics and starter cases for one component. |
| [eval-document-metrics](skills/eval-document-metrics/SKILL.md) | Document scoring rules and audit risk coverage in `METRICS.md`. |
| [eval-curate-dataset](skills/eval-curate-dataset/SKILL.md) | Import, rotate or promote reviewed cases. |
| [eval-tune-prompt](skills/eval-tune-prompt/SKILL.md) | Compare prompt revisions, diagnose regressions and log iterations. |

Once you have a registered component, run one case with
`python -m tests.offline.run --component <component> --case-id <case-id>`.

### Grow the regression suite

To add cases, use [`eval-curate-dataset`](skills/eval-curate-dataset/SKILL.md)
with a local file or an Opik project. Start with synthetic dialogs to check
the workflow. The [bundled CSV](examples/pizzeria/dialogs.csv) shows one input
format. Use a new synthetic dialogue to add a case to the existing demo
dataset with `--mode=extend`. Opik requires an adapter for your project and
a review of the sanitized dataset before you commit it.

After reviewing the expected results, ask `eval-curate-dataset` to promote
the selected IDs with `--mode=promote`. All five bundled cases are already
`stable` and take part in regression checks.

## Documentation

- [Changelog](CHANGELOG.md) — release notes and upgrade instructions.
- [Pizza Counter walkthrough](docs/pizza-counter.md) — setup, troubleshooting,
  and prompt comparison.
- [Component map](COMPONENTS.md) and [demo metrics](tests/offline/local_model/METRICS.md).
- [Evaluation guide](tests/offline/EVALUATION_GUIDE.md),
  [dataset sizing](tests/offline/DATASET_SIZING.md), and
  [updating datasets](tests/offline/DATASET_UPDATE_METHODOLOGY.md).

## Support and contributions

Use the repository’s Issues tab for questions and bug reports. See
[CONTRIBUTING.md](CONTRIBUTING.md) to propose a change and
[SECURITY.md](SECURITY.md) to report a vulnerability privately.

## Author

Konstantin Gornostaev

## License

Component Eval Kit is released under the [MIT License](LICENSE).
