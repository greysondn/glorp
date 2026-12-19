"""
Tidies the 65816 code that lowering writes.

Lowering walks a tree and gives each value it works out a slot on the stack,
so it copies from slot to slot and never looks past one instruction. This
looks across them, and does three things until nothing changes:

- reads a value from where it first was, rather than from a copy of it, and
  leaves out a load or a store of what is already there;
- leaves out what writes only what nothing reads: a register, a flag, or
  bytes of the frame;
- joins the switches between a byte and a word of accumulator.

Only registers, flags and the body's own frame are touched. A read or write
of anything else is left as written, as it may be hardware, and so is what
is in a part of the frame whose address was taken.
"""

from collections.abc import Collection
from typing import Any

from glorp.isa.w65816 import (
    effects,
    registers,
    state as states,
)
from glorp.isa.w65816.definitions import (
    ACCUMULATOR,
    IMMEDIATE,
)
from glorp.isa.w65816.emitter import (
    BYTE_MASK,
    LOWERED_FROM,
    ORIGIN,
)
from glorp import branches
from glorp.lexparse.ast import (
    ASTBranch,
    ASTGoto,
    ASTInstruction,
    ASTLabel,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTRegister,
)

STACK:str = "stack"
"""
The operand kind that is a distance from the stack pointer.
"""

BY_WIDTH:frozenset[str] = frozenset((
    "lda", "sta", "adc", "sbc", "and", "ora", "eor", "cmp", "pha", "asl",
    "lsr", "rol", "ror", "inc", "dec", "txa", "tya",
))
"""
The mnemonics that use only A's low byte when it is a byte wide.
"""

OF_X:frozenset[str] = frozenset(("ldx", "ldy", "stx", "sty", "cpx", "cpy"))
"""
The mnemonics whose memory is as wide as the index registers.
"""

FROM_SLOT:frozenset[str] = frozenset((
    "lda", "adc", "sbc", "and", "ora", "eor", "cmp",
))
"""
The mnemonics that may take their value from elsewhere that holds it.
"""

REMOVABLE:frozenset[str] = FROM_SLOT | frozenset((
    "sta", "tax", "txa", "tsc", "clc", "sec",
))
"""
What may be left out when nothing reads what it writes.
"""

UNCONDITIONAL:frozenset[str] = frozenset(("bra", "brl", "jmp"))
"""
The jumps that are never passed.
"""

SETS_FLAGS_FROM_A:frozenset[str] = frozenset((
    "lda", "and", "ora", "eor", "pla",
))
"""
The instructions that leave A's zero and negative flags as a compare of A
with 0 would, and set nothing else that a compare would.
"""

CALLS:frozenset[str] = frozenset(("jsr", "jsl"))
"""
The calls, which come back with the stack as it was.
"""

TRACKED:frozenset[str] = frozenset(("p.n", "p.v", "p.z", "p.c", "x", "y"))
"""
What liveness follows besides A's two bytes and the frame's.
"""


class _Line:
    """
    One node, with what is known where it is.
    """

    def __init__(self, node:ASTNode) -> None:
        """
        Read a node.

        Args:
            node: an instruction or a label
        """
        self.node:ASTNode = node
        self.mnemonic:str|None = None
        self.kind:str|None = None
        self.number:int|None = None
        self.target:str|None = None
        self.label:str|None = None
        self.m:int = 0
        self.x:int = 0

        # The bytes of the frame it names, however much is pushed by then.
        self.slot:int|None = None
        self.size:int = 0
        self.reads:set = set()
        self.writes:set = set()

        if (isinstance(node, ASTLabel)):
            self.label = node.name
        else:
            self.mnemonic = node.mnemonic
            self._operand(node)

    def _operand(self, node:ASTInstruction) -> None:
        """
        Read an instruction's operand.

        Args:
            node: the instruction
        """
        for operand in node.operands:
            if (not isinstance(operand, ASTOperand)):
                self.kind = ACCUMULATOR
            elif (operand.kind == "relative"):
                self.kind = operand.kind
                self.target = operand.values[0].name
            else:
                self.kind = operand.kind

                if (isinstance(operand.values[0], ASTNumber)):
                    self.number = operand.values[0].value

