---
name: verify
description: "Collect revision-specific evidence for acceptance criteria and applicable checks."
---

# verify

- **Invoke:** Before review, after changes and after merge when required.
- **Context:** Repository validation strategy, test boundaries and baseline conditions.
- **Inputs:** Candidate revision or exact diff, criteria, check list and environment.
- **Deterministic tools:** Repository build, type checker, test runner, Git diff checks and `factory gates <task-id>`.

## Procedure

1. Map each criterion to a command or reproducible observation. Confirm commands are safe; a deployment wrapper is not a local build.
2. Run targeted checks and required broader checks. Capture command, revision, environment, exit status, executed test counts and sanitized outcome. Inspect skips and failure propagation.
3. Reproduce failures against a comparable baseline where possible. Separate existing, introduced and unknown causes. Record results and inspect outstanding gates.

**Decision rules:** No test execution, missing credentials or skipped required checks cannot prove success. Not applicable requires a reason. Invalidate incompatible evidence after edits.

**Output:** Criterion-to-evidence map, commands, actual results, comparisons and outstanding gates.

**Verify:** Confirm expected assertions ran against the candidate; reconcile exit codes and results with the gate report.

**On failure:** Preserve failures, return actionable defects for bounded revision and escalate unavailable required validation.

**Done:** Every criterion and required check has a truthful disposition; only verified results count as passes.
