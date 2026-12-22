---
name: assess-ci
description: "Determine which validation actually executes for each repository."
---

# assess-ci

- **Invoke:** Bootstrap, onboarding, architectural shift, escaped regression, repeated failure, slowdown or retrospective.
- **Context:** Repository boundaries, deployment constraints, prior strategy and available provider access.
- **Inputs:** Manifests, lockfiles, configuration, workflow definitions, branch rules and observed runs.
- **Deterministic tools:** `factory discover`, script inventory, Git history, provider run and check inspection.

## Procedure

1. Identify affected applications, frameworks, build commands, tests, integration dependencies and deployment targets. Distinguish local checks from remote execution.
2. Trace each trigger through filters, jobs, scripts and assertions. Inspect actual runs, skip rules, required checks, failure propagation, timing and flake evidence.
3. Classify each relevant capability as present and verified, present but incomplete, missing, not applicable with reason, or unknown. Separate confirmed gaps from precautions.

**Decision rules:** A file or installed dependency does not prove successful execution. A missing visible workflow does not rule out external CI.

**Output:** Repository-specific matrix with evidence, gaps, costs where observed, unknowns and reassessment triggers.

**Verify:** Match observed run revisions to applicable definitions and verify test discovery counts where available.

**On failure:** Mark inaccessible provider evidence unknown; do not trigger deployments to fill gaps.

**Done:** The matrix supports a proportionate recommendation or explicitly records why none is needed.
