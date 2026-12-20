---
description: Edit or replace a function in the Super NES program translated from a Game Boy game.
---

# Edit or replace a function

Glorp never patches a Game Boy cartridge. It can [translate its code to the Super NES](../../reference/machines/index.md#game-boy-on-the-super-nes), and there you can change a function: edit some of it, or put your own in its place. What you write is 65816 assembly, not portable code, and it goes in the Super NES image only.

Translation is used from Python. The program has to fit in one bank and use only what translates.

You need your own copy of the cartridge, glorp [installed](../install.md), and the project from [Name a variable](lift-variable.md). Map every function the program calls. The values here are made up.

## 1. The build script

`translate_game.py`:

```python
"""
Make a Super NES image of a Game Boy program, with your own versions of some
of its functions.

    python translate_game.py game.yaml game.gb out.sfc [mine.asm ...]

Each file after the image holds 65816 functions. One with the name of a
translated function takes its place.
"""

import pathlib
import sys

from glorp import (
    decoder,
    lexparse,
)
from glorp.analysis import Analysis
from glorp.gbc import (
    build,
    runtime,
    to_snes,
)
from glorp.snes.platform import Platform as Snes
from glorp.translate import Translator

ENTRY:str = "game_main"
BOARD:str = "none"
TITLE:str = "MADE UP"


def translated(description:str, rom:bytes) -> dict:
    """Translate each function the project maps in the image named game."""
    project = Analysis(pathlib.Path(description), [rom]).project
    processor = project.machines["game"].instruction_set
    names = {}

    for function in project.source_functions["game"]:
        names[function["found"].start] = function["symbol"].split(".")[-1]

    translator = Translator(
        processor, Snes().instruction_set, to_snes.rules(),
    )
    ret = {}

    for function in project.source_functions["game"]:
        name = names[function["found"].start]
        tree = decoder.Decoder(
            processor, project.original.read, names,
        ).decode(name, function["found"])
        ret[name] = translator.translate(tree, None, runtime.FACTS)

    return ret


def text_of(function) -> str:
    """Write one function as source."""
    tree = lexparse.ast.AST()
    tree.add_node(function)

    return lexparse.Printer().print_tree(tree)


def mine(path:str) -> list:
    """Read the functions of a file of 65816 source."""
    text = pathlib.Path(path).read_text(encoding="utf-8")
    tree = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(text), main_isa="w65816",
    )

    return tree.body


def main() -> None:
    """Translate, swap in your functions, and build."""
    rom = pathlib.Path(sys.argv[2]).read_bytes()
    functions = {
        name: done.function
        for name, done in translated(sys.argv[1], rom).items()
    }

    for path in sys.argv[4:]:
        for function in mine(path):
            if (function.name not in functions):
                raise SystemExit(f"no function {function.name} to replace")

            functions[function.name] = function

    built = build.image(rom, list(functions.values()), ENTRY, BOARD, TITLE)
    pathlib.Path(sys.argv[3]).write_bytes(built.image)
    print(f"wrote {sys.argv[3]}")

    for name in functions:
        print(f"    {name} at {built.where[name]:#x}")


if (__name__ == "__main__"):
    main()
```

Set `ENTRY` to the function the program starts in, `BOARD` to the cartridge's board (`none`, `mbc1`, `mbc3` or `mbc5`) and `TITLE` to a name. The script makes no sound driver, and no routine for `jp hl` or `rst`, so a program that uses either does not build with it.

```powershell
python translate_game.py game.yaml game.gb translated.sfc
```

```text
wrote translated.sfc
    game_main at 0xc01bfa
    add_life at 0xc01c09
    cap_lives at 0xc01c11
    heal at 0xc01c29
    take_third at 0xc01c33
```

## 2. Print the function

`show.py`:

```python
"""
Print a translated function.

    python show.py game.yaml game.gb cap_lives
"""

import pathlib
import sys

import translate_game

rom = pathlib.Path(sys.argv[2]).read_bytes()
done = translate_game.translated(sys.argv[1], rom)[sys.argv[3]]
print(translate_game.text_of(done.function), end="")
```

```powershell
python show.py game.yaml game.gb add_life
```

```glorp
# translated from sm83 to w65816
def add_life():
    # from gb/game:0 0x200
    asm.lda(absolute(0xc010))
    # from gb/game:0 0x203
    asm.inc(reg.a)
    # from gb/game:0 0x204
    asm.sta(absolute(0xc010))
    # from gb/game:0 0x207
    asm.rts()
```

## 3. Edit part of it

Save that text as `add_life.asm`, without a redirect in Windows PowerShell 5, which does not write UTF-8. Change the lines you want and keep the rest. This adds a second life:

```glorp
def add_life():
    asm.lda(absolute(0xc010))
    asm.inc(reg.a)
    asm.inc(reg.a)
    asm.sta(absolute(0xc010))
    asm.rts()
```

## 4. Or replace all of it

Write a function with the same name. `heal.asm`:

```glorp
def heal():
    asm.lda(absolute(0xc021))
    asm.clc()
    asm.adc(imm8(50))
    asm.sta(absolute(0xc021))
    asm.rts()
```

## 5. Build

```powershell
python translate_game.py game.yaml game.gb changed.sfc add_life.asm heal.asm
```

A function in a file takes the place of the translated one of the same name, so every call to it reaches yours.

## What your code has to keep

| Game Boy | In translated code |
|---|---|
| `a` | the accumulator, 8 bits. `x` and `y` are 8 bits too |
| `c`, `b`, `e`, `d`, `l`, `h` | direct page bytes 0 to 5 |
| Z and C flags | the 65816's Z and C |
| work RAM and high RAM | bank `0x7E` at the same offsets, which is the data bank |

The translator keeps a flag only where the original code reads it. Added code has to leave the registers and flags that the code after it reads.

Test the image in an emulator. The printed text is made of the game's code, so it and the image stay on your machine.
