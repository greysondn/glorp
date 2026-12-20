# The intermediate language

**Decided:** one tree, with a portable and a machine level, that maps cleanly
in and out of the Pythonic text; the machine level's nodes and spelling; and
the first portable subset. **Proposed:** everything else on this page.
**Built:** both levels' nodes, the parser and the printer
(`glorp.lexparse`), the portable level's check (`glorp.portable`), and for
MIPS I and the 65816 decode, lower, layout and encode (`glorp.decoder`,
`glorp.lowering`, `glorp.layout`, `glorp.isa.mips_i`, `glorp.isa.w65816`).
Resolve as a pass of its own and
translate are not built: names are bound by the check and by layout.

## The gap

The design says that there is no second, lower language beneath the tree,
and that nothing is rewritten into one. It also needs all of these:

- `add(a, b)`, which means the same on every processor;
- `asm.lda(...)`, which means one exact instruction on one processor;
- lowering, where one node becomes several instructions;
- translation, where one processor's instructions become another's.

These fit in one language only if that language has levels, and if each pass
says which levels it takes and gives.

## One tree, two levels

**Decided.**

| Level | A node means | Tied to a processor | Comes from |
|---|---|---|---|
| Portable | an intent: call, assign, add, branch if | no | a person |
| Machine | exactly one instruction, label, goto or run of data | yes | decoding, lowering, translating, or a person |

Both levels use the same node base, the same printer and the same Pythonic
text. One function may mix them, and is then machine-specific.

There is no third level for placed code. Addresses are what layout returns,
kept beside the tree.

"Nothing is rewritten" is then exact for resolving, which only annotates.
Lowering and translating build a **new tree in the same language**. The
input tree is left as it was, and each new node records its origin.

## The passes

```
source text  --parse----->  portable and/or machine tree
game bytes   --decode---->  machine tree (source processor)

any tree     --resolve--->  the same tree, names bound
portable     --lower----->  machine tree (target processor)
machine (A)  --translate->  machine tree (processor B)
machine      --layout---->  addresses and lengths, beside the tree
machine      --encode---->  bytes

any tree     --print----->  source text
```

| Pass | May change nodes | Needs to know the machine | Fails when |
|---|---|---|---|
| parse | makes them | no | the text is not in the subset |
| decode | makes them | yes | an opcode or a needed fact is unknown |
| resolve | annotations only | no | never: it marks what is unbound |
| lower | makes a new tree | yes | a name is unbound, a rule of the level is broken, or no lowering exists |
| translate | makes a new tree | both machines | no rule exists for a node |
| layout | no | through the contract | it does not fit |
| encode | no | yes | a value does not fit its field |
| print | no | no | never |

Repointing is not a level. It is decode, rebind references, layout, encode.

## The nodes

Machine level:

| Node | Holds |
|---|---|
| instruction | isa, mnemonic, operands |
| operand | a bare number, register or reference; or a kind (addressing mode or field role), a width if stated, and the values it is made of |
| label | a name local to its function |
| goto | a label of its function: an unconditional jump to it |
| branch | a condition (a flag, or two registers) and a label: a jump to it when the condition holds, one instruction |
| compare and branch | a register, how it compares (`==` `!=` `<` `>=` `>` `<=`, unsigned), an operand and a label: the processor's compare, then the branch on what it set |
| loop | a branch or compare and branch as its test, and a block of machine statements done while it holds |
| data | format and length of the whole run, plus user-written values or a source range |

Both levels:

| Node | Holds |
|---|---|
| module | functions |
| function | namespace, name, arguments, result, isa if machine-specific, body |
| reference | the name as written, an addend, which part (all, low, high, carried high, bank), and a bank it is seen through, if not its own |
| call | a reference and arguments |

Portable level:

| Node | Holds |
|---|---|
| parameter | a name, and a type if written |
| assignment | a target, a value, and a type where it declares a local |
| unary and binary operation | an operator and its values, comparisons among them |
| if | a condition, a body, and what is otherwise (an `elif` is an if in that) |
| while | a condition and a body |
| do while | a while that tests at the bottom: the condition for going round, and a body |
| return | a value, or none |

A constant is a number node and a variable is a reference.

