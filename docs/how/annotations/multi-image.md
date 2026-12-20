---
description: Keep the same names across releases or images that put things at different addresses.
---

# Annotate the same things in more than one image

## One map for each release

Glorp refuses a project that lists two releases, on every platform:

```text
glorp: error: snes's registers: the game has more than one release, so this has to say which it is for, under versions
```

Write one map per release instead, with the same names and each release's addresses. Patches and bodies use the names, so they are written once. The files below are invented.

`usa.yaml`:

```yaml
meta:
    game: example
    platform: snes
    versions:
        usa:
            files:
                main: "0123456789abcdef0123456789abcdef01234567"
variables:
    -   name: start lives
        address: 0x808200
        length: 1
```

`europe.yaml`:

```yaml
meta:
    game: example
    platform: snes
    versions:
        europe:
            files:
                main: "89abcdef0123456789abcdef0123456789abcdef"
variables:
    -   name: start lives
        address: 0x808240
        length: 1
```

`more_lives.yaml`:

```yaml
patches:
    -   name: more lives
        what: start lives
        to: 9
```

`mod_usa.yaml`, and `mod_europe.yaml` the same with `europe.yaml`:

```yaml
include: [usa.yaml, more_lives.yaml]
```

Build each from its own file. Each needs the real SHA-1 of your copy.

```powershell
glorp apply mod_usa.yaml -g usa.sfc -o out_usa
```

```powershell
glorp apply mod_europe.yaml -g europe.sfc -o out_europe
```

```text
applied: mod_europe: more lives (europe)
wrote out_europe
```

An entry cannot be shared between the maps if its address differs: each map repeats its name, length and other keys.

## Two images in one project

A project that works with two files at once names them as [images](../../reference/files/projects.md#images), and each address says its image as `bank`. This is for reading from one file while building another. One name cannot be bound twice, so give each its own.

```yaml
meta:
    platform: snes
    versions:
        pair:
            files:
                usa: "0123456789abcdef0123456789abcdef01234567"
                europe: "89abcdef0123456789abcdef0123456789abcdef"
    images:
        -   name: usa
            file: usa
        -   name: europe
            file: europe
variables:
    -   name: usa start lives
        address: 0x808200
        bank: usa
        length: 1
    -   name: europe start lives
        address: 0x808240
        bank: europe
        length: 1
```

```powershell
glorp list pair.yaml -g usa.sfc -g europe.sfc
```
