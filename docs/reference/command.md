---
description: Every glorp command and its options.
---

# The command

```text
glorp {apply,identify,list,status,decode} ...
```

From a checkout that is not installed, it is `python -m glorp` with `src` on
the path.

| Command | Does |
| --- | --- |
| `glorp apply PROJECT... [-g FILE] -o FOLDER` | applies projects in order, all or nothing |
| `glorp identify FILE...` | prints each file's SHA-1, in the form `versions` takes |
| `glorp list PROJECT [-g FILE]` | prints each name, its name in source, and the patches |
| `glorp status FOLDER [-g FILE]` | checks a built folder and prints what was done to it |
| `glorp decode PROJECT FUNCTION -g FILE [-o FILE]` | turns a function of the game into a body to edit |

`-g`, `--game` names one of the game's files. Give it again for each other.
A command that fails says why and exits with status 1.

## Options of `apply`

| Option | Does |
| --- | --- |
| `-o`, `--output FOLDER` | where the patched copies go. Required unless `--dry-run` |
| `-p`, `--patch NAME` | applies only this patch. Give it again for each other, in the order wanted. Takes one project |
| `--release NAME` | which release of the game |
| `--dry-run` | does everything but write |
| `-W {all,extra,error,pedantic}` | [warnings](#warnings) |

## Options of `list` and `decode`

| Option | Does |
| --- | --- |
| `--release NAME` | which release of the game |
| `-W` | [warnings](#warnings) |
| `--portable` | `decode` only: writes portable statements, when the whole function is copies and arithmetic on named variables, branches, loops and multiply or divide loops. The bytes it builds to are then the compiler's and may differ |
| `-o`, `--output FILE` | `decode` only: the file to create. It does not overwrite one. Left out, the text is printed |

`list` includes the hardware registers, which are names too, so it is long.

## Warnings

A warning is printed and the build goes on. `-W` chooses which are given, and
whether they stop it. Give it once for each level.

| Level | Does |
|---|---|
| (none) | the warnings glorp always gives |
| `all` | adds warnings on bad practice |
| `extra` | `all`, and every other warning there is |
| `error` | makes every warning given an error, so the project is refused |
| `pedantic` | accepted. It has no warnings, and says so |

| Warning | Given from | An error from |
|---|---|---|
| a variable has a key glorp does not read | always | `error` |
| a variable with named values lies inside a function | always | `error` |
| a label hides another name | always | `error` |
| a constant where a place is wanted | always | `all` |
| a constant or an import that nothing uses, an inline function that nothing calls | `all` | `error` |
| a function dropped by its `env_if` | `extra` | `error` |
