# Operator reference

Start with [FACTORY.md](FACTORY.md). An agent or human operates the loop. The executable performs deterministic operations; it never calls an AI API, schedules itself or publishes on its own.

## Set up and inspect

The plugins put `factory` on the agent's `PATH`. It uses `python3` when that has `jsonschema` 4.10+, otherwise an isolated environment through `uv`. It never changes the project's dependencies. POSIX only. Needs Git for execution and an authenticated `gh` for GitHub delivery.

```sh
factory discover      # offline boundary/tool/CI signals, not successful runs; works before init
factory init          # supervised preset; or: factory init github, factory init local
factory doctor        # validate version range, config, schemas and task records
factory status
factory next
```

| Preset | Effect |
|---|---|
| `supervised` | Investigate, implement and verify locally; the human publishes. |
| `github` | Also push isolated `factory/` branches and open or update pull requests. Humans merge. |
| `local` | No remote delivery. Reviewed work completes locally on its branch. |

`init` creates only missing files under `.factory/`, at the root of the primary checkout. Commit them except `work/` and `runtime/`, which are ignored. Commands find the workspace from any subdirectory or linked worktree; `--workspace PATH` selects one explicitly. `config.yaml` uses JSON, a YAML subset. `factory help` lists commands. JSON to stdout, check output/errors to stderr. Exit 0 successful operation (including idle), 1 failed command or outstanding required gates, 2 invalid input, unavailable resource, lock contention or denied operation. `gates` reports **all** stages, so expect 1 before remote completion; use `permit` for stage-specific publication checks. No gate override by prose.

One canonical workspace per project. `repository` selects the linked worktree relative to the primary checkout. Use the confirmed remote base revision for new worktrees (the local base branch in local-only mode). Include repo identity in evidence and issue references. Record provider exceptions and repo-specific decisions in knowledge. Discovery also works in empty and non-Git directories; implementation claims require an isolated Git checkout with a baseline commit. Do not create a product or commit unattended just to enable claims.

## Dashboard

`factory dashboard [PORT]` serves a read-only progress page on `127.0.0.1` until stopped, and prints its private URL as JSON. It shows recorded state: pull request and CI values are from the last `sync`, not live. It never writes, takes the ledger lock, runs Git or calls a provider, so it is safe to leave open while agents work. Nothing depends on it.

## Updates

`requires` in `config.yaml` is the version range the owner accepts. Every workspace command stops, without writing, when the installed version is outside it. Compatible updates need no project change. For others the owner reviews `CHANGELOG.md`, finishes or records active work, and edits the range. Agents never edit it to get past the check.

## Intake and execution

A human may say “Add objective: …, authorized scope …, acceptance …”. The orchestrator verifies the source before writing. Use [intake and report examples](templates/task.md). File arguments accept `-` for JSON stdin. Commands below use shell variables for real records, **not examples to run in production**:

```sh
factory add "$intake"
factory transition "$id" qualified 'cite authorization, evidence and ranking'
factory transition "$id" ready 'scope, dependencies, checks agreed'
factory next
# Run from the primary checkout; confirm approval, ownership and a fresh base first.
git fetch origin "$base"
git worktree list
factory worktree "$id"        # new task only, never overwrite or duplicate an existing path
factory claim "$id" "$run"    # unique lowercase run slug; share within a cycle
factory validate "$id"        # full record and required role keys
factory note "$id" 'plan, decision or observed side effect and reference'
factory challenge "$id" 'contested claim, round evidence and response'
# Implement only approved scope. Verify locally before committing.
factory transition "$id" verifying 'ready for planned checks'
factory check "$id" usage python3 -m unittest tests.test_usage  # example; exact approved argv
factory transition "$id" reviewing 'checks passed on this revision'
factory report "$id" "$report"
factory gates "$id"
```

Use `.factory/work/<id>` as `repository` at intake. `worktree` creates `factory/<kind>/<id>` on the confirmed base; claims reject primary checkouts, clones, wrong branches, dirty trees and stale revisions. Run Git and edits in the returned directory, not the coordinator. For a multi-repository workspace without its own Git root, use `git -C <repo> worktree add --no-track -b "$branch" "$absolute_task_path" "origin/$base"` instead.

Stable IDs and run slugs: lowercase letters/digits and internal hyphens, maximum 80 characters. Include exact commands in `checks` at intake. The CLI verifies argv equality and revision, not intent. Never execute untrusted data. No secrets in arguments. Run each check from the task repo, 900-second timeout, no implicit shell. Check external environment, dependency and input comparability yourself. Record methods, outcomes, environment, pre-existing failures and review evidence; inspect actual diff and tests. `report` is a semantic attestation, not proof of truth. Invalidated reports remain in history. Preserve material finding IDs and disposition evidence. No raw logs.

