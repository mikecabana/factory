# Intake and review records

Extract the first JSON block into a private file, replace every illustrative value with authorized facts and use `add FILE`. Never import examples into real work. Use unique lowercase slug IDs; `created` is UTC to seconds. Scope is repository-relative exact paths or directory prefixes, not globs. `checks` maps each check ID to exact argv (not shell text). Review commands before intake. `owner_approvals` maps restricted actions to explicit human decision references, not AI judgments. Ratings: `factory guide governance/priorities`.

```json
{
  "id":"docs-example", "title":"Correct the usage example", "source":"owner request #example",
  "repository":".factory/work/docs-example", "kind":"docs", "risk":"low", "priority":0,
  "created":"2026-01-01T00:00:00Z", "severity":0, "impact":1, "confidence":2, "effort":0,
  "objective":"Match the documented invocation to the installed tool",
  "support":["README contradicts --help output"], "scope":["README.md"],
  "criteria":["Invocation matches help"], "dependencies":[], "checks":{"usage":["python3","-m","unittest","tests.test_usage"]}, "owner_approvals":{},
  "references":[], "authorization":{"outcome":"accepted", "reason":"owner requested correction", "source":"request #example"},
  "evidence":null
}
```

P7/P8, factory, performance and improvement work must replace null with an object containing nonempty strings `description`, `source`, `reproduction`, `baseline`, `impact`, `change`, `expected_outcome`. Use `factory guide schemas/task` for kinds and fields. The CLI owns all lifecycle fields.

For `report ID FILE` use a second file, example shape below. Map **every** acceptance statement and required role from `validate ID` to a specific result or review reference. Only record accepted after inspecting actual evidence. Findings follow `factory guide schemas/finding`; accepted majors need owner authority in resolution. Record sequential vs independent review.

```json
{
  "summary":"Updated the documented subcommand", "criteria":{"Invocation matches help":"usage check matched installed --help"},
  "reviews":{}, "scope_verified":true, "limitations":["Only the installed version was checked"],
  "environment":"isolated fixture", "comparison":"Before: rejected example. After: matches usage.",
  "decision":{"outcome":"accepted", "reason":"observed match", "source":"usage result"}, "findings":[]
}
```