An instruction node is plain data and is defined with the other nodes. What
the instruction *is* (encoding, effects) belongs to the processor's registry
and is looked up by isa, mnemonic and operand kinds. So the middle can hold
an `lda` without importing the 65816. This answers the design's open
question: an operation's *occurrence* is the step 2 node, and its
*definition* is not in the tree.

A reference has a part and an addend because addresses get split: `lui` and
`addiu` on MIPS, a bank and an offset on the 65816, `lda #<table` on the
6502. Without them the split halves cannot follow a move. *Carried high* is
not plain high: `addiu` and the loads sign-extend the low half, so when its
top bit is set the high half must be one more. `ori` takes the plain one.

## Where each fact lives

| Kind | Examples | Lives | Printed |
|---|---|---|---|
| Meaning | isa, mnemonic, mode, operand width | in the node | always, except what the entry gives |
| Binding | which function a name is | annotation | no, the name prints |
| Origin | source address, node it was lowered from | annotation | as a comment |
| Spelling | the base a number was written in | annotation | while it still says the value |
| Analysis | known registers, live flags | annotation, can be thrown away | no |
| Placement | address, branch form chosen | layout's result | no |

The test: **delete every annotation, print, parse, resolve, and the same
bytes come out at the same addresses**, given the same entries and layout
inputs. A fact that breaks this was meaning and belongs in the node.

Nodes compare and hash by identity, so that side tables can have one entry
for each occurrence. Whether two trees say the same is asked with
`meaning()`, which leaves every annotation out.

That settles immediate width on the 65816. The width is meaning, so it is in
the node and in the text. The `m` and `x` state carried through layout
*checks* the written width, and a disagreement is an error. It never
silently picks one.

## How it is written

Machine level, on MIPS I:

```python
def count_up():
    asm.lui(reg.t0, carried_high(game.counter))
    asm.lw(reg.t1, offset(low(game.counter), reg.t0))
    asm.sll(reg.zero, reg.zero, 0)
    asm.addiu(reg.t1, reg.t1, 1)
    asm.jr(reg.ra)
    asm.sw(reg.t1, offset(low(game.counter), reg.t0))
```

The `sll` is the load delay, and the last `sw` is in the delay slot of the
`jr`. Both are written where they execute, because nothing reorders for the
author and decoding never prints a pseudo-instruction.

On the 65816:

```python
def wait_for_pad():
    asm.sep(imm8(0x20))
    label wait
    asm.lda(absolute(hardware.hvbjoy))
    asm.and_(imm8(0x01))
    asm.bne(relative(wait))
    asm.rts()
```

**Built:** every one of the 65816's operands is a kind that names its mode:

| Kind | Is |
|---|---|
| `imm8`, `imm16` | an immediate, always with its width |
| `reg.a` | the accumulator, as in `asm.asl(reg.a)` |
| `direct`, `direct_x`, `direct_y` | in the direct page |
| `absolute`, `absolute_x`, `absolute_y` | in the data bank, or the program's for `jmp` and `jsr` |
| `long`, `long_x` | a whole address |
| `indirect`, `indexed_indirect`, `indirect_long` | what a jump reads its target from |
| `direct_indirect`, `direct_indirect_y`, `direct_indexed_indirect` | through a pointer in the direct page |
| `direct_indirect_long`, `direct_indirect_long_y` | through a three-byte one |
| `stack`, `stack_indirect_y` | from the stack pointer |
| `relative` | a branch, `brl` and `per` too |
| `block` | a block move's bank from, then to |

A written width is checked against `m` and `x` as they reach it and is never
picked. Where they are not known it is an error. A name under `absolute`
needs a known `db` that reaches it, and one under `direct` a known `dp`:
`low(name)` is how to say that you know. `asm.assume(m(1), x(0))` is no
bytes: it is how an `entry_state` inside a function looks in the text. One
that nothing above it reaches says where the code is entered, so what it
leads to, branches included, knows its facts. (Built.)

- **What the text does not say, the parser is given.** `asm` means the
  function's isa and a file's functions have a namespace. Both come from the
  function's entry in the data (where a missing isa means the machine's main
  processor), so parsing takes them as inputs. Printing and parsing round
  trip given the same entry.
