---
name: eval-setup
metadata:
  version: "0.1.0"
description: >-
  Install or update shared offline evaluation tools, runners, audits, tests, and guides
  for a Python agent project. Use the bundled template by default or an explicit
  reference project. Choose init for a new installation, sync to apply updates,
  check for a read-only comparison, or update-deps for dependencies and ignore rules.
---

# Set up offline evaluation

**Usage** `eval-setup [--mode=init|sync|check|update-deps] [--source-ref=<sha|branch>] [--source=path:<dir>|git]`

Set up `tests/offline/` for a Python service built with Google ADK, LangGraph,
LlamaIndex, AutoGen, CrewAI, or a custom framework. The shared tools support
component evaluations, prompt comparisons, and pull request (PR) reviews.

Keep application code, component adapters, datasets, and project configuration
intact. Limit changes outside `tests/offline/` to a missing `tests/__init__.py`,
dependency metadata, `.gitignore`, and a short section in `AGENTS.md` or `README.md`.
Review the plan with the user before nontrivial changes, including overwrites,
dependency upgrades, and onboarding edits. Honor decisions already made.
Leave staging, commits, and publishing to a separate request.

## Modes and arguments

| Skill mode | When to use it | Action |
|---|---|---|
| `init` | `tests/offline/` is absent | Install the infrastructure with an empty registry. |
| `sync` | An installation already exists | Compare it with the selected source, preserve project files, and apply reviewed updates. |
| `check` | The user wants to inspect drift | Report differences and exit without modifying the target. |
| `update-deps` | Only dependency and ignore rules need attention | Follow steps 3 and 6 only after identifying the project and source. |

- `--mode` overrides automatic selection. Check that the target meets the mode's prerequisites.
- `--source=path:<dir>` selects a reference checkout rooted at `<dir>`.
- `--source=git` selects a reference Git repository identified by the user.
- `--source-ref=<sha|branch>` pins a reference revision. Resolve it in the chosen
  project. If the project is unknown, ask for it before proceeding.

These are **skill arguments**. The bundled installer accepts only `--target`
and `--mode init|sync|check`. It has no reference or `update-deps` mode.

## Files in scope

| Path | Ownership and changes |
|---|---|
| `tests/__init__.py` | Add the package marker on init if missing. |
| `tests/offline/__init__.py`, `tests/offline/shared/*.py` | Shared infrastructure and tests, installed or updated by the scaffold. |
| `tests/offline/run.py`, `compare.py`, `run_all.py` | Component runners. |
| `tests/offline/pr_plan.py`, `pr_summary.py` | PR impact plan and review summary. |
| `tests/offline/dataset_lint.py`, `components_audit.py`, `metrics_audit.py` | Dataset and documentation checks. |
| `tests/offline/test_*.py` | Infrastructure tests. |
| `tests/offline/EVALUATION_GUIDE.md`, `DATASET_SIZING.md`, `DATASET_UPDATE_METHODOLOGY.md` | Shared guides. |
| `tests/offline/registry.py` | Created on init. The target owns registrations and settings. |
| `tests/offline/.scaffold-template.json` or `tests/offline/.scaffold-source` | Template hashes or reference revision and adaptation decisions. |
| `pyproject.toml`, `.gitignore` | Dependencies and generated file patterns. |
| `AGENTS.md` or `README.md` | Instructions for the target project. |

## Step 0. Inspect the target and source

### 0.1. Identify the target

Run `git rev-parse --show-toplevel` in the target working tree. Use that root
as `TARGET`, even when reading this skill from a different clone. Inspect the
application entry point, Python version, test command, dependency manager,
and local changes. Preserve the existing setup. A standard-library project
without dependency metadata can start with the minimal `pyproject.toml` in step 3.

### 0.2. Identify the framework

Reuse the discovery procedure in `eval-map-components`. Look for imports
and verify how the application actually calls the model.

| Import | Framework |
|---|---|
| `google.adk` | Google ADK |
| `langgraph` | LangGraph |
| `llama_index.agent` or `llama_index.core.agent` | LlamaIndex |
| `autogen` | AutoGen |
| `crewai` | CrewAI |

