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
| `glorp list PROJECT [-g FILE]` | prints each name, its name in source, and the patches. Hardware registers are names too, so it is long |
| `glorp status FOLDER [-g FILE]` | checks a built folder and prints what was done to it |
| `glorp decode PROJECT FUNCTION -g FILE [-o FILE]` | turns a function of the game into a body to edit |

`list` and `decode` also take `--release` and `-W`. `decode` takes `--portable`, to print portable statements where it can.

## Options of `apply`

| Option | Does |
| --- | --- |
| `-g`, `--game FILE` | one of the game's files. Give it again for each other |
| `-o`, `--output FOLDER` | where the patched copies go |
| `-p`, `--patch NAME` | apply only this patch. Give it again for each other |
| `--release NAME` | which release of the game |
| `--dry-run` | do everything but write |
| `-W {all,extra,error,pedantic}` | more warnings, or make them errors |

## Warnings

**Decided (2026-12-16, by the author). Built, but for `pedantic`.** A
warning is said and the build goes on. Which are said, and whether they stop the build, is set
by levels, after GCC's `-W` (the command line's `-W all` and so on, and the
same for `Analysis`):

| Level | Does |
|---|---|
| (none) | the warnings glorp always gives, such as a constant where a place is wanted |
| `all` | adds warnings that catch bad practice |
| `extra` | `all`, and every other warning glorp has |
| `error` | turns every warning given into an error, so the build is refused until it is fixed |
| `pedantic` | adds warnings on following the coding standard in source. A stretch goal: it is taken, and says it has no warnings yet |

The warnings there are so far, in `glorp/diagnostic.py`'s terms:

| Warning | From | An error from |
|---|---|---|
| a key the map does not know, code read as values | always | `error` |
| a constant where a place is wanted | always | `all` (the author's ruling: an error in any "wall" mode) |
| a constant nothing uses, an import nothing uses, an inline function nothing calls | `all` | `error` |
| a function dropped by its `env_if` | `extra` | `error` |

`apply`, `list` and `decode` take `-W`, once for each level; `Analysis`
takes `warning_levels`. A project with an error at the levels chosen is
refused when it is read.
