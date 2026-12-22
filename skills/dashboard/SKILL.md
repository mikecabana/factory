---
name: dashboard
description: Open the read-only factory progress page.
disable-model-invocation: true
allowed-tools: Bash(factory dashboard)
---

Start `factory dashboard` as a background Bash task from the project directory. It keeps running and prints one JSON line with its `url`. Give the user that exact URL, and tell them it is read-only and that they can ask you to stop it. Do not run factory work.

If it exits, report its error.
