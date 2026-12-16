# How many cases does an offline eval need?

Choose a dataset size that lets you estimate the pass rate with the precision
you need and detect a drop in quality often enough to act on it.

---

## The question

After changing a component in a multi-agent system, **has quality declined?**

You can run the component on a dataset and measure the fraction of cases that
pass. That fraction estimates the true pass rate for the population the sample
represents. The number of cases affects the precision of the estimate.

---

## Key concepts

### Confidence interval (CI)

A method for computing a 95% confidence interval should produce intervals that
contain the true pass rate in about 95% of repeated samples. Actual coverage
depends on the method and sample size.

If 90 out of 100 cases pass, the observed pass rate is 90%. The two-sided 95%
Clopper–Pearson interval is 82.4% to 95.1%. This calculation assumes independent
cases with the same probability of passing.

### Statistical power

Power is the probability that a check triggers for a specified drop in the true
pass rate. It depends on the dataset size, the size of the drop and the decision
rule. With 95% power, the check would trigger in about 95 out of 100 runs under
the specified conditions.

### False alarm

A false alarm occurs when the check triggers at the baseline level of quality.
For example, you might require the probability of a false alarm to stay below
5%.

---

## How to choose a sample size

```text
1. Set the baseline pass rate and the trigger threshold.
                        |
                        v
2. Choose the smallest drop you need to detect (Δ).
   How many percentage points would make a difference?
                        |
                        v
3. Set the maximum false alarm rate and the desired power.
                        |
                        v
4. Choose N so the decision rule meets both targets.
```

Use the confidence interval width formula to estimate precision. Calculate the
probability of triggering the check separately for the chosen rule and sample
size. The tables below illustrate two thresholds.

### Parameters

| Parameter | Question | Example |
|---|---|---|
| **Baseline (p₀)** | What pass rate do you expect under normal conditions? | 90% |
| **Threshold** | Below what observed pass rate should the check trigger? | 80% |
| **Δ (drop)** | For what drop do you want the specified power? | 20 percentage points (from 90% to 70%) |
| **False alarm rate** | How often may the rule trigger at baseline? | Less than 5% |
| **Power** | How often should the rule trigger after that drop? | At least 95% |

### How to interpret a run

In the examples below, the check triggers when the observed pass rate is
**strictly below** the threshold. A trigger calls for investigation.

A different rule asks whether the data support a claim that the true pass rate
meets the threshold. To use that rule, check whether the lower confidence limit
is at least the threshold. A lower limit below the threshold leaves the claim
unconfirmed. Recalculate the trigger probabilities if you choose this rule.

---

## Estimating N from the desired precision

Use the normal approximation for the full width of a 95% confidence interval
for one proportion.

```text
width ≈ 2 × 1.96 × sqrt(p × (1 - p) / N)
```

Let `p` be the expected pass rate and `w` the maximum full width. Enter both as
fractions, such as `0.9` and `0.1`, and round the sample size up.

```text
N = ceil(4 × 1.96² × p × (1 - p) / w²)
```

### Dataset size for a given 95% interval width

| Full width | N at an expected pass rate of 90% | N at an expected pass rate of 80% |
|---|---|---|
| 20 percentage points | 35 | 62 |
| 10 percentage points | 139 | 246 |
| 5 percentage points | 554 | 984 |

A full width of 10 percentage points corresponds to roughly ±5 percentage
points. The variance `p × (1 - p)` is smaller at 90% than at 80%, so fewer
cases are needed for the same width.

---

## Half-width of a 95% interval for different sample sizes

These values use the normal approximation at an expected pass rate of 90%.
This approximation can be unreliable for small samples or pass rates near 0%
or 100%. For an actual run, consider a Wilson or Clopper–Pearson interval.

| Cases (N) | Half-width (±) |
|---|---|
| 5 | ±26 percentage points |
| 30 | ±11 percentage points |
| 50 | ±8 percentage points |
| 100 | ±6 percentage points |
| 200 | ±4 percentage points |
| 500 | ±3 percentage points |

---

## Trigger probabilities for `pass_threshold = 0.7`

Both tables assume a baseline pass rate of 90%. For `N` independent cases,
use the binomial distribution at the specified true pass rate. Add the
probabilities of all outcomes where the observed fraction of passing cases
falls strictly below the threshold. The false alarm column uses 90%. The
other columns show power at each lower pass rate. Values are rounded to the
nearest tenth of a percent, with bounds near 0% and 100%.

| N | False alarm | Drop to 60% | Drop to 50% |
|---|---|---|---|
| 5 | 8.1% | 66.3% | 81.3% |
| 10 | 1.3% | 61.8% | 82.8% |
| 30 | <0.1% | 82.4% | 97.9% |
| 50 | <0.1% | 90.4% | 99.7% |
| 100 | <0.1% | 97.5% | >99.9% |

## Trigger probabilities for `pass_threshold = 0.8`

| N | False alarm | Drop to 75% | Drop to 70% | Drop to 60% |
|---|---|---|---|---|
| 30 | 2.6% | 65.2% | 84.0% | 98.3% |
| 50 | 0.9% | 73.8% | 92.1% | 99.8% |
| 100 | <0.1% | 85.1% | 98.4% | >99.9% |
| 200 | <0.1% | 94.2% | >99.9% | >99.9% |
| 500 | <0.1% | 99.5% | >99.9% | >99.9% |

For the example above, 100 cases meet both targets. The false alarm rate is
below 0.1%, and the check detects a drop to 70% with 98.4% power. These
probabilities describe a single pass rate checked against a threshold. A
[paired prompt comparison](EVALUATION_GUIDE.md) uses a different rule.

---

## Example sizing targets for a pizzeria

| Component | Priority | Tolerable Δ | Recommended N |
|---|---|---|---|
| Order taking | High | 5 percentage points for errors in cart contents | 100–150 for an initial run |
| Menu questions | Medium | 10 percentage points for incorrect answers about ingredients | 100 for an initial run |

These are illustrative targets. Calculate the size for your threshold, baseline
and desired power using the approach above.

As a starting point, plan for 100–150 cases for high-priority components where
a drop of 10 percentage points is critical. For low-priority components, 30–50
cases may suffice to catch major failures.

### Domain coverage

For a pizzeria, check coverage of orders, ingredient substitutions, pickup and
delivery. To draw conclusions about any one group, you need enough cases
within that group.

---

## References

1. Cochran, W. G. (1977). *Sampling Techniques*, 3rd ed., Wiley. Sample size for estimating a proportion.
2. Fleiss, J. L., Levin, B., Paik, M. C. (2003). *Statistical Methods for Rates and Proportions*, 3rd ed., Wiley. Sample size for comparing proportions.
3. Clopper, C. J., Pearson, E. S. (1934). “The use of confidence or fiducial limits illustrated in the case of the binomial”, *Biometrika*, 26(4), 404–413. Exact confidence intervals.
4. Cohen, J. (1988). *Statistical Power Analysis for the Behavioral Sciences*, 2nd ed., Routledge. Statistical power and sample size.
5. [NIST on confidence intervals for a proportion](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/propconf.htm)
6. [NIST on sample size for testing a proportion](https://itl.nist.gov/div898/handbook/prc/section2/prc242.htm)

### Online calculator for cross-checking

- [Sample size for one proportion](https://epitools.ausvet.com.au/oneproportion)
