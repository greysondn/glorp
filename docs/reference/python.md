---
description: Run a build from a script, with values of your own.
---

# Building from Python

`glorp.analysis.Analysis` is the way in for another program. It reads a project
once and can build it many times, returning bytes rather than writing a folder.
This builds the project of [the tutorial](../tutorial/index.md):

```python
import pathlib

from glorp.analysis import Analysis

analysis = Analysis(pathlib.Path("project.yaml"), [])

for name, runs in analysis.build().items():
    for offset, data in runs:
        print(name, offset, len(data))
```

The second argument is the game's files, as bytes. The tutorial's project has
none. For one that does, pass their contents:
`[pathlib.Path("GAME.EXE").read_bytes()]`.

## `Analysis`

| Argument | Is |
|---|---|
| `path` | the project's file |
| `files` | the game's files, as bytes |
| `release` | the release. Left out, it is told from the files |
| `texts` | text of project files by path, read in place of the disk |
| `warning_levels` | [levels](command.md#warnings) such as `["all"]`. A project with an error at those levels is refused here |

## `build`

| Argument | Is |
|---|---|
| `settings` | numbers laid over the project's `settings` |
| `chosen` | patch names, in the order wanted. Left out, all |
| `given` | bytes by name, for [write patches](files/patches.md#writes) |

It returns a dictionary. Each key is an image's name, or a file's key in
`versions` where the file is no image. Each value is a list of runs,
`(offset, data)`, holding every byte written, whether or not it changed, so
that a run can be laid over another build of the same file.

Each build starts from the originals. No receipt is written.

Both raise `LookupError` when something needed is not there,
`NotImplementedError` for what glorp does not do, and `ValueError` when the
project does not hold up or a patch cannot be applied. The constructor also
raises `OSError` for a file it cannot read.
