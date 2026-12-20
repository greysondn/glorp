---
description: Read the buttons from a PlayStation game's own copy of them.
---

# Read the joypad

Glorp has no routine that reads a controller. A game already reads it, usually every frame, and keeps the buttons in memory. Name that variable and test it from portable code.

## 1. Find the game's buttons

In an emulator's memory viewer or debugger, hold one button at a time and look for the bytes that change. Write down the value for each button you want. Do not assume the controller's own order or sense: games and their libraries swap bytes and flip bits.

## 2. Test them

`pad.yaml` builds on [Lift a variable](lift-variable.md). The address is made up:

```yaml
include: [game.yaml]
variables:
    -   {name: buttons, namespace: main, address: 0x80020040, length: 2, format: uint}
bodies:
    -   file: pad.glorp
patches:
    -   name: a life for a button
        what: main::take_third
        to: pad::take_third
```

`pad.glorp`, with the value you saw for your button:

```glorp
import main

@constant()
MY_BUTTON:UInt16 = 0x4000

def take_third():
    if ((main.buttons & MY_BUTTON) != 0):
        main.add_life()
```

```powershell
glorp apply pad.yaml -g GAME.EXE -o out
```

```text
applied: pad: a life for a button (usa), in free space graded certain
wrote out
```

The test is true each time your function runs while the button is held. For one action per press, keep last time's value in a [variable of your own](../../reference/language/variables-platforms.md#declarations).

The controller port's registers, `joy_data`, `joy_stat`, `joy_mode`, `joy_ctrl` and `joy_baud`, are named too. Talking to them yourself, beside a game that also does, is not covered here.
