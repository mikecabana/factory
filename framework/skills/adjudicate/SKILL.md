---
name: adjudicate
description: "Resolve conflicting findings by evidence within a bounded debate."
---

# adjudicate

- **Invoke:** Review objection, failed check or conflicting recommendation.
- **Context:** Original criteria, governance, authority, previous decisions and round limit.
- **Inputs:** Finding IDs, claims, counterevidence, reproductions, statuses and current revision.
- **Deterministic tools:** Repository checks, `factory validate <task-id>` and `factory gates <task-id>`.

## Procedure

1. Group duplicates and compare each claim with explicit requirements, then reproducible evidence. Run the cheapest discriminating check.
2. Request a targeted response only while the round budget remains (default two). Resolve proven fixes, dismiss disproved findings with reasons and preserve outstanding issues.
3. Record the decision, source, owner authority for any accepted major issue and retest criteria. Re-evaluate gates after recording results.

**Decision rules:** Consensus never overrides facts. Unresolved blockers and unaccepted major findings prevent delivery. Reopen dismissals only with new evidence. Preferences cannot block.

**Output:** Finding dispositions, evidence-backed decisions, remaining gates and precise escalations.

**Verify:** Check that each resolution meets the original criterion and no material issue disappeared.

**On failure:** After the limit use deterministic proof where possible; escalate remaining material decisions, never loop.

**Done:** Each objection is resolved, explicitly accepted where permitted, dismissed with proof or escalated.
