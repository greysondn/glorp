"""
The decoder: turns a function in the user's copy into a tree.

This is step 2 of "Back to the Pythonic form" in docs/internals/raising.md:
every instruction as itself, with labels where the function jumps within itself
and names where something is known. Nothing is guessed. What it makes records
the user's game, so it stays on the user's machine.
"""

import functools
from collections.abc import Mapping
from typing import (
    Any,
    Optional,
)

from glorp import (
    branches,
    flow,
)
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    Operated,
    Reader,
    Read,
)
from glorp.lexparse.ast import (
    ASTData,
    ASTFunctionDef,
    ASTBranch,
    ASTLoop,
    ASTCompareBranch,
    ASTRegisterOperation,
    ASTGoto,
    ASTInstruction,
    ASTLabel,
    ASTLabelReference,
    ASTNode,
    ASTOperand,
    ASTReference,
    ORIGIN,
    SOURCE_ADDRESS,
)

LABEL_START:str = "at_"
"""
How a decoded label's name starts. The rest is where it was found, as a
disassembler shows it.
"""

SOURCE_FORMAT:str = "bytes"
"""
The format data from the user's copy is given.
"""

Decoded = list[tuple[Address, ASTNode]]
"""
list[tuple[where it was, the statement]]
"""


class Decoder:
    """
    Turns functions of one processor in the user's copy into trees.
    """

    def __init__(
        self,
        instruction_set:Reader,
        read_source:Read,
        names:Optional[Mapping[Address, str]]=None,
        elements:Optional[Mapping[Address, tuple[str, int]]]=None,
    ) -> None:
        """
        Make a decoder.

        Args:
            instruction_set: the processor
            read_source: reads the user's own copy
            names: what is known to be where, as source writes names
            elements: where each element of an array is past its start, as
                      the array's name and how many bytes in, which the map
                      says and is not a guess
        """
        self._instruction_set:Reader = instruction_set
        self._read_source:Read = read_source
        self._names:dict[Address, str] = {}
        self._found:AddressRange|None = None
        self._targets:set[Address] = set()
        self._labeled:dict[str, Address] = {}
        self._said:dict[int, Mapping[str, Any]] = {}
        self._known:dict[int, Any] = {}

        self._elements:dict[Address, tuple[str, int]] = dict(elements or {})

        if (names is not None):
            self._names.update(names)

    def decode(
        self,
        name:str,
        found:AddressRange,
        namespace:str="",
        inline_data:Optional[list[AddressRange]]=None,
        said:Optional[Mapping[Address, Mapping[str, Any]]]=None,
    ) -> ASTFunctionDef:
        """
        Decode one function.

        Args:
            name: what to call it
            found: where it is in the user's copy
            namespace: the namespace its entry gives it
            inline_data: runs inside it that are not instructions
            said: the entry_states inside it, the one it starts with
                  among them

        Returns:
            the function, all at the machine level

        Raises:
            LookupError: when it cannot be read, or holds what is neither
                         registered nor annotated as data
            ValueError: when the data or a jump does not fall on the start
                        of a statement
        """
        self._found = found
        self._targets = set()
        self._labeled = {}
        self._said = {}

        if (said is not None):
            for address, facts in said.items():
                if (found.contains(address)):
                    self._said[address.offset] = facts
        data:list[AddressRange] = []

        if (inline_data is not None):
            data = list(inline_data)

        self._check_inside(data)
        code:bytes = self._code_of(found)

        self._known = self._flowed(code, data)

        # The first walk finds what is jumped to, and the second names it.
        self._statements(code, data)
        statements:Decoded = self._statements(
            code,
            self._split_at_targets(data),
        )

        ret:ASTFunctionDef = ASTFunctionDef(
            name,
            namespace=namespace,
            isa=self._instruction_set.name,
        )
        ret.annotations[ORIGIN] = f"from {found}"
        unplaced:set[Address] = set(self._targets)

        for address, node in statements:
            # An assume shares its address with what it is said of.
            if (address in unplaced):
                label:ASTLabel = ASTLabel(_label_at(address))
                label.annotations[SOURCE_ADDRESS] = address
                ret.add_node(label)
                unplaced.discard(address)

            node.annotations[SOURCE_ADDRESS] = address
            ret.add_node(node)

        # A label can only go before a statement.
        if (len(unplaced) > 0):
            places:list[str] = []

            for address in unplaced:
                places.append(str(address))

            raise ValueError(
                f"{name} jumps inside a statement, at " +
                ", ".join(sorted(places))
            )

        return ret

    def _code_of(self, found:AddressRange) -> bytes:
        """
        Read the function's bytes.

        Args:
            found: where it is

        Returns:
            the bytes

        Raises:
            LookupError: when they are not all to be had
        """
        code:bytes|None = self._read_source(found)

        if (code is None):
            raise LookupError(f"{found} of the user's copy cannot be read")

        if (len(code) != found.length):
            raise LookupError(f"Only {len(code)} bytes of {found} were read")

        ret:bytes = code

        return ret

    def _check_inside(self, data:list[AddressRange]) -> None:
        """
        Refuse inline data that is not inside the function.

        Args:
            data: the runs of it

        Raises:
            ValueError: when one is empty, outside or on another
        """
        for number, span in enumerate(data):
            if (
                (span.length == 0) or
                (not self._found.contains(span.start)) or
                (span.end > self._found.end)
            ):
                raise ValueError(f"{span} is not inside {self._found}")

            for other in data[:number]:
                if (span.overlaps(other)):
                    raise ValueError(f"{span} and {other} overlap")

    def _statements(self, code:bytes, data:list[AddressRange]) -> Decoded:
        """
        Walk the function once.

        Args:
            code: its bytes
            data: the runs in it that are not instructions

        Returns:
            each statement and where it was
        """
        ret:Decoded = []
        data_at:dict[int, AddressRange] = {}
        unknown:Any = self._instruction_set.initial_state()
        state:Any = unknown
        done:int = 0

        for span in data:
            data_at[span.start.offset] = span

        while (done < self._found.length):
            here:Address = self._found.start.plus(done)
            node:ASTNode|None = None
            length:int = 0

            state = self._known.get(here.offset, state)
            assumed:ASTInstruction|None = self._assumed_at(here)

            if (assumed is not None):
                ret.append((here, assumed))
                state = self._instruction_set.next_state(assumed, state)

            if (here.offset in data_at):
                run:AddressRange = data_at[here.offset]
                length = run.length
                node = ASTData(
                    SOURCE_FORMAT,
                    length,
                    source=(here.offset, run.end),
                )
            else:
                node, length = self._instruction(code[done:], here, state)
                goes_on, _ = self._instruction_set.following(node)
                state = self._instruction_set.next_state(node, state)

                if (not goes_on):
                    state = unknown

                self._check_clear(here, length, data)

            ret.append((here, node))
            done += length

        return ret

    def _assumed_at(self, here:Address) -> ASTInstruction|None:
        """
        Write what is said of a place, where the text would lose it.

        Args:
            here: the place

        Returns:
            the statement that says it, or None
        """
        ret:ASTInstruction|None = None

        # What a function is entered with comes with its entry.
        if (
            (here != self._found.start) and
            (here.offset in self._said)
        ):
            ret = self._instruction_set.assumed(self._said[here.offset])

        return ret

    def _flowed(
        self,
        code:bytes,
        data:list[AddressRange],
    ) -> dict[int, Any]:
        """
        Find the state that reaches each instruction.

        Args:
            code: the function's bytes
            data: the runs in it that are not instructions

        Returns:
            each one's, by where it is
        """
        start:int = self._found.start.offset
        ret:dict[int, Any] = flow.settled(
            start,
            self._instruction_set.initial_state(self._said.get(start)),
            functools.partial(self._next_places, code, data),
            self._instruction_set.joined_state,
        )

        return ret

    def _next_places(
        self,
        code:bytes,
        data:list[AddressRange],
        offset:int,
        state:Any,
    ) -> list[tuple[int, Any]]:
        """
        Say what is next after what is at one place.

        Args:
            code: the function's bytes
            data: the runs in it that are not instructions
            offset: the place
            state: what reaches it

        Returns:
            each next place, and the state that goes to it
        """
        ret:list[tuple[int, Any]] = []
        done:int = offset - self._found.start.offset

        if ((done >= 0) and (done < self._found.length)):
            here:Address = self._found.start.plus(done)
            after:Any = state
            assumed:ASTInstruction|None = self._assumed_at(here)
            places:list[int] = []

            if (assumed is not None):
                after = self._instruction_set.next_state(assumed, after)

            for span in data:
                if (span.contains(here)):
                    places.append(span.end)

            if (len(places) == 0):
                node, length = self._instruction(code[done:], here, after)
                goes_on, labels = self._instruction_set.following(node)
                after = self._instruction_set.next_state(node, after)

                if (goes_on):
                    places.append(offset + length)

                for label in labels:
                    places.append(self._labeled[label].offset)

            for place in places:
                ret.append((place, after))

        return ret

    def _instruction(
        self,
        code:bytes,
        here:Address,
        state:Any,
    ) -> tuple[ASTNode, int]:
        """
        Decode one instruction.

        Args:
            code: the bytes from it on
            here: where it is
            state: the processor's state there

        Returns:
            its node and length

        Raises:
            LookupError: when it is not registered, with the annotation
                         that would cover it if it is data
        """
        ret:tuple[ASTNode, int]|None = None

        # Only here is it known what a person could do about it.
        try:
            ret = self._instruction_set.decode(
                code,
                here,
                state,
                self._refer,
            )
        except LookupError as error:
            raise LookupError(
                f"{error}. If that is data and not code, annotate it: " +
                f"{{address: {here.offset:#x}, kind: inline_data, " +
                f"length: {self._instruction_set.alignment}}}"
            ) from error

        return ret

    def _check_clear(
        self,
        here:Address,
        length:int,
        data:list[AddressRange],
    ) -> None:
        """
        Refuse an instruction that runs into inline data.

        Args:
            here: where it is
            length: how long it is
            data: the runs of data

        Raises:
            ValueError: when it does
        """
        taken:AddressRange = AddressRange(here, here.offset + length)

        for span in data:
            if (taken.overlaps(span)):
                raise ValueError(
                    f"The data at {span} starts inside the instruction " +
                    f"at {here}"
                )

    def _refer(self, address:Address) -> ASTReference|None:
        """
        Say what to write for an address the function names.

        Args:
            address: the address

        Returns:
            a label if it is inside, a name if one is known, or else None
        """
        ret:ASTReference|None = None

        # Right or absent: an address is never matched to one near it.
        if (self._found.contains(address)):
            label:str = _label_at(address)

            self._targets.add(address)
            self._labeled[label] = address
            ret = ASTLabelReference(label)
        elif (address in self._names):
            ret = ASTReference(self._names[address])
        elif (address in self._elements):
            ret = ASTReference(*self._elements[address])
        else:
            ret = None

        return ret

    def _split_at_targets(
        self,
        data:list[AddressRange],
    ) -> list[AddressRange]:
        """
        Cut data where the function jumps into it, so a label can go there.

        Args:
            data: the runs of it

        Returns:
            the runs, cut
        """
        ret:list[AddressRange] = []

        for span in data:
            cuts:set[int] = {span.start.offset, span.end}

            for target in self._targets:
                if (span.contains(target)):
                    cuts.add(target.offset)

            edges:list[int] = sorted(cuts)

            for start, end in zip(edges[:-1], edges[1:]):
                first:Address = span.start.plus(start - span.start.offset)
                ret.append(AddressRange(first, end))

        return ret

