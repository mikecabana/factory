---
name: run
description: Run the project's software factory. Use when the user asks to run or set up the factory, or for its status, next task, continuation, improvement, PR review or retrospective.
argument-hint: "[request]"
allowed-tools: Bash(factory guide *) Bash(factory guide) Bash(factory version) Bash(factory doctor) Bash(factory status) Bash(factory next) Bash(factory discover)
---

Run `factory guide` and follow the operating contract it prints.

- Request: $ARGUMENTS
- With no request, execute **Run factory** for one cycle. Otherwise use the requested mode and keep any objective, scope or limit the user gave.
- If the command fails or the request is unclear, stop and report that instead of starting work.

Invoking this skill grants no additional permissions.
