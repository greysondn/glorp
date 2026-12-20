---
description: Why glorp holds none of the games it changes.
---

# The legal line

A glorp project says where something is in a game and how to call it, along with what you wrote. It holds none of the game. When glorp runs it reads your copy, and checksums say that it is the right one.

## Why does a project hold none of the game?

So that no copyrighted data is involved, and a project is something you can hand to another person. It also means the person needs the game, which was the idea. A function the game owns is therefore always a location and a contract, never bytes, and anything that records original bytes stays on your machine.

## Why is there no checksum for a few bytes?

A checksum of something short is a copy of it. The CRC-32 of a four byte instruction turns straight back into the instruction, and a strong hash of three bytes is found by trying every value in about a second. So a shared checksum covers only a stretch far too long to search. The limits are on [Patches](../reference/files/patches.md).

## Why does the package carry ten bytes of machine code?

`glorp.gbc.memory.OAM_DMA_STUB` is the widely documented routine that runs the Game Boy's sprite DMA. The exception is that constant and nothing else.

## Why are the tests made-up games?

The same line applies to building glorp as to using it: tests, checks and measurements use made-up games and traces, and no real game's file is read to try something out.
