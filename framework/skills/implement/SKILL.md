---
name: implement
description: "Make one isolated, reversible change against the approved plan."
---

# implement

- **Invoke:** After a successful claim and scope check.
- **Context:** Applicable instructions, relevant interfaces, existing automation and retry budget.
- **Inputs:** Active task, plan, acceptance checks, baseline and branch ownership.
- **Deterministic tools:** Git status and diff in the mandatory linked task worktree; repository test runner and `factory transition <task-id> <state> "reason"`.

## Procedure

1. Confirm the correct revision and preserve unrelated work. Establish regression coverage and reproduce the original failure where feasible.
2. Reuse existing capabilities, changing only the necessary paths. Update tests and affected documentation alongside behaviour.
3. Inspect all edits including staged and new files. Record decisions, attempts and recovery points before handing off for verification.

**Decision rules:** Avoid speculative cleanup, new dependencies without approval and edits to success thresholds. Factory evolution stays separate.

**Output:** Change summary, file scope, regression evidence, remaining risks and next check.

**Verify:** Review the whole candidate diff against the plan and run the smallest discriminating check.

**On failure:** Preserve unrelated changes; undo only identified unsuccessful owned edits when safe. Diagnose before spending another retry.

**Done:** The coherent candidate is ready for verification or a reproducible blocker is recorded.
