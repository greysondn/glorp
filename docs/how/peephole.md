---
description: Add a peephole optimization to the code lowered to the 65816.
---

# Add a peephole optimization

A peephole optimization looks at a few neighbouring instructions and writes them a shorter or faster way. In glorp the 65816 has them, in `src/glorp/isa/w65816/tidy.py`. There is no registry of passes: you write a function there and call it from `tidied`, in a checkout of the source ([Change glorp](change.md)).

These passes run on lowered portable bodies only. Code written in `asm` and translated code are not touched. MIPS I has no such pass.

## How a pass works

`tidied` runs each pass over the body again and again until none changes anything. A pass takes a list of lines and returns a list of nodes. Each line has one instruction or label, with its `mnemonic`, its operand `kind` and `number`, the widths `m` and `x` there, and what it `reads` and `writes`. `_alive(lines)` gives, for each line, what may be read after it.

Two rules keep a pass honest:

- Drop or change only what touches registers, flags and the body's own frame. Any other memory may be hardware.
- Ask `_alive` before you lose a result. An instruction that leaves a register as it was may still set a flag that something reads.

A label is a line with no `mnemonic`, so a pattern of two instructions does not match across one.

## Example: two flips that undo each other

`~~x` lowers to `eor #$FFFF` twice, which leaves A as it was. Put the pass beside the others:

```python
def _undone(lines:list[_Line]) -> list[ASTNode]:
    """
    Leave out two flips of A by the same number in a row, which leave A as
    it was, where nothing reads the flags that the second one set.

    Args:
        lines: the lines

    Returns:
        the nodes
    """
    after:list[set] = _alive(lines)
    ret:list[ASTNode] = []
    place:int = 0

    # Step over each pair that undoes itself, and keep every other line.
    while (place < len(lines)):
        first:_Line = lines[place]
        is_pair:bool = False

        if ((first.mnemonic == "eor") and (place + 1 < len(lines))):
            second:_Line = lines[place + 1]
            is_pair = (
                (second.mnemonic == "eor") and
                (first.kind == IMMEDIATE) and
                (second.kind == IMMEDIATE) and
                (first.number is not None) and
                (first.number == second.number) and
                (first.m == second.m) and
                (not (after[place + 1] & {"p.n", "p.z"}))
            )

        if (is_pair):
            place += 2
        else:
            ret.append(first.node)
            place += 1

    return ret
```

Then call it in the loop in `tidied`, after the last pass there:

```python
        ret = _joined(_lines(ret))
        ret = _undone(_lines(ret))
```

The docstring at the top of `tidy.py` lists what the module does, so add a line to it.

This removes the pair for a `UInt16`. A `UInt8` is masked between the two flips, so they are not neighbours and both stay.

A pass that replaces an instruction, and does not only drop one, builds a new `ASTInstruction` and copies the old one's `annotations` onto it. `_moved` in the same file does that.

## Test it

Add a test to `tests/glorp/portable/w65816_lowering_test.py`:

```python
def test_two_flips_that_undo_each_other_are_left_out() -> None:
    """
    Check that a not of a not writes neither flip of the accumulator.
    """
    made:str = printed(lowered(
        "def tried(given:UInt16) -> UInt16:\n" +
        "    return ~~given\n"
    ))

    assert ("eor" not in made)
```

```powershell
pipenv run invoke test
```

The whole suite has to pass with the pass on. The random programs in that test file compare what the lowered code does with what the source means, on a model of the 65816.