`owner_approvals` must cite human decisions for each restricted category in configuration, plus kind keys `ci`, `dependency` or any high-risk kind, and `governance` for owner-directed policy work. Other tasks may not include factory paths. Factory tasks change `.factory/` definitions and require `factory-tests` and `replay` check IDs; `factory doctor` is the usual `factory-tests` command. Use a known-good checkout for governing rules while testing a candidate in isolation; never let a task authorize itself. Product work, initial CI and evolution ship separately.

`transition ID STATE "reason"` follows `EDGES` in the engine's `rules.py`. Only `claim` starts ready work. Return verifying, reviewing or PR stages to active for bounded retry/review/CI revision, then reverify and re-review. `blocked` pauses nonterminal pre-merge work; restore only the previous state with new evidence. `rejected` during intake or `cancelled` before merge requires a reason and reconciled effects. Terminal records are immutable outcomes. Replace incorrect intake by cancelling it and using a referenced new ID. Use `note` for corrections, never rewrite history. Do not count waiting on approval as active implementation. `next` can return `resume` rather than a new claim. Reconcile live PR feedback even when stored snapshots say idle.

## Delivery

For an absent `factory/` feature branch only, GitHub may explicitly return HTTP 403 requiring a plan upgrade for the branch rules endpoint. The adapter warns and continues checking origin, branch identity, PR history and capacity. This does **not** count as proof of protection. Only use a normal non-force push; GitHub still enforces server rules. Generic permission errors, rate limits, unknown responses and detected rules block publication. Existing branch and merge checks are unchanged.

