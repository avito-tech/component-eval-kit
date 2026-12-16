## Step 4. Evaluate NEW on its own

### 4.1. Select the cases

Agree on the same selection for the standalone evaluation and comparison.
Use all reviewed stable cases by default. In Pizza Counter this selects all
five synthetic cases. Set the Bash or Zsh array for the agreed selection.

| Selection | Example |
|---|---|
| Stable cases (default) | `case_args=(--case-status stable)` |
| Affected cases and controls, including candidates if needed | `case_args=(--case-id LM-001,LM-004)` |
| One risk | `case_args=(--risk-id local_model.wrong_fields)` |
| All cases regardless of status | `case_args=()` |

Different filter types intersect. Omit the status filter when selected IDs
include candidates. If no stable cases exist, choose an exploratory sample
explicitly or review candidates for promotion. An empty selection supplies
no evidence. When using a component-specific runner, verify that it supports
the intended selection.

### 4.2. Run the evaluator and verify the evidence

Record existing report timestamps and the diagnostics position before
running. Avoid simultaneous runs that write to the same results directory.

```bash
"${eval_python[@]}" -m tests.offline.run --component "$component" "${case_args[@]}"
```

Inspect only newly produced evidence.

- The JSON result list is normally `tests/offline/results/<component>_eval_report.json`.
  Some components also generate an HTML report. Verify paths against the evaluator.
- By default, diagnostics append to `tests/offline/results/eval_run_diagnostics.jsonl`.
  Check the project configuration and any overrides. Match the new
  `run_snapshot` and `run_finished` events by component and `run_id`.
  The standalone CLI does not create the paired comparison's `run.json`.
- Require a nonempty selection with exactly one result per selected ID.
  A filtered run may cover only part of the full dataset. Check completeness
  against the requested selection.
- Check for exceptions, missing output, `status` other than `ok`,
  `valid: false`, invalid reasons and missing required judge verdicts.
  If diagnostics are unavailable, state what you could verify independently.
- Inspect terminal errors such as `gateway_429`, `gateway_auth_500`,
  `gateway_5xx`, `gateway_connection` and `llm_call_limit`. Check for an open
  circuit breaker, `infra_failed_cases` and unusually high call counts
  where reported. Distinguish recovered retries from failed cases.

If execution failed, the selection is incomplete or validity cannot be
established, log the reason and affected cases in Step 9. Defer comparison
and finalization until the problem is resolved. A valid run can exit with
code 1 when the pass rate falls below the threshold. Record that result and
continue the comparison.

Once verified, archive the fresh result. The historical filename
`baseline_eval` refers to the **standalone NEW run**. OLD is measured in
Step 5.

```bash
cp "$results/${component}_eval_report.json" "${prefix}_baseline_eval.json"
```

If this invocation also wrote an HTML report, copy it to
`${prefix}_baseline_eval.html`. Record passed / selected, the pass threshold
and per-metric results using the component's scoring rules.

## Step 5. Compare OLD and NEW

Use the same selection and base. Use the project's default concurrency
from `tests/offline/config.yaml` or the built-in default when absent.
Only pass `--concurrency` with a positive integer for an explicit override.
Keep required judges enabled.

```bash
set -o pipefail
"${eval_python[@]}" -m tests.offline.compare \
  --component "$component" --ref "$base" "${case_args[@]}" \
  2>&1 | tee "${prefix}_compare.txt"
```

Inspect the exit status and the fresh `run.json` and `compare.json` in
`tests/offline/results/`. A skipped comparison can leave an earlier
`compare.json` on disk. A valid comparison can return a nonzero exit code
for a regression.

Before drawing conclusions, verify all of the following.

1. The manifest has `status: ok`, `valid: true` and no invalid reasons.
   Read diagnostics for this comparison and check both sides for
   infrastructure errors or missing required judgments.
2. Both files agree on `run_id`, component, filters, selected and processed
   IDs, Git revision, base ref and SHA, prompt, dataset and dependency
   hashes. Verify the selected IDs and revision against the plan.
3. Each selected ID occurs exactly once in `case_deltas` with `paired: true`
   and Boolean `old_passed` and `new_passed` values. Expect at least one pair.

If these checks fail, record available diagnostics and missing cases.
Individual results may help debug the failure. Withhold aggregate quality
claims and rerun before proceeding.

Save the verified pair together.

```bash
cp "$results/compare.json" "${prefix}_compare.json"
cp "$results/run.json" "${prefix}_run.json"
```

Use the paired JSON for calculations and the text report for context.
Extract the following evidence.

- OLD and NEW pass counts and rates over the same pairs.
- `binary_ci.mean`, `lo`, `hi` and `verdict` for NEW minus OLD.
- Per-metric bootstrap intervals where the adapter reports them.
- Regressions (`delta: -1`, pass to fail), improvements (`delta: 1`,
  fail to pass) and cases that failed both versions.

Read `old_result` and `new_result` for actual outputs and any judge details.
Cross-check NEW against the standalone run by case ID (often `test_case_id`).
Record differences between the two runs of NEW, especially for stochastic
models. Keep the paired results together in the analysis.

If an adapter records only scores, identify missing evidence. For an
additional OLD run, use an isolated project copy with the exact base prompt
and the same evaluation inputs. Use an earlier `final_eval.json` only if
its prompt, dataset, selection and runtime match. Preserve the user's index
and working tree.

---

## Step 6. Interpret the paired result

Report OLD and NEW pass rates, sample size, filter scope and the 95%
bootstrap confidence interval (CI). Express a difference in rates as
percentage points by multiplying the fractional delta by 100.

| Binary CI | Regressions | Interpretation | Next step |
|---|---|---|---|
| Lower bound above zero | 0–2 | Statistically significant improvement | Review any failures, then log the result |
| Lower bound above zero | 3 or more | Improvement with trade-offs | Diagnose regressions in Step 7 |
| Includes zero | 0 | No statistically significant difference | Check the target cases, then log the result |
| Includes zero | 1 or more | Inconclusive with individual regressions | Step 7 |
| Upper bound below zero | Any | Statistically significant regression | Step 7 |
| One pair, null bounds | Any | Insufficient data for an interval | Report the observed change only |

For a small or targeted sample, limit claims to the tested cases. Always
check failed stable cases and issue examples, even when the interval is
entirely positive. A favorable average cannot override the PR verdict.