- **Registers** are written `reg.sp`, as `$sp` is not Python.
- **Fields the processor ignores** are kept, and printed when they are not
  zero, as operands on the end named for the field: `rs(3)`. Otherwise
  decoding would lose bits.
- **Keywords.** `and`, `or` and `break` are mnemonics, and `asm.and(...)` is
  not Python. A mnemonic that is a keyword takes a trailing underscore.
- **Namespaces.** `main::do_stuff` is not Python either. Data keeps `::` and
  source writes `main.do_stuff`.
- **A decoded function** has its origin as one comment over it, and not one
  for each line. Its labels are named for where they were found
  (`at_80100014`), which is where a line can be found in a disassembler.
- **Labels** are statements, so unstructured flow can be written before
  blocks and loops are recovered. Recovery is never needed to rebuild.
- **The mode is always written.** Direct page and absolute can name the same
  byte and differ in length and timing, so it is never inferred from a value.
- **Widths** are in bits, on the end of the kind: `imm16(0x20)` is the kind
  `imm`, 16 bits. So a kind never ends in a digit.
- **An addend** is one number after the name: `game.table + 4`,
  `wait - 2`. Part words go round that and nothing else:
  `low(game.table + 4)`. They are never operand kinds.
- **A mirror** is the same place seen through another bank:
  `long(mirror(mailbox.pointer, 0x00))` writes `$7E1E30` as `$001E30`, as
  asar's `sta.l $001E30` does. It is of one name and its addend, a part
  goes round it, and the machine refuses a bank that does not show that
  place. A processor with no banks refuses it. (Decided 2026-12-16; the
  author left the spelling to the implementer. Built for the 65816.)
- **A label** is declared by the keyword `label` and a bare name, `label wait`,
  and is an identifier in its function: a bare name used anywhere in the
  function, before or after its `label`, is that label. (Decided
  2026-12-18.) A label that has the name of a global, an import, a
  parameter or a local hides it, which is a language warning. A string is
  only text, so one where a value is wanted is an error that says to
  write the name. An inlined function may use a label of the function it
  is inlined into, by its bare name, as long as nothing global is named
  the same.
- **`goto`** is a keyword and a statement, `goto wait`: an unconditional jump
  to a label of its own function, and to nothing else. (Decided and built
  2026-12-18.) Layout turns it into the processor's jump: the short relative
  one where the label is within reach, else the one that reaches anywhere in
  the function. Each goto starts short, one that cannot reach is made long,
  and the rest are looked at again, as that moved things; a long one never
  goes back. The 65816 gives `bra` or `brl`, the SPC700 `bra` or `jmp`, the
  SM83 `jr` or `jp`, the 6502 `jmp` (it has no relative jump) and MIPS I `j`,
  whose delay slot is the statement after it. The 6502 and SM83 are only read,
  so for them it is lifted but cannot be laid out.
- **Label and goto among portable statements** (built 2026-12-18). Both
  lower to each compiler's own jump, which reaches anywhere and is the same
  wherever the body is (`brl` on the 65816, a `beq` of zero with its slot
  filled on MIPS I), and a label the body names itself is kept from the
  names the lowering makes (`else_1`). A label is at the top of the body, not
  inside an `if` or `while`, because what is surely assigned on a jump into
  a block is not worked out: that is refused with a message saying so. A goto
  may be anywhere, so it can leave a block or a loop. What is surely
  assigned at a label is what is sure on every way in: falling into it and
  each goto to it. A goto back changes that, so the checker goes round until
  nothing changes. Data among portable statements is still refused.
- **Lifting a jump.** A step on a decoded function (`decoder.lift_jumps`, which
  the `decode` command runs), not part of decoding, as what translates a
  function wants its instructions as they are. It writes a `goto` in place of
  an instruction only where layout would give back exactly that instruction: so `bra` that
  reaches, and `brl` that must be long, are gotos; a `jmp` the 65816 could
  have done with `bra`, a `brl` that did not need to be long, and any
  conditional branch stay as they are. A function whose long jumps are long
  only because other long jumps push them out can build shorter than its
  original; that is the one case where a lifted function does not rebuild
  the same bytes.
- **A statement** that is not an instruction, `label`, `goto` or `data` is a
  call.
  A body with nothing in it is a lone `pass`.