For a direct model call, use the `custom` profile. Find the call site, client
setup, prompt format and path, and test runner. For an application without a
model, clarify which component the user wants to evaluate.

### 0.3. Choose the source

Use the **bundled template** in this skill's `assets/offline/` for a new project
unless the user selected a reference. Locate this skill's directory as `SKILL_DIR`
and verify that it contains both `scripts/install.py` and the assets.

For an existing installation, inspect the files in `tests/offline/`.

- `.scaffold-template.json` identifies a bundled installation. Use the installer.
- `.scaffold-source` identifies a reference installation. Keep its source unless
  the user requested a migration.
- With neither manifest, inspect the current files and compare contents with
  the selected source. There is no recorded baseline for local changes.
- If the manifests conflict or the requested source would change installation
  types, review a separate migration plan. Preserve local files and registrations.

### 0.4. Resolve a reference revision

For Git, resolve the requested ref or the reference repository's default
branch to a commit SHA. For a local checkout, inspect `git rev-parse HEAD` and
the status of `tests/offline/` in that checkout. Verify that the files match
the selected revision before recording its SHA. If they differ, read the
requested tree into a temporary directory or resolve the discrepancy with
the user. Never switch branches or discard working changes in the source.

### 0.5. Summarize the plan

```text
Scaffold offline eval for <target project>

Target           <absolute path>
Framework        <framework or custom>
Agent configs    <paths or none>
Pipeline         <file or none>
Source           <bundled template or reference project>
Source path      <skill directory or reference location>
Source revision  <ref and SHA for a reference>
Shared modules   <file count or absent>
Guides           <file count or absent>
Installation     <bundled, reference, unmanaged, or absent>
Mode             <init, sync, check, or update-deps>

Proceed with these settings? [yes / edit / abort]
```

## Step 1. Select the workflow

Default to `init` when `tests/offline/` is absent and `sync` for an existing
installation. If only part of the tree exists, inspect it before choosing a
repair. An existing directory, even an empty one, prevents bundled `init`.
A missing manifest prevents bundled `sync` and `check`. For an unmanaged tree,
show a content comparison and agree on how to track future updates.

- For `update-deps`, go to step 3, then step 6 and report the changes.
- For a bundled installation, use the procedure below.
- For a reference installation, continue with steps 2–4.

### Install or update the bundled template

Run the following commands from the target root using the project's Python.
Set `SKILL_DIR` to the directory containing this `SKILL.md`. Choose the command
for the current mode.

```bash
TARGET="$(git rev-parse --show-toplevel)"
python "$SKILL_DIR/scripts/install.py" --mode init --target "$TARGET"
```

Before `init`, review the dependency plan in step 3. The installer copies the
bundled Python and Markdown files, creates the initial registry, and records
SHA-256 hashes in `tests/offline/.scaffold-template.json`. Keep the registry
empty until the first component is ready.

For `check` or before `sync`, inspect the pending changes.

```bash
python "$SKILL_DIR/scripts/install.py" --mode check --target "$TARGET"
```

| Exit code | Meaning |
|---|---|
| `0` | No installer writes pending. Read messages about retained local changes and retired files. |
| `1` | The installer lists files it would write. |
| `2` | Resolve the reported error or conflict before continuing. |

In `check` mode, report the result and stop here. Missing managed files are pending restores. A clean check can coexist
with edited local files. Use a direct file comparison if byte equality matters.

For `sync`, compare pending files with `assets/offline/` and review any
overwrites. The installer applies the entire pending set in one invocation.
If both versions changed, review both before reconciling them. Keep local
customizations and retired files unless the user approves changes. Review a
missing registry before sync, since the template can recreate an empty one.

```bash
python "$SKILL_DIR/scripts/install.py" --mode sync --target "$TARGET"
python "$SKILL_DIR/scripts/install.py" --mode check --target "$TARGET"
```

After `sync`, verify the registry as described below. For either `init` or
`sync`, the installer already handles the three guides. Continue with step 5.3
and steps 6–9. Keep prompt parsing and model calls in the component adapter
described in `eval-create-suite`.

### Verify registrations after sync

The installer preserves an existing `tests/offline/registry.py`. Review
registration changes separately and include them in the summary.

1. For each registered component, trace the comparison handler to the prompt
   file it reads or passes to `run_comparison_flow`.
