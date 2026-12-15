"""
Which bytes are known to be jumps, and which only might be.

Where instructions are all one length, each is where alignment puts it.
Where they vary, one is known only by following the code from where the map
says it is entered. What is merely after a return is not followed: it can
be data, with code that starts at any byte of it. Nor does what is after a
call prove that no jump is there: what was called can take the bytes after
it for a table and never come back to them.
"""

from collections.abc import (
    Collection,
    Mapping,
    Sequence,
)
from enum import Enum
from typing import (
    Any,
    NamedTuple,
)

from glorp import (
    entries,
    flow,
)
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    InstructionSet,
    Read,
)
from glorp.lexparse.ast import ASTInstruction

DATA_KINDS:tuple[str, ...] = ("inline_data", "jump_table")
"""
The annotations that say bytes are not instructions.
"""


class Found(Enum):
    """
    What a candidate for a jump is found to be.
    """

    JUMP = "a jump"
    POSSIBLE = "what may be a jump"
    INSIDE = "inside an instruction"


class Reached(NamedTuple):
    """
    What following one function found.

    Attributes:
        starts: where each instruction that was reached starts
        inside: every other byte of those instructions
        is_whole: whether all the ways through it could be followed, so
                  that inside is sure to be no jump
        sure: those of inside that are reached without passing a call
    """

    starts:frozenset[Address]
    inside:frozenset[Address]
    is_whole:bool
    sure:frozenset[Address]


def lengths_vary(instruction_set:InstructionSet) -> bool:
    """
    Say whether where an instruction starts takes more than alignment.

    Args:
        instruction_set: the processor

    Returns:
        True when it does, so that some jumps are only possible
    """
    ret:bool = (instruction_set.longest > instruction_set.alignment)

    return ret

class KnownCode:
    """
    What one map shows of the user's copy's code.
    """

    def __init__(
        self,
        instruction_set:InstructionSet,
        read_source:Read,
        functions:Sequence[entries.Function],
        annotations:Sequence[entries.Annotation],
        entry_states:Mapping[Address, Mapping[str, Any]],
        entered:Collection[Address],
    ) -> None:
        """
        Get ready to say. Nothing is followed until it is asked about.

        Args:
            instruction_set: the processor
            read_source: reads the user's own copy
            functions: the map's functions
            annotations: the map's annotations
            entry_states: the facts said of places
            entered: every place the map says is entered
        """
        self.varies:bool = lengths_vary(instruction_set)
        self._isa:InstructionSet = instruction_set
        self._read:Read = read_source
        self._functions:Sequence[entries.Function] = functions
        self._annotations:Sequence[entries.Annotation] = annotations
        self._said:Mapping[Address, Mapping[str, Any]] = entry_states
        self._entered:Collection[Address] = entered
        self._reached:dict[AddressRange, Reached] = {}

    def found_at(self, address:Address) -> Found:
        """
        Say what a candidate at a place is.

        Args:
            address: where it starts

        Returns:
            a jump where an instruction is known to start there, inside
            where one is known not to, and possible where neither is
        """
        ret:Found = Found.POSSIBLE

        if (not self.varies):
            ret = Found.JUMP
        else:
            for reached in self._around(AddressRange(
                address,
                address.offset + 1,
            )):
                if (address in reached.starts):
                    ret = Found.JUMP
                elif (
                    (ret == Found.POSSIBLE) and
                    (reached.is_whole) and
                    (address in reached.sure)
                ):
                    ret = Found.INSIDE
                else:
                    # Another function's finding stands.
                    pass

        return ret

    def found_in_value(self, address:Address, span:AddressRange) -> Found:
        """
        Say what a candidate is in and around a value a patch writes.

        Args:
            address: where it starts
            span: what is written

        Returns:
            a jump where it starts an instruction or the value changes
            one, as that moves what is known, and otherwise possible
        """
        ret:Found = Found.POSSIBLE

        if (self.found_at(address) == Found.JUMP):
            ret = Found.JUMP
        elif (self._changes_code(span)):
            ret = Found.JUMP
        else:
            # What was inside need not be, with other bytes there.
            ret = Found.POSSIBLE

        return ret

    def _changes_code(self, span:AddressRange) -> bool:
        """
        Say whether a range has some of a known instruction in it.

        Args:
            span: the range

        Returns:
            True when it has
        """
        ret:bool = False

        for reached in self._around(span):
            for distance in range(span.length):
                here:Address = span.start.plus(distance)

                if ((here in reached.starts) or (here in reached.inside)):
                    ret = True

        return ret

    def _around(self, span:AddressRange) -> list[Reached]:
        """
        Follow the map's functions that meet a range.

        Args:
            span: the range

        Returns:
            what each gave
        """
        ret:list[Reached] = []

        for function in self._functions:
            extent:AddressRange|None = function["found"]

            if ((extent is not None) and (extent.overlaps(span))):
                if (extent not in self._reached):
                    self._reached[extent] = self._followed(function, extent)

                ret.append(self._reached[extent])

        return ret

    def _followed(
        self,
        function:entries.Function,
        extent:AddressRange,
    ) -> Reached:
        """
        Follow one function from each of its entries.

        Args:
            function: the function
            extent: where it is

        Returns:
            what that found
        """
        data:list[AddressRange] = []
        no_return:set[Address] = set()
        roots:list[Address] = [extent.start]
        has_table:bool = False

        for annotation in self._annotations:
            kind:str = annotation["kind"]
            span:AddressRange = annotation["span"]

            if ((kind in DATA_KINDS) and (extent.contains(span.start))):
                data.append(span)

            if (kind == "no_return"):
                no_return.add(span.start)

            if (
                (kind == "jump_table") and
                (annotation["owner"] == function["symbol"])
            ):
                has_table = True

        for address in self._entered:
            if ((extent.contains(address)) and (address not in roots)):
                roots.append(address)

        walk:Walk = Walk(
            self._isa,
            self._read,
            extent,
            data,
            self._said,
            no_return,
            has_table,
        )

        for root in roots:
            walk.follow(root)

        ret:Reached = Reached(
            starts=frozenset(walk.starts),
            inside=frozenset(walk.inside),
            is_whole=walk.is_whole,
            sure=frozenset(walk.sure),
        )

        return ret