- **Data** is `data("uint", 4, game.table + 8)` for what a lifted function
  prints (a person writes an array: see below) and
  `data("bytes", 0x10, source(0x100, 0x110))` for a range of their copy,
  its end exclusive. The length is bytes in the whole run. Whether values
  fit that format and length is the encoder's check. A part of an address
  is data too, meaning what it means in the function's processor's
  operands, for a value that wide: on the 65816 `data("uint", 2,
  low(reset))` is the address in its bank, as asar's `dw reset&$FFFF`.
  (Built.)
- **Text data** is a format named by its encoding: `data("ascii", 7,
  "SNESAI", 0)`. Each string is its characters' bytes and each number one
  byte. A terminator is written, never added. `ascii` is the only encoding
  so far.
- **A declared array is data too.** `@constant()` and then `NAME:UInt16[2] =
  [1, 2]` in a body are its bytes there, and `NAME` is a label. At a module's
  top level it is placed in free space when built code names it. (Built
  2026-12-19; see language-todo.md, "Arrays in the image".)
- **A source range is in its function's own space and bank.** One that is
  not says where, after the numbers: `source(0x100, 0x110, "gb", "5")`.
  (Decided. The parser takes only the two numbers so far.)
- **Bytes from a game are never printed into anything shared.** A data node
  from a game prints as a source range.
- **Numbers** print as they were written. One that never was written prints
  in decimal below ten either side of zero, and otherwise in hex.

## What a processor must say about an instruction

| Fact | Used by |
|---|---|
| encode, decode, length | layout, encode, decode |
| registers and flags read, written, clobbered | liveness, lowering, tracing |
| flow: next, branch, jump, call, return, unknown | the graph, reachability |
| memory read or written, and through what | hardware sites, repointing |
| change to decoding state | decode, layout |
| change to the stack | finding pushed-address jumps |
| cycles, as a range when they vary | timing contracts |
| hazards: delay slot, load delay, HI/LO, coprocessor (see design.md, "Hazards") | lowering, the verifier |

This is enough for analysis to be written once, without describing what an
instruction computes.

**Built (M7a, step 1):** `glorp.contract` is split. `Reader` is what reading
code needs: decode, flow, the decoding state, `assumed`, and `effects`. A
processor that is only translated from implements that alone.
`InstructionSet` is a `Reader` that is written to as well: lowering,
encoding, fill and parts of addresses, as layout needs all of reading.
`effects` gives the registers and flags read and written, whether memory is
read or written (the stack aside), and the bytes pushed or pulled, `None`
where the state does not say. The 65816's are data
(`glorp.isa.w65816.effects`). The SPC700's are worked out from its opcode
table, each operand saying what it touches and each mnemonic which operands
it reads and writes (`glorp.isa.spc700.effects`), and its cycles are the
manual's, by opcode, with two more for a branch taken
(`glorp.isa.spc700.cycles`). MIPS I says its are not built yet. `cycles` gives the processor's cycles as a range, the fewest and the
most (`None` for no bound, as a block move or `wai`), from the state: on
the 65816 the manual's extras for 16 bit registers, a direct page off a
page's start, an indexed read across a page, a branch taken and native mode
are taken where the state says and are the range where it does not
(`glorp.isa.w65816.cycles`). What a cycle costs in time by the memory it
touches is the platform's, and is not built.

## Translating between processors

Translation goes from machine level to machine level. It does **not** go up
through portable: that needs decompiling, which is left out, and it loses the
flags and timing that the consistency principle protects.

A translator is a set of rules for one (source, target) pair. A rule gets a
node, or a run of nodes with no label inside, plus the analysis facts, and
gives target nodes.

**Built (M7a, step 3), as `glorp.translate`.** A `Translator` is a source
`Reader`, a target `InstructionSet` and rules tried in order. At each place
a rule is given the instructions from there to the next label or data, and
the facts about each: the source state reaching it, its effects, what may
be read after it before it is written (liveness, from effects; a return or
a jump out keeps everything, a call reads everything), and its cycles. It
answers how many it takes and what they become, or leaves the place to the
next rule; a place no rule takes is an error that says where it is.
Labels and data are copied. The decoder notes each statement's address
(`source_address`), each node a rule makes keeps the address of the run it
came from, and `address_map` reads the source-to-target map off layout.
Each run reports the cycles of what it took and of what it made, in the
target's own state. `identity` is the rule that keeps an instruction as it
is. The tests translate made-up 65816 code to the 65816 and SPC700 code to
the SPC700, with a rule that joins a load of zero and its store where
nothing reads what the load set (`tests/glorp/translate_test.py`).

