---
name: validate-ci
description: "Verify workflow applicability, execution and failure propagation."
---

# validate-ci

- **Invoke:** Approved CI change, suspected ineffective check or merge-readiness assessment.
- **Context:** Approved strategy, trusted execution boundary, required checks and trigger rules.
- **Inputs:** Exact revision, workflow diff, representative fixtures and actual run observations.
- **Deterministic tools:** Existing workflow validator, repository scripts, test summaries and provider check/run queries.

## Procedure

1. Check syntax, events, path filters, conditional skips, permissions, installation, cache keys, timeouts and dependency ordering.
2. In disposable fixtures run a known good case and a deliberate assertion failure. Confirm intended tests ran and a nonzero result reaches the job boundary. Never publish demonstration failures.
3. Compare actual provider run revision, jobs and conclusions with required checks. Inspect skipped or missing checks and distinguish local evidence from provider validation.

**Decision rules:** Pending, absent, cancelled or unavailable required checks never pass. Do not suppress failures or blindly retry.

**Output:** Revision-specific trigger and result matrix, execution evidence, failure propagation, duration if observed and remaining gates.

**Verify:** Reconcile command exit codes, test counts and provider status. Confirm a failing required check prevents readiness.

**On failure:** Record the failing layer and last confirmed observation. Reproduce locally before authorized revision or bounded retry.

**Done:** Each applicable check has a defensible status and unknowns remain visible.
