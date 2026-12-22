---
name: understand
description: "Resolve the minimum trustworthy context for one operation."
---

# understand

- **Invoke:** New workspace, changed revision or unfamiliar task boundary.
- **Context:** Applicable repository instructions, factory contract and relevant knowledge entry.
- **Inputs:** Objective, repository path and affected behaviour.
- **Deterministic tools:** `factory discover`, Git status and file search.

## Procedure

1. Locate the repository, package and execution boundary. Read only instructions that apply to the intended paths.
2. Trace the objective to an authoritative source, then the smallest relevant implementation, tests and tooling. Check persisted facts against current files.
3. Separate verified facts, assumptions and unresolved decisions. Point to the sources rather than copying their contents.

**Decision rules:** Current authoritative sources outrank stale memory; an empty workspace does not imply an application stack.

**Output:** Scope, source references, constraints, available checks and unknowns.

**Verify:** Resolve cited paths and confirm the revision and tooling match the intended target.

**On failure:** Narrow the search; report unresolved authority or missing inputs without guessing.

**Done:** The next action and its boundaries are clear or a specific blocker is identified.