OPERATION_LONGEST:int = 2
"""
The most statements an operation is read from: the carry set, then the
instruction.
"""


def lift_jumps(function:ASTFunctionDef, instruction_set:Reader) -> None:
    """
    Write each unconditional jump to a label of the function as a goto,
    where layout would give back exactly that instruction. It is a step on a
    decoded function and not part of decoding, as what translates a function
    wants its instructions as they are.

    Args:
        function: a decoded function, changed where it stands
        instruction_set: its processor
    """
    labels:dict[str, Address] = {}

    for node in function.body:
        if (
            (isinstance(node, ASTLabel)) and
            (SOURCE_ADDRESS in node.annotations)
        ):
            labels[node.name] = node.annotations[SOURCE_ADDRESS]

    for number, node in enumerate(function.body):
        if (SOURCE_ADDRESS in node.annotations):
            function.body[number] = _lifted(
                node,
                node.annotations[SOURCE_ADDRESS],
                labels,
                instruction_set,
            )

    function.body[:] = _compared(function.body, instruction_set)
    function.body[:] = _operated(function.body, instruction_set)
    function.body[:] = _looped(function.body)


def _looped(body:list[ASTNode]) -> list[ASTNode]:
    """
    Write each loop of exactly the shape layout makes of one as a loop: its
    label, the test that leaves it, the block, a goto back and the label
    that is out. The smallest are found first, so a loop in a loop is one in
    the other's block.

    Nothing else may use the loop's two labels, and nothing from outside may
    go to a label in the block, or it would not be a loop with one way in.

    Args:
        body: the statements, their jumps and compares lifted

    Returns:
        the statements
    """
    ret:list[ASTNode] = list(body)
    found:tuple[int, int]|None = _smallest_loop(ret)

    while (found is not None):
        start, end = found
        test:ASTNode = ret[start + 1]
        label:ASTLabelReference = ASTLabelReference(ASTLoop.TARGET)

        if (isinstance(test, ASTCompareBranch)):
            held:ASTNode = ASTCompareBranch(
                test.register,
                branches.COMPARE_INVERSE[test.operator],
                test.operand,
                label,
            )
        else:
            held = ASTBranch(branches.inverse_of(test.condition), label)

        held.annotations.update(test.annotations)
        loop:ASTLoop = ASTLoop(held)
        loop.annotations.update(ret[start].annotations)

        for node in ret[start + 2:end - 1]:
            loop.add_node(node)

        ret[start:end + 1] = [loop]
        found = _smallest_loop(ret)

    return ret


