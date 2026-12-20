"""
Layout: where each statement lands, and then the bytes.

It is one fold that carries a processor's state, and it knows processors only
by glorp.contract. See docs/internals/layout.md, "Segments, layout and the
assembler".
"""

import bisect
import collections
import copy
import functools
from collections.abc import (
    Collection,
    Hashable,
    Iterable,
    Mapping,
)
from typing import (
    Any,
    Optional,
    TypedDict,
)

from glorp import (
    branches,
    constants,
    flow,
    names,
)
from glorp.isa.base import reaches_short
from glorp.lexparse.ast import statements_in
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    InstructionSet,
    Lookup,
    Problem,
    Read,
    Reader,
)
from glorp.lexparse.ast import (
    ASTData,
    ASTFunctionDef,
    ASTBranch,
    ASTCompareBranch,
    ASTRegisterOperation,
    ASTGoto,
    ASTInstruction,
    ASTLabel,
    ASTLoop,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTText,
    Part,
    TEXT_FORMATS,
)

BYTE_MAX:int = 0xFF
"""
The largest number a byte holds, which a constant made one more must stay
within.
"""

BYTES_FORMAT:str = "bytes"
"""
The format that is a byte for each value.
"""

UNSIGNED_FORMAT:str = "uint"
"""
The format of whole numbers with no sign.
"""

SIGNED_FORMAT:str = "int"
"""
The format of whole numbers with a sign.
"""

BYTE_BITS:int = 8
"""
How many bits a byte has.
"""


class Emitted(TypedDict):
    """
    One function's bytes, and where they go.

    Keys:
        address: where the first goes
        code: the bytes
    """

    address:Address
    code:bytes


class Placed(TypedDict):
    """
    One statement, once it has been laid out.

    Keys:
        node: the statement
        address: where it is
        length: how many bytes it takes
        state: the processor's state there
    """

    node:ASTNode
    address:Address
    length:int
    state:Any


class Placement:
    """
    One function laid out from a start. It is kept beside the tree.
    """

    def __init__(
        self,
        function:ASTFunctionDef,
        instruction_set:InstructionSet,
        start:Address,
        found:AddressRange|None,
        entry:Mapping[str, Any]|None=None,
    ) -> None:
        """
        Lay a function out.

        Args:
            function: the function
            instruction_set: its processor
            start: where it goes
            found: where the user's copy has it, or None if it has not
            entry: the facts it is entered with, or None for none known

        Raises:
            NotImplementedError: when some of it is still to be lowered
            ValueError: when a label is there twice
        """
        self.function:ASTFunctionDef = function
        self.instruction_set:InstructionSet = instruction_set
        self.start:Address = start
        self.found:AddressRange|None = found
        self.statements:list[Placed] = []
        self.labels:dict[str, Address] = {}

        entered:Any = instruction_set.initial_state(entry)

        # A goto is whichever jump reaches, which is known once it is laid.
        body:list[ASTNode] = expand_gotos(
            function.body,
            instruction_set,
            entered,
            self.name,
        )
        reaching:list[Any] = reaching_states(body, instruction_set, entered)
        here:Address = start

        # Each length is asked in the state that reaches it.
        for node, state in zip(body, reaching):
            length:int = self._length(node, state)

            if (isinstance(node, ASTLabel)):
                self._add_label(node.name, here)

            self.statements.append(Placed(
                node=node,
                address=here,
                length=length,
                state=state,
            ))

            here = here.plus(length)

        self.span:AddressRange = AddressRange(start, here.offset)

    @property
    def name(self) -> str:
        """
        The function's full name, as source writes it.

        Returns:
            its namespace and name, with dots
        """
        ret:str = names.qualified(self.function.namespace, self.function.name)

        return ret

    @property
    def end(self) -> Address:
        """
        The address one past it, where one packed after it would start.

        Returns:
            the address
        """
        ret:Address = self.start.plus(self.span.length)

        return ret

    def code_runs(self) -> list[AddressRange]:
        """
        List the runs of instructions, which data breaks up.

        Returns:
            the runs, in order
        """
        ret:list[AddressRange] = []

        for placed in self.statements:
            if (isinstance(placed["node"], ASTInstruction)):
                span:AddressRange = AddressRange(
                    placed["address"],
                    placed["address"].offset + placed["length"],
                )

                _join_or_add(ret, span)

        return ret

    def instruction_starts(self) -> list[int]:
        """
        List where instructions start, where they are not all one length.

        Returns:
            each one's distance from the start, or none where alignment
            says them all
        """
        ret:list[int] = []
        instruction_set:InstructionSet = self.instruction_set

        if (instruction_set.longest > instruction_set.alignment):
            for placed in self.statements:
                if (
                    (isinstance(placed["node"], ASTInstruction)) and
                    (placed["length"] > 0)
                ):
                    ret.append(placed["address"].offset - self.start.offset)

        return ret

    def source_of(self, data:ASTData) -> AddressRange:
        """
        Find the place in the user's copy that data is taken from.

        Args:
            data: the data, which has a source

        Returns:
            the range, in the space and bank the function was found in
        """
        home:Address = self.start
        first, end = data.source

        if (self.found is not None):
            home = self.found.start

        ret:AddressRange = AddressRange(
            Address(home.space, home.bank, first),
            end,
        )

        return ret

    def found_code(self) -> list[AddressRange]:
        """
        List what is code in the user's copy of this function.

        Returns:
            where it was found, less what it takes as data
        """
        ret:list[AddressRange] = []

        if (self.found is not None):
            ret.append(self.found)

            # Data would be read as instructions it never was.
            for data in self._copied_data():
                ret = _without(ret, self.source_of(data))

        return ret

    def _copied_data(self) -> list[ASTData]:
        """
        List the data that comes from the user's copy.

        Returns:
            each piece of it
        """
        ret:list[ASTData] = []

        for placed in self.statements:
            node:ASTNode = placed["node"]

            if (isinstance(node, ASTData)):
                if (node.source is not None):
                    ret.append(node)

        return ret

    def _length(self, node:ASTNode, state:Any) -> int:
        """
        Say how long a statement is.

        Args:
            node: the statement
            state: the processor's state there

        Returns:
            its length in bytes

        Raises:
            NotImplementedError: when it is still to be lowered
        """
        ret:int = length_of(node, state, self.instruction_set, self.name)

        return ret

    def _add_label(self, name:str, address:Address) -> None:
        """
        Note where a label is.

        Args:
            name: the label
            address: where it is

        Raises:
            ValueError: when it is there already
        """
        if (name in self.labels):
            raise ValueError(f"{self.name} has the label {name!r} twice")

        self.labels[name] = address


