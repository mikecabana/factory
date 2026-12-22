---
name: deliver
description: "Reconcile and perform authorized Git and pull request operations."
---

# deliver

- **Invoke:** Existing owned PR inspection, verified change handoff, revision or post-merge follow-up.
- **Context:** Delivery profile, ownership, repository rules, remote identity and applicable protection policy.
- **Inputs:** Task ID, base and candidate revisions, scope, evidence, approvals, gates and recorded side effects.
- **Deterministic tools:** Git status, branch, worktree, log and diff; `factory gates <task-id>`; authorized provider tools such as `gh pr list`, `gh pr view` and `gh pr checks`.

## Procedure

1. Reconcile branch, commits, current ownership, PR including closed states, checks and feedback before each effect. Resolve the base from repository evidence. Keep the primary checkout on its base branch. Use one linked worktree per task from the refreshed base; no primary or clone fallback.
2. Inspect scope and delivery gates. If permitted, commit only verified paths using Conventional Commits (see `factory guide REFERENCE`, Delivery), then push only the authorized feature branch. Record intent before each effect and resulting IDs afterward.
3. Create or update one PR using `factory guide templates/pull-request`. Include actual results, risks, findings, limitations and reversal. Record delivery only after observing an opened PR.
4. Inspect applicable CI, conflicts and feedback. Return justified revisions for revalidation. Verify required approvals, protection and merge readiness on the current head. Wait for authorized merge.
5. Confirm actual merge revision, run required post-merge checks and only then complete. Clean only verified owned resources when permitted. For explicit local-only mode follow local gates and never invent remote states.

**Decision rules:** A closed PR is not proof of merge. No force push, bypass, guessed remote outcome or automatic external reply. Respect human-controlled delivery and merge settings.

**Output:** Branch, commit, PR reference, CI and feedback status, merge evidence, remaining gates and next safe action.

**Verify:** Read back provider and Git state after each effect; reconcile with recorded identifiers and rerun gates.

**On failure:** On ambiguity or network failure pause writes, preserve progress and reconcile before retry. Escalate nontrivial conflicts.

**Done:** The recorded lifecycle matches observed delivery state, including pending review or blocked actions.
