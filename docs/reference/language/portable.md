---
description: Code tied to no processor, as first built and ruled.
---

# Portable code

**Decided, and built for MIPS I.** Only enough to write a replacement body,
and to prove the toolchain on MIPS I and then the 65816:

- integers of stated width: `UInt8`, `Int8`, `UInt16`, `Int16`, `UInt32`, `Int32`. They
  wrap. A processor with no lowering for a width refuses it, by name;
- locals state their type when first assigned (`count:UInt16 = 0`), and a bare
  literal takes the type of what it is used with, or is an error;
- no implicit widening, and no mixing of signed and unsigned. A conversion
  is a call named for the type (`UInt16(x)`);
- named variables from the map, read and written with their stated width;
- memory at a computed address only through named calls that state the
  width (`load(UInt16, address)`, `store(UInt16, address, value)`);
- arguments and one result, placed by the convention;
- calls, assignment, add, subtract, `%`, bitwise, shifts, compare, `if`,
  `elif`, `else`, `while`, `for`, `do while`, `match`/`case`, `return`
  and `pass`;
- a comparison is only a condition, and `and`, `or` and `not` join only
  conditions, short-circuiting as in Python;
- no recursion and no re-entry from an interrupt, so locals can have fixed
  slots where the stack is poor;
- no `+=` or its like, and no `break` or `continue`: **by design** (the
  author, 2026-12-19), not only for now;
- no heap, floats, closures, and no `for`. Strings
  are only the bytes of a charset (`Text("A")`, a byte, or
  `name:Text[] = "CAB"`, an array of them); classes, structs, arrays and
  pointers (`Pointer[T]`) are in, as [Roadmap](../../project/roadmap.md) says;
- `*` and `/` are operators, as in Python, though a quotient rounds toward
  zero (below). They were the named calls `multiply` and `divide` until
  2026-12-19, so that their cost showed; the author ruled they are to be
  real operators, to be overloaded as the others are, and the calls are gone.

