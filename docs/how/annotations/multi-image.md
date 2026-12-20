---
description: Keep the same names across releases or images that put things at different addresses.
---

# Annotate the same things in more than one image

## Releases

One project serves every release of a game. List each release under `versions` in `meta`, and give each entry a place for each release under its own `versions`. The files below are invented.

`both.yaml`:

```yaml
meta:
    game: example
    platform: snes
    versions:
        usa:
            files:
                main: "0123456789abcdef0123456789abcdef01234567"
        europe:
            files:
                main: "89abcdef0123456789abcdef0123456789abcdef"
variables:
    -   name: start lives
        length: 1
        versions:
            usa: {address: 0x80B200}
            europe: {address: 0x80B240}
patches:
    -   name: more lives
        what: start lives
        to: 9
```

Put each copy's real SHA-1 in, then build from whichever you have. The file says which release it is.

```powershell
glorp apply both.yaml -g usa.sfc -o out_usa
```

```powershell
glorp apply both.yaml -g europe.sfc -o out_europe
```

```text
applied: both: more lives (europe)
wrote out_europe
```

What is shared stays at the top of the entry, and what differs goes under the release's name. An entry with no `versions` is refused when there is more than one release, so no address is carried to another release by accident. The machine's registers need none.

With no game file, `glorp list` has to be told the release:

```powershell
glorp list both.yaml --release europe
```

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
