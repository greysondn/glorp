---
description: goto, conditions, branches and the machine level while.
---

# Branches and loops

## Statements

```mermaid
railroad-ebnf
title "Statement"

statement = simple_statement newline
          | if_statement | while_statement | do_while_statement
          | for_statement | match_statement | constant ;
simple_statement = "pass" | "return" [ expression | text ] | "label" name | "goto" name
          | assignment | declaration | call
          | instruction | register_operation | data ;
```

A statement takes one line, or opens a block. There is no `;` between two statements, and no `if x: y` on one line. A `constant` in a function body is a [table of data](machine-level.md#data).

```mermaid
railroad-ebnf
title "Assignment"

assignment = target [ ":" type ] "=" ( expression | text ) ;
target = dotted_name ( "[" expression "]" ( "." name )* )* | "*" primary ;
```

There is no `+=` or its like, and no `a = b = c` or `a, b = c, d`.

`break` and `continue` are refused. `goto` is accepted.

## Conditions

```mermaid
railroad-ebnf
title "Condition"

condition = "(" test ")" | call | dotted_name ( "[" expression "]" )* ;
test = comparison | "not" term
     | term ( "and" term )+ | term ( "or" term )+
     | machine_test ;
term = "(" test ")" ;
comparison = expression ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) ( expression | text ) ;
```

- A condition is in parentheses. A name, an element, a field or a call may go without, as `if flags.zero:` does.
- Each side of an `and` or an `or` has its own parentheses, and so does what `not` is on, unless that is a name or a call. `and` and `or` do not mix without them.
- Comparisons do not chain.
- In portable code a condition is a comparison, or `and`, `or`, `not` of comparisons. A number is not one: write `!= 0`. `and` and `or` stop early, as in Python.
- A comparison is only a condition. It is not a value that can be assigned.

`machine_test` is under [Machine branches](#machine-branches).

## if

```mermaid
railroad-ebnf
title "If"

if_statement = "if" condition ":" block
               ( "elif" condition ":" block )*
               [ "else" ":" block ] ;
```

## Loops

```mermaid
railroad-ebnf
title "Loops"

while_statement = "while" condition ":" block ;
do_while_statement = "do" "while" condition ":" block ;
for_statement = "for" "(" [ step ] ";" condition ";" [ step ] ")" ":" block ;
step = assignment | call ;
```

A `do while` runs its block once before it tests.

## match

```mermaid
railroad-ebnf
title "Match"

match_statement = "match" subject ":" newline indent case+ dedent ;
subject = "(" expression ")" | dotted_name ( "[" expression "]" )* ;
case = "case" ( "_" | expression ( "," expression )* ) ":" block ;
```

Cases are tried in order, and only the first that holds runs. There is no fall-through. `case _` is last, and needs a case before it. The subject cannot be a call, as it is tested again for each case.

## All of them

```glorp
def steer(a:UInt8) -> UInt8:
    n:UInt8 = 0

    for (i:UInt8 = 0; (i < 4); i = i + 1):
        n = n + a

    while (n > 10):
        n = n - 10

    do while (n < 3):
        n = n + 1

    match (n):
        case 3, 4:
            return 1
        case _:
            return n
```

A `for` is read as its start, then a `while` whose block ends in the step. A `match` is read as `if` and `elif`. Both print back that way.

## label and goto

`label name` marks a place in a function. `goto name` jumps to it, always. It goes to a label of its own function and nowhere else. A condition goes around it.

```glorp
def count_to_five() -> UInt32:
    n:UInt32 = 0
    label again
    n = n + 1

    if (n < 5):
        goto again

    return n
```

In portable code:

- A label is at the top of the body, not inside an `if` or a loop. A `goto` may be anywhere, so it can leave a block.
- A local must have a value on every way to a label where it is read.
- A `goto` is built as the processor's long jump.

In a function of instructions, a `goto` becomes the short jump where the label is in reach and the long one where it is not.

| Processor | Short | Long |
| --- | --- | --- |
| 65816 | `bra` | `brl` |
| SPC700 | `bra` | `jmp` |
| SM83 (Game Boy) | `jr` | `jp` |
| 6502 | | `jmp` |
| MIPS I | | `j`, with the next statement in its delay slot |

The 6502 and SM83 are only read, so their gotos can be decoded but not built.

## Machine branches

A branch on the processor's flags or registers is written as an `if` that holds only a `goto`, with no `else`.

```glorp
def wait_and_count():
    label top

    if (reg.a >= imm8(5)):
        goto top

    if (not flags.carry):
        goto top

    while (reg.a < imm8(5)):
        asm.inc(reg.a)

    if flags.zero:
        goto top
```

```mermaid
railroad-ebnf
title "Machine test"

machine_test = [ "not" ] "flags" "." name
             | "reg" "." name ( "==" | "!=" ) "reg" "." name
             | "reg" "." name ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) operand ;
```

| Test | Is | Processors |
| --- | --- | --- |
| `flags.carry`, `flags.zero`, `flags.negative`, `flags.overflow` | one branch | 65816, 6502, SPC700. The Game Boy has `carry` and `zero` |
| `reg.t1 == reg.zero`, `!=` | one branch, with the next statement in its delay slot | MIPS I |
| `reg.a >= imm8(5)` | a compare, then a branch | 65816 and 6502 (`a`, `x`, `y`), SPC700, Game Boy (`a`) |

- A compare is **unsigned**.
- `>` and `<=` cost a second branch, unless the other side is a number under `0xFF`: then `reg.a > 5` is built as `reg.a >= 6`, and `reg.a <= 5` as `reg.a < 6`. [Why two branches?](../../why/language-code.md#why-do-and-on-a-register-take-two-branches)
- A condition that a processor has no branch for is an error when the function is laid out.
- A branch that does not reach is built as its opposite over a long jump. MIPS I has no long branch.

A `while` with a machine test is a loop with the test at the top, around machine statements. Loops nest.

!!! warning
    Do not give a `do while` a register comparison, as `do while (reg.a < imm8(5)):`. The parser accepts it and drops the comparison, leaving `do while 1`. The loop is then obeyed exactly.

## What decoding gives back

`glorp decode` writes these forms where building them gives the same bytes back.

- A `bra` that reaches, and a `brl` that has to be long, become `goto`. A long jump that could have been short stays an instruction. So does a conditional branch in that position.
- A compare joins the branch **directly after it**. Anything between them, a label included, keeps them apart. Signed branches (`bmi`, `bpl`, `bvs`, `bvc`) are not joined. [Why only directly after?](../../why/language-code.md#why-is-a-compare-joined-only-to-the-branch-right-after-it)
- `>` and `<=` come back as their two branches, and a long branch as its two instructions.
- A top-tested loop becomes `while`. A loop with another way into it or another use of its labels, a bottom-tested loop, and a loop that ends the function stay as instructions.
- The SPC700's `cbne`, `dbnz` and bit branches and the Game Boy's conditional `jp`, `call` and `ret` stay as instructions.

A function whose long jumps are long only because other long jumps push them out can build shorter than its original once decoded.
