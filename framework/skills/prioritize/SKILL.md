---
name: prioritize
description: "Use the deterministic selector and explain its choice."
---

# prioritize

- **Invoke:** After source reconciliation or a dependency, budget or evidence change.
- **Context:** Configured budgets, priorities and current task records.
- **Inputs:** Qualified candidates, dependencies, open claims and supporting evidence.
- **Deterministic tools:** `factory status`, `factory validate <task-id>`, `factory next`, `factory claim <task-id> <run-id>`.

## Procedure

1. Check identity, authorization, supporting evidence, dependencies and current eligibility. Requalify only if relevant evidence changed.
2. Use the core to order eligible records. Explain priority, then severity, impact, confidence, effort, creation time and stable ID as needed to resolve ties.
3. For execution only, claim the selected task atomically. For previews return the selection without claiming.

**Decision rules:** Never hand-sort around a failed gate. Waiting PRs may coexist with independent work within limits.

**Output:** Selected ID, evidence and decisive ordering field, or exclusions and idle/block reason.

**Verify:** Compare selection with current status; require claim success before implementation.

**On failure:** On a race refresh selection. Surface dependency cycles or exhausted limits instead of forcing changes.

**Done:** Exactly one selection or explicit no-selection result is returned.