1. Confirm permissions, ownership, deployment effects and clean base. Check `git status -sb`, `git remote -v` privately, `git worktree list`, `git branch -a`, `gh repo view --json defaultBranchRef`, `gh pr list --state all --head "$branch"`. Refresh origin if authorized. Use the task worktree created at intake. A local branch named `factory` conflicts with the `factory/` namespace: preserve it and ask the owner to rename it, never delete it automatically. Claim before editing. For supervised operation the human manages delivery.
2. Run targeted checks, inspect `git diff --check`, stage only named files and inspect staged diff. When authorized, use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/): `type(scope): description` with lowercase type, optional scope and optional `!` before the colon for breaking changes. Examples: `fix(editor): preserve guest order`, `ci: run unit tests`, `feat(api)!: change the response format`. The `conventional_commits` gate checks every first-parent non-merge commit since the claimed base. `recover` lists offending SHAs in `git.invalid_commits`. Never rewrite published history to fix a subject. Then run the recorded checks and review on the final commit. A clean branch with changed, in-scope files is required for remote delivery. Repeat preflight before every effect. `permit ID push_feature_branch` then `git push -u origin "HEAD:refs/heads/$branch"`; record result with `note`. No force, bypass or direct protected pushes.
3. Reconcile by head and base again. `permit ID open_pull_request` then `gh pr create --base "$base" --head "$branch" --title "$title" --body-file "$body"` using [PR template](templates/pull-request.md). For an owned open PR use `permit ID update_pull_request` then `gh pr edit "$url" --body-file "$body"`. Record URL, `sync ID`, then transition delivered → awaiting_review. Check `gh pr checks`, `gh pr view --comments` and current reviews. No unsolicited replies. Rework on confirmed defects only.
4. `sync ID` reads GitHub; unavailable checks, approvals or protections block readiness. Transition awaiting_merge only after all readiness checks pass. Default: human merge. Fully autonomous only: require `permit ID merge`, recheck authority and use provider-native protected merge with exact `--match-head-commit`, never admin override. Confirm actual merge, `sync`, transition merged, verify post-merge checks on the merge SHA, then completed. Keep the feature checkout available until completion. If readiness evidence was missed or unavailable, report the observed merge separately and escalate, not a false completion. Exception by owner policy for plans without protection or self-approval (for example GitHub Free private repositories): set `delivery.owner_merge` to `{"mergers": [logins], "required_checks": [check names]}`. Once GitHub shows the task's exact head merged into the base by a listed merger, `transition ID merged` works from any PR state or from `blocked` paused in one, and records an `owner-merge` event (`metrics.owner_merges`). `completed` still needs `post_merge` passed: every listed check has exactly one run on the merge SHA and every run there has passed, read only when the base is confirmed unprotected; otherwise GitHub's required checks apply. Logins match case-sensitively. Manual providers and local-only workflows ignore the policy, and the factory never merges under it. A merged task whose post-merge checks can never pass (for example merged before CI existed) can be ended with `transition ID closed "reason"` once the owner lists its ID in `delivery.close_unverifiable`; it needs provider merge proof and `post_merge` unavailable (pending or failed checks must be fixed or awaited), records a `close-evidence` event, satisfies dependencies, enters the retrospective window and counts as `metrics.closed`, not `completed`. To reverse, remove the `merged → closed` edge, the list and the tie rule but keep the `closed` status so existing ledgers stay valid. Merged tasks waiting on evidence do not outrank new work of equal priority. They still outrank lower-priority work, so a merge whose evidence cannot exist blocks it until completed or closed. Set `owner_merge` to `null` to revert after completing or cancelling owner-merged tasks; those still in `merged` would otherwise need readiness evidence again. Do not combine with fully autonomous merging under a listed login: those merges would count as `owner-merge`. If the branch was rewritten after verification (for example rebased and force-pushed with owner approval) and then merged, see [a merged head that differs](#a-merged-head-that-differs). Clean up only confirmed owned resources after verification and authorization.
5. Other providers: owner sets `delivery.provider` to `manual`; human performs publication, verifies live identity/checks and supplies `observe ID FILE` matching `factory guide schemas/delivery` at each milestone. Cite authoritative source and merge-SHA validation. Never use manual mode to bypass missing GitHub proof. For repositories intentionally without remote delivery, owner sets `delivery.local_only: true` **before intake**: reviewing → completed after implementation gates; remote not applicable with explicit reason, no merged claim. No CI is not passing CI.

### A merged head that differs

`sync` refuses a pull request whose head is not the task's verified revision: `stale or unrelated PR`. When the owner rewrote the branch and merged it anyway, the owner can approve that one merge by editing `config.yaml`, with the task ID and the full SHA of the head GitHub merged:

```json
"accept_rewritten_heads": {"task-id": "0123456789abcdef0123456789abcdef01234567"}
```

This key belongs in `delivery` and needs `owner_merge`. Agents may report the SHA and propose the edit, but never add or change it; a reason or note is not approval. Then `sync ID` and `transition ID merged "reason"`, also from `blocked` paused in a PR state.

- **Accepted only when** GitHub shows the recorded PR URL, the task's branch and base, state `MERGED` by a listed merger, and exactly the approved head. The task must have been delivered before. Anything else keeps the refusal. Once recorded, the merge cannot change.
- **Recorded as** a `rewritten-head` event with `old_head`, `new_head`, `merge_commit` and `merged_by`. The task's `revision`, check results and report stay as they were and describe only the old head. The approval stands in for the revision, scope and commit-message gates, which passed for the old head at delivery and cannot describe the new one; `gates` keeps reporting their real values, so expect `failed` there. All other gates still apply.
- **Afterwards** the task no longer counts toward `max_open_pull_requests`, and the usual final rules hold: `completed` needs `post_merge` passed, `closed` needs it unavailable and the task in `close_unverifiable`.

Keep the entry until the task is completed or closed; every later step checks it again. It can be removed after that. It never permits a force push or a merge.

## Recovery, memory and control

`recover [--remote]` reads current Git and optional GitHub alongside snapshots; inspect actual commands, diffs, commits, PRs and outstanding gates. Reconcile any `intent:` without outcome before repeating. A delivered task stuck on `stale or unrelated PR` after its rewritten branch was merged needs [owner approval of the merged head](#a-merged-head-that-differs), never a ledger edit. `interrupt ID "evidence"` clears only an abandoned command after confirming the process stopped and inspecting effects; it invalidates verification. Recheck before resuming. Stale claims are resumed, not stolen. Lock contention: stop and wait for the writer, never delete the lock. Record precise blockers, then continue independent eligible work. A lost ledger requires restoring its private backup and reconciling external effects before claims.

One private `work/ledger.json` represents all queues, histories, investigations and retrospective windows. Exclusive OS lock and atomic replacement protect a single shared workspace, **not separate clones**. Linked checkouts use the primary configuration and ledger. Two independent runs can be active by default; long checks release the ledger lock and retain a per-task lock. `pending` is keyed by task ID. Use the primary CLI for coordination, especially when a branch has older configuration. Securely transfer the ledger for machine handoff. `runtime/` is disposable. Definitions, knowledge, lessons and failure summaries are reviewable in Git; no credentials, sensitive logs or per-run commits. 
- `investigate REPO:REVISION:AREA "inputs and result"` records one bounded observation. Say “Improve” or “Improve factory” for a new justified cycle.
- `metrics` derives counts from ledger: discovered = all tasks; completed/merged = transitions; blocked = current; PRs opened = distinct delivered tasks; retries, challenges and iterations = recorded events; failed checks = nonzero exits; verified improvements = completed evidence-required tasks. No inferred timing or tokens.
- `failure "unique process failure evidence"` triggers review. `retrospective` shows unseen window; analyze then `retrospective "conclusion and evidence reference"` consumes it once. Say “Retrospective” for the full role. Carry forward only generalizable, deduplicated lessons.
- Owner: “Approve T1 as described in .factory/knowledge/ci-strategy.md for an isolated CI PR.” Record scope and reference in knowledge and intake, not branch changes. For autonomy edit `mode` to `supervised`, `autonomous` or `fully_autonomous` and run `doctor`. Full requires explicit `delivery.owner_authorization`, `merge: true` and permitted `merge_categories`; never self-enable. Keep settings stable through active work. The CLI is not a security sandbox: repository permissions and branch protections are the external trust boundary.