class Memory:
    """
    Memory as it will be once some bytes are written over the user's copy.
    """

    def __init__(
        self,
        built:list[Emitted],
        read_source:Read|None,
    ) -> None:
        """
        Make a view of it.

        Args:
            built: what will be written, none of it overlapping
            read_source: reads the user's copy, or None
        """
        self._read_source:Read|None = read_source
        self._starts:dict[tuple[str, str|None], list[int]] = {}
        self._code:dict[Address, bytes] = {}

        # It is read for every instruction, so it is searched by halving.
        for emitted in built:
            if (len(emitted["code"]) > 0):
                start:Address = emitted["address"]
                numbering:tuple[str, str|None] = (start.space, start.bank)
                starts:list[int] = self._starts.setdefault(numbering, [])

                bisect.insort(starts, start.offset)
                self._code[start] = emitted["code"]

    def read(self, span:AddressRange) -> bytes|None:
        """
        Read memory.

        Args:
            span: what to read

        Returns:
            the bytes, or None if they are not to be had
        """
        ret:bytes|None = None
        start:Address = span.start
        starts:list[int] = self._starts.get((start.space, start.bank), [])
        place:int = bisect.bisect_left(starts, span.end) - 1
        is_written:bool = False

        # The last run to start before the span's end is all that can meet it.
        if (place >= 0):
            first:Address = Address(start.space, start.bank, starts[place])
            code:bytes = self._code[first]
            skip:int = start.offset - first.offset

            # What is partly written over is no longer what the copy says.
            is_written = (skip < len(code))

            if ((skip >= 0) and (skip + span.length <= len(code))):
                ret = code[skip:skip + span.length]

        if ((not is_written) and (self._read_source is not None)):
            ret = self._read_source(span)

        return ret