**Built (M7b, step 5).** `identity` may name a target processor that runs
the source's instructions as they are: the 6502's become the 65816's, as
emulation mode runs them. `site` makes a rule from a machine's hardware
places: an instruction that names one outright becomes a call, given as
the target writes it, to the shim a function chooses by the instruction
and the place. A translator told to keep lengths refuses a run that is
not as long as what it was made from, so that nothing moves, and each run
says both lengths. The test translates a made-up NES program to where a
HiROM image shows it in bank 0x01, each site `jsr shim`, every other byte
the program's own (`tests/glorp/nes/translate_test.py`). An access to
hardware through a pointer or a register is not seen by a site rule.

`snesai` has built this by hand for the Game Boy, and it shows what the
language has to carry:

| What that translator needed | What it asks of this language |
|---|---|
| compute only the flags something reads | effects on every instruction, liveness |
| carry is inverted on the 65816, fused into the next branch | rules over runs, labels as barriers |
| registers mapped to A and direct page | one stated register mapping per pair |
| each memory access classed exact, region or dynamic | access facts, hardware sites as annotations |
| computed jumps through a source-to-target table | layout gives out a source-to-target address map |
| a push of a code address later taken by a return | references to code as values, stack effects |
| block copy and fill replaced whole | a reference can bind to a native body |
| data left at its source addresses | every address says which space it is in |

Its NES translator is the other extreme: 6502 code is copied as it is and
only hardware sites are patched. Here that is the identity rule plus a few
site rules, so it needs no separate mechanism.

### The alternative not taken

