---
description: goto, conditions, branches and the machine level while.
---

# Branches and loops

**Decided.**

- **`goto` is an unconditional jump, and it jumps to a label.** No other
  target, no alternative. The condition of a conditional jump sits above it,
  not in it. So `goto` is not blocked by the analysis below, and is built
  (2026-12-18); it is only useful where the jump is unconditional. The platforms'
  own words for the same thing (`jmp`, `bra`, `jp`, `jr`) are what it lowers
  to, short or long form as the distance allows.
- **Proper conditionals come next, by themselves.** They are lifted from and
  lowered to the machine's branches. They differ by machine: a comparison is
  sometimes several instructions, and a branch is often one instruction that
  reads flags an earlier instruction set. So lifting needs an analysis (which
  instruction set the flag the branch reads, and whether anything between could
  change it), a piece to be bitten off alone. (The flow engine proposed in
  [What glorp is for](../../why/purpose.md) may host it; not looked at.)
- **Loop structures follow it:** inferring them and defining the basic ones.
  A loop is a branch back to an earlier label, so it needs conditionals first.

**Built since (2026-12-18): `label` and `goto` among portable statements.**
The author asked why they were refused and said to allow them. Both lower to
each compiler's own jump (`brl` on the 65816, `beq zero,zero` and a filled
slot on MIPS I); a label the body names itself is kept from the names the
lowering makes (`else_1`). **A label is at the top of the body, not inside an
`if` or `while`**, because what is surely assigned on a jump into a block is
not worked out (refused, with that said). A `goto` may be anywhere, so it can
leave a block. What is surely assigned at a label is what holds on every way
in, the fall into it and each goto to it, found by going round until a goto
back changes nothing more. Not done: a label inside a block (needs the
assigned-state to be worked out for a jump into it); the short `bra` for a
portable goto (it uses the long form).

**Conditionals: the first step (built 2026-12-18).** The author chose "a
machine-level if, all branches", with no analysis. A branch is its own node,
`ASTBranch(condition, target)`, written `if flags.zero: goto done`, and it is
one instruction: layout gives the processor's branch for the condition,
and `decoder.lift_jumps` writes one for every branch to a label of the
function, so a decoded function reads and rebuilds the same bytes. A condition
is what the instruction tests and nothing about what set it: a flag
(`flags.carry`, `flags.zero`, `flags.negative`, `flags.overflow`, written
`not flags.zero` when clear) on the 65816, 6502, SPC700 and Game Boy (`jr` on
Z or C), or two registers (`reg.t1 == reg.zero`, `!=`) on MIPS I, whose slot is
the next statement, as for `goto`. An `if` whose condition is one of these
and which holds only a `goto` and no `else` is a branch; registers are no
portable values, so `if reg.a == reg.b:` that holds more is refused. The
processors take it through `branch(condition, label)` and `branch_of(node)`
(contract.py). **Limits:** a branch out of reach is made long (below); a condition
a processor has no branch for (`flags.overflow` on the Game Boy, a flag on MIPS)
is refused when laying out; the 6502 and Game Boy readers only decode, so
their round trip is tested as text; the SPC700's `cbne`, `dbnz` and bit
branches, the 65816's `bra`, and the Game Boy's conditional `jp`, `call` and
`ret` are left as instructions. Lifting a comparison and long branches
followed the same day: see "Conditionals: compare and long" below.

**Conditionals: compare and long (built 2026-12-18).** *Compare and
branch.* `ASTCompareBranch(register, operator, operand, target)` is written
`if reg.a >= imm8(5): goto top` and is two instructions: the processor's
compare, then the branch on what it set. The relations are the four a
compare decides alone, and **unsigned**: `==`, `!=`, `<`, `>=`; `>` and `<=`
are written too and made of those, with nothing for the programmer to do (next
paragraph but one). The 65816 and 6502 compare a, x or y
(`cmp`, `cpx`, `cpy`), the SPC700 `cmp` of a, x or y with an operand, the Game
Boy `cp` of a; on the Game Boy the carry after a compare says *smaller*, so
`<` is `jr c` there (`COMPARE_BORROWS`). MIPS I has no compare of this kind
(its branch compares two registers). The decoder joins a compare to the branch
**directly after it** that reads one of those flags. That is the whole
analysis, on purpose: with nothing between them nothing could change the flag,
and a label between them (something jumping into the branch alone) keeps
them apart; a signed branch (`bmi`, `bpl`, `bvs`, `bvc`) is not joined, as
a compare alone does not decide it. The two are joined only where layout would
give both back exactly. *Long branches.* A branch that does not reach is made
as its opposite stepping over a long jump (`beq +3` then `brl`), the way a
`goto` is made long, so layout settles both together; the lifting does not
rejoin that form, so a decoded long branch stays two instructions. MIPS I
has none (`LONG_BRANCHES` is false). *`>` and `<=`.* A compare has the register on
its left only, so swapping the sides (`a > x` as `x < a`) is not possible: the
other side is an operand, a constant or a place in memory, and would have to be
loaded into a register first, clobbering one. What is done instead: with a
constant one more, `reg.a > 5` is `reg.a >= 6` and `reg.a <= 5` is `reg.a < 6`
(one branch, when the constant is under 0xFF, so one more fits whichever
width); otherwise `>` is the compare, `beq` over a `bcs` to the label, and `<=`
is the compare, then the branch on smaller and the branch on equal, each to the
label. The decoder does not rejoin these into `>` or `<=` (it lifts the single
branch it sees). **Not done:** a compare that is not
directly before its branch (with other instructions between, which means
knowing each one's flag effects and that it does not move the register or the
operand); signed relations (a signed `>` is a different compare of the overflow and
negative flags).

**Conditionals: while (built 2026-12-18).** A loop at the machine level is
`while <test>: <block>`, the test being what a branch or compare and branch
takes (`while reg.a < imm8(5):`, `while not flags.zero:`, `while reg.t1 !=
reg.zero:`), with machine statements in the block, and nesting. It is
`ASTLoop`, a kind of `ASTWhile` that holds a test where the portable while
holds an expression. **Lowered** as the shape a top-tested loop has: a label,
the test's opposite as a branch out (`bcs` for `<`), the block, a `goto` back
and the label that is out, so the branches and the jump are made long where
they have to be. **Lifted** by the decoder, after its branches and compares,
from exactly that shape: a label, then a branch or compare and branch to a
later label, then a block ending in a `goto` to the first label directly
before the label the test goes to. It is not lifted if anything else names the
loop's two labels (a `continue` or a `break` to them), or anything outside
goes to a label inside the block, as the loop would then have more than one
way in; a loop that the other shapes make (a test at the bottom, which jumps
in at the test; a `jmp` that is long though short would reach, which is not
what a goto gives back) stays as instructions. The smallest loop is found
first, so loops nest. **Limits:** the way out is a label, so a loop that ends
the function (its test going to the address past the end) is not seen; a
bottom-tested loop (`do ... while`), which is the form compilers of this
machine's code likeliest write, is the next shape, and it needs its own
statement; a loop gets no counter or for-form.

The author said (2026-12-18) that building out the whole conditional graph is
not wanted yet. Open: how decoded code gets locals, so a lifted condition for
now would name registers and addresses.
