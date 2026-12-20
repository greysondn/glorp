---
description: Change how portable code becomes a processor's instructions.
---

# Add a lowering rule

Lowering turns a checked portable body into machine-level code. Its rules are Python in glorp's source. There is no plugin, registry or rule file for them, so you edit the source of a checkout. [Change glorp](change.md) sets one up, and [Lowering](../internals/lowering.md) says what the compilers do now.

A lowering rule belongs to a processor, not to a platform. Every platform that uses the 65816 gets the same 65816 lowering.

## Find the file

| To change how this is lowered | Edit |
|---|---|
| a value or an expression, on the 65816 | `src/glorp/isa/w65816/expressions.py` |
| the instructions for an operator, word by word | `src/glorp/isa/w65816/operations.py` |
| a statement, a call convention, the start and end of a body | `src/glorp/isa/w65816/compiler.py` |
| a value or an expression, on MIPS I | `src/glorp/isa/mips_i/expressions.py` |
| a statement or a body, on MIPS I | `src/glorp/isa/mips_i/compiler.py` |
| loops, `and` and `or`, for both | `src/glorp/portable/lowering.py` |
| values known before either compiler runs | `src/glorp/portable/folding.py` |

A new construct in the portable level also needs the checker, `src/glorp/portable/checker.py`, to accept it and give it a type.

## Test it

Add a test to `tests/glorp/portable/w65816_lowering_test.py`, which has `lowered` and `printed` to lower a source text and read the result. For MIPS I, the tests are beside it.

```powershell
pipenv run invoke test
```

The 65816 file also runs random programs on a model of the processor and compares each access, call and result with what the source means. A rule that produces wrong code for a program it generates fails there. It does not generate every construct, so test the values yours changes.

## Lowering for a new processor or platform

A new platform on a processor that already lowers needs no lowering rules. It is a class that satisfies `Platform` in `glorp.contract`, with that processor as its `instruction_set`, added to `PLATFORMS` in `src/glorp/cli.py`. That dictionary is edited in the source. Some features refuse every processor but the 65816, among them `copy_to`, moving a function, sites and the coverage gate.

A new processor is a package under `src/glorp/isa/` that satisfies `InstructionSet` in `glorp.contract`. Its `lower` method takes the checked body and returns a new machine-level function, so the package brings its own compiler. `glorp.isa.mips_i` and `glorp.isa.w65816` are the two to read. [What a processor says](../internals/processor-contract.md) lists the rest of what the package has to answer.

## Translation rules are something else

[Translation](../internals/translation.md) turns machine code into machine code and never goes through the portable level. A `Translator` takes its rules as a list from its caller. Lowering takes no such list.
