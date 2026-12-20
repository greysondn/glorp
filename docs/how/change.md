---
description: Set up a checkout, run the tests and keep the documentation in step.
---

# Change glorp

## Set up

```powershell
pipenv install --dev
```

```powershell
pipenv run invoke test
```

## Rules

- Tests use made-up games and traces. No real game's files, and no emulator: see [The legal line](../design.md#the-legal-line).
- A doc comment is Google style, and its Markdown is shown on the [API pages](../api/glorp.md).
- A new module goes in the `api` plugin's list in `mkdocs.yaml`. A test fails until it does.
