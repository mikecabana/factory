# Choosing work

Reconcile current instructions, interrupted tasks and owned PR checks, feedback and conflicts. Check approved issues, requirements, decisions, reproduced defects and prior findings. The project's `.factory/knowledge/conventions.md` names its tracker and the marker for approved agent work; verify scope, authorization and live dependencies there. With no such marker, ask rather than infer approval. A TODO, unapproved issue, comment or idea alone is not authorization.

Record source, qualification rationale and supporting evidence once; revisit when relevant inputs change. Exclude unauthorized, duplicate, finished, claimed, decision-blocked, unsupported, dependency-blocked and over-budget candidates. Surface cycles. Waiting PRs count toward open PR limits but need not occupy an implementation slot.

Use `factory next`, not subjective scoring:

- P0 current human instruction; P1 confirmed critical defect/regression.
- P2 owned PR CI failure; P3 actionable PR feedback; P4 conflict or interrupted authorized work.
- P5 approved backlog/requirement; P6 confirmed behaviour gap; P7 measured software improvement; P8 measured factory improvement. P9 is idle, not a task.

Within priority compare these ordinal bands in row order, then oldest creation timestamp, then ascending stable ID. Cite evidence for ratings; missing evidence is not a low rating.

| Field | 0 | 1 | 2 | 3 | Prefer |
|---|---|---|---|---|---|
| Severity | cosmetic | inconvenience | degraded workflow | critical failure | higher |
| Demonstrated impact | isolated example | single path | several paths | system-wide | higher |
| Evidence confidence | indirect signal | documented observation | reproducible case | independently corroborated | higher |
| Estimated effort | single edit | localized change | coordinated edits | cross-system | lower |

When higher priorities run out, time-box one authorized investigation. Rotate among relevant areas; record area, revision, inputs and result to avoid rechecking unchanged evidence. Qualify improvements only with observable harm, reproducible baseline and bounded verifiable remedy. If none qualify, stop idle. Never generate work to fill a budget.
