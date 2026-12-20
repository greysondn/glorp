---
description: Every glorp command and its options.
---

# The command

```text
glorp {apply,identify,list,status,decode} ...
```

From a checkout without installing, it is `python -m glorp` with `src` on the path.

| Command | Does |
| --- | --- |
| `glorp apply PROJECT... [-g FILE] -o FOLDER` | applies projects in order, all or nothing |
| `glorp identify FILE...` | prints each file's SHA-1, as a map takes it |
| `glorp list PROJECT` | prints each name, its name in source, and the patches. Hardware registers are names too, so it is long |
| `glorp status FOLDER` | checks a built folder and prints what was done to it |
| `glorp decode PROJECT FUNCTION -g FILE [-o FILE]` | turns a function of the game into a body to edit |

## Options of `apply`

| Option | Does |
| --- | --- |
| `-g`, `--game FILE` | one of the game's files. Give it again for each other |
| `-o`, `--output FOLDER` | where the patched copies go |
| `-p`, `--patch NAME` | apply only this patch. Give it again for each other |
| `--release NAME` | which release of the game |
| `--dry-run` | do everything but write |
| `-W {all,extra,error,pedantic}` | more warnings, or make them errors |