def _smallest_loop(body:list[ASTNode]) -> tuple[int, int]|None:
    """
    Find the shortest stretch of a body that is a loop.

    Args:
        body: the statements

    Returns:
        where its label is and where the label that is out is, or None
    """
    ret:tuple[int, int]|None = None
    positions:dict[str, int] = {
        node.name: number for number, node in enumerate(body)
        if (isinstance(node, ASTLabel))
    }
    uses:dict[str, int] = {}

    for node in body:
        for name in _labels_used(node):
            uses[name] = uses.get(name, 0) + 1

    for start, node in enumerate(body[:-3]):
        test:ASTNode = body[start + 1]

        if (
            (isinstance(node, ASTLabel)) and
            (isinstance(test, (ASTBranch, ASTCompareBranch))) and
            (test.target.name in positions) and
            (uses.get(node.name, 0) == 1) and
            (uses.get(test.target.name, 0) == 1)
        ):
            end:int = positions[test.target.name]
            back:ASTNode = body[end - 1]

            if (
                (end > start + 2) and
                (isinstance(back, ASTGoto)) and
                (back.target.name == node.name) and
                (_is_closed(body, start, end))
            ):
                if ((ret is None) or (end - start < ret[1] - ret[0])):
                    ret = (start, end)

    return ret


