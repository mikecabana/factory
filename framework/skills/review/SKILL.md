---
name: review
description: "Review the actual change for requirement, quality and regression issues."
---

# review

- **Invoke:** Candidate ready for review or material feedback addressed.
- **Context:** Repository standards, architectural constraints and adversarial policy.
- **Inputs:** Original objective, complete diff, tests, revision and prior findings.
- **Deterministic tools:** Git diff from verified base, Git status, source search, relevant tests and `factory validate <task-id>`.

## Procedure

1. Compare the original objective to behaviour, not the implementation summary. Inspect staged, unstaged and new paths for scope drift.
2. Check callers, failure paths, compatibility, maintainability and whether tests catch regressions. Apply the risk-specific challenge passes.
3. For each issue record ID, agent, classification, claim, evidence, consequence, reproduction where applicable, resolution criteria and status. Include coverage gaps.

**Decision rules:** Use BLOCKER, MAJOR, MINOR, HYPOTHESIS or PREFERENCE. Preferences never block. Disclose sequential rather than independent review.

**Output:** Revision, review scope, findings, evidence and recommendation.

**Verify:** Reproduce material findings or label them hypotheses. Recheck resolutions against changed revisions.

**On failure:** Report missing context or verification rather than approving by default.

**Done:** Every original requirement is accounted for and material objections enter adjudication.