class Layout:
    """
    Lays out a pool of functions, then turns all of them to bytes or none.

    Every address is known before anything is encoded, so nothing is
    patched afterwards.

    Placing a function somewhere else is not yet repointing it (M6). What
    it writes as a label or a name follows it. An address that it holds as
    numbers, or that a jump table holds, does not, and nor does anything
    that refers to it from outside.
    """

    def __init__(
        self,
        instruction_sets:Iterable[InstructionSet],
        symbols:Optional[Mapping[str, Address]]=None,
        read_source:Optional[Read]=None,
        read_current:Optional[Read]=None,
    ) -> None:
        """
        Make an empty layout.

        Args:
            instruction_sets: the processors functions may be for
            symbols: where names already are, as source writes them
            read_source: reads the user's own copy
            read_current: reads what the functions land in, where that
                          has been patched since, or None for that copy
        """
        self.placements:list[Placement] = []
        self._symbols:dict[str, Address] = {}
        self._read_source:Read|None = read_source
        self._read_current:Read|None = read_current

        if (read_current is None):
            self._read_current = read_source

        self._by_name:dict[str, Placement] = {}
        self._instruction_sets:dict[str, InstructionSet] = {}

        for instruction_set in instruction_sets:
            self._instruction_sets[instruction_set.name] = instruction_set

        if (symbols is not None):
            self._symbols.update(symbols)

    def add(
        self,
        function:ASTFunctionDef,
        start:Address,
        found:Optional[AddressRange]=None,
        entry:Optional[Mapping[str, Any]]=None,
    ) -> Placement:
        """
        Lay out a function from a start.

        Args:
            function: the function, all at the machine level
            start: where it goes
            found: where the user's copy has it. Its source ranges are in
                   that space and bank, and the hazards that copy has are
                   right as found.
            entry: the facts it is entered with, from its entry_state

        Returns:
            where everything in it landed

        Raises:
            LookupError: when nothing here is its processor
            ValueError: when it has no processor, is placed already, lands
                        on another, or is moved and cannot be
        """
        isa:str|None = function.entry_isa

        # It is always some one machine's code by now.
        if (isa is None):
            raise ValueError(f"{function.name} has no isa to be laid out for")

        if (isa not in self._instruction_sets):
            raise LookupError(f"No instruction set here is {isa}")

        ret:Placement = Placement(
            function,
            self._instruction_sets[isa],
            start,
            found,
            entry,
        )

        if (ret.name in self._by_name):
            raise ValueError(f"{ret.name} is placed already")

        for other in self.placements:
            if (ret.span.overlaps(other.span)):
                raise ValueError(
                    f"{ret.name} at {ret.span} lands on {other.name} " +
                    f"at {other.span}"
                )

        if (found is not None):
            if (start != found.start):
                _check_movable(ret)

        self.placements.append(ret)
        self._by_name[ret.name] = ret

        return ret

    def build(self) -> list[Emitted]:
        """
        Encode and check every function.

        Returns:
            each one's bytes, in the order they were added

        Raises:
            LookupError: when a name is not bound, or the user's copy
                         cannot be read where it is needed
            ValueError: when a statement cannot be encoded, or a
                        processor's rule is broken
        """
        ret:list[Emitted] = []

        for placement in self.placements:
            ret.append(Emitted(
                address=placement.start,
                code=self._encoded(placement),
            ))

        # All are encoded first, as each is seen by its neighbours' checks.
        read:Read = Memory(ret, self._read_current).read
        faults:list[str] = []

        for placement in self.placements:
            for problem in self._new_problems(placement, read):
                faults.append(f"{placement.name}: {problem['message']}")

        if (len(faults) > 0):
            raise ValueError("\n".join(faults))

        return ret

    def _encoded(self, placement:Placement) -> bytes:
        """
        Encode one function.

        Args:
            placement: where it landed

        Returns:
            its bytes

        Raises:
            LookupError: when something in it is not to be had
            ValueError: when something in it does not encode
        """
        parts:list[bytes] = []
        lookup:Lookup = functools.partial(self._address_of, placement)

        for number, placed in enumerate(placement.statements, start=1):
            place:str = (
                f"in {placement.name}, statement {number}, " +
                f"at {placed['address']}"
            )

            # What fails cannot know where in the function it is.
            try:
                parts.append(self._statement(placement, placed, lookup))
            except LookupError as error:
                raise LookupError(f"{error} ({place})") from error
            except ValueError as error:
                raise ValueError(f"{error} ({place})") from error

        ret:bytes = b"".join(parts)

        return ret

    def _statement(
        self,
        placement:Placement,
        placed:Placed,
        lookup:Lookup,
    ) -> bytes:
        """
        Encode one statement.

        Args:
            placement: its function
            placed: the statement
            lookup: answers where a reference in it is

        Returns:
            its bytes

        Raises:
            ValueError: when it is not as long as it was laid out
        """
        ret:bytes = b""
        node:ASTNode = placed["node"]

        match node:
            case ASTInstruction():
                ret = placement.instruction_set.encode(
                    node,
                    placed["address"],
                    placed["state"],
                    lookup,
                )
            case ASTData():
                ret = self._data(placement, node, lookup)
            case _:
                ret = b""

        # A wrong length would move all that follows.
        if (len(ret) != placed["length"]):
            raise ValueError(
                f"It is {len(ret)} bytes and was laid out as " +
                f"{placed['length']}"
            )

        return ret

    def _data(
        self,
        placement:Placement,
        data:ASTData,
        lookup:Lookup,
    ) -> bytes:
        """
        Get data's bytes, from the values or from the user's copy.

        Args:
            placement: its function
            data: the data
            lookup: answers where a reference in it is

        Returns:
            the bytes

        Raises:
            LookupError: when the copy cannot be read there
        """
        ret:bytes = b""

        if (data.source is None):
            ret = _written_bytes(data, placement.instruction_set, lookup)
        else:
            ret = self._copy_of(placement.source_of(data))

        return ret

    def _copy_of(self, span:AddressRange) -> bytes:
        """
        Read the user's copy, which has to have what is asked.

        Args:
            span: the range

        Returns:
            its bytes

        Raises:
            LookupError: when they are not to be had
        """
        found:bytes|None = None

        if (self._read_source is not None):
            found = self._read_source(span)

        if (found is None):
            raise LookupError(
                f"{span} of the user's own copy is needed and cannot be read"
            )

        if (len(found) != span.length):
            raise LookupError(f"Only {len(found)} bytes of {span} were read")

        ret:bytes = found

        return ret

    def _address_of(
        self,
        placement:Placement,
        reference:ASTReference,
    ) -> Address:
        """
        Find where a reference is, from inside a function.

        Args:
            placement: the function
            reference: the reference

        Returns:
            its address, with the addend added

        Raises:
            LookupError: when it is not bound
        """
        base:Address|None = None
        name:str = reference.name

        if (isinstance(reference, ASTLabelReference)):
            base = placement.labels.get(name)
        else:
            # A label of the function (or of what it is inlined into) is
            # first: it is a name in the function, which a global one may
            # not hide.
            if (("." not in name) and (name in placement.labels)):
                base = placement.labels[name]

            # A name with no dot is in the function's own namespace first.
            if ((base is None) and ("." not in name)):
                base = self._named(
                    names.qualified(placement.function.namespace, name)
                )

            if (base is None):
                base = self._named(name)

            # A site's exit, as hooked.next, is in the namespace too.
            if (base is None):
                base = self._named(
                    names.qualified(placement.function.namespace, name)
                )

        if (base is None):
            raise LookupError(f"{name!r} is not bound to an address")

        ret:Address = base.plus(reference.addend)

        # The same place, seen through the bank said, if the machine has it.
        if (reference.mirror is not None):
            ret = placement.instruction_set.mirrored(ret, reference.mirror)

        return ret

    def _named(self, name:str) -> Address|None:
        """
        Find where a full name is.

        Args:
            name: the name

        Returns:
            where it is placed here, or else where it already was, or None
        """
        ret:Address|None = self._symbols.get(name)

        # A function placed here is at its new address.
        if (name in self._by_name):
            ret = self._by_name[name].start

        return ret

    def _new_problems(
        self,
        placement:Placement,
        read:Read,
    ) -> list[Problem]:
        """
        Find the broken rules that the user's copy does not already break.

        Args:
            placement: the function
            read: reads memory as it will be

        Returns:
            the problems that are ours
        """
        ret:list[Problem] = new_problems(
            placement.instruction_set,
            placement.code_runs(),
            list(placement.labels.values()),
            read,
            placement.found_code(),
            self._read_source,
        )

        return ret