def _is_closed(body:list[ASTNode], start:int, end:int) -> bool:
    """
    Say whether nothing outside a stretch goes to a label inside it.

    Args:
        body: the statements
        start: where the stretch starts
        end: where it ends, which is its last statement

    Returns:
        True when nothing does
    """
    inside:set[str] = {
        node.name for node in body[start + 1:end]
        if (isinstance(node, ASTLabel))
    }
    ret:bool = True

    for number, node in enumerate(body):
        if (not start <= number <= end):
            if (inside & set(_labels_used(node))):
                ret = False

    return ret


def _labels_used(node:Any) -> list[str]:
    """
    List the labels a statement goes to or names, all the way down.

    Args:
        node: a node, a list of them, or a plain value

    Returns:
        the names, once for each use
    """
    ret:list[str] = []

    if (isinstance(node, ASTLabelReference)):
        ret.append(node.name)

    if (isinstance(node, ASTNode)):
        for attribute in type(node).MEANING:
            ret.extend(_labels_used(getattr(node, attribute)))
    elif (isinstance(node, (list, tuple))):
        for each in node:
            ret.extend(_labels_used(each))

    return ret


def _compared(
    body:list[ASTNode],
    instruction_set:Reader,
) -> list[ASTNode]:
    """
    Join each compare to the branch directly after it that reads what it
    sets, as one compare and branch. With nothing between them, nothing
    could change the flag, and no label means nothing jumps in between.

    Args:
        body: the statements, their branches lifted
        instruction_set: the processor

    Returns:
        the statements
    """
    ret:list[ASTNode] = []

    for node in body:
        joined:ASTNode|None = None

        if ((isinstance(node, ASTBranch)) and (len(ret) > 0)):
            joined = _compare_and_branch(ret[-1], node, instruction_set)

        if (joined is None):
            ret.append(node)
        else:
            ret[-1] = joined

    return ret