def _lines(nodes:list[ASTNode]) -> list[_Line]:
    """
    Read a run of nodes, with the widths and what each reads and writes.

    Args:
        nodes: instructions and labels, which start with both registers wide

    Returns:
        the lines
    """
    ret:list[_Line] = []
    widths:dict[str, int] = {"m": 0, "x": 0}
    pushed:int = 0

    for node in nodes:
        line:_Line = _Line(node)

        line.m = widths["m"]
        line.x = widths["x"]
        ret.append(line)

        if ((line.mnemonic is None) or (line.mnemonic == states.ASSUME)):
            # A label, or a word about what is so, which does nothing.
            continue

        if (line.mnemonic in ("rep", "sep")):
            for name, bit in (("m", states.M_BIT), ("x", states.X_BIT)):
                if (line.number & bit):
                    widths[name] = int(line.mnemonic == "sep")

        used = effects.effects_of(
            line.mnemonic,
            line.kind,
            line.number,
            states.State(m=line.m, x=line.x),
        )
        width:int = line.x if (line.mnemonic in OF_X) else line.m

        if (line.kind == STACK):
            line.slot = line.number - pushed
            line.size = 2 - width

        _uses(line, used)

        if (line.mnemonic not in CALLS):
            pushed += used.stack or 0

    return ret

def _uses(line:_Line, used) -> None:
    """
    Say what a line reads and writes, of what liveness follows.

    Args:
        line: the line
        used: its effects
    """
    low:bool = ((line.m == 1) and (line.mnemonic in BY_WIDTH))
    halves:tuple[str, ...] = ("a.l",) if (low) else ("a.l", "a.h")

    for names, into in (
        (used.reads, line.reads),
        (used.writes, line.writes),
    ):
        into.update(names & TRACKED)

        if ("a" in names):
            into.update(halves)

    if (line.slot is not None):
        held:range = range(line.slot, line.slot + line.size)

        if (used.reads_memory):
            line.reads.update(held)

        if (used.writes_memory):
            line.writes.update(held)

    if (line.mnemonic in CALLS):
        # The arguments are in them, and a callee may leave any as it was.
        line.reads.update(("a.l", "a.h", "x", "y"))
        line.writes.clear()

def _alive(lines:list[_Line]) -> list[set]:
    """
    Say what is read after each line, before it is written again.

    Args:
        lines: the lines

    Returns:
        for each line, what is still wanted once it is done
    """
    labels:dict[str, int] = {
        line.label: place
        for place, line in enumerate(lines) if (line.label is not None)
    }
    before:list[set] = [set() for _ in lines]
    after:list[set] = [set() for _ in lines]
    changed:bool = True

    while (changed):
        changed = False

        for place in range(len(lines) - 1, -1, -1):
            line:_Line = lines[place]
            wanted:set = set()

            if (
                (line.mnemonic not in UNCONDITIONAL) and
                (place + 1 < len(lines))
            ):
                wanted |= before[place + 1]

            if (line.target in labels):
                wanted |= before[labels[line.target]]

            after[place] = wanted
            needed:set = (wanted - line.writes) | line.reads

            if (needed != before[place]):
                before[place] = needed
                changed = True

    return after

def _with_operand(
    line:_Line,
    symbol:tuple|None,
    slot:int|None,
    mnemonic:str|None=None,
) -> ASTNode:
    """
    Write an instruction again with its value taken from elsewhere.

    Args:
        line: the instruction
        symbol: what it reads, where that is a number to write in it
        slot: where it is to read from otherwise
        mnemonic: the new one, or None for the same

    Returns:
        the new instruction
    """
    operand:ASTOperand|None = None

    if (slot is None):
        width:int = 8 * (2 - line.m)
        number:int = symbol[1] & ((1 << width) - 1)
        operand = ASTOperand(IMMEDIATE, [ASTNumber(number)], width)
    else:
        # What is pushed moves it as far as it moved the one it replaces.
        operand = ASTOperand(
            STACK, [ASTNumber(slot + line.number - line.slot)],
        )

    ret:ASTInstruction = ASTInstruction(
        line.node.isa, mnemonic or line.mnemonic, [operand],
    )
    ret.annotations.update(line.node.annotations)

    return ret