def length_of(
    node:ASTNode,
    state:Any,
    instruction_set:Reader,
    name:str,
) -> int:
    """
    Say how long a statement is.

    Args:
        node: the statement
        state: the processor's state there
        instruction_set: the processor
        name: the function's name, for a message

    Returns:
        its length in bytes

    Raises:
        NotImplementedError: when it is still to be lowered
    """
    ret:int = 0

    match node:
        case ASTInstruction():
            ret = instruction_set.length(node, state)
        case ASTData():
            ret = node.length
        case ASTLabel():
            ret = 0
        case _:
            raise NotImplementedError(
                f"{name} has a {type(node).__name__}, which " +
                "has to be lowered before layout"
            )

    return ret


def expand_gotos(
    body:list[ASTNode],
    instruction_set:Reader,
    entered:Any,
    name:str,
) -> list[ASTNode]:
    """
    Turn each goto and branch into the processor's own instructions: the
    short jump where the label is near enough, and else the one that
    reaches anywhere (for a branch, its opposite over a long jump).

    Every one starts short. One that cannot reach is made long, and then
    the others are looked at again, as that moved things. A long one never
    goes back, so it ends.

    Args:
        body: the statements
        instruction_set: their processor
        entered: the state the first is entered in
        name: the function's name, for a message

    Returns:
        the statements with no goto or branch in them, or the same list if
        there was none

    Raises:
        ValueError: when one goes to a label the function has not
    """
    ret:list[ASTNode] = _operated(
        _compared(_looped(body), instruction_set),
        instruction_set,
    )
    body = ret
    jumpers:list[int] = [
        number for number, node in enumerate(body)
        if (isinstance(node, (ASTGoto, ASTBranch)))
    ]
    names:set[str] = {
        node.name for node in body if (isinstance(node, ASTLabel))
    }

    for number in jumpers:
        label:str = body[number].target.name

        if (label not in names):
            raise ValueError(f"{name} goes to {label}, which it has not")

    long:set[int] = set()
    changed:bool = (len(jumpers) > 0)

    while (changed):
        changed = False
        ret, where = _jumps_for(body, instruction_set, long, names)
        states:list[Any] = reaching_states(ret, instruction_set, entered)
        starts:list[int] = []
        labels:dict[str, int] = {}
        here:int = 0

        for node, state in zip(ret, states):
            starts.append(here)

            if (isinstance(node, ASTLabel)):
                labels.setdefault(node.name, here)

            here += length_of(node, state, instruction_set, name)

        for number in jumpers:
            if (number in long):
                continue

            node = body[number]
            at:int = where[number]
            short:ASTInstruction = _short_jump(node, instruction_set)

            if (short is None):
                continue

            ends:int = starts[at] + instruction_set.length(
                short,
                states[at],
            )
            distance:int = labels[node.target.name] - ends

            if (isinstance(node, ASTGoto)):
                wanted:ASTInstruction = instruction_set.goto(
                    node.target.name,
                    distance,
                )
                is_long:bool = (wanted.mnemonic != short.mnemonic)
            else:
                is_long = (not reaches_short(distance))

            if (is_long):
                long.add(number)
                changed = True

    return ret