def raise_function(
    function:ASTFunctionDef,
    instruction_set:Reader,
    widths:Mapping[str, int],
    places:Mapping[Address, str]|None=None,
    arrays:Mapping[str, tuple[int, int]]|None=None,
    unsigned:frozenset[str]|None=None,
) -> bool:
    """
    Raise a whole decoded function to portable statements, where every
    statement of it is one of the fragments the processor defines. What is
    raised is the same in meaning and not in bytes, as the compiler writes
    the smallest form of a statement and a hand's may be another. Assembly
    is not mixed into a portable body, so a function that has anything else
    in it is left as it is.

    Args:
        function: a decoded function, with its jumps lifted, which is
                  changed where it stands if it is raised
        instruction_set: its processor
        widths: the bits of each variable, by the name source writes it with
        places: what each variable is called where it is, for a processor
                that reaches memory through a register that holds the address
        arrays: for each array, the bits of an element and how many there
                are, by the name source writes it with
        unsigned: the variables that are known to have no sign, which a
                  division of them needs

    Returns:
        whether it was raised
    """
    raiser:Any = getattr(instruction_set, "raise_body", None)
    raised:list[ASTNode]|None = None

    if (raiser is not None):
        raised = raiser(
            function.body,
            widths,
            {address.offset: name for address, name in (places or {}).items()},
            arrays,
            unsigned,
        )

    if (raised is not None):
        function.body[:] = raised

    return raised is not None


def _operated(
    body:list[ASTNode],
    instruction_set:Reader,
) -> list[ASTNode]:
    """
    Write each add, subtract, and, or or exclusive or of a register as the
    operation it does, `reg.a = reg.a + imm8(5)`, where layout would give
    back exactly the instructions that were there. An add is the carry
    cleared and then the add: the carry cleared by something else, or not
    at all, is not an add, and stays as it is.

    A branch on the carry or the zero after it still reads what it sets, as
    the operation is those same instructions.

    Args:
        body: the statements, their jumps and compares lifted
        instruction_set: the processor

    Returns:
        the statements
    """
    ret:list[ASTNode] = []
    number:int = 0

    while (number < len(body)):
        found:tuple[ASTNode, int]|None = _operation_at(
            body,
            number,
            instruction_set,
        )

        if (found is None):
            ret.append(body[number])
            number += 1
        else:
            ret.append(found[0])
            number += found[1]

    return ret


def _operation_at(
    body:list[ASTNode],
    number:int,
    instruction_set:Reader,
) -> tuple[ASTNode, int]|None:
    """
    Read the statements at a place as an operation. The processor's reader
    says it is one only where layout gives the same instructions back: the
    width of an immediate is not in the text, and the state that gave it
    when the instructions were decoded gives it again when they are laid
    out.

    Args:
        body: the statements
        number: where to read
        instruction_set: the processor

    Returns:
        the operation and how many statements it is, or None
    """
    ret:tuple[ASTNode, int]|None = None
    found:Operated|None = instruction_set.operated(
        body[number:number + OPERATION_LONGEST],
    )

    if (found is not None):
        joined:ASTNode = ASTRegisterOperation(
            found.register,
            found.operator,
            found.operand,
            found.source,
        )

        joined.annotations.update(body[number].annotations)
        ret = (joined, found.used)

    return ret


