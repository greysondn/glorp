# The glorp command

How to use it. Why it works this way is in
[design.md](design.md#putting-code-into-a-game), and what goes in the files
is in [data-formats.md](data-formats.md).

It needs `ruamel.yaml` (`pipenv install`). From a checkout it is
`python -m glorp` with `src` on the path. Installed, it is `glorp`.

It builds patched **copies of the files taken off a disc**. It does not put
them back on a disc, and it does not talk to a running game.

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

## Changing a function

```
glorp decode game.yaml main::do_stuff -g GAME.EXE -o do_stuff.glorp
```

Edit that, name it under `bodies`, and make a patch `to` it. Use `-o` and
not `>`: Windows PowerShell 5's `>` does not write UTF-8.

## When it says no

- **Not for these files:** another revision. The message has the SHA-1.
- **Bytes short:** shorten the body, or claim free space after it. If
  weaker free space would do, the message says the `accept` to write.
- **Entered in the middle:** something jumps into what would be replaced.
  If that "jump" is data, annotate it `inline_data`. If it is real, the
  function's bounds are wrong or it shares code with its neighbour.
- **Already written by:** build again from the originals without that
  patch. There is no undo in a built folder.
- **Needs a running game:** the condition or guard looks at memory.

What comes out, the receipt's folder and anything from `decode` stay on your
machine. The project is what is shared.
