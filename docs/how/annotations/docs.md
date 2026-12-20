---
description: Get API pages out of what your project files say of a game.
---

# Document what you annotated

The [documentation theme](https://github.com/greysondn/mkdocs-lab-lattice) glorp uses can write API pages from a project's classes, variables and functions, shaped like the pages of a glorp module. It needs no game file.

You need the theme and glorp [installed](../install.md) in the same Python.

## 1. Write what you know

Give entries a `doc`, written like a [doc comment](../../reference/language/doc-comments.md). `notes.yaml`, with made-up contents:

```yaml
meta:
    namespace: myGame

classes:
    -   name: Enemy
        doc: |
            An enemy ingame.
        fields:
            -   {name: hp, type: UInt8, doc: current hit points}

variables:
    -   {name: potato, address: 0x7E1000, type: UInt8, doc: how potato it do be}
```

## 2. List the file

In `mkdocs.yaml`:

```yaml
plugins:
    - api:
        modules:
            - annotations: notes.yaml
```

```powershell
mkdocs build --strict
```

Each namespace gets a page, with its classes, their fields and methods, its variables and its functions. Each shows its address and, where you said `in`, the registers. Files the one you list includes are documented with it; glorp's own maps of the machine are left out.

Other keys you put on an entry are not written out.