def _compare_and_branch(
    before:ASTNode,
    branch:ASTBranch,
    instruction_set:Reader,
) -> ASTCompareBranch|None:
    """
    Join a compare and the branch after it, where layout would give both
    back exactly.

    Args:
        before: the statement before the branch
        branch: the branch
        instruction_set: the processor

    Returns:
        the compare and branch, or None where they are not one
    """
    ret:ASTCompareBranch|None = None
    compared:tuple[str, Any]|None = None

    if (isinstance(before, ASTInstruction)):
        compared = instruction_set.compared(before)

    relation:str|None = branches.relation_of(
        branch.condition,
        instruction_set.COMPARE_BORROWS,
    )

    if ((compared is not None) and (relation is not None)):
        joined:ASTCompareBranch = ASTCompareBranch(
            compared[0],
            relation,
            compared[1],
            branch.target,
        )
        joined.annotations.update(before.annotations)

        if (_same(before, instruction_set.compare(*compared))):
            ret = joined

    return ret


def _lifted(
    node:ASTNode,
    address:Address,
    labels:Mapping[str, Address],
    instruction_set:Reader,
) -> ASTNode:
    """
    Give a goto for a statement that is the jump layout would make of one.

    Args:
        node: the statement
        address: where it was
        labels: where each label of the function was
        instruction_set: the processor

    Returns:
        a goto, or the statement as it was
    """
    ret:ASTNode = node
    label:str|None = _label_of(node)
    branch:tuple[str, str]|None = None

    if (isinstance(node, ASTInstruction)):
        branch = instruction_set.branch_of(node)

    # A branch is the one instruction layout would give back, so it is lifted
    # wherever it goes to a label of the function.
    if ((branch is not None) and (branch[1] in labels)):
        wanted_branch:ASTInstruction = instruction_set.branch(*branch)

        if (_same(node, wanted_branch)):
            ret = ASTBranch(branch[0], ASTLabelReference(branch[1]))
            ret.annotations.update(node.annotations)
    elif ((label is not None) and (label in labels)):
        # A goto is measured from the end of its short form.
        short:ASTInstruction = instruction_set.goto(label, 0)
        ends:int = address.offset + instruction_set.length(
            short,
            instruction_set.initial_state(),
        )
        wanted:ASTInstruction = instruction_set.goto(
            label,
            labels[label].offset - ends,
        )

        if (_same(node, wanted)):
            ret = ASTGoto(ASTLabelReference(label))
            ret.annotations.update(node.annotations)

    return ret


def _label_of(node:ASTNode) -> str|None:
    """
    Find the label an instruction names, where that is all it has.

    Args:
        node: the statement

    Returns:
        the label, or None
    """
    ret:str|None = None

    if ((isinstance(node, ASTInstruction)) and (len(node.operands) == 1)):
        written:ASTNode = node.operands[0]

        if (
            (isinstance(written, ASTOperand)) and
            (len(written.values) == 1)
        ):
            written = written.values[0]

        if (isinstance(written, ASTLabelReference)):
            ret = written.name

    return ret


def _same(first:Any, second:Any) -> bool:
    """
    Say whether two nodes mean the same, all the way down.

    Args:
        first: a node, a list of them, or a plain value
        second: another

    Returns:
        True when they do
    """
    ret:bool = False

    if (isinstance(first, ASTNode)):
        ret = (type(first) is type(second))

        if (ret):
            for attribute in type(first).MEANING:
                if (not _same(
                    getattr(first, attribute),
                    getattr(second, attribute),
                )):
                    ret = False
    elif (isinstance(first, (list, tuple))):
        ret = (
            (isinstance(second, (list, tuple))) and
            (len(first) == len(second))
        )

        if (ret):
            for left, right in zip(first, second):
                if (not _same(left, right)):
                    ret = False
    else:
        ret = (first == second)

    return ret


def _label_at(address:Address) -> str:
    """
    Name the label for an address.

    Args:
        address: the address

    Returns:
        the label
    """
    ret:str = f"{LABEL_START}{address.offset:x}"

    return ret
