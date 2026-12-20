---
description: Decode a function of your own copy of a game, edit it and build it back.
---

# Turn a game's function into text

You need your own copy of the game's files and a project whose map names the
function. See [Data files](../reference/files/index.md) for the map, and
`glorp identify` for the checksums it wants. For a Super NES function as
portable code, tied to no processor, follow
[Lift a function](lift-function.md) instead.

1. Decode the function into a new file. Use `-o` and not `>`, as Windows
   PowerShell 5's `>` does not write UTF-8. `-o` does not overwrite a file.

    ```powershell
    glorp decode game.yaml main::do_stuff -g GAME.EXE -o do_stuff.glorp
    ```

2. Edit `do_stuff.glorp`.
3. In the project, list the file under `bodies` and make a
   [patch](../reference/files/patches.md) `to` it.
4. Build into a new folder.

    ```powershell
    glorp apply game.yaml -g GAME.EXE -o out
    ```

If glorp refuses, [When it says no](apply.md#when-it-says-no) lists the usual
reasons. The decoded text is made of the game's code, so it stays on your
machine. The project is what you share.