2. Record the repository-relative path as `prompt_path`. For an older
   `Component` class, add `prompt_path: str | None = None` if needed. Share a
   path constant with the adapter where possible. If the path is determined
   at runtime, explain how it is selected. Preserve handlers and settings.
3. Add repository-relative paths for source files outside the component's
   eval directory that affect its behavior. Preserve existing entries in
   `dependency_paths`. Add `dependency_paths: tuple[str, ...] = ()` to an
   older `Component` class if needed.
4. From the project root, import `build_pr_plan` from `tests.offline.pr_plan`.
   For each prompt or dependency path, verify that
   `build_pr_plan(ref="path-check", paths=[path]).impacted_components`
   includes the component. Passing paths directly works without a Git diff.

## Step 2. Inspect a reference project

For an explicit reference source, follow [reference inspection](references/reference-source.md)
before planning dependencies. Skip this step for the bundled template.

## Step 3. Review dependencies

Read `[tool.poetry.dependencies]` for Poetry or the `dependencies` array
under `[project]` for PEP 621. Check test groups and other active dependency
files. For a bundled install, read `DEPENDENCIES` in `scripts/install.py`.
For a reference, inspect direct imports, including the adapter and logger.

| Package | Bundled requirement | Purpose |
|---|---|---|
| `litellm` | `>=1.60` | Client used by the shared judge helper |
| `pydantic` | `>=2` | Structured judge responses |
| `pyyaml` | `>=6` | Datasets and configuration |
| `pytest` | `>=7` | Test runner |
| `pytest-asyncio` | `>=0.21` | Async tests |

Show a minimal change plan. For example,

```text
[+] litellm >=1.60           missing
[~] pydantic >=2             project pins 1.10, review upgrade
[=] pyyaml >=6               already covered
[+] pytest >=7               missing
[+] pytest-asyncio >=0.21    missing

The reference adapter requires another SDK. The target has its own adapter.
Apply the proposed dependency edits? [yes / no / edit]
```

With approval, add only missing or agreed requirements to the appropriate
sections. Preserve ordering, dependency groups, and the project's workflow.
For a custom setup or unsupported format, show the required edits and leave
the file intact. Use the target's adapter or skip an incompatible integration.

On bundled `init` the installer creates a minimal `pyproject.toml` with
`requires-python = ">=3.10"` only if it finds none of `pyproject.toml`,
`setup.py`, `setup.cfg`, `requirements.txt`, or `Pipfile`. Review the generated
name, version, Python requirement, and dependencies. Existing metadata stays
unchanged by the script. If another manager is in use, account for it before
running init. For a reference without project metadata, propose a minimal
manifest based on the selected modules.

## Step 4. Apply the reference plan

Only for a reference installation, follow the [file transfer procedure](references/reference-plan.md)
for the selected mode. Use the [module inventory](references/modules.md) for
source tracking. Preserve registrations and local changes.

## Step 5. Align the guides and onboarding instructions

### 5.1. Install the guides

Handle `EVALUATION_GUIDE.md`, `DATASET_SIZING.md`, and
`DATASET_UPDATE_METHODOLOGY.md` like other shared files. Install on `init`
and review changes on `sync`.

### 5.2. Review reference-specific examples

Search the guides for `data/<source_project>/` and component names missing
from the target. Show the proposed changes before applying them.

- Replace reference dataset inventories with `tests/offline/<component>/dataset.yaml`.
  Document the target's datasets in its own project guide.
- Replace assumed locations such as `data/<source_project>/agent_configs/<component>.yaml`
  with examples such as `data/<project>/agent_configs/`, `prompts/`, or `app/configs/`.
- Label a reference such as `menu_agent/METRICS.md` as an example from the
  source project if it does not exist in the target.

### 5.3. Add an onboarding section

Prefer an existing `AGENTS.md`, otherwise use `README.md`. Preserve the
project description. If an equivalent section exists, only propose a diff
where needed. Use the project's language, environment, commands, and
integrations. For a reference installation, replace the template details
with the source and commit from `.scaffold-source`.

````markdown
## Offline eval

The component evaluation tools live in `tests/offline/`. The
`eval-setup` skill installed the bundled template. See
`tests/offline/.scaffold-template.json` for its file hashes.

