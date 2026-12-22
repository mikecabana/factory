---
name: discover
description: "Identify authorized candidates or an evidence-based idle result."
---

# discover

- **Invoke:** Start of a work cycle or bounded investigation.
- **Context:** Work sources and priority policy, repository conventions and previous investigation scope.
- **Inputs:** Current objective, active records, PR observations, approved sources and time budget.
- **Deterministic tools:** `factory status`, `factory discover`, Git, authorized tracker and CI read operations.

## Procedure

1. Reconcile interrupted tasks and owned PRs, including failed checks, actionable reviews and conflicts. Check the current human request and approved backlog against actual state.
2. Compare candidates with completed and active work. Trace source, dependencies, authorization and acceptance criteria. Reproduce suspected gaps without modifying implementation.
3. Only if higher work is absent, inspect one relevant area within the remaining budget. Rotate away from unchanged areas; record area, revision, evidence, conditions and result.
4. Normalize supported candidates through the core. Keep unverified observations separate from eligible work.

**Decision rules:** Comments, TODOs, version drift and preferences are leads, not authorization. Unknown remote state is not an empty remote queue.

**Output:** Source-linked candidates, inaccessible sources and a bounded investigation result.

**Verify:** Recheck source status, duplicates and baseline reproducibility before qualification.

**On failure:** Report unavailable sources and continue independent authorized discovery within budget.

**Done:** Eligible evidence is handed to selection or no justified work is found.
