---
description: Name an array or ROM table of a NES program and lift reads of its elements.
---

# Lift an array

Give the variable a `type` that is an array. This works for memory and for a table in the ROM. The elements' values are not written out, and glorp has no command that turns a table's bytes into source.

```yaml
variables:
    -   {name: lives, namespace: main, address: 0x0010, length: 1}
    -   {name: bonus, namespace: main, address: 0x0011, length: 1}
    -   {name: scores, namespace: main, address: 0x0040, length: 4, type: 'UInt8[4]'}
    -   {name: costs, namespace: main, address: 0xC080, bank: game, length: 4, type: 'UInt8[4]'}
```

Then run [the lifting script](lift-function.md). A read at a fixed address comes out as an element:

```glorp
import main

# from nes/game 0xc100 to 0xc107
def sub_c100():
    main.lives = main.scores[2]
```

```glorp
import main

# from nes/game 0xc140 to 0xc147
def sub_c140():
    main.lives = main.costs[2]
```

Code that indexes with X or Y stays as instructions, which is how most code walks an array:

```glorp
import main

# from nes/game 0xc120 to 0xc129
def sub_c120():
    asm.ldx(direct(main.lives))
    asm.lda(absolute_x(main.scores))
    asm.sta(absolute(main.bonus))
    asm.rts()
```

For that you write the portable line yourself, here `main.lives = main.scores[main.bonus]` with `bonus` standing in for whatever X held. Nothing checks it against the game.
