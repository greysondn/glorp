---
description: Build a Super NES image from two small files, and break it twice.
---

# Your first patch

You will write one function, have glorp build it into an image, then make two mistakes on purpose and read what glorp says. You need no game: the image is made from nothing.

You need Python 3.11 or later and a checkout of glorp, installed as [Install glorp](../how/install.md) says.

## 1. Describe the image

Make an empty folder, and in it a file called `project.yaml`.

```yaml
meta:
    game: tutorial
    platform: snes
    versions:
        built: {files: {}}
    images:
        -   name: rom
            made: {size: 0x10000, fill: 0, layout: HiROM}
variables:
    -   {name: score, address: 0x7E0010, length: 2}
functions:
    -   {name: add_points, address: 0xC08000, bank: rom, length: 0x40,
        convention: jsl, action: {type: replace, body: points::add_points}}
bodies:
    -   file: points.glorp
```

This says there is a 64 KB image called `rom`, a two byte variable called `score` in work RAM, and a function called `add_points` with 64 bytes to live in. Nothing says what the function does yet.

## 2. Write the function

Beside it, make `points.glorp`.

```glorp
def add_points(points:UInt16):
    total:UInt16 = score + points

    if (total > 9999):
        total = 9999

    score = total
```

`score` is the variable from the project. `total` is a local, so it states its type.

## 3. Build it

In that folder:

```powershell
glorp apply project.yaml -o out
```

Glorp prints what it applied and where it wrote. `out` now holds `rom.sfc`, the image with your function in it, and `glorp.receipt.yaml`, the record of what was done. Ask for that record:

```powershell
glorp status out
```

## 4. Leave out the parentheses

Change the condition to `if total > 9999:`, as Python would allow, and build again into another folder.

```powershell
glorp apply project.yaml -o out2
```

Glorp refuses:

```text
glorp: error: points.glorp: A condition is written in parentheses, as `if (a < 1):`, and so is each side of an `and` or an `or`, and what a `not` is on unless it is a name or a call (in the statement at line 4)
```

Nothing was written. Put the parentheses back.

## 5. Ask for too little room

In `project.yaml`, change `length: 0x40` to `length: 4` and build again.

```text
glorp: error: tutorial: add_points: points.add_points is 45 bytes and there is room for 4, so it is 41 bytes short. Room is the function and what is free directly after it, graded unreached or surer
```

A function has to fit where the old one was, or in free space the project claims. Put `0x40` back.

## Next

[Turn a game's function into text](../how/edit-a-function.md), which needs a game of your own.
