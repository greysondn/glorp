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

A pass that replaces an instruction, and does not only drop one, builds a new `ASTInstruction` and copies the old one's `annotations` onto it. `_moved` in the same file does that.

Call the new pass in the loop in `tidied`, after the last pass there, and add a line to the docstring at the top of `tidy.py`, which lists what the module does.

## Test it

Add a test to `tests/glorp/portable/w65816_lowering_test.py`, which has `lowered` and `printed` to lower a source text and read the result.

```powershell
pipenv run invoke test
```

The whole suite has to pass with the pass on. The random programs in that test file compare what the lowered code does with what the source means, on a model of the 65816.