**`%`** (built 2026-12-19, at the author's word) is what is left of a
division, in portable code and in the arithmetic of constants and operands.
It is what `/` leaves over, so it has the dividend's sign: -7 % 2 is -1,
where Python says 1. It binds as tightly as `*` and `/`, tighter than `+`, as
in Python. Both values are of one type, and a divisor of 0 is as for `/`. It
costs what a division does.

**`*` and `/`** (built 2026-12-19, replacing the calls `multiply(a, b)` and
`divide(a, b)`). Each takes two values of one integer type and gives that
type. A bare number takes the other's type, and two bare numbers are worked
out where the type they meet is known (`x = 3 * 4`), where the calls refused
them. A product keeps what fits the type, as a sum does. A quotient is rounded toward zero, as the processors do and Python does
not, and the one with no room (`Int8` -128 by -1) wraps. A divisor written as 0
is refused; one that turns out to be 0 is not checked, and what comes back is
whatever the processor or the loop gives, which is not to be relied on. MIPS I
uses `multu`, `div` or `divu` and `mflo`, with no-ops where the next one would
come too soon. The 65816 has no such instruction, so a loop is written where
the call stands, a turn for each bit (16, or 32 for a 32-bit type): it is
long, and slow. The SNES's multiplier and divider registers are not used, as
they are the machine's and not the processor's, and an interrupt may be using
them. In a constant or an operand they are worked out when building, the
quotient rounding toward zero. On a class, `*` and `/` call `mult` and `div`,
which is how an overload of them is written.

**Scalar locals, parameters and results of `Bool`, `Char` and fixed point**
(built 2026-12-19). Each is held as the integer of its width, as a variable or
an array element of that type is (`glorp/held_values.py`). What is written
where it meets one, in a local's value, on the other side of a comparison, as
an argument or after `return`, is a value of its type:

```python
def step():
    speed:Fixed16F8 = -1.5
    speed = speed + 0.25
    letter:Char = "A"
    done:Bool = False
    if (letter == "A"):
        done = True
```

- `speed + 1` on a fixed point number adds one, not one of its smallest
  steps. A number it cannot hold exactly is an error.
- A `Char` takes one ASCII character, and no number. In a comparison, text is
  written on the right. A `Bool` takes `True`, `False`, 0 or 1. It is not a
  condition by itself: write `done == True`.
- Two of these types are not mixed. A plain integer is not told from them, as
  both are integers once held, so mixing with one is not refused.
- Bitwise operators and shifts act on the bits, and a number there is bits.
- `*` takes at most one fixed point number (the other a count), and `/`
  divides one by a count only.
- A constant is bits already, so give it the local's type.
- An entry of the map gives a function integers, which agree with these types
  of the same width. A call by the name of a function that a body replaces
  converts as that body says, and is refused when the bodies that replace it
  say differently.
- An `@inline` function cannot take or give them yet, and no reference
  (`&Bool`) is made to one.
- An array element or a variable is still given its integer in portable
  code.

Classes (each method a function of its own, placed in free space where no
patch binds it), arrays, pointers and charsets are described in
[Roadmap](../../project/roadmap.md), sections 3 and 4 and "Arrays: the meaning".

**Classes by value** (built 2026-12-19). A local, a parameter and a result may
be a class (`glorp/class_values.py`):

```python
def made(low:UInt8) -> Pair:
    p:Pair = Pair()       # zero, but where a field says otherwise
    p.low = low
    return p

def use():
    q:Pair = made(5)
    r:Pair = q            # a copy of its own
```

- A local takes `Name()`, another of its class by name (a local, a parameter
  or a variable), or what a function gives back.
- A parameter is a copy: the function is given the address and copies from
  it. A result is written into space the caller names. A call that gives a
  class back stands only as a local's whole value.
- `self` is still passed by reference.
- A local is stack space in whole words. Fields are where the class puts
  them, so on MIPS I a field off its width's alignment cannot be reached,
  as for any class.
- Copying is field by field. An array of classes inside one cannot be copied
  yet, and a class is not yet held by value in a field or a local array.
- The code is long on the 65816: making one of two fields, giving it back and
  adding them came to more than 256 bytes.

**Branches and loops at the machine level** (built 2026-12-18) are written
`if flags.zero: goto done`, `if reg.a >= imm8(5): goto done` and `while
reg.a < imm8(5):`. They are lowered by layout (`layout.expand_gotos`: loops
first, then compares, then the jumps, a branch out of reach becoming its
opposite over a long jump) and lifted by the decoder (`decoder.lift_jumps`: a
branch, a compare and the branch directly after it, then a loop of exactly the
lowered shape). Each processor says its branches through `branch` and
`branch_of`, and its compares through `compare` and `compared`
(contract.py). [goto and conditionals (the author, 2026-12-18)](statements.md), has the rules and
the limits.

```python
def add_gems(amount:UInt8) -> UInt32:
    total:UInt32 = gems + UInt32(amount)
    if (total > 9999):
        total = 9999
    gems = total
    return total
```

## What the list above left open

**Decided (2026-12-15, the choice delegated) and built.**

- **Signatures.** A type is in the text, in the function's entry (`args`,
  `returns`) or in both, which then agree. Where a callee's entry is silent
  and one body in the project replaces it, that body's text speaks. A callee
  whose arguments nobody says can be called with none. One whose result
  nobody says is no value.
- **A declared name is a local for the whole body** and covers the map's.
  It has a value on every way to each use, or is an error.
- **A shift's count** has no sign. A written one is less than the width. A
  computed one of the width or more gives what shifting one bit at a time
  would (0, or all sign), whatever the processor does.
- **`address_of(name)`** gives an address, in the processor's pointer type
  (`UInt32` on MIPS I).
- **The level's own words** (the types, `address_of`, `load` and `store`) cannot also be names in the map that a body sees. Give the
  map's a `symbol`.
- **Every read or write that is written is one access**, left to right,
  never folded, dropped or reordered, as any may be hardware.
- **Guards.** Writing a variable whose guard says never is an error, and one
  whose guard looks at memory is not built. A store at a computed address is
  *not* checked against guards, as where it lands is not known.
- **`pass` alone** is a function that does nothing and returns. A body at
  the machine level that comes out as no code is refused.
- **Recursion** is found through the portable calls of one project. A body
  calling the function it replaces is recursion, as the original is gone.
  Assembly's calls, another project's and interrupts are not looked through.
- **Assembly may be mixed in** if it runs straight on: no labels, data,
  branches, jumps or `sp`, and a call has its slot written after it. A
  register it names never holds a local or a temporary. Between statements
  lowering may use `at`, `v0` and the argument registers.
- **Not built, and refused by name:** variables in the other byte order,
  variables not aligned for their width (on MIPS I), assembly mixed in (on
  the 65816), and conventions other than o32, `jsr` and `jsl`.