def _looped(body:list[ASTNode]) -> list[ASTNode]:
    """
    Write each loop as its test at the top, which goes out when it does not
    hold, the block, a jump back, and the label that is out.

    Args:
        body: the statements

    Returns:
        the statements with no loop in them, or the same list if there was
        none
    """
    ret:list[ASTNode] = body

    if (any(isinstance(node, ASTLoop) for node in statements_in(body))):
        taken:set[str] = {
            node.name for node in statements_in(body)
            if (isinstance(node, ASTLabel))
        }
        ret = _unrolled(body, taken, [0])

    return ret


def _unrolled(
    body:list[ASTNode],
    taken:set[str],
    counter:list[int],
) -> list[ASTNode]:
    """
    Flatten the loops in a block, the ones inside them first.

    Args:
        body: the statements
        taken: the labels there are, which the ones made keep clear of
        counter: how many loops have been made, in a list to be shared

    Returns:
        the statements with no loop in them
    """
    ret:list[ASTNode] = []

    for node in body:
        if (not isinstance(node, ASTLoop)):
            ret.append(node)
            continue

        counter[0] += 1
        top:str = f"loop_{counter[0]}"
        end:str = f"loop_{counter[0]}_end"

        while ((top in taken) or (end in taken)):
            top += "_"
            end += "_"

        taken.update((top, end))
        label:ASTLabelReference = ASTLabelReference(end)
        test:ASTNode = node.test

        # It goes out when the test does not hold.
        if (isinstance(test, ASTCompareBranch)):
            leave:ASTNode = ASTCompareBranch(
                test.register,
                branches.COMPARE_INVERSE[test.operator],
                copy.deepcopy(test.operand),
                label,
            )
        else:
            leave = ASTBranch(branches.inverse_of(test.condition), label)

        leave.annotations.update(test.annotations)
        first:ASTLabel = ASTLabel(top)
        first.annotations.update(node.annotations)
        ret.append(first)
        ret.append(leave)
        ret.extend(_unrolled(node.body, taken, counter))
        ret.append(ASTGoto(ASTLabelReference(top)))
        ret.append(ASTLabel(end))

    return ret


def _short_jump(
    node:ASTNode,
    instruction_set:Reader,
) -> ASTInstruction|None:
    """
    Give the short form of a goto or branch.

    Args:
        node: a goto or a branch
        instruction_set: the processor

    Returns:
        the instruction, or None where it has no long form to move to
    """
    ret:ASTInstruction|None = None

    if (isinstance(node, ASTGoto)):
        ret = instruction_set.goto(node.target.name, 0)
    elif (instruction_set.LONG_BRANCHES):
        ret = instruction_set.branch(node.condition, node.target.name)

    return ret


def _operated(body:list[ASTNode], instruction_set:Reader) -> list[ASTNode]:
    """
    Write each operation of a register as the instructions that do it.

    Args:
        body: the statements
        instruction_set: their processor

    Returns:
        the statements, or the same list if there was none
    """
    ret:list[ASTNode] = body

    if (any(isinstance(node, ASTRegisterOperation) for node in body)):
        ret = []

        for node in body:
            if (isinstance(node, ASTRegisterOperation)):
                steps:list[ASTInstruction] = instruction_set.operate(
                    node.register,
                    node.operator,
                    copy.deepcopy(node.operand),
                    node.source,
                )

                steps[0].annotations.update(node.annotations)
                ret.extend(steps)
            else:
                ret.append(node)

    return ret


def _compared(body:list[ASTNode], instruction_set:Reader) -> list[ASTNode]:
    """
    Write each compare and branch as the compare and the branch that reads
    what it sets.

    Args:
        body: the statements
        instruction_set: their processor

    Returns:
        the statements, or the same list if there was none
    """
    ret:list[ASTNode] = body

    if (any(isinstance(node, ASTCompareBranch) for node in body)):
        ret = []
        taken:set[str] = {
            node.name for node in body if (isinstance(node, ASTLabel))
        }

        for number, node in enumerate(body):
            if (isinstance(node, ASTCompareBranch)):
                ret.extend(_compare_and_branches(
                    node,
                    instruction_set,
                    f"compare_skip_{number}",
                    taken,
                ))
            else:
                ret.append(node)

    return ret


