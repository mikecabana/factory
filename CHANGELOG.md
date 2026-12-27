# Changelog

Before 1.0, minor releases may require changes to a project's `.factory/`; patch releases never do.

## [0.2.1]

- Fix: a task whose branch was rewritten after verification and then merged by the owner no longer stays stuck, holding a pull request slot. The owner can approve the exact merged head in `delivery.accept_rewritten_heads`; the factory records the merge as a `rewritten-head` event and keeps the original evidence unchanged. See "A merged head that differs" in the operator reference.

No project change is needed, and nothing changes unless the setting is used. Releases before 0.2.1 reject a config that contains it, so raise `requires` to `>=0.2.1,<0.3.0` when you add it.

## [0.2.0]

- Optional dashboard: `/factory dashboard` in Pi, `/factory:dashboard` in Claude Code. A read-only local page showing progress, checks, reviews and blockers as agents work.
- MIT license.

To accept this release in a project set up with 0.1, change `requires` to `>=0.2.0,<0.3.0`. Nothing else changes.

## [0.1.0]

First standalone release, extracted from the project where the factory was developed.

- Install as a Pi package or a Claude Code plugin; both use the same `factory` command and project state.
- `factory init` sets up a project from the `supervised`, `github` or `local` preset.
- Instructions ship with the plugin (`factory guide`), so projects keep only configuration, knowledge and memory.
- `requires` in `.factory/config.yaml` stops releases the project has not approved.
- Existing embedded workspaces work unchanged with the installed command.
