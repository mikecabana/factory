---
name: falsify
description: "Attempt to disprove a behavioural claim using safe reproducible fixtures."
---

# falsify

- **Invoke:** Boundary risk, revision, defect correction or unresolved hypothesis.
- **Context:** Contract, isolated environment, fixture ownership and safety restrictions.
- **Inputs:** Claim, expected invariant, candidate, baseline and failure model.
- **Deterministic tools:** Repository test runner, temporary directories, deterministic fixtures, controlled clocks and mocks.

## Procedure

1. Design the smallest input that distinguishes the claim from a plausible failure. Include invalid values, concurrency, interruption or dependency failure only where relevant.
2. Run in isolation with fixed seed and controlled sequencing. Compare expected and actual outcomes against baseline and candidate.
3. Minimize counterexamples, preserve reproduction details and remove owned fixtures. Suggest a regression assertion that detects the failure.

**Decision rules:** Use no live external effects or production data. Failure to find a counterexample is not proof of universal correctness.

**Output:** Case, preconditions, seed or ordering, observed result, consequence and reproduction or bounded negative result.

**Verify:** Repeat the minimized case and confirm that the intended path actually ran.

**On failure:** Stop if isolation is uncertain. Mark unstable or unverified outcomes as hypotheses.

**Done:** The result is reproducible or its uncertainty is documented.
