# Factory

A software factory for coding agents. Your agent does the thinking; the factory decides what may start, what counts as proof, and when to stop.

- **Evidence gates.** Work advances only when its planned checks pass on the exact revision under review.
- **Isolated work.** Every task gets its own Git worktree and `factory/` branch.
- **Adversarial review.** Skeptic, red-team, architect and auditor passes, chosen by the kind and risk of the change.
- **Bounded autonomy.** You set permissions and budgets. By default it does not publish, and it never force-pushes or pushes to protected branches.

It runs in [Pi](https://pi.dev) and [Claude Code](https://code.claude.com). Both share the same project state, so you can stop in one and continue in the other.

> Early release. Before 1.0, minor versions may require project changes; see [updates](#updates).

## Install

You need Linux or macOS, Git, and either [uv](https://docs.astral.sh/uv/) or Python 3.10+ with `jsonschema`. GitHub delivery also needs an authenticated [`gh`](https://cli.github.com).

**Pi**

```sh
pi install git:github.com/mikecabana/factory
```

**Claude Code**

```sh
claude plugin marketplace add mikecabana/factory
claude plugin install factory@mikecabana
```

## Use

Open your project and set it up once:

| | Pi | Claude Code |
|---|---|---|
| Set up | `/factory init` | `/factory:init` |
| Run one cycle | `/factory` | `/factory:run` |
| Report state | `/factory status` | `/factory:status` |
| Preview the next task | `/factory next` | `/factory:next` |
| Resume | `/factory continue` | `/factory:continue` |
| Check open PRs | `/factory review` | `/factory:review` |
| Improve something | `/factory improve` | `/factory:improve` |
| Learn from history | `/factory retrospective` | `/factory:retrospective` |
| Watch progress | `/factory dashboard` | `/factory:dashboard` |

You can also just ask: "run the factory on issue 12".

Setup asks you to pick a preset:

| Preset | The factory may |
|---|---|
| `supervised` | Work and verify locally. You publish. |
| `github` | Also push `factory/` branches and open or update pull requests. You merge. |
| `local` | Finish reviewed work on a local branch, with no remote. |

### Dashboard

The dashboard is optional. It opens a page on your machine that follows the work as it happens: what is being built, which checks and reviews have passed, what is blocked and why. It is read-only, and nothing leaves your computer. Pull request details are as of the factory's last sync. In Pi it closes with your session; in Claude Code, ask it to stop the dashboard.

## What lives in your project

```text
.factory/
├── config.yaml    permissions, budgets and accepted versions
├── knowledge/     verified facts and decisions about this project
├── memory/        lessons and process failures
├── agents/        optional: your own specialist roles
├── skills/        optional: your own procedures
├── work/          task ledger and worktrees (ignored by Git)
└── runtime/       scratch space (ignored by Git)
```

The engine and built-in instructions stay in the plugin. An update never edits these files. Your own agents and skills appear as `project/...` in `factory guide --list`, so they cannot collide with new built-in ones.

## Updates

| | Pi | Claude Code |
|---|---|---|
| Update | `pi update git:github.com/mikecabana/factory` | `claude plugin marketplace update mikecabana && claude plugin update factory@mikecabana` |
| Automatic | No | Off by default. Turn it on under `/plugin` → Marketplaces. |
| Pin a release | `pi install git:github.com/mikecabana/factory@v0.2.1` | `claude plugin marketplace add mikecabana/factory#v0.2.1` |

`requires` in `config.yaml` records the versions your project accepts, for example `>=0.2.0,<0.3.0`. Outside that range every workspace command stops without writing anything. To accept a newer release, read the [changelog](CHANGELOG.md) and edit the range.

## Limits

The factory guides and checks an agent; it is not a security sandbox. Real enforcement comes from your harness permissions, credentials and branch protection.

## License

[MIT](LICENSE)

## Develop

```sh
PYTHONPATH=engine python3 -m unittest discover -s engine/tests   # needs jsonschema
pi -e .                                                          # try it in Pi
claude --plugin-dir .                                            # try it in Claude Code
```

`engine/` enforces the rules, `framework/` holds the instructions, `skills/` and `adapters/pi/` are the thin harness entry points. To release, change the version in `package.json` and `.claude-plugin/plugin.json`, add a changelog entry, and tag `vX.Y.Z`.