def _forwarded(lines:list[_Line], private:Collection[int]) -> list[ASTNode]:
    """
    Take each value from where it first was, and leave out a load or a store
    of what is there already. It knows only what a run of instructions that
    nothing jumps into has done.

    Args:
        lines: the lines
        private: the bytes of the frame that only instructions that name
                 them reach

    Returns:
        the nodes
    """
    after:list[set] = _alive(lines)
    ret:list[ASTNode] = []

    # What A and each word of the frame hold, and where each was first.
    held:dict = {}
    first:dict[tuple, int] = {}

    gone_to:dict[str, int] = {}

    for line in lines:
        if (line.target is not None):
            gone_to[line.target] = gone_to.get(line.target, 0) + 1

    # What was held at each branch, for the label it goes to.
    at_branch:dict[str, tuple[dict, dict]] = {}
    was_jump:bool = False


    for place, line in enumerate(lines):
        node:ASTNode = line.node

        if (
            ((line.label is not None) and (line.label in gone_to)) or
            (line.mnemonic in UNCONDITIONAL)
        ):
            held.clear()
            first.clear()

            if (
                was_jump and
                (line.label is not None) and
                (gone_to[line.label] == 1) and
                (line.label in at_branch)
            ):
                # The one way in is the branch before, as the code before
                # the label never gets there.
                held.update(at_branch[line.label][0])
                first.update(at_branch[line.label][1])

            was_jump = (line.mnemonic in UNCONDITIONAL) or (
                was_jump and (line.label is not None)
            )
            ret.append(node)
            continue

        was_jump = False

        if (line.target is not None):
            at_branch[line.target] = (dict(held), dict(first))

        if (line.label is not None):
            # Nothing jumps here, so what is held is held.
            ret.append(node)
            continue

        is_own:bool = (
            (line.slot is not None) and
            (line.slot in private) and
            (line.slot + line.size - 1 in private)
        )
        symbol:tuple|None = None

        if (line.kind == IMMEDIATE):
            if (line.number is not None):
                symbol = ("c", line.number)
        elif (is_own):
            symbol = held.get(line.slot)

        byte:int|None = None

        if (line.m == 1):
            byte = _byte_of(held, line, is_own)

            if (
                (line.mnemonic in FROM_SLOT) and
                is_own and
                (byte is not None)
            ):
                symbol = ("c", byte)

        if (
            (line.mnemonic == "and") and
            (symbol == ("c", BYTE_MASK)) and
            (line.m == 0) and
            (held.get("low") is not None)
        ):
            # The byte that is kept is known, so the whole of A is.
            symbol = ("c", held["low"])
            node = _with_operand(line, symbol, None, "lda")
            held["a"] = symbol
            ret.append(node)
            continue

        if ((line.mnemonic in FROM_SLOT) and (is_own)):
            if ((symbol is not None) and (symbol[0] == "c")):
                node = _with_operand(line, symbol, None)
            elif (symbol is not None):
                origin:int|None = first.get(symbol)

                if (
                    (origin is not None) and
                    (origin != line.slot) and
                    (held.get(origin) == symbol)
                ):
                    node = _with_operand(line, None, origin)
            elif (line.m == 0):
                symbol = ("v", place)
                held[line.slot] = symbol
                first[symbol] = line.slot
            else:
                # A byte of it says nothing of the word.
                pass

        is_left_out:bool = False

        if ((line.mnemonic == "lda") and (line.m == 0)):
            is_left_out = (
                (symbol is not None) and
                (held.get("a") == symbol) and
                (not (after[place] & {"p.n", "p.z"}))
            )

            if (symbol is None):
                symbol = ("v", place)

            held["a"] = symbol
        elif ((line.mnemonic == "sta") and (is_own) and (line.m == 0)):
            symbol = held.get("a", ("v", place))
            held["a"] = symbol
            is_left_out = (held.get(line.slot) == symbol)

            if (not is_left_out):
                _forget(held, line)
                held[line.slot] = symbol
                first.setdefault(symbol, line.slot)

                if (held.get(first[symbol]) != symbol):
                    first[symbol] = line.slot
        else:
            if (line.writes & {"a.l", "a.h"}) or (line.mnemonic in CALLS):
                held.pop("a", None)

            if ((line.slot is not None) and (line.writes - TRACKED)):
                _forget(held, line)

        _keep_bytes(held, line, symbol, byte, is_own)

        if (not is_left_out):
            ret.append(node)

    return ret

