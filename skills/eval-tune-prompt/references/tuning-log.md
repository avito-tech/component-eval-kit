## Step 9. Append to the tuning log

Use `tests/offline/<component>/tuning_logs/<TASK>.md`. Create its header
only once. Use the actual path and prompt symbol or key from Step 0A.

```markdown
# Tuning log for <component> · <TASK>

**Issue** <shareable URL or none>
**Goal** <issue goal or freeform objective>
**Component** <component>
**Prompt** <repository-relative path and key or symbol>
**Started** <date and time>
**Branch** <branch or detached HEAD>
**Base** <reference and resolved SHA>
```

Append an entry after every attempt. Keep the previous history intact.
When a run is invalid, record the error, unavailable cases and retry plan.
Mark unavailable metrics as such and withhold quality conclusions.

```markdown
## Iteration <N> — <YYYY-MM-DD HH:MM>

**Prompt changes**
- <edit and hypothesis>

**Evidence**
- Base and revision, dataset and prompt hashes, filters and run IDs
- Standalone NEW — <validity, passed/selected, pass threshold>
- Paired OLD and NEW — <validity, paired/selected>
- Infrastructure failures — <counts by error type, affected IDs>
- Missing or excluded cases — <IDs and reasons>
- Scope of conclusions — <sample limitations or reason for withholding them>

**Paired results**
- Pass rate — OLD <X>/<N> → NEW <Y>/<N> (<delta> percentage points)
- Binary delta — mean <mean>, 95% CI [<lo>, <hi>], <verdict>
- Per-metric changes — <metric, count or rate change, interval if available>
- Issue examples — <passed/total, failing and untested IDs>
- Stable failures — <IDs, including failures on both versions>
- Regressions — <category, count and case IDs>
- Improvements — <category, count and case IDs>

**What to try next**
- <specific proposal and test cases>

**Do not repeat**
- <edit and resulting failure, if established>
```
