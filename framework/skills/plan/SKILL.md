---
name: plan
description: "Turn an authorized objective into a bounded testable change."
---

# plan

- **Invoke:** Before implementation or a material revision.
- **Context:** Authoritative requirements, repository conventions, approved scope and existing capabilities.
- **Inputs:** Task ID, evidence, baseline, dependencies, risk and available checks.
- **Deterministic tools:** `factory validate <task-id>`, Git diff, source search and repository test discovery.

## Procedure

1. Write observable acceptance criteria tied to the original objective. Identify exclusions, dependencies, affected paths and rollback.
2. Compare the smallest working approach with existing tools or doing nothing. Note compatibility and approval boundaries.
3. Map each criterion to an executable check or explicit observation. Select review passes for the risk and define the stop condition.

**Decision rules:** A trivial change needs only a short checklist. Never relax criteria to fit the implementation.

**Output:** Scoped plan, risk, dependencies, verification matrix, required reviews and reversal.

**Verify:** Trace every planned edit to a criterion and every criterion to a result that could disprove it.

**On failure:** Return unresolved product decisions or missing authority through the orchestrator.

**Done:** A proportionate, verifiable path is authorized or blocked explicitly.