def _byte_of(held:dict, line:_Line, is_own:bool) -> int|None:
    """
    Say what byte a line reads, when A is a byte wide and it is known.

    Args:
        held: what each place holds
        line: the line
        is_own: whether it names the body's own bytes

    Returns:
        the byte, or None
    """
    ret:int|None = None

    if ((line.kind == IMMEDIATE) and (line.number is not None)):
        ret = line.number & BYTE_MASK
    elif (is_own):
        ret = held.get(("byte", line.slot))
    else:
        # Nothing is said of what is elsewhere.
        pass

    return ret

def _keep_bytes(
    held:dict,
    line:_Line,
    symbol:tuple|None,
    byte:int|None,
    is_own:bool,
) -> None:
    """
    Keep which bytes are known numbers once a line is done: A's low one, and
    those of the frame written from it.

    Args:
        held: what each place holds, which is changed
        line: the line
        symbol: what A or the operand holds, where that is known
        byte: the byte the line reads when A is a byte wide
        is_own: whether it names the body's own bytes
    """
    if ((line.mnemonic == "lda") and (line.m == 1)):
        held["low"] = byte
    elif (line.mnemonic == "lda"):
        is_number:bool = ((symbol is not None) and (symbol[0] == "c"))
        held["low"] = (symbol[1] & BYTE_MASK) if (is_number) else None
    elif (line.writes & {"a.l", "a.h"}) or (line.mnemonic in CALLS):
        held["low"] = None
    elif ((line.mnemonic == "sta") and (is_own) and (line.m == 1)):
        held[("byte", line.slot)] = held.get("low")
    else:
        # Neither A nor a byte that is kept changes.
        pass

def _forget(held:dict, line:_Line) -> None:
    """
    Drop what was known of the words that a line writes over.

    Args:
        held: what each place holds
        line: the line, which writes to the frame
    """
    for slot in range(line.slot - 1, line.slot + line.size):
        held.pop(slot, None)

    for slot in range(line.slot, line.slot + line.size):
        held.pop(("byte", slot), None)

def _used(lines:list[_Line], private:Collection[int]) -> list[ASTNode]:
    """
    Leave out what writes only what nothing reads.

    Args:
        lines: the lines
        private: the bytes of the frame that only instructions that name
                 them reach

    Returns:
        the nodes
    """
    after:list[set] = _alive(lines)
    ret:list[ASTNode] = []

    for place, line in enumerate(lines):
        is_dead:bool = (
            (line.mnemonic in REMOVABLE) and
            # A read of anything but the frame is seen from outside.
            (line.kind in (None, ACCUMULATOR, IMMEDIATE, STACK)) and
            (not (line.writes & after[place])) and
            (all(
                (byte in private)
                for byte in line.writes if (isinstance(byte, int))
            ))
        )

        if (not is_dead):
            is_dead = _repeats_flags(lines, place, after[place])

        if (not is_dead):
            ret.append(line.node)

    return ret

def _repeats_flags(lines:list[_Line], place:int, wanted:set) -> bool:
    """
    Say whether a compare with 0 only sets again what the instruction before
    it set: its zero and its negative, from the same value in A.

    Args:
        lines: the lines
        place: which one
        wanted: what is read after it

    Returns:
        whether it can be left out
    """
    line:_Line = lines[place]
    ret:bool = False

    if (
        (line.mnemonic == "cmp") and
        (line.kind == IMMEDIATE) and
        (line.number == 0) and
        (place > 0) and
        # A compare also sets the carry, so nothing may read it.
        ("p.c" not in wanted)
    ):
        before:_Line = lines[place - 1]
        ret = (
            (before.mnemonic in SETS_FLAGS_FROM_A) and
            (before.label is None) and
            (before.m == line.m)
        )

    return ret

