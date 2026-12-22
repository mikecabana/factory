---
name: continue
description: Resume interrupted factory work, then run one cycle.
disable-model-invocation: true
allowed-tools: Bash(factory guide *) Bash(factory guide) Bash(factory version) Bash(factory doctor) Bash(factory status) Bash(factory next) Bash(factory discover)
---

Run `factory guide` and follow the operating contract it prints. Factory request: **Continue**. $ARGUMENTS

If the command fails, stop and report that. Invoking this skill grants no additional permissions.
