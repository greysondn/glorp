---
description: Patch files, one patch at a time or a whole project.
---

# Use the command

You need glorp [installed](install.md), your own copy of the game's files, and
a project that describes them. [Data files](../reference/files/index.md) says
what goes in a project, and [The command](../reference/command.md) lists every
option.

Glorp writes patched **copies** into a folder of their own. It never writes to
an original. It does not put the files back on a disc, put a cartridge's
checksum right or talk to a running game.
[Why copies?](../why/actions.md#why-is-there-no-binary-patch-format)

## Apply a project

1. Get the checksum of each of the game's files, and paste the output into the
   project's `versions`.

    ```powershell
    glorp identify GAME.EXE
    ```

2. Build. `-g` is given again for each file of the game.

    ```powershell
    glorp apply project.yaml -g GAME.EXE -o out
    ```

This applies every function whose action is `replace`, then every patch, in
order. One bad patch and nothing is written.

3. See what was done.

    ```powershell
    glorp status out
    ```

## One patch at a time

```powershell
glorp apply first.yaml -g GAME.EXE -o out
glorp apply second.yaml -o out
glorp apply third.yaml -o out
```

The first names the game's files. The others carry on from the receipt in
`out`. The result is byte for byte the same as

```powershell
glorp apply first.yaml second.yaml third.yaml -g GAME.EXE -o out
```

A patch in a file of its own includes the map it talks about:

```yaml
include: [game.yaml]
patches:
    -   name: pause
        what: game state
        to: paused
```

To pick patches out of a bigger project, use `-p NAME`, again for each in the
order wanted. `--dry-run` does everything but write.

## A new image

An image the project [makes](../reference/files/projects.md#images) is written
into the folder beside the copies, named for the image with the machine's
ending: `target.sfc` for the Super NES, `ram.bin` for its sound RAM. A project
whose release has no files is all made, and needs no `-g`:

```powershell
glorp apply examples/snesai/bootstrap/project.yaml -o out
```

The receipt records each made image's size and fill, not its bytes, so a later
`apply` into the same folder makes it again and checks it.

## Change a function

See [Turn a game's function into text](edit-a-function.md).

## Write a body without assembly

A body can be [portable](../reference/language/portable.md), and `glorp apply`
lowers it to the machine's code.

```glorp
def add_gems(amount:UInt8) -> UInt32:
    total:UInt32 = gems + UInt32(amount)
    if (total > 9999):
        total = 9999
    gems = total
    return total
```

`gems` is a variable in the map. To call a function of the game and give it
something, or use what it gives back, its entry needs `args` and `returns`.
Lowered code is plainer than a person's, so it may need more room than the
assembly would.

## When it says no

| The message says | Do this |
|---|---|
| not for these files | it is another revision. The message has the SHA-1 |
| bytes short | shorten the body, or claim free space after the function. If weaker free space would do, the message names the `accept` to write |
| entered in the middle | something jumps into what would be replaced. If that "jump" is data, [annotate](../reference/files/annotations.md) it `inline_data`. If it is real, the function's bounds are wrong or it shares code with its neighbour |
| already written by | build again from the originals without that patch. There is no undo in a built folder |
| what may be jumps (Super NES) | see below |
| a width is not known | say `m` or `x` in an `entry_state` at the function's start, or where two ways in meet |
| a line of a body | the message has the body, the line and the rule |
| come back round | the body recurses, which portable bodies cannot do. A call to the function being replaced counts |
| needs a running game | a condition or guard looks at memory |

"What may be jumps" means bytes that would be jumps if they are code.
Annotate data as `inline_data`, or map the function they are in with an
`entry_state` for its `m` and `x`. That shows which are jumps and which are
operands, where every way through can be followed. After a call an operand is
never sure, as what is called may read what follows as a table. For the rest,
`accept_possible_jumps: true` on the patch takes the risk: if one was code, the
game will crash when it runs. A known jump is refused all the same.

What comes out, the receipt's folder and anything from `decode` hold the game's
code, so they stay on your machine. The project is what you share.
