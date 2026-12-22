---
name: design-ci
description: "Design the least costly reliable validation for demonstrated repository risks."
---

# design-ci

- **Invoke:** CI assessment shows missing, ineffective or disproportionately expensive checks.
- **Context:** Existing strategy, repository tooling, provider constraints and approval policy.
- **Inputs:** Coverage matrix, risk evidence, failure history, measured overhead and adoption constraints.
- **Deterministic tools:** Lockfile-aware package manager, existing scripts, provider configuration inspection and available workflow validators.

## Procedure

1. Map risks to T0 local, T1 PR, T2 integration, T3 scheduled or T4 release. Propose only applicable triggers and required checks.
2. Define reproducible installation, exact commands, permissions, timeouts, failure handling and non-deploying fixtures. Parallelize independent work; key caches to relevant inputs. Use full checks if impact selection is unreliable.
3. Document current evidence, expected benefits, adoption order, dependencies, effort, overhead, unknowns and reversal in `.factory/knowledge/ci-strategy.md`. Request approval before first adoption; implement approved changes separately.

**Decision rules:** Never trade coverage for speed without equivalent demonstrated protection. New infrastructure or dependencies need approval. Do not modify branch protections.

**Output:** Tiered proposal with triggers, required results, cost assumptions, approval boundary and validation plan.

**Verify:** Trace every proposed job to an observed risk and a test that would make it fail.

**On failure:** Retain the proposal without activation if authority, credentials or applicability are unclear.

**Done:** A reviewable strategy exists with a clearly bounded next decision.