def _stepped(lines:list[_Line]) -> list[ASTNode]:
    """
    Write a load and an add of 1, or a subtract of 1, as the load and an
    increment or a decrement of A, where nothing reads the carry or the
    overflow that the add or the subtract set.

    Args:
        lines: the lines

    Returns:
        the nodes
    """
    after:list[set] = _alive(lines)
    ret:list[ASTNode] = []
    place:int = 0

    while (place < len(lines)):
        step:str|None = None

        if (place + 2 < len(lines)):
            step = _step_at(lines, place, after[place + 2])

        if (step is None):
            ret.append(lines[place].node)
            place += 1
        else:
            made:ASTInstruction = ASTInstruction(
                lines[place].node.isa,
                step,
                [ASTRegister(ACCUMULATOR)],
            )
            made.annotations.update(lines[place + 2].node.annotations)
            ret.append(
                lines[place + 1].node
                if (lines[place].mnemonic in ("clc", "sec"))
                else lines[place].node
            )
            ret.append(made)
            place += 3

    return ret

def _step_at(lines:list[_Line], place:int, wanted:set) -> str|None:
    """
    Say whether three lines are a load and a step of 1, and which.

    Args:
        lines: the lines
        place: where the first is
        wanted: what is read after the third

    Returns:
        inc or dec for the step, or None where it is not one
    """
    ret:str|None = None
    steps:dict[tuple[str, str], str] = {
        ("clc", "adc"): "inc",
        ("sec", "sbc"): "dec",
    }
    shapes:tuple[tuple[int, int], ...] = ((0, 1), (1, 0))
    last:_Line = lines[place + 2]

    for carry, load in shapes:
        flag:_Line = lines[place + carry]
        middle:_Line = lines[place + load]

        if (
            ((flag.mnemonic, last.mnemonic) in steps) and
            (middle.mnemonic == "lda") and
            (last.kind == IMMEDIATE) and
            (last.number == 1) and
            (flag.m == last.m) and
            (middle.m == last.m) and
            (not (wanted & {"p.c", "p.v"}))
        ):
            ret = steps[(flag.mnemonic, last.mnemonic)]

    return ret

def _joined(lines:list[_Line]) -> list[ASTNode]:
    """
    Leave out a switch of A's width that the next instruction switches back.

    Args:
        lines: the lines

    Returns:
        the nodes
    """
    kept:list[_Line] = []

    for line in lines:
        last:_Line|None = kept[-1] if (kept) else None

        if (
            (last is not None) and
            (line.mnemonic in ("rep", "sep")) and
            (last.mnemonic in ("rep", "sep")) and
            (line.mnemonic != last.mnemonic) and
            (line.number == states.M_BIT) and
            (last.number == states.M_BIT) and
            # The first of the two changed it, so both can go.
            (last.m != int(last.mnemonic == "sep"))
        ):
            kept.pop()
        else:
            kept.append(line)

    ret:list[ASTNode] = [line.node for line in kept]

    return ret

def _again(line:_Line, known:registers.Known) -> bool:
    """
    Say whether an instruction sets again what is known to be so.

    Args:
        line: the instruction
        known: what is known of the registers before it

    Returns:
        whether it changes nothing but the flags a load sets
    """
    ret:bool = False

    if (line.mnemonic == "clc"):
        ret = (known.carry == 0)
    elif (line.mnemonic == "sec"):
        ret = (known.carry == 1)
    elif (
        (line.mnemonic in ("lda", "ldx", "ldy")) and
        (line.kind == IMMEDIATE) and
        (line.number is not None)
    ):
        register:str = line.mnemonic[2]
        wide:bool = ((line.m if (register == "a") else line.x) == 0)
        mask:int = 0xFFFF if (wide) else 0xFF

        ret = (
            registers.value_of(known, register, wide) == (line.number & mask)
        )

    return ret