Run the commands from the project root in the active Python environment.
Register a component first. Set `COMPONENT` to its name and `BASE` to a
Git revision that contains its prompt. The stable filters require reviewed
cases. Omit the filter to explore a new dataset.

```bash
# Evaluate all registered components.
python -m tests.offline.run_all

# Run the reviewed cases for one component.
python -m tests.offline.run --component "$COMPONENT" --case-status stable

# Plan the PR checks, compare prompts, and summarize that comparison.
python -m tests.offline.pr_plan --ref "$BASE"
python -m tests.offline.compare --component "$COMPONENT" --ref "$BASE" --case-status stable
python -m tests.offline.pr_summary --component "$COMPONENT"
```

Both `run` and `compare` support `--case-id`, `--risk-id`, and `--case-status`.
A full PR review requires paired results for all stable cases. Generate the
summary before another run overwrites the comparison's `run.json`.

The guides describe how to evaluate a component (`tests/offline/EVALUATION_GUIDE.md`),
size a dataset (`tests/offline/DATASET_SIZING.md`), and maintain it
(`tests/offline/DATASET_UPDATE_METHODOLOGY.md`).

Use `eval-map-components` to document the architecture, `eval-create-suite`
to create the first evaluation, and `eval-document-metrics` to maintain the metric
definitions. Use `eval-curate-dataset` with a local synthetic file or a configured
Opik adapter. Review expected results before promoting new cases to `stable`.
Use `eval-tune-prompt` to compare prompt revisions.
````

Include environment variable names only for clients the target actually
uses. Keep credentials and their values out of the documentation.

## Step 6. Check ignore rules and environment variables

Compare these patterns with the target's `.gitignore`. Offer missing rules
as one block and append them under a comment when approved. Respect existing
rules that already cover the same paths.

```gitignore
# offline eval
tests/offline/results/
*_eval_report.json
*_eval_report.html
run_all_report.html
eval_run_diagnostics.jsonl
tests/offline/*/reports/iter_*
/tmp/populate_*
```

The results directory covers `run.json`, `compare.json`, `pr_plan.json`,
`pr_plan.md`, and `pr_summary.md`. The leading slash in `/tmp/populate_*`
refers to the repository root. Check custom output paths separately. Keep raw
traces, credentials, and sensitive content out of the repository.

Document required environment variable names in step 5.3 or report them in
`update-deps` mode. Leave environment files untouched.

## Step 7. Locate the other skills

Look beside this skill for the other kit directories. For example, read
`../eval-create-suite/SKILL.md` relative to this skill's directory.
Use the same kit version for related tasks. If the kit is split across
locations, check the client's skill catalog or a path the user supplied.

Report missing skills and conflicting copies. Explain which path to use.
For automatic discovery, the kit includes `scripts/install_skills.py` at
its repository root. Installing skills is a separate, explicit action.

## Step 8. Verify the installation

### 8.1. Check imports, commands, and tests

Use the target's dependency environment without the reference checkout,
its `PYTHONPATH`, or private reference packages. If the environment is
unavailable, report which checks remain unverified.

```bash
python -m compileall -q tests/offline
for cli in run compare run_all pr_plan pr_summary dataset_lint components_audit metrics_audit; do
  python -m "tests.offline.$cli" --help || exit 1
done
python -m pytest --collect-only -q tests/offline
python -m pytest -q tests/offline
```

Import every installed infrastructure module, including HTML generators and
selected integrations. Run existing application tests. A missing command,
collection failure, or missing import means the installation is incomplete.

### 8.2. Check the registry and comparison flow

In a fresh installation with an empty registry, run
`python -m tests.offline.run_all`. Expect exit code `1` and
`No offline eval components registered.` Verify that there was no model call
or successful run artifact. Keep this check separate from a real component
run, which may call a model.

For an integration check in a **temporary copy**, register a test component
with a local fixture. Run `run`, `run_all`, and `compare` on a synthetic case
using a Git baseline for the prompt. Inspect the paired results in
`compare.json` and the validity of `run.json`. Repeat sync and verify that
the adapter and registration survive. The bundled installer test exercises
this workflow in a temporary project.