def _compare_and_branches(
    node:ASTCompareBranch,
    instruction_set:Reader,
    skip:str,
    taken:set[str],
) -> list[ASTNode]:
    """
    Write one compare and branch as its compare and the branches after it.

    The processor has branches for the four relations a compare decides.
    For the other two there is no swapping of the sides, as the compare has
    the register on the left only. A constant is made one more, so that
    `reg.a > 5` is `reg.a >= 6` and `reg.a <= 5` is `reg.a < 6`, one branch.
    Anything else is the compare with two branches: `>` is not equal and
    larger or equal, `<=` is smaller or equal.

    Args:
        node: the compare and branch
        instruction_set: the processor
        skip: the start of the name of the label made, if one is
        taken: the labels there are

    Returns:
        the compare, then its branches, and a label where one jumps over
        another
    """
    operator:str = node.operator
    operand:ASTNode = copy.deepcopy(node.operand)
    borrows:bool = instruction_set.COMPARE_BORROWS
    wanted:list[str] = []
    steps:list[str] = []

    if (operator in (">", "<=")):
        written:list[ASTNode] = operand.values

        # One more fits whichever width the register is, so nothing is lost.
        if (
            (len(written) == 1) and
            (isinstance(written[0], ASTNumber)) and
            (0 <= written[0].value < BYTE_MAX)
        ):
            written[0] = ASTNumber(written[0].value + 1)
            operator = ">=" if (operator == ">") else "<"

    if (operator == ">"):
        while (skip in taken):
            skip += "_"

        steps = [
            branches.flag_of("==", borrows),
            branches.flag_of(">=", borrows),
        ]
        wanted = [skip, node.target.name]
    elif (operator == "<="):
        steps = [
            branches.flag_of("<", borrows),
            branches.flag_of("==", borrows),
        ]
        wanted = [node.target.name, node.target.name]
    else:
        steps = [branches.flag_of(operator, borrows)]
        wanted = [node.target.name]

    compare:ASTInstruction = instruction_set.compare(node.register, operand)
    compare.annotations.update(node.annotations)
    ret:list[ASTNode] = [compare]

    for flag, label in zip(steps, wanted):
        ret.append(ASTBranch(flag, ASTLabelReference(label)))

    if (operator == ">"):
        ret.append(ASTLabel(skip))

    return ret


def _jumps_for(
    body:list[ASTNode],
    instruction_set:Reader,
    long:set[int],
    names:set[str],
) -> tuple[list[ASTNode], list[int]]:
    """
    Put the processor's instructions in place of each goto and branch.

    Args:
        body: the statements
        instruction_set: their processor
        long: which, by place in the body, are the long form
        names: the labels there are, which the ones made keep clear of

    Returns:
        the statements, a new list, and where each of the body's is in it
    """
    ret:list[ASTNode] = []
    where:list[int] = []

    for number, node in enumerate(body):
        where.append(len(ret))

        if (isinstance(node, ASTGoto)):
            distance:int|None = None if (number in long) else 0
            jump:ASTInstruction = instruction_set.goto(
                node.target.name,
                distance,
            )
            jump.annotations.update(node.annotations)
            ret.append(jump)
        elif (isinstance(node, ASTBranch)):
            if (number in long):
                # The opposite branch steps over a jump that reaches.
                skip:str = f"branch_skip_{number}"

                while (skip in names):
                    skip += "_"

                over:ASTInstruction = instruction_set.branch(
                    branches.inverse_of(node.condition),
                    skip,
                )
                over.annotations.update(node.annotations)
                ret.append(over)
                ret.append(instruction_set.goto(node.target.name, None))
                ret.append(ASTLabel(skip))
            else:
                branch:ASTInstruction = instruction_set.branch(
                    node.condition,
                    node.target.name,
                )
                branch.annotations.update(node.annotations)
                ret.append(branch)
        else:
            ret.append(node)

    return ret, where


def reaching_states(
    body:list[ASTNode],
    instruction_set:Reader,
    entered:Any,
) -> list[Any]:
    """
    Find the state that reaches each statement.

    Args:
        body: the statements, all at the machine level
        instruction_set: their processor
        entered: the state the first is entered in

    Returns:
        each one's, where what nothing reaches knows only what is above it
        or an assume above it says
    """
    labeled:dict[str, int] = {}

    for number, node in enumerate(body):
        if (isinstance(node, ASTLabel)):
            labeled.setdefault(node.name, number)

    step:Any = functools.partial(_next_places, body, instruction_set, labeled)
    unknown:Any = instruction_set.initial_state()
    starts:dict[int, Any] = {0: entered}
    known:dict[int, Any] = flow.settled_from(
        starts,
        step,
        instruction_set.joined_state,
    )
    unreached:int|None = None

    # A processor with no state has no assume.
    try:
        word:str = instruction_set.assumed({}).mnemonic
        unreached = _first_unreached(body, word, known)
    except ValueError:
        word = ""

    # An assume says how code is entered, so one that nothing above reaches
    # is entered from elsewhere: what it reaches is known from it too.
    while (unreached is not None):
        starts[unreached] = unknown
        known = flow.settled_from(
            starts,
            step,
            instruction_set.joined_state,
        )
        unreached = _first_unreached(body, word, known)

    state:Any = unknown
    ret:list[Any] = []

    for number, node in enumerate(body):
        state = known.get(number, state)
        ret.append(state)

        if (isinstance(node, ASTInstruction)):
            goes_on, _ = instruction_set.following(node)
            state = instruction_set.next_state(node, state)

            if (not goes_on):
                state = unknown

    return ret

