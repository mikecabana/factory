---
name: challenge
description: "Expose the assumption most likely to invalidate a proposed decision."
---

# challenge

- **Invoke:** Material uncertainty, autonomous proposal, architectural choice or process change.
- **Context:** Applicable adversarial coverage, authority and challenge budget.
- **Inputs:** Claim, decision, source, evidence and expected consequence.
- **Deterministic tools:** Git history and diff, source lookup, deterministic tests and `factory validate <task-id>`.

## Procedure

1. State the claim and what would refute it. Select a distinct perspective on need, design, correctness, evidence or factory evolution.
2. Compare a simpler alternative or no intervention. Locate direct evidence and specify a discriminating reproduction.
3. Return each objection with stable ID, agent, classification, claim, evidence, consequence, reproduction if applicable, resolution criteria and status. Record round and independence.

**Decision rules:** Evidence is mandatory for demonstrated issues. Unverified concerns are HYPOTHESIS; taste is PREFERENCE. Explicit requirements stand unless the human revises them.

**Output:** Structured findings or a bounded no-finding result, including examined scope.

**Verify:** Check material consequences against the source and deduplicate prior findings.

**On failure:** If evidence is missing, request a controlled test; stop at the configured round limit and adjudicate.

**Done:** The decision has been challenged with falsifiable evidence, not a vote.
