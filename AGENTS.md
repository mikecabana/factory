# Working on the factory

- `engine/` must not know which harness is calling. Harness code belongs in `adapters/` and `skills/`, and stays thin.
- Never write to the installed package at runtime. Project state belongs in the project's `.factory/`.
- A patch release must not require changes to a project's `.factory/`.
- Keep project names, private history and credentials out of code, fixtures and examples.
- Run `PYTHONPATH=engine python3 -m unittest discover -s engine/tests` and `claude plugin validate --strict .` before committing. Use Conventional Commits.