def _first_unreached(
    body:list[ASTNode],
    word:str,
    known:Mapping[int, Any],
) -> int|None:
    """
    Find the first assume that nothing reaches.

    Args:
        body: the statements
        word: the mnemonic an assume has
        known: the state at each statement reached

    Returns:
        its number, or None when each is reached
    """
    ret:int|None = None

    for number, node in enumerate(body):
        if (
            (ret is None) and
            (isinstance(node, ASTInstruction)) and
            (node.mnemonic == word) and
            (number not in known)
        ):
            ret = number

    return ret

def _next_places(
    body:list[ASTNode],
    instruction_set:Reader,
    labeled:Mapping[str, int],
    number:int,
    state:Any,
) -> list[tuple[int, Any]]:
    """
    Say what is next after one statement.

    Args:
        body: the statements
        instruction_set: their processor
        labeled: where each label is among them
        number: the statement
        state: what reaches it

    Returns:
        each next statement, and the state that goes to it
    """
    ret:list[tuple[int, Any]] = []

    if (number < len(body)):
        node:ASTNode = body[number]
        after:Any = state
        places:list[int] = [number + 1]

        if (isinstance(node, ASTInstruction)):
            goes_on, labels = instruction_set.following(node)
            after = instruction_set.next_state(node, state)

            if (not goes_on):
                places.clear()

            for name in labels:
                if (name in labeled):
                    places.append(labeled[name])

        for place in places:
            ret.append((place, after))

    return ret

def new_problems(
    instruction_set:InstructionSet,
    code:list[AddressRange],
    entered:Collection[Address],
    read:Read,
    was:list[AddressRange],
    read_source:Read|None,
) -> list[Problem]:
    """
    Find the broken rules that the user's copy does not already break.

    Args:
        instruction_set: the processor
        code: the runs of instructions
        entered: places in them known to be jumped to
        read: reads memory as it will be
        was: what was code there in the user's copy, if anything was
        read_source: reads that copy, or None

    Returns:
        the problems that are ours

    Raises:
        LookupError: when the copy is needed and cannot be read
    """
    ret:list[Problem] = []
    problems:list[Problem] = instruction_set.check(code, entered, read)
    excused:collections.Counter[Hashable] = collections.Counter()

    # The game's own code is right as found. It is only read if needed.
    if ((len(problems) > 0) and (len(was) > 0)):
        excused = _as_found(instruction_set, was, read_source)

    for problem in problems:
        if (excused[problem["key"]] > 0):
            excused[problem["key"]] -= 1
        else:
            ret.append(problem)

    return ret

def _as_found(
    instruction_set:InstructionSet,
    was:list[AddressRange],
    read_source:Read|None,
) -> collections.Counter[Hashable]:
    """
    Count the rules that the user's copy already breaks.

    Args:
        instruction_set: the processor
        was: what is code in that copy
        read_source: reads it

    Returns:
        how many times each is broken

    Raises:
        LookupError: when it cannot be read there
    """
    ret:collections.Counter[Hashable] = collections.Counter()

    # Without it every excuse would be lost, so say so.
    for run in was:
        found:bytes|None = None

        if (read_source is not None):
            found = read_source(run)

        if (found is None):
            raise LookupError(
                f"{run} of the user's own copy is needed and cannot be read"
            )

        if (len(found) != run.length):
            raise LookupError(f"Only {len(found)} bytes of {run} were read")

    original:list[Problem] = instruction_set.check(was, (), read_source)

    for problem in original:
        ret[problem["key"]] += 1

    return ret

def _check_movable(placement:Placement) -> None:
    """
    Refuse to move a function that jumps where the tree does not say.

    Where it was, every such target is right. Moved, it would jump back into
    the old body. See docs/internals/layout.md, "Jumps whose target is not in
    the instruction".

    Args:
        placement: the moved function

    Raises:
        ValueError: when it has such a jump
    """
    for placed in placement.statements:
        node:ASTNode = placed["node"]

        if (isinstance(node, ASTInstruction)):
            if (placement.instruction_set.is_indirect_jump(node)):
                raise ValueError(
                    f"{placement.name} cannot be moved: the " +
                    f"{node.mnemonic} at {placed['address']} jumps to " +
                    "what a register holds, which is most likely a place " +
                    "in the old body. Moving it needs that jump's targets " +
                    "given, which is repointing (M6). It can be rebuilt " +
                    f"at {placement.found.start}."
                )

def _join_or_add(runs:list[AddressRange], span:AddressRange) -> None:
    """
    Add a span to some runs, joining it to the last if they meet.

    Args:
        runs: the runs, in order, which are changed
        span: what comes after them
    """
    joins:bool = False

    if (len(runs) > 0):
        joins = (runs[-1].end == span.start.offset)

    if (joins):
        runs[-1] = AddressRange(runs[-1].start, span.end)
    else:
        runs.append(span)

