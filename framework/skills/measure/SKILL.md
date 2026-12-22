---
name: measure
description: "Compare like-for-like observations without overstating the result."
---

# measure

- **Invoke:** Optimization, autonomous improvement, reliability claim or disputed baseline.
- **Context:** Expected effect, measurement protocol and applicable noise sources.
- **Inputs:** Baseline and candidate, workload, metric definition, expected direction and environment.
- **Deterministic tools:** Existing benchmarks, tests, timers, CI run records and `factory metrics` where relevant.

## Procedure

1. Fix inputs, versions, hardware class, cache policy, sample size, units and decision rule before testing. For correctness use the same reproduction or regression assertion.
2. Run baseline and candidate under comparable conditions. Alternate repeated runs where drift matters; preserve failures and record dispersion as well as central values.
3. Compare outcomes against the original rule and check for lost correctness. Attribute only effects supported by the design.

**Decision rules:** If noise or differing conditions explain the change, classify it as inconclusive. Never cherry-pick samples or rewrite the baseline.

**Output:** Method, environment, sample summary, baseline, outcome, comparison, decision and limitations.

**Verify:** Repeat a representative case and verify inputs, units and denominators match.

**On failure:** Record missing data or confounders; do not claim a gain.

**Done:** The comparison is reproducible or explicitly inconclusive.
