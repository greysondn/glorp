---
description: Why addresses are what a person sees, and why ranges stop short.
---

# Addresses

The type and its rules are in [The one address type](../internals/layout.md#the-one-address-type).

## Why is code named by address and not by file offset?

A cartridge is banked, so the number in an instruction is an address on the bus and not a position in the file. Where the bytes landed in one image is an accident of that image. Moving a function means choosing a new address, working out where its bytes go, and rewriting each reference, which is one conversion used three ways.

## Why does a range end one past the last address?

Its length is then `end - start`, two ranges that meet share a number, and one that reaches the top of a 16 bit space ends at `0x10000`.

## Why is the number kept as a disassembler shows it?

That is the number a person has to hand. In code it also carries meaning: the part of a PlayStation address that picks a mirror says whether the access is cached and whether a jump reaches. So two addresses can reach the same place without being equal.

## Why is an overlay a bank?

PlayStation games load different code at one address. It is the same problem as a switched ROM bank and gets the same answer.

## Why does glorp refuse an address where overlays load?

Only one overlay may be known there so far, and others may not be known yet. Glorp will not guess which was meant.
