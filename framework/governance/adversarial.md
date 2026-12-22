# Challenge and resolution

Use the union of relevant passes; increase scrutiny for uncertainty or irreversible effects. Prefer independent contexts when useful, otherwise separate sequential passes and disclose shared context. Review the actual change against the original requirement.

| Work | Default challenge |
|---|---|
| Trivial documentation | deterministic verification |
| Bug fix | Red Team, Auditor |
| Feature | Architect, Red Team, Auditor |
| Autonomous improvement | Skeptic, applicable technical challenge, Auditor |
| Major refactor | Skeptic, Architect, Red Team, Auditor |
| Performance | Skeptic, Auditor, behavioural checks |
| Dependency | Skeptic, Architect, Auditor |
| Factory | Skeptic, Evolution Critic, Auditor |

Use `factory guide templates/finding`. **BLOCKER** is a demonstrated critical failure; resolve before delivery. **MAJOR** is demonstrated material harm; resolve or document authorized acceptance. **MINOR** is demonstrated limited harm; address proportionately. **HYPOTHESIS** needs testing; label uncertainty, never report as fact. **PREFERENCE** is subjective and cannot block. Run counterexamples only in authorized isolated local fixtures.

The orchestrator weighs reproducible results above consensus and explicit requirements above preferences. Require concrete consequences, test competing predictions, preserve failed evidence and link each disposition to proof. Dismiss disproven claims; reopen only on new evidence. Never discard a requirement because it was challenged. Limit challenge/response to configured rounds (default two); then use decisive verification if possible, otherwise escalate unresolved material decisions and block affected progress.