def _zero_store(line:_Line, known:registers.Known) -> ASTNode|None:
    """
    Write a store of a register that holds 0 as a store of zero.

    Args:
        line: the instruction
        known: what is known of the registers before it

    Returns:
        the instruction, or None where it is not a store of zero
    """
    ret:ASTNode|None = None
    register:str|None = {"sta": "a", "stx": "x", "sty": "y"}.get(
        line.mnemonic,
    )

    if (
        (register is not None) and
        (line.kind in registers.WRITES_ZERO) and
        # stz is as wide as A is, and a store of X or Y is as wide as they.
        ((register == "a") or (line.m == line.x)) and
        (registers.value_of(known, register, line.m == 0) == 0)
    ):
        ret = ASTInstruction(line.node.isa, "stz", line.node.operands)
        ret.annotations.update(line.node.annotations)

    return ret


def _moved(line:_Line, known:registers.Known) -> ASTNode|None:
    """
    Write a load of a number as a transfer, where a register holds it.

    Args:
        line: the instruction
        known: what is known of the registers before it

    Returns:
        the transfer, or None where there is no such register
    """
    ret:ASTNode|None = None

    if (
        (line.mnemonic in ("lda", "ldx", "ldy")) and
        (line.kind == IMMEDIATE) and
        (line.number is not None)
    ):
        mnemonic:str|None = registers.transfer_for(known, line)

        if (mnemonic is not None):
            ret = ASTInstruction(line.node.isa, mnemonic, [])
            ret.annotations.update(line.node.annotations)

    return ret


def _remembered(lines:list[_Line]) -> list[ASTNode]:
    """
    Use what a run of instructions has put in the registers: leave out a
    load of a number or a carry that is so already, write a store of 0 as
    stz, and a load of a number that another register holds as a transfer.

    Args:
        lines: the lines

    Returns:
        the nodes
    """
    after:list[set] = _alive(lines)
    known:registers.Known = registers.NOTHING
    ret:list[ASTNode] = []

    for place, line in enumerate(lines):
        node:ASTNode|None = line.node

        if (line.label is not None):
            known = registers.NOTHING
        elif (line.mnemonic != states.ASSUME):
            # A load also sets the zero and negative flags.
            is_read:bool = bool(after[place] & {"p.n", "p.z"})
            is_load:bool = (line.mnemonic[0] == "l")

            if ((_again(line, known)) and (not (is_load and is_read))):
                node = None
            else:
                node = _zero_store(line, known) or _moved(line, known) or node

            known = registers.after(known, line, effects.effects_of(
                line.mnemonic,
                line.kind,
                line.number,
                states.State(m=line.m, x=line.x),
            ))

        if (node is not None):
            ret.append(node)

    return ret

def _commented(before:list[ASTNode], after:list[ASTNode]) -> None:
    """
    Keep each statement's comment on the first of what is left of it.

    Args:
        before: the nodes as they were
        after: the nodes as they are, whose annotations are added to
    """
    still:set[tuple[int, str]] = {
        (id(node.annotations.get(LOWERED_FROM)), node.annotations[ORIGIN])
        for node in after if (ORIGIN in node.annotations)
    }
    lost:list[tuple[Any, str]] = [
        (node.annotations.get(LOWERED_FROM), node.annotations[ORIGIN])
        for node in before
        if (
            (ORIGIN in node.annotations) and
            ((id(node.annotations.get(LOWERED_FROM)),
              node.annotations[ORIGIN]) not in still)
        )
    ]

    for source, comment in lost:
        for node in after:
            if (
                (node.annotations.get(LOWERED_FROM) is source) and
                (ORIGIN not in node.annotations)
            ):
                node.annotations[ORIGIN] = comment
                break

def tidied(
    nodes:list[ASTNode],
    private:Collection[int],
    saved:Collection[int],
) -> list[ASTNode]:
    """
    Tidy a body's instructions.

    Args:
        nodes: its instructions and labels, from where both registers are
               wide and nothing is pushed, to where the frame is dropped
        private: the bytes of the frame, counted from 1, that only
                 instructions that name them reach
        saved: the bytes above it where A, X and Y are kept, which are read
               once the body is done

    Returns:
        the nodes that do the same
    """
    ret:list[ASTNode] = list(nodes)
    changed:bool = True

    while (changed):
        was:list[ASTNode] = ret

        ret = _forwarded(_lines(ret), set(private) | set(saved))
        ret = _remembered(_lines(ret))
        ret = _used(_lines(ret), private)
        ret = _stepped(_lines(ret))
        ret = _joined(_lines(ret))
        changed = (
            (len(ret) != len(was)) or
            (any((new is not old) for new, old in zip(ret, was)))
        )

    _commented(nodes, ret)

    return ret