def _without(
    runs:list[AddressRange],
    hole:AddressRange,
) -> list[AddressRange]:
    """
    Take one range out of some runs.

    Args:
        runs: the runs
        hole: what to take out

    Returns:
        what is left
    """
    ret:list[AddressRange] = []

    for run in runs:
        if (run.overlaps(hole)):
            if (run.start.offset < hole.start.offset):
                ret.append(AddressRange(run.start, hole.start.offset))

            if (hole.end < run.end):
                after:Address = run.start.plus(hole.end - run.start.offset)
                ret.append(AddressRange(after, run.end))
        else:
            ret.append(run)

    return ret

def _written_bytes(
    data:ASTData,
    instruction_set:InstructionSet,
    lookup:Lookup,
) -> bytes:
    """
    Turn the values a person wrote into bytes.

    Args:
        data: the data, which has values
        instruction_set: its function's processor, which says which end of
                         a number is first and what part of an address is
        lookup: answers where a reference is

    Returns:
        the bytes

    Raises:
        NotImplementedError: on a format or part that is not built
        ValueError: when the values are not that format and length
    """
    if (data.format in TEXT_FORMATS):
        ret:bytes = _text_bytes(data, instruction_set, lookup)
    elif (data.format in (BYTES_FORMAT, UNSIGNED_FORMAT, SIGNED_FORMAT)):
        ret = _number_data(data, instruction_set, lookup)
    else:
        raise NotImplementedError(
            f"Data of format {data.format!r} cannot be encoded yet"
        )

    return ret

def _text_bytes(
    data:ASTData,
    instruction_set:InstructionSet,
    lookup:Lookup,
) -> bytes:
    """
    Turn text and bytes into bytes of the data's encoding. A terminator is
    written as a byte, never added.

    Args:
        data: the data, of a format of text
        instruction_set: its function's processor
        lookup: answers where a reference is

    Returns:
        the bytes

    Raises:
        ValueError: when text is not of the encoding, a number is not a
                    byte, or they are not the data's length
    """
    parts:list[bytes] = []

    for node in data.values:
        if (isinstance(node, ASTText)):
            try:
                parts.append(node.text.encode(data.format))
            except UnicodeEncodeError as error:
                raise ValueError(
                    f"\"{node.text}\" is not all {data.format}"
                ) from error
        else:
            constants.check_field(node, BYTE_BITS)
            parts.append(_number_bytes(
                _value_of(node, instruction_set, 1, lookup),
                1,
                "little",
                False,
            ))

    ret:bytes = b"".join(parts)

    if (len(ret) != data.length):
        raise ValueError(
            f"That text is {len(ret)} bytes, not the {data.length} said"
        )

    return ret

def _number_data(
    data:ASTData,
    instruction_set:InstructionSet,
    lookup:Lookup,
) -> bytes:
    """
    Turn numbers into bytes, each as wide as the data's length shares out.

    Args:
        data: the data, of a format of numbers
        instruction_set: its function's processor, which says which end of
                         a number is first
        lookup: answers where a reference is

    Returns:
        the bytes

    Raises:
        ValueError: when the values are not that format and length, or a
                    part is not the processor's
    """
    count:int = len(data.values)
    width:int = data.length // count

    if (
        ((width * count) != data.length) or
        ((data.format == BYTES_FORMAT) and (width != 1))
    ):
        raise ValueError(
            f"{count} values do not make {data.length} bytes of " +
            data.format
        )

    parts:list[bytes] = []

    for node in data.values:
        constants.check_field(node, width * BYTE_BITS)
        parts.append(_number_bytes(
            _value_of(node, instruction_set, width, lookup),
            width,
            instruction_set.byte_order,
            (data.format == SIGNED_FORMAT),
        ))

    ret:bytes = b"".join(parts)

    return ret

def _value_of(
    node:ASTNode,
    instruction_set:InstructionSet,
    width:int,
    lookup:Lookup,
) -> int:
    """
    Find the value of one piece of data.

    Args:
        node: a number or a reference
        instruction_set: the processor, which says what a part of an
                         address is
        width: how many bytes the value fills
        lookup: answers where a reference is

    Returns:
        the value

    Raises:
        TypeError: on anything else, which nodes do not allow
    """
    ret:int = 0

    match node:
        case ASTNumber():
            ret = node.value
        case ASTReference():
            ret = lookup(node).offset

            # What a part is belongs to the processor.
            if (node.part != Part.ALL):
                ret = instruction_set.part_of(ret, node.part, width)
        case _:
            raise TypeError(f"{type(node).__name__} is not data")

    return ret

def _number_bytes(
    value:int,
    width:int,
    byte_order:str,
    is_signed:bool,
) -> bytes:
    """
    Write one number in bytes, refusing one that does not fit.

    Args:
        value: the number
        width: how many bytes
        byte_order: which end is first
        is_signed: whether it may be negative

    Returns:
        the bytes

    Raises:
        ValueError: when it does not fit
    """
    lowest:int = 0
    end:int = 1 << (width * BYTE_BITS)

    if (is_signed):
        end = end >> 1
        lowest = -end

    if ((value < lowest) or (value >= end)):
        raise ValueError(f"{value:#x} does not fit in {width} bytes")

    ret:bytes = value.to_bytes(width, byte_order, signed=is_signed)

    return ret
