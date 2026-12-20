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

## Example: multiply by 0

The 65816 has no multiply instruction, so a multiplication that shifts and adds do not cover becomes a loop. `x * 0` is one of those, and counts 16 times round a loop to arrive at 0.

In `src/glorp/isa/w65816/expressions.py`, `_simplified` rewrites an operation as a cheaper one before it is lowered. A multiplication by 0 can become a mask of no bits. The other value is still read, which matters when it is hardware.

Change the test on `number.value` from `> 0` to `>= 0`, and give 0 its own branch ahead of the others:

```python
        if (
            (isinstance(number, ASTNumber)) and
            (number.value >= 0) and
            (number.value & (number.value - 1) == 0) and
            (self._checked.types.get(number) == type_)
        ):
            power:int = number.value.bit_length() - 1
            made:tuple[Operator, int]|None = None

            if (number.value == 0):
                # Only the multiplication: a division by 0 is left as it is.
                if (operator == Operator.MULTIPLY):
                    made = (Operator.BIT_AND, 0)
            elif (operator == Operator.MULTIPLY):
                made = (Operator.SHIFT_LEFT, power)
```

The rest of the method stays as it is. Add a sentence to its docstring for the new case.

## Test it

Add a test to `tests/glorp/portable/w65816_lowering_test.py`, which already has `lowered` and `printed`:

```python
def test_a_multiplication_by_nothing_has_no_loop() -> None:
    """
    Check that times 0 is a mask, and does not count round a loop.
    """
    made:str = printed(lowered(
        "def tried(given:UInt16) -> UInt16:\n" +
        "    return given * 0\n"
    ))

    assert ("multiply" not in made)
    assert ("asm.and_(imm16(0))" in made)
```

```powershell
pipenv run invoke test
```

That file also runs random programs on a model of the 65816 and compares each access, call and result with what the source means. A rule that produces wrong code for a program it generates fails there. It does not generate every construct, so test the values yours changes.

## Lowering for a new processor or platform

A new platform on a processor that already lowers needs no lowering rules. It is a class that satisfies `Platform` in `glorp.contract`, with that processor as its `instruction_set`, added to `PLATFORMS` in `src/glorp/cli.py`. That dictionary is edited in the source. Some features refuse every processor but the 65816, among them `copy_to`, moving a function, sites and the coverage gate.

A new processor is a package under `src/glorp/isa/` that satisfies `InstructionSet` in `glorp.contract`. Its `lower` method takes the checked body and returns a new machine-level function, so the package brings its own compiler. `glorp.isa.mips_i` and `glorp.isa.w65816` are the two to read. [What a processor says](../internals/processor-contract.md) lists the rest of what the package has to answer.

## Translation rules are something else

[Translation](../internals/translation.md) turns machine code into machine code and never goes through the portable level. A `Translator` takes its rules as a list from its caller. Lowering takes no such list.