def unframed(nodes:list[ASTNode], size:int) -> list[ASTNode]|None:
    """
    Write a tidied body as it is with no frame, where nothing uses its own.

    Args:
        nodes: what tidied gave
        size: the frame's bytes

    Returns:
        the nodes, with what is above the frame reached from that much
        nearer, or None where the frame is used
    """
    lines:list[_Line] = _lines(nodes)
    is_used:bool = any(
        (
            # The stack pointer is read to take an address in the frame.
            (line.mnemonic == "tsc") or
            ((line.slot is not None) and (1 <= line.slot <= size))
        )
        for line in lines
    )
    ret:list[ASTNode]|None = None

    if (not is_used):
        ret = []

        for line in lines:
            node:ASTNode = line.node

            if ((line.slot is not None) and (line.slot > size)):
                node = _with_operand(line, None, line.slot - size)

            ret.append(node)

    return ret

def relaxed(nodes:list[ASTNode]) -> list[ASTNode]:
    """
    Leave the length of each jump to layout: a `brl` is a goto, which is
    the short jump where the label is near, and a branch over a `brl` is
    the opposite branch straight to the label, which layout writes as the
    pair again only where the label is out of its reach.

    Args:
        nodes: a body's instructions and labels, all of it

    Returns:
        the nodes that do the same
    """
    uses:dict[str, int] = {}

    for node in nodes:
        if (isinstance(node, ASTInstruction)):
            for operand in node.operands:
                if (
                    isinstance(operand, ASTOperand) and
                    (operand.kind == "relative") and
                    isinstance(operand.values[0], ASTLabelReference)
                ):
                    name:str = operand.values[0].name
                    uses[name] = uses.get(name, 0) + 1

    ret:list[ASTNode] = []
    place:int = 0

    while (place < len(nodes)):
        node:ASTNode = nodes[place]
        condition:tuple[str, str]|None = None
        far:str|None = None

        if (isinstance(node, ASTInstruction)):
            condition = branches.relative_condition(node)
            far = _long_jump_to(node)

        # Labels that nothing goes to may stand between the two.
        unused:int = place + 1

        while (
            (unused < len(nodes)) and
            isinstance(nodes[unused], ASTLabel) and
            (uses.get(nodes[unused].name, 0) == 0)
        ):
            unused += 1

        over:str|None = None

        if (unused + 1 < len(nodes)):
            over = _long_jump_to(nodes[unused])

        if (
            (condition is not None) and
            (over is not None) and
            isinstance(nodes[unused + 1], ASTLabel) and
            (nodes[unused + 1].name == condition[1]) and
            (uses[condition[1]] == 1)
        ):
            made:ASTNode = ASTBranch(
                branches.inverse_of(condition[0]),
                ASTLabelReference(over),
            )
            made.annotations.update(node.annotations)
            ret.append(made)
            ret.extend(nodes[place + 1:unused])
            place = unused + 2
        elif (far is not None):
            made = ASTGoto(ASTLabelReference(far))
            made.annotations.update(node.annotations)
            ret.append(made)
            place += 1
        else:
            ret.append(node)
            place += 1

    return ret

def _long_jump_to(node:ASTNode) -> str|None:
    """
    Read a `brl` to a label of the body.

    Args:
        node: a node

    Returns:
        the label, or None when it is no such jump
    """
    ret:str|None = None

    if (
        isinstance(node, ASTInstruction) and
        (node.mnemonic == "brl") and
        (len(node.operands) == 1) and
        isinstance(node.operands[0], ASTOperand) and
        isinstance(node.operands[0].values[0], ASTLabelReference) and
        (node.operands[0].values[0].addend == 0)
    ):
        ret = node.operands[0].values[0].name

    return ret
