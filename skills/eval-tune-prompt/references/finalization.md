## Step 11. Finalize the chosen iteration

### 11.1. Build and verify the PR summary

Check that the working prompt, dataset, dependencies, revision, selection
and plan still correspond to this iteration. Preserve any previous final
artifacts until the new evidence is verified. Use the manifest from the
comparison in Step 5.

```bash
"${eval_python[@]}" -m tests.offline.pr_summary --component "$component" \
  --run "${prefix}_run.json" \
  --compare "${prefix}_compare.json" \
  --pr-plan "${prefix}_pr_plan.json" \
  --md-path "${prefix}_pr_summary.md"
```

Read the fresh summary and record its verdict in the log. Exit code 2
indicates an input or command error. Exit code 1 means the verdict is
something other than `pass`. Inspect the reasons before proceeding.

| Verdict | Action |
|---|---|
| `invalid` | Resolve invalid or inconsistent evidence and rerun |
| `fail` | Check the stable pass rate and the paired bootstrap verdict |
| `review_required` | Review gaps, especially missing stable pairs, and rerun as needed |
| `pass` | Check the task goal and trade-offs, then prepare the agreed artifacts |

A missing or malformed plan supplied via `--pr-plan` is an input error.
Repeat Step 3 if the baseline, affected components or case coverage changed.
Review gaps for other components separately before merging. Changes to
component code, shared eval modules or configuration require a fresh comparison.

Check the new prompt's pass rate over all stable pairs against the dataset
threshold. Four passes out of five clear Pizza Counter's threshold of 0.75.
A significant bootstrap drop on stable pairs still blocks the PR. If the
summary passes with a warning, review each regression and record the
trade-offs before finalizing.

Once checks pass, review the content for sharing and confirm that replacing
any existing final report is intended. Copy only the agreed artifacts.

```bash
cp "${prefix}_baseline_eval.json" "$reports/final_eval.json"
cp "${prefix}_compare.txt" "$reports/final_compare.txt"
cp "${prefix}_compare.json" "$reports/final_compare.json"
cp "${prefix}_pr_summary.md" "$reports/final_pr_summary.md"
```

### 11.2. Verify local exclusions

Check that `.gitignore` covers these patterns. Propose missing entries.
Keep intermediate reports and raw diagnostics out of the PR.

```gitignore
tests/offline/*/reports/iter_*
tests/offline/results/
*_eval_report.json
*_eval_report.html
run_all_report.html
eval_run_diagnostics.jsonl
```

### 11.3. Propose staging

Show the actual paths and inspect their diffs first. For a prompt embedded
in a file with unrelated edits, propose staging only the intended hunks.
For files containing only reviewed changes, use the following commands.

```bash
git add -- "$prompt_file" "$component_dir/tuning_logs/$task.md"
git add -- "$reports/final_eval.json" "$reports/final_compare.txt" \
  "$reports/final_compare.json" "$reports/final_pr_summary.md"
```

### 11.4. Suggest a commit message

Follow the repository's commit conventions. A sample message follows.

```text
<TASK>: tune <component> prompt for <goal>

- <count> iterations, final 95% CI [<lo>, <hi>]
- Pass rate <X>/<N> → <Y>/<N> (<delta> percentage points)
- Target metric <metric> moved from <X>% to <Y>%
- Issue examples resolved <K>/<M>
- Trade-offs <brief list or none>

See tests/offline/<component>/tuning_logs/<TASK>.md for the full history.
```

Leave the commit to the user unless explicitly asked to create it.

---
