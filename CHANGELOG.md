# Changelog

Before 1.0, minor releases may require changes to a project's `.factory/`; patch releases never do.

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
