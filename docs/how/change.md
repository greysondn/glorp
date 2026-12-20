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

A new worktree makes a new environment, so install again in each. The tests run in parallel; `--workers 0` runs them in one process, `--timeout` sets the seconds a test may take (60 by default) and `--cov` measures coverage. `GLORP_FUZZ_CASES` sets how many cases the graph's fuzz makes (100 by default). Python 3.11 and 3.15 are claimed and have not been tested.

## Rules

- Tests use made-up games and traces. No real game's files, and no emulator: see [The legal line](../why/legal-line.md).
- No asar, nor any outside assembler.
- Docs and tests use invented addresses, names and bytes. Facts about real games and consoles go in the `claude_game_notes` repo, which is worth reading before tracing anything.
- No linter and no formatter. The coding standard is in `claude_standards`, and `CLAUDE.md` says how it applies.
- A compiler pass is proved on the [traces](../why/legal-line.md): the same tests pass with it on, and one says it made the code smaller or faster.
- A doc comment is Google style, and its Markdown is shown on the [API pages](../api/glorp.md).
- A new module goes in the `api` plugin's list in `mkdocs.yaml`. A test fails until it does.
