## Step 4. Apply the reference plan

### Init

Review and confirm the file list before writing.

1. Create `tests/offline/` and `tests/offline/shared/`. Preserve package
   markers and add missing `__init__.py` files in the test package tree.
2. Install the selected shared modules from step 2.3, including case schema
   and selection, risk indexing, run artifacts, change impact, comparison,
   diagnostics, and reporting.
3. Add the runners, PR tools, audits, tests, and three guides listed under
   “Files in scope.” Adapt the registry to the target. In a new installation,
   remove reference component registrations and imports from the registry
   and all entry points. Check required component lists and PR path mappings.
4. Verify that help works with an empty registry, an unknown component fails,
   and `run_all` reports the empty registry before writing a successful run.
5. Record the revision and decisions in `tests/offline/.scaffold-source`
   using the reference tracking format in the module inventory. Keep project-specific dataset details in the
   target documentation.

### Sync

Compare each file with its reference version, for example with `diff -u`.
Show a summary and offer the appropriate choices.

```text
Sync tests/offline/ against <source>@<sha> on <date>

[IDENTICAL]  shared/comparison_report.py, shared/constants.py
[DIFF]       shared/bootstrap.py             +12 -3
[DIFF]       shared/eval_component_base.py   +45 -8
[DIFF]       shared/llm_judge_base.py         +2 -1
[NEW]        <file only in the reference>
[LOCAL-ONLY] shared/my_custom_judge.py       keep local customization

[a] Apply all reviewed changes and additions, overwriting changed files
[s] Show each diff and choose files individually
[m] Add new files only
[q] Exit without changes
```

Apply the user's selection. Keep local files, including possible renames,
and preserve component registrations. Verify the registry as in step 1.
Update `.scaffold-source` with the selected SHA and any remaining differences
or adaptations. If the user quits, leave the state file unchanged.

### Check

Produce the same report without apply options and return immediately.
Leave all target files, including tracking metadata, unchanged.
