## Step 11. Debug and calibrate

### Start with the debug cases

Run the evaluator, replacing `NAME` with the component ID.

```sh
python -m tests.offline.NAME.evaluator
```

Check the processed cases, validity, individual metric values, JSON report,
and exit status. Distinguish a working evaluator that finds a real product
failure from a broken evaluation pipeline.

- If the pipeline works, report exactly what the small run verified.
  For option **[a]** in Step 6, run
  `eval-curate-dataset <component> --mode=initial` with the agreed local file
  or Opik project, then calibrate below. For **[b]**, leave the debug set
  intact and resume calibration when the user expands it.
- If the pipeline fails or reports incorrect results, diagnose the runner,
  metrics, evaluator, and optional judge. Fix the relevant code and rerun.
  Update the documentation through the skills in Step 11.5 if contracts
  changed. Preserve genuine model failures as findings.

### Calibrate on the populated dataset

Whether cases came from a local file or Opik, check the labels, duplicates,
and distribution before calibrating.

#### 11.1. Audit case consistency

Use short, local checks as needed. Avoid adding permanent scripts solely
for a one-time audit.

- **Consistent fields.** Compare labels with the reference output. For
  example, `expected.domain` and a `Domain` field in a reference answer
  should agree.
- **Reference format.** Check that every reference uses the output format the
  current prompt requires. Traces can reflect a different prompt version or
  a JSON response where the current component emits labeled text.
- **Label distribution.** Inspect the classes represented in each expected
  field. Test each deterministic check with known correct and incorrect
  outputs. A perfect model score alone cannot show whether a check would
  catch errors.
- **Duplicates.** Check for identical inputs, which can occur when real
  users repeat a request. Flag duplicates and conflicting labels.
- **Input quality.** Check what the component could infer from its input.
  For example, when retrieval returns irrelevant material, the expected
  behavior may be to recognize the missing evidence.

Show ambiguous or inconsistent cases to the data owner and propose
corrections. Keep the affected cases out of the stable set until the expected
results have been reviewed. For approved candidates, use
`eval-curate-dataset <component> --mode=promote --case-id=TC-001,TC-002` with
the actual IDs, or specify the approved selection in plain language.
Recheck coverage with `metrics_audit` and verify the stable selection with
`python -m tests.offline.run --component NAME --case-status stable`.

#### 11.2. Calibrate the metrics

Run `python -m tests.offline.NAME.evaluator` on the populated dataset.
Inspect individual outcomes against reviewed examples.

- **False failures.** Check for overly strict thresholds or a rule that
  penalizes valid variation.
- **False passes.** Check for overly permissive thresholds or a missing
  check that lets real errors through.
- **Uniform scores.** If all results are true or all are false, inspect
  label coverage and challenge the check with controlled examples.
- **Required fields.** Base `REQUIRED_FIELDS` and similar checks on the
  actual output contract and downstream usage. Explain why each field is
  required.

Agree on changes to thresholds or logic using specific examples. Keep
the original outcomes available for comparison.

#### 11.3. Calibrate the LLM judge, if present

Real-world examples can expose several common problems.

- **Outside knowledge.** Instruct the judge to evaluate only the evidence
  in the supplied case.
- **Duplicate checks.** Exclude fields already verified deterministically,
  such as the domain label.
- **Excessive strictness.** Define acceptable synonyms, paraphrases, and
  levels of detail under `correct=true`.

Verify known positive and negative verdicts. Also test a missing required
verdict and confirm that the run is invalid for PR decisions.

#### 11.4. Record prompt tuning

Use `eval-tune-prompt` for iterative changes to the application
prompt. It maintains `tests/offline/<component>/tuning_logs/<TASK>.md`
for a Jira task or a freeform session. The log captures the baseline, each
edit, comparison results, regression categories, ideas to try next, and
approaches to avoid repeating. Keep the history there instead of creating
a separate `COMPONENT_TUNING_LOG.md`.

#### 11.5. Reconcile documentation and results

Repeat the relevant checks until known failures are detected and valid
examples pass. Report remaining product errors, coverage gaps, or blocked
checks separately.

- If metric logic or thresholds changed, use `eval-document-metrics <component>`
  to audit and update `tests/offline/<component>/METRICS.md`.
- If the implemented metrics changed, run
  `eval-map-components <component> --mode=update`.
- If the approved dataset or `pass_threshold` changed, keep `dataset.yaml`
  and the project's documentation in sync. Use `eval-curate-dataset` for case
  maintenance and rerun dataset lint and the coverage audit.

---
