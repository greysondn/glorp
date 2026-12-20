---
description: Patch files, one patch at a time or a whole project.
---

# Use the command

How to use it. Why it works this way is in
[Actions and patches](../why/actions.md#putting-code-into-a-game), and what goes in the files
is in [Data files](../reference/files/index.md).

It needs `ruamel.yaml` (`pipenv install`). From a checkout it is
`python -m glorp` with `src` on the path. Installed, it is `glorp`.

It builds patched **copies of the files taken off a disc, or of a LoROM or HiROM cartridge's image**. It does not put them back on a disc, it does not put a
cartridge's checksum right, and it does not talk to a running game.

| Command | Does |
|---|---|
| `glorp identify FILE...` | prints each file's SHA-1, as a map takes it |
| `glorp list PROJECT` | prints each name, its name in source, and the patches |
| `glorp decode PROJECT FUNCTION -g FILE` | turns a function of the game into a body to edit |
| `glorp apply PROJECT... -g FILE -o FOLDER` | applies projects in order, all or nothing |
| `glorp status FOLDER` | checks a built folder and prints what was done to it |

`-g` is given again for each file of the game.

## One patch at a time

```
glorp apply first.yaml -g GAME.EXE -o out
glorp apply second.yaml -o out
glorp apply third.yaml -o out
```

The first names the game's files. The others carry on from the receipt in
`out`. The result is the same, byte for byte, as

```
glorp apply first.yaml second.yaml third.yaml -g GAME.EXE -o out
```

A patch in a file by itself includes the map it talks about:

```yaml
include: [game.yaml]
patches:
    -   name: pause
        what: game state
        to: paused
```

`-p NAME` picks one patch out of a bigger project, and again for each other
in the order wanted. `--dry-run` does everything but write.

## A whole project

A project is the same kind of file, with more in it. `glorp apply` does
every function whose action is `replace`, then every patch, in order.

## A new image

An image the project makes (`made:` in meta's images) is built at run time
and written into the folder beside the copies, named for the image with the
machine's ending: `target.sfc` for the SNES, `ram.bin` for sound RAM. What
goes into it, such as a range copied from the game, is read from the files
given then. A project whose release has no files is all made, and needs no
`-g`:

```
glorp apply examples/snesai/bootstrap/project.yaml -o out
```

The receipt says each made image's size and fill, never its bytes, so a
later `apply` into the same folder makes it again and checks it.

## Changing a function

```
glorp decode game.yaml main::do_stuff -g GAME.EXE -o do_stuff.glorp
```

Edit that, name it under `bodies`, and make a patch `to` it. Use `-o` and
not `>`: Windows PowerShell 5's `>` does not write UTF-8.

## Writing one without assembly

A body can be portable, and `glorp apply` lowers it. Nothing else is typed.

```python
def add_gems(amount:UInt8) -> UInt32:
    total:UInt32 = gems + UInt32(amount)
    if (total > 9999):
        total = 9999
    gems = total
    return total
```

Names are the map's. Types may be left to the function's `args` and
`returns`. To call a function of the game and give it something, or use
what it gives back, its entry needs those. The rules are in
[The tree and the passes](../internals/tree-and-passes.md), "The portable level,
first version". Lowered code is plainer than a person's, so it may need
more room than the assembly would.

## When it says no

- **Not for these files:** another revision. The message has the SHA-1.
- **Bytes short:** shorten the body, or claim free space after it. If
  weaker free space would do, the message says the `accept` to write.
- **Entered in the middle:** something jumps into what would be replaced.
  If that "jump" is data, annotate it `inline_data`. If it is real, the
  function's bounds are wrong or it shares code with its neighbour.
- **Already written by:** build again from the originals without that
  patch. There is no undo in a built folder.
- **What may be jumps,** on the SNES: bytes that would be jumps if they
  are code. Annotate data `inline_data`, or map the function they are in
  with an `entry_state` for its `m` and `x`. That shows which are jumps,
  and which are operands where every way through can be followed. After a
  call an operand is never sure, as what is called may read what follows
  as a table. For the rest, `accept_possible_jumps: true` on that patch
  takes the risk: if one was code, the game will crash when it runs. A
  known jump is refused all the same.
- **A width is not known:** say `m` or `x` in an `entry_state` at the
  function's start, or where two ways in meet.
- **A line of a body:** the message has the body, the line and the rule.
  Nothing has been written.
- **Come back round:** recursion, which portable bodies cannot have. To
  call the function being replaced is that too.
- **Needs a running game:** the condition or guard looks at memory.

What comes out, the receipt's folder and anything from `decode` stay on your
machine. The project is what is shared.