A semantic micro-operation language (as in Ghidra's P-code) would make N
sources and M targets cost N+M instead of N times M. It is not proposed:

- it is the second, lower language the design rules out;
- there is one planned translation target (the 65816), so N times M is N;
- flags, decimal adjust and cycle counts are where such languages grow
  large, and are what matters most here.

Look again if a second translation target becomes real.

## The portable level, first version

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
  pointers (`Pointer[T]`) are in, as `language-todo.md` says;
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
`language-todo.md`, sections 3 and 4 and "Arrays: the meaning".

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
(contract.py). `language-todo.md`, "goto and conditionals", has the rules and
the limits.

```python
def add_gems(amount:UInt8) -> UInt32:
    total:UInt32 = gems + UInt32(amount)
    if (total > 9999):
        total = 9999
    gems = total
    return total
```

### What the list above left open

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

### Lowering to MIPS I

**Decided (2026-12-15, the choice delegated) and built.**

- o32. A caller extends narrow values, and neither the callee nor, for a
  result, the caller trusts that the other did.
- A local has one home for the whole body, a register while there are any
  and then the stack. There is no liveness, so lowered code is longer and
  slower than a person's would be.
- Delay slots get a no-op, and so does a load that what follows would read
  too soon.
- The result is an ordinary tree at the machine level. It prints, with each
  statement's source as a comment, and parses back to the same bytes.

### Lowering to the 65816

**Decided (2026-12-15, the choice delegated) and built.**

- **The convention has to be said,** for the body and for each thing it
  calls: `jsr` where it returns by `rts`, `jsl` where by `rtl`. There is no
  usual one, and a wrong guess loses the stack.
- **Arguments are words in A, X and Y,** a 32 bit one as two with the low
  first. More than three words is not built and is refused. A result is in
  A, its high word in X. A narrow value is extended to its word, and neither
  a caller nor a callee is trusted to have done it.
- **Everything else is as it was found:** A, X, Y, the flags, the data bank,
  the direct page and the stack pointer, whichever widths it is entered in.
- **A function may be free with its registers (2026-12-20, `@free_registers`,
  the author's choice of an opt-in per function).** It does not keep A, X and
  Y for its caller: it takes its arguments straight from them, and leaves its
  result in A and, for a 32 bit one, X. It still keeps the flags, the data
  bank and the direct page. A function that replaces one in a game is not
  free, as the game's callers may count on the registers; a body that is new
  may be, which saves about six bytes of pushes and pulls and some of the
  moves of the arguments. A frame over ten bytes that is made through A still
  keeps them, for a function that is given arguments.
- **A callee's widths have to be said,** by an `entry_state` at its address
  with `m` and `x`, unless it is lowered as well. Where that says `db` or
  `dp`, lowering sets them for the call. A word is never passed through X or
  Y to or from what is entered with `x: 1`: that is an error.
- **What is known when building is worked out then (the author, 2026-12-19),**
  as far as it reasonably can be. A checked body's locals are followed: a
  number given to one is put where it is read and worked out, an `if` that is
  then settled is only the block that runs, and a local nothing reads is not
  given its number (`glorp.portable.folding`, for every processor). Not yet
  followed: what is in memory (a class local's fields, an array's elements),
  what a call gives back, and what a loop changes.
- **A value is one or two words on the stack.** There is no register
  allocation. Lowering gives each value it works out a slot of its own, and
  the body is then tidied (`glorp.isa.w65816.tidy`): a value is read from
  where it first was rather than from a copy, what writes only what nothing
  reads is left out, and needless width switches are joined. Only registers,
  flags and the body's own frame are touched, never other memory. A frame past what stack-relative reaches, 255 bytes, is
  an error.
- **Variables are reached long,** so no bank need be known. A computed
  address is reached by setting the data bank for that one access, so **an
  interrupt handler must not assume the data bank**. Nothing live is ever
  below the stack pointer.
- **What is on the stack at a known place is reached from the stack pointer,**
  with no address worked out: a local array at a constant index, or a field of
  a local class. A constant offset from an address that is worked out goes in
  the instruction, and is not added first.
- **32 bits are two accesses,** low first, as the processor has no wider.
  An interrupt can fall between them.
- **`address_of(name)`** is a `UInt32`, as no portable type is three bytes.
- **`stack_push(T, v)` and `stack_pull(T)`** are `pha` and `pla`, a long as two
  words with the high one first; a push is pulled in the block it is in.

## Constants, types and choices made when building

**Decided (2026-12-16, by the author), for M6c.** What asar's defines,
macros and conditionals did, so that `snesai`'s loader stub and sound
drivers can be written in the intermediate form. Constants are built (in
`glorp/constants.py`), and `@inline` and `@env_if` (in `glorp/inline.py`).
Of the types table, `Bool`, `Str` and `Char` are built, and fixed point
for constants.

- **A constant** is an assignment at the top level of a file, and its name
  is in upper case and marked: `@constant()` on its own line, then
  `TICK = 0x10`, or typed, `TICK:UInt8 = 0x10`. glorp enforces the case. An
  unmarked top-level declaration is a variable (language-todo.md, "Variables
  declared in source"). A constant is defined once, may be used
  before it is defined, and may not refer to itself through others.
- **Constant arithmetic** goes wherever a number does in an operand or in
  data, after a name too: `direct(P1 + DUTY)`, `absolute(table + (DUTY <<
  1))`. The operators are `+ - | ^ & << >>`, and `~` and `-` before a
  value, bound as Python binds them. It is worked out when building, into a number, or into a name and
  how far past it: arithmetic on a name that is not a constant is only
  adding or taking away a number. A name with one number added is the
  name's own addend, as it always was. There is no `*` yet: snesai's code
  does not need one.
- **A constant has no parts.** `low(TICK)` is an error that says to work
  the byte out with `&` and `>>`. `low(table) + 1` is an error too, as it is
  not `low(table + 1)`. A part is still only of one name and a number
  (`low(table + 16)`): `low(table + OFFSET)` cannot be written yet.
- **Arithmetic on typed constants** has the wider type of the two. Portable
  code has its constants put in as typed numbers, and its arithmetic is
  left to wrap at run time.
- **A typed constant is checked where it is defined and where it is used.**
  `TICK:UInt8 = 0x1FF` is an error. In portable code it is its type, and a
  conversion is written (`UInt16(TICK)`). At the machine level its type has to
  fit the field it goes in, so `imm8(TICK)` of a `UInt16` is an error even
  when the value fits. The 65816, the SPC700 and data check this; MIPS I
  does not yet. An untyped constant is as a bare literal is: it takes
  the type of what it is used with, and only its value is checked.
- **A constant is a number, never a place.** A place has a space and a bank,
  so it is a name in the map or in an imports file. A constant where a place
  is wanted (`absolute(PLAY_EXIT)`) is a warning, which says to name it.
  Each instruction set says which operand kinds name places (`places` in
  the contract); a constant distance past a name (`absolute(table +
  STEP)`) is no warning.
- **`@inline`** marks a function that is laid out where it is called, as a
  macro is. Its parameters are values known when building (numbers,
  constants, names, labels), not arguments at run time. Each expansion has
  its own labels. It may not call itself, has no address, and cannot be
  placed, jumped to or named in the map. It is for the machine level: at the
  portable level "inline" would mean inlining typed arguments, which is a
  decision of its own. A parameter written with an addend (`v + 4`) or a
  part (`low(v)`) takes them onto its argument; a part needs a name.
  Arguments are read as a call's are, so they are numbers, names and their
  arithmetic, not registers or labels. Each copy's labels are named
  `label@n`.
- **`@env_if(condition)`** keeps a function only when the condition holds.
  "env" is the build's execution environment: the project's `settings`, with
  the values a build is given laid over them. A setting is declared in the
  project with its default, so there is no `defined()`. A statement kept or
  dropped is a call to an `@inline @env_if(...)` function, which comes to
  nothing when dropped. A call to a function that is not inline and was
  dropped is an error. A plain `if` stays what it is in portable code: a
  test at run time. A setting is written `env.name`. The condition is
  worked out when the project is read, on the project's own settings; a
  build given another value for a setting an `env_if` read is refused, so
  that what was built is never out of step with what was chosen. Working
  the choice out again for each build is left until it is needed.

### Modules and imports

**Decided (2026-12-16, by the author), and built.** A file is a module,
and a name of another module is reached only through an import:

- `import nes.apu_tables` finds and reads that module, and its names are
  written `nes.apu_tables.PITCH_LO`. `from nes.apu_tables import PITCH_LO`
  names one, and `as` renames either. `import *` is an error.
- **Relative imports** are as Python's: `from . import tables`, `from
  ..shared import voices`. They are counted from the importing module's
  folder, and one that goes above its source root is an error.
- **A name of another module that is not imported is an error.** Nothing
  reaches across.
- **An import says what a module uses; it runs nothing.** Two modules may
  import each other, as code refers both ways, and order does not matter.
- **The map is a module too.** A namespace of the map (`main`) is imported
  as a file is: `from main import first`. A namespace of the map and a
  module of one name is an error. A name in the map with no namespace is the
  game's own and is reached from every module with no import, as Python's
  builtins are (the implementer's choice, to be confirmed).
- A function of the map whose action is `replace` names its body, as no
  body shares its full name any more.
- A module's name comes from its path, so the parser is given it, as it is
  given the main processor.
- A module may not take one of the language's own words (`UInt16`,
  `load`, `store`, `address_of` and the rest) as a name, by a function or an
  import, as a call of it could mean either. `as` gives it another.
- After imports are read, every reference is written as its full name
  (`glorp.modules`), so nothing later knows of imports. A decoded function
  is printed with an import of each namespace of the map it names.

### Types

Every type name starts with a capital (decided 2026-12-18), so that a type
used raw reads as a type and not as a function. The lower case spellings
(`u8`, `bool`, `u16f8`, `load_u16`, `store_u16`) are refused by the parser,
and the error says what to write. `load` and `store` take their type as the
first argument, raw: `load(UInt16, address)`, `store(UInt16, address, value)`.

| Type | Is | When |
|---|---|---|
| `UInt8`, `Int8`, `UInt16`, `Int16`, `UInt32`, `Int32` | integers of stated width | built |
| `Bool` | true or false: `True`, `False`; one byte, 0 or 1, where it is kept | built for constants: `True` and `False` are 1 and 0 anywhere, as in Python |
| `Str` | text. Where it is written into data it says its encoding, ASCII when not said; a terminator is written, never added | built for constants: it goes only in data of a text format. An untyped constant of text is a `Str` |
| `Char` | a `Str` of one character, whose byte is its encoding's | built for constants: a `UInt8` where a number goes |
| fixed point | a stated width and a stated count of fraction bits | built for constants: where used, a constant is its bits, a number of the type it is held in |
| `Float32`, `Float64` | for working out constants only: no target has floating point at run time, and a conversion to an integer or fixed type is written | when needed |

A fixed-point type is written as its width and its fraction bits:
`UFixed16F8` is unsigned, 16 bits, of which 8 are fraction (**decided** by the
author, 2026-12-16, and built). A literal (`1.5`) has to be
exact in its type, or be converted with the rounding said (rounding is not
built). A number with a fraction is written only in a constant, a variable's
start value, or where it meets a fixed point local. A constant of it needs
a fixed-point type; it has `+` and `-`, and other constants are their exact
values in it. `RATE:UFixed16F8 = 1.5` is `0x180` where it is used. Adding, subtracting and comparing two of one type are the
integer instructions. Another type is a written conversion. Multiplying and
dividing are named calls, as for integers.

### Structs

A class is a module-level definition, `class Name:` or `class Name(Parent):`
(`struct` was folded into it, 2026-12-19; "struct" below means a class),
with an optional doc comment first and then fields, `name:type` with an
optional `= value` and an optional doc comment right after. Fields go in the
order written, each after the one before, and the struct is the sum of their
sizes. A field's type is an integer, `Bool`, `Char` or fixed-point type, or
`Pad(bytes)`: bytes that hold nothing, which a child may put its own fields
in.

- A child starts after the whole of its parent and appends its fields.
- `@pack_into(pad)` on a field puts it in a pad of a parent, in the first
  free stretch it fits; `@pack_into(pad, offset)` puts it that many bytes in
  from where the pad was written. The size never changes. What is left of a
  pad stays a pad of the same name.
- `@reserved` on a `Pad` stops anything being packed into it.
- `@size(bytes)` on a struct is checked, never set.
- A length, offset, size or value is worked out of numbers and constants.

Built in `lexparse` (the tree, text and printer) and `glorp.structs` (the
layout); see `language-todo.md`, "What is left", for what is not built.

## The verifier

Run between passes. Each rule is an error that names the node and its origin.

1. A function has one isa at machine level.
2. Every label is defined once, and every local branch finds its label.
3. Operand kinds and widths are ones the registry has.
4. A written width agrees with the decoding state that reaches it.
5. Every path to a join agrees on that state, or an annotation states it.
6. Delay slots are filled, nothing branches into one unless marked, and no
   hazard rule is broken, except as the user's copy already does (design.md,
   "Hazards").
7. Before encoding, every reference is bound to something that will exist:
   a declared segment, or a unit that is itself emittable (see design.md,
   "When a missing function is a problem").
8. No node holding a game's bytes reaches a file meant for sharing.

The nodes already hold to rule 1 as they are built, the registry to rule 3
as it encodes, and layout to the hazards of rule 6 and to rule 7 as far as a
name having an address. The verifier as a pass is not built.

## How to know it works

In the order they can be reached:

1. Parse, print and parse again gives an equal tree. (Built, and tested in
   `tests/glorp/lexparse`.)
2. For every registered opcode, decode, print, parse and encode gives
   identical bytes, including fields the processor ignores. (Built, for
   MIPS I and the 65816, and tested in `tests/glorp/isa`.)
3. A function decoded and rebuilt at its own address is byte-identical.
   (Built, and tested for MIPS I in `tests/glorp/layout_test.py` and for
   the 65816 in `tests/glorp/snes`.)
4. The same function at another address differs only in its references.
   (Tested for what layout moves: labels and names. Repointing is M6.)
5. A lowered body does what the portable body means: its result, each
   access and call in order, and the registers it has to keep. (Built, for
   MIPS I and the 65816, against a reference that uses none of glorp, on
   traces and not on a console or an emulator: `tests/glorp/portable`.)
6. A translated instruction, run from many starting states, matches a model
   of the source processor (the method `snesai`'s tests already use).
7. A recorded run is compared on known memory, as a diagnostic. Timing is
   an aim, so drift is reported and explained, and is not by itself a
   failure.