```bash
python -m pytest -q "$SKILL_DIR/scripts/test_install.py"
```

Leave the new project's working registry empty until `eval-create-suite`
registers a real component. Report infrastructure test results and the
number of evaluated cases separately.

### 8.3. Diagnose failures

| Symptom | Likely cause | Action |
|---|---|---|
| `ModuleNotFoundError: yaml` | PyYAML missing | Check the active environment and install declared dependencies with the project's manager. |
| `ModuleNotFoundError: litellm` | Missing judge dependencies | Check the dependencies from step 3 and the active environment. |
| Reference adapter fails to import | The target uses a different SDK | Review the file list and select the target adapter. |
| `SyntaxError` | Python version mismatch | Check the interpreter and both projects' supported versions. |
| `ImportError: cannot import name 'X'` | API mismatch or skipped dependency | Trace the import and update the related files or supply a compatible implementation. |

Report the error and the relevant corrective action. Recheck after resolving it.

## Step 9. Summarize and recommend the next action

If there is no `COMPONENTS.md`, recommend `eval-map-components --mode=init`.
If the component map exists and the registry is empty, recommend
`eval-create-suite <component>` for the first end-to-end evaluation. Mention
any missing skills and how to read them by path.

Use actual results. Distinguish skipped checks and unresolved conflicts from
successful checks. For `check` and `update-deps`, report only the applicable
steps.

```text
Scaffold result for <target project>

Mode                  <mode>
Files                 <copied / updated / retained / skipped>
Shared modules        <count>
CLI and audits        <results>
Guides                <count>
Dependency metadata   <changed / unchanged / manual edits needed>
.gitignore            <changed / unchanged>
Onboarding            <file and change>
Registry              <registrations and path verification>
Tests and imports     <results>
Evaluated cases       <count and scope>
Artifacts             <run.json, compare.json, PR plan and summary checks>
Source                <template manifest or reference commit>
Open issues           <conflicts or unverified checks>
Next action           <recommendation>
```

## Edge cases

| Situation | Response |
|---|---|
| Existing `tests/offline/` without tracking metadata | Review a content diff and propose a migration or a reference baseline. |
| Python version below the source minimum | Identify incompatibilities and report unverified behavior. Avoid claiming support without running the checks. |
| Unavailable reference | Use a matching local copy if supplied. Otherwise report the missing source. |
| Invalid `--source-ref` | Stop the transfer and identify the unresolved revision. |
| Custom agent implementation | Trace its model call in step 0.2 and select the applicable modules. |
| Custom packaging, e.g. Hatch, uv, `setup.py`, or `requirements.txt` | Follow the project's metadata conventions. For unsupported formats provide the proposed edits without changing files. |
| A skipped module is required for verification | Restore the reviewed dependency or adapt the integration, then rerun the failing check. |
| Local file may have been renamed upstream | Report both paths and preserve the local file. |
| Existing component with its own history | Limit sync to shared infrastructure and guides. Review registry metadata separately. Preserve the component and its dataset. |

## Related skills

Use this skill to bootstrap the project, check for drift before a release,
sync updates as needed, or refresh dependencies. Other skills can direct the
user here when shared infrastructure is missing.

- `eval-map-components --mode=init` creates the component map.
- `eval-create-suite <component>` creates and registers a component evaluation.
- `eval-curate-dataset <component>` adds cases from a local file or Opik.
  New cases start as `candidate`. Use `--mode=promote` after reviewing
  expected outputs to include selected cases in the stable set.
- `eval-document-metrics <component>` documents metrics, thresholds, and risk coverage.
- `eval-tune-prompt` compares prompt revisions and reviews regressions.

## Finishing checklist

- [ ] Verified the target profile, mode, source, and file list.
- [ ] Installed or updated the selected shared modules, tests, and three guides.
- [ ] Checked dependencies, ignore rules, and onboarding instructions.
- [ ] Located the other skills and reported any missing copies.
- [ ] Verified source tracking and preserved local registrations.
- [ ] Checked imports, CLI help, test collection, and tests in the target environment.
- [ ] Checked empty-registry behavior separately from evaluation results where applicable.
- [ ] Reported changed files, retained overrides, unresolved issues, and next actions.
