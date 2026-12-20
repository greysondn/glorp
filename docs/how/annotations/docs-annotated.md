---
description: Write a page from everything a project's maps say, with or without any code.
---

# Generate docs from a map

Glorp has no command for this, and the site's `api` plugin reads `.glorp` files, not maps. A script over `glorp.loader.Loader` can do it. It needs the project's files only, not the game, and it covers things that have no code behind them: a variable, or a function nobody has written a body for.

## Write the script

Save this as `map_docs.py`. It writes every key of every entry, including keys glorp does not read.

```python
"""
Write every entry of a project's maps as a Markdown page.
"""

import pathlib
import sys

from glorp.loader import Loader

HEXED = ("address", "end", "length", "start", "to")


def lines_for(key, value, depth):
    pad = "    " * depth

    if isinstance(value, dict):
        yield f"{pad}- **{key}**"

        for inner, held in value.items():
            yield from lines_for(inner, held, depth + 1)
    elif isinstance(value, list):
        yield f"{pad}- **{key}**"

        for number, held in enumerate(value, start=1):
            if isinstance(held, dict):
                held = dict(held)
                number = held.pop("name", number)

            yield from lines_for(number, held, depth + 1)
    else:
        if key in HEXED and type(value) is int:
            value = hex(value)

        yield f"{pad}- **{key}**: {' '.join(str(value).split())}"


def section(title, entries):
    if not entries:
        return

    yield f"## {title}"
    yield ""

    for entry in entries:
        value = dict(entry["value"])
        heading = value.pop("name", None) or value.get("kind") or entry["where"]

        if "kind" in value and type(value.get("address")) is int:
            heading = f"{heading} at {value['address']:#x}"

        yield f"### {heading}"
        yield ""

        for key, held in value.items():
            yield from lines_for(key, held, 0)

        yield ""


def page(loader):
    yield f"# {loader.game or loader.path.stem} ({loader.platform})"
    yield ""
    yield "## Releases"
    yield ""

    for release, files in loader.releases.items():
        for key, sha1 in files.items():
            yield f"- {release}, `{key}`: SHA-1 `{sha1}`"

    yield ""

    for name in ("functions", "variables", "annotations", "patches"):
        yield from section(name.title(), loader.entries[name])

    yield from section("Labeled stretches", loader.labeled)
    yield from section("Free stretches", loader.free)
    yield from section("Images", loader.images)
    yield from section("Banks", loader.banks)
    yield from section("Imported names", loader.imports)


loader = Loader(pathlib.Path(sys.argv[1]))
pathlib.Path(sys.argv[2]).write_text("\n".join(page(loader)), encoding="utf-8")
```

## Run it

A map with invented contents, saved as `game.yaml`. Put your own file's SHA-1 in (see [Identify the source image](source-image.md)).

```yaml
meta:
    game: example
    platform: snes
    versions:
        usa:
            files:
                main: "0123456789abcdef0123456789abcdef01234567"
    regions:
        cartridge:
            labeled:
                -   name: level table
                    start: 0x818000
                    end: 0x818100
variables:
    -   name: lives
        description: how many tries are left
        address: 0x7E0100
        length: 1
functions:
    -   name: add life
        namespace: player
        description: gives the player a try
        docstring: Called when the player takes a bonus.
        address: 0x808100
        length: 0x10
        convention: jsl
        args:
            -   name: count
                docstring: how many to add
                length: 1
                format: uint
        returns:
            length: 1
            format: uint
annotations:
    -   address: 0x808100
        kind: entry_state
        state: {m: 1, x: 1}
```

Check the map first, then write the page. The script does not check anything itself.

```powershell
glorp list game.yaml
```

```powershell
python map_docs.py game.yaml map.md
```

`map.md` starts like this:

```markdown
## Functions

### add life

- **namespace**: player
- **description**: gives the player a try
- **docstring**: Called when the player takes a bonus.
- **address**: 0x808100
- **length**: 0x10
- **convention**: jsl
- **args**
    - **count**
        - **docstring**: how many to add
        - **length**: 0x1
        - **format**: uint
- **returns**
    - **length**: 0x1
    - **format**: uint

```

It goes on with the variables, annotations, patches, stretches, images, banks and imported names, whichever the project has. Files the project includes are covered too.

## Where to put the words

Every key in the map comes out, so write what you know in the map.

| Entry | Keys for text |
|---|---|
| function | `description`, `docstring`, and `docstring` on each of `args` |
| variable | `description`. Any other key, such as `note`, is kept and draws a warning |
| labeled or free stretch | `name`, `evidence` |
| patch | `name`, `description` |
| annotation | none. A key for text is an error |

- YAML comments are not written out. The script sees only keys and values.
- Line breaks inside a value are joined into one line.
- `glorp decode` does not copy a function's `description` or `docstring` into the body it writes.