class Walk:
    """
    Follows the ways through one function, and keeps where they went.
    """

    def __init__(
        self,
        instruction_set:InstructionSet,
        read_source:Read,
        extent:AddressRange,
        data:Sequence[AddressRange],
        said:Mapping[Address, Mapping[str, Any]],
        no_return:Collection[Address],
        has_table:bool,
    ) -> None:
        """
        Get ready to follow a function.

        Args:
            instruction_set: the processor
            read_source: reads the user's own copy
            extent: the function
            data: what in it is not instructions
            said: the facts said of places
            no_return: what is called and does not come back
            has_table: whether its indirect jumps' targets are said
        """
        self._isa:InstructionSet = instruction_set
        self._read:Read = read_source
        self._extent:AddressRange = extent
        self._data:Sequence[AddressRange] = data
        self._said:Mapping[Address, Mapping[str, Any]] = said
        self._no_return:Collection[Address] = no_return
        self._has_table:bool = has_table
        self._code:bytes|None = read_source(extent)

        self.starts:set[Address] = set()
        self.inside:set[Address] = set()
        self.sure:set[Address] = set()
        self.is_whole:bool = (self._code is not None)

    def follow(self, root:Address) -> None:
        """
        Follow every way from one entry.

        Args:
            root: the entry
        """
        if (self._code is not None):
            flow.settled(
                root.offset,
                (self._isa.initial_state(self._said.get(root)), False),
                self._next_places,
                self._joined,
            )

    def _joined(
        self,
        first:tuple[Any, bool],
        second:tuple[Any, bool],
    ) -> tuple[Any, bool]:
        """
        Keep what two ways to a place agree on.

        Args:
            first: the state by one, and whether that passed a call
            second: the same by the other

        Returns:
            the state, and whether every way passed a call
        """
        ret:tuple[Any, bool] = (
            self._isa.joined_state(first[0], second[0]),
            ((first[1]) and (second[1])),
        )

        return ret

    def _next_places(self, offset:int, state:Any) -> list[tuple[int, Any]]:
        """
        Note what is at a place and say what is next after it.

        Args:
            offset: the place
            state: what reaches it

        Returns:
            each next place, and the state that goes to it
        """
        ret:list[tuple[int, Any]] = []
        done:int = offset - self._extent.start.offset

        if ((done >= 0) and (done < self._extent.length)):
            here:Address = self._extent.start.plus(done)
            past_data:int|None = None

            for span in self._data:
                if (span.contains(here)):
                    past_data = span.end

            if (past_data is not None):
                ret.append((past_data, state))
            else:
                ret = self._after_instruction(here, done, state)
        else:
            # Running off the end is a sign of a wrong width or extent.
            self.is_whole = False

        return ret

    def _after_instruction(
        self,
        here:Address,
        done:int,
        state:Any,
    ) -> list[tuple[int, Any]]:
        """
        Note an instruction and say what is next after it.

        Args:
            here: where it is
            done: how far into the function that is
            state: what reaches it

        Returns:
            each next place, and the state that goes to it, or none
            where it cannot be known what is there
        """
        ret:list[tuple[int, Any]] = []
        after, has_called = state

        if (here in self._said):
            after = self._isa.next_state(
                self._isa.assumed(self._said[here]),
                after,
            )

        # What cannot be read proves nothing, and is not guessed past.
        try:
            node, length = self._isa.decode(
                self._code[done:],
                here,
                after,
                lambda _: None,
            )
            self._note(here, node, length, has_called)

            if (self._isa.is_call(node)):
                has_called = True

            for place, left in self._ways_on(here, node, length, after):
                ret.append((place, (left, has_called)))
        except (LookupError, ValueError):
            self.is_whole = False

        return ret

    def _note(
        self,
        here:Address,
        node:ASTInstruction,
        length:int,
        has_called:bool,
    ) -> None:
        """
        Keep where an instruction is.

        Args:
            here: where it starts
            node: the instruction
            length: how long it is
            has_called: whether every way to it passed a call
        """
        self.starts.add(here)

        for distance in range(1, length):
            self.inside.add(here.plus(distance))

            if (not has_called):
                self.sure.add(here.plus(distance))

        if ((self._isa.is_indirect_jump(node)) and (not self._has_table)):
            self.is_whole = False

    def _ways_on(
        self,
        here:Address,
        node:ASTInstruction,
        length:int,
        state:Any,
    ) -> list[tuple[int, Any]]:
        """
        Say where an instruction goes.

        Args:
            here: where it is
            node: the instruction
            length: how long it is
            state: what is so there

        Returns:
            each next place, and the state that goes to it
        """
        ret:list[tuple[int, Any]] = []
        after:Any = self._isa.next_state(node, state)
        taken:AddressRange = AddressRange(here, here.offset + length)
        goes_on, _ = self._isa.following(node)

        for source, target in self._isa.direct_targets([taken], self._read):
            # Its operand's bytes are tried as well, and are not it.
            if (source == here):
                if (target in self._no_return):
                    goes_on = False

                if (self._extent.contains(target)):
                    ret.append((target.offset, after))

        if (goes_on):
            ret.append((here.offset + length, after))

        return ret
