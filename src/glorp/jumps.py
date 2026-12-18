"""
Which bytes are known to be jumps, and which only might be.

Where instructions are all one length, each is where alignment puts it.
Where they vary, one is known only by following the code from where it is
known to be entered: every entry the map and the header give, all followed
as one, on the bytes as they now are. So what one function enters in
another is known, a jump out of a function is followed, and what a write
into code changed is followed again.

What is merely after a return is not followed: it can be data, with code
that starts at any byte of it. Nor does what is after a call prove that no
jump is there: what was called can take the bytes after it for a table and
never come back to them.
"""

from collections.abc import (
    Callable,
    Collection,
    Mapping,
    Sequence,
)
from enum import Enum
from typing import Any

from glorp import entries
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    Reader,
    Read,
)
from glorp.lexparse.ast import ASTInstruction

DATA_KINDS:tuple[str, ...] = (
    "inline_data",
    "jump_table",
    "pointer",
    "processor",
)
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


def lengths_vary(instruction_set:Reader) -> bool:
    """
    Say whether where an instruction starts takes more than alignment.

    Args:
        instruction_set: the processor

    Returns:
        True when it does, so that some jumps are only possible
    """
    ret:bool = (instruction_set.longest > instruction_set.alignment)

    return ret

Effect = tuple[Any, ...]
"""
What one step of following leaves in the graph, as a kind and its details:
("start", address), ("inside", address), ("sure", address),
("flag",) for unsure code in no function, ("unsure", extent) and
("ref", source, target).
"""

Step = tuple[list[tuple[Address, tuple[Any, bool]]], list[Effect]]
"""
What following does at one place in one state: where it goes next, and the
effects.
"""


class Following:
    """
    What following the known code found, kept from one graph to the next.

    Following settles the state at each place from every root, and what each
    place leaves in the graph depends only on its settled state. When bytes
    change, only the places that can be reached from the changed ones are
    settled again, and the rest is kept. A change that would alter a place
    outside them is not followed that way: everything is settled again.
    """

    def __init__(self) -> None:
        """
        Start with nothing followed.
        """
        self._given:dict[Address, Any] = {}
        self.reset()

    def reset(self) -> None:
        """
        Forget everything that was found.
        """
        self._states:dict[Address, Any] = {}
        self._outs:dict[Address, list[tuple[Address, Any]]] = {}
        self._preds:dict[Address, set[Address]] = {}
        self._effects:dict[Address, list[Effect]] = {}
        self.decoded:dict[Address, Any] = {}
        self.starts:dict[Address, int] = {}
        self.inside:dict[Address, int] = {}
        self.sure:dict[Address, int] = {}
        self.unsure:dict[AddressRange, int] = {}
        self.loose:int = 0
        self._refs:dict[Address, list[Address]] = {}
        self._flat:list[tuple[Address, Address]]|None = None

    def references(self) -> list[tuple[Address, Address]]:
        """
        List what the known instructions say outright that they go to.

        Returns:
            each instruction's address and where it goes
        """
        if (self._flat is None):
            self._flat = [
                (source, target)
                for source, targets in self._refs.items()
                for target in targets
            ]

        ret:list[tuple[Address, Address]] = list(self._flat)

        return ret

    def settle(
        self,
        starts:Mapping[Address, Any],
        step:Callable[
            [Address, Any],
            tuple[list[tuple[Address, Any]], list[Effect], Any],
        ],
        join:Callable[[Any, Any], Any],
        dirty:Collection[Address],
    ) -> None:
        """
        Settle every place that is reached from the roots.

        Args:
            starts: each root and the state it is entered in
            step: for a place and its state, says where it goes next in
                  which states, what it leaves, and the state it was
                  decoded in (None where nothing was)
            join: keeps what two states agree on
            dirty: the places whose steps may now differ, since the last
                   time this was asked
        """
        if ((len(self._states) == 0) or (dict(starts) != self._given)):
            self.reset()
            self._given = dict(starts)
            self._run(dict(starts), step, join, set(self._given))
        else:
            try:
                self._again(step, join, dirty)
            except _Unsettled:
                self.reset()
                self._run(dict(starts), step, join, set(self._given))

    def _again(
        self,
        step:Callable[
            [Address, Any],
            tuple[list[tuple[Address, Any]], list[Effect], Any],
        ],
        join:Callable[[Any, Any], Any],
        dirty:Collection[Address],
    ) -> None:
        """
        Settle again what the changed places reach.

        Args:
            step: as for settle
            join: as for settle
            dirty: the places whose steps may now differ

        Raises:
            _Unsettled: when a place outside what they reach would change
        """
        cone:set[Address] = {
            place
            for place in dirty
            if (place in self._states)
        }
        waiting:list[Address] = list(cone)

        while (len(waiting) > 0):
            here:Address = waiting.pop()

            for target, _ in self._outs[here]:
                if (target not in cone):
                    cone.add(target)
                    waiting.append(target)

        # What arrives from outside, kept from the last time.
        arrivals:list[tuple[Address, Any]] = []

        for place in cone:
            for before in self._preds.get(place, ()):
                if (before not in cone):
                    arrivals.extend(
                        (target, state)
                        for target, state in self._outs[before]
                        if (target in cone)
                    )

        for place in cone:
            self._drop(place)

        fresh:dict[Address, Any] = {}

        for root, state in self._given.items():
            if (root in cone):
                fresh[root] = state

        for target, state in arrivals:
            if (target in fresh):
                fresh[target] = join(fresh[target], state)
            else:
                fresh[target] = state

        self._run(fresh, step, join, set(fresh), strict=True)

    def _run(
        self,
        arriving:dict[Address, Any],
        step:Callable[
            [Address, Any],
            tuple[list[tuple[Address, Any]], list[Effect], Any],
        ],
        join:Callable[[Any, Any], Any],
        added:set[Address],
        strict:bool=False,
    ) -> None:
        """
        Settle from places that are entered in states.

        Args:
            arriving: each place and the state it is entered in
            step: as for settle
            join: as for settle
            added: the places that are not settled from before
            strict: whether to refuse to change a place that was settled
                    before

        Raises:
            _Unsettled: when strict and such a place would change
        """
        self._states.update(arriving)
        waiting:list[Address] = list(arriving)

        # A join only ever forgets, so this ends.
        while (len(waiting) > 0):
            here:Address = waiting.pop()
            ways, effects, decoded = step(here, self._states[here])
            self._drop_found(here)
            self._outs[here] = ways
            self._effects[here] = effects
            self._take(here, effects)

            if (decoded is not None):
                self.decoded[here] = decoded

            for target, state in ways:
                self._preds.setdefault(target, set()).add(here)
                held:Any = state

                if (target in self._states):
                    held = join(self._states[target], state)

                is_new:bool = (target not in self._states)

                if ((is_new) or (held != self._states[target])):
                    if ((strict) and (not is_new) and (target not in added)):
                        raise _Unsettled()

                    self._states[target] = held
                    added.add(target)
                    waiting.append(target)

    def _drop(self, place:Address) -> None:
        """
        Forget a place and what it left.

        Args:
            place: it
        """
        self._drop_found(place)

        for target, _ in self._outs.pop(place, []):
            if (target in self._preds):
                self._preds[target].discard(place)

        self._effects.pop(place, None)
        self._states.pop(place, None)
        self.decoded.pop(place, None)

    def _drop_found(self, place:Address) -> None:
        """
        Take back what a place left in the graph.

        Args:
            place: it
        """
        for effect in self._effects.pop(place, []):
            self._count(effect, -1)

        if (place in self._refs):
            del self._refs[place]
            self._flat = None

        self.decoded.pop(place, None)

    def _take(self, place:Address, effects:list[Effect]) -> None:
        """
        Put what a place leaves in the graph.

        Args:
            place: it
            effects: what it leaves
        """
        for effect in effects:
            if (effect[0] == "ref"):
                self._refs.setdefault(place, []).append(effect[2])
                self._flat = None
            else:
                self._count(effect, 1)

    def _count(self, effect:Effect, change:int) -> None:
        """
        Count one effect more or less.

        Args:
            effect: it
            change: 1 or -1
        """
        kind:str = effect[0]

        if (kind == "ref"):
            pass
        elif (kind == "flag"):
            self.loose += change
        else:
            counts:dict[Any, int] = {
                "start": self.starts,
                "inside": self.inside,
                "sure": self.sure,
                "unsure": self.unsure,
            }[kind]
            counts[effect[1]] = counts.get(effect[1], 0) + change

            if (counts[effect[1]] == 0):
                del counts[effect[1]]


class _Unsettled(Exception):
    """
    A change reaches a place that was settled and outside what was redone.
    """


class StepCache:
    """
    What following did at each place, kept from one graph to the next so that
    only the places whose bytes changed are decoded again.

    A step depends on the bytes of the instruction, the state and whether
    every way there passed a call, and on what the map says, which does not
    change while one project is built.
    """

    def __init__(
        self,
        locate:Callable[[AddressRange], Any],
        longest:int,
    ) -> None:
        """
        Start empty.

        Args:
            locate: finds where an address range is in its file, as a place
                    with `sha1`, `start` and `end`, or None
            longest: the most bytes an instruction takes
        """
        self._locate:Callable[[AddressRange], Any] = locate
        self._longest:int = longest
        self._steps:dict[tuple[Address, Any, bool], Step] = {}
        self.following:Following = Following()
        self.dirty:set[Address] = set()
        self._at:dict[tuple[str, int], list[tuple[Address, Any, bool]]] = {}

    def get(self, key:tuple[Address, Any, bool]) -> Step|None:
        """
        Give a step that was kept.

        Args:
            key: the place, its state and whether every way passed a call

        Returns:
            it, or None
        """
        ret:Step|None = self._steps.get(key)

        return ret

    def keep(self, key:tuple[Address, Any, bool], step:Step) -> None:
        """
        Keep a step, unless its place is in no file.

        Args:
            key: the place, its state and whether every way passed a call
            step: what was done there
        """
        place:Any = self._locate(AddressRange(key[0], key[0].offset + 1))

        if (place is not None):
            self._steps[key] = step
            self._at.setdefault((place["sha1"], place["start"]), []).append(
                key
            )

    def forget(self, place:Any) -> None:
        """
        Drop every step that read a byte of a place in a file: those that
        start up to the longest instruction before it, or inside it.

        Args:
            place: where bytes changed, with `sha1`, `start` and `end`
        """
        first:int = max(0, place["start"] - (self._longest - 1))

        if (len(self._steps) > 0):
            for offset in range(first, place["end"]):
                for key in self._at.pop((place["sha1"], offset), []):
                    self._steps.pop(key, None)
                    self.dirty.add(key[0])


class KnownCode:
    """
    One graph of the code that is known, and of what it refers to.

    It is followed once, when first asked, from every root at once. Build
    another when the bytes change.
    """

    def __init__(
        self,
        instruction_set:Reader,
        read:Read,
        functions:Sequence[entries.Function],
        annotations:Sequence[entries.Annotation],
        entry_states:Mapping[Address, Mapping[str, Any]],
        entered:Collection[Address],
        steps:StepCache|None=None,
    ) -> None:
        """
        Get ready to say. Nothing is followed until it is asked about.

        Args:
            instruction_set: the processor
            read: reads the bytes as they now are
            functions: the map's functions
            annotations: the map's annotations
            entry_states: the facts said of places
            entered: every place known to be entered: the map's, its
                     jump tables' and the header's
            steps: what following did before, kept by whoever builds graphs
                   over bytes that change, or None
        """
        self._steps:StepCache|None = steps
        self._following:Following = Following()

        if (steps is not None):
            self._following = steps.following

        self.varies:bool = lengths_vary(instruction_set)
        self._isa:Reader = instruction_set
        self._read:Read = read
        self._said:Mapping[Address, Mapping[str, Any]] = entry_states
        self._entered:Collection[Address] = entered
        self._extents:list[AddressRange] = []
        self._tabled:list[AddressRange] = []
        self._data:list[AddressRange] = []

        # What the lists above say of a place, kept: they are made once, and
        # a place is asked about in every pass of following.
        self._extent_memo:dict[Address, AddressRange|None] = {}
        self._tabled_memo:dict[Address, bool] = {}
        self._past_data_memo:dict[Address, Address|None] = {}
        self._no_return:set[Address] = set()
        self._is_followed:bool = False

        # What following finds, as it was when it was followed.
        self._starts:set[Address] = set()
        self._inside:set[Address] = set()
        self._sure:set[Address] = set()
        self._unsure:set[AddressRange] = set()
        self._is_loose_unsure:bool = False
        self._references:list[tuple[Address, Address]] = []
        self._decoded_in:dict[Address, Any] = {}

        self._take_map(functions, annotations)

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
            self._follow()

            if (address in self._starts):
                ret = Found.JUMP
            elif ((address in self._sure) and (not self._is_unsure(address))):
                ret = Found.INSIDE
            else:
                ret = Found.POSSIBLE

        return ret

    def found_in_value(self, address:Address, changes:bool) -> Found:
        """
        Say what a candidate is in and around a value a patch writes.

        Args:
            address: where it starts
            changes: whether the value changes known code, as
                changes_code says; asked once for the value, as a large
                one holds many candidates

        Returns:
            a jump where it starts an instruction or the value changes
            one, as that moves what is known, and otherwise possible
        """
        ret:Found = Found.POSSIBLE

        if (self.found_at(address) == Found.JUMP):
            ret = Found.JUMP
        elif (changes):
            ret = Found.JUMP
        else:
            # What was inside need not be, with other bytes there.
            ret = Found.POSSIBLE

        return ret

    def changes_code(self, span:AddressRange) -> bool:
        """
        Say whether a range has some of a known instruction in it.

        Args:
            span: the range

        Returns:
            True when it has
        """
        ret:bool = False

        self._follow()

        distance:int = 0
        known:int = len(self._starts) + len(self._inside)

        if (known < span.length):
            # A large value, as a copy is, is quicker asked the other way.
            ret = any(
                span.contains(address)
                for address in self._starts | self._inside
            )
        else:
            while ((not ret) and (distance < span.length)):
                here:Address = span.start.plus(distance)
                ret = ((here in self._starts) or (here in self._inside))
                distance += 1

        return ret

    def roots(self) -> frozenset[Address]:
        """
        Give the places it was told are entered, which it follows from.

        Returns:
            them
        """
        ret:frozenset[Address] = frozenset(self._entered)

        return ret

    def references(self) -> list[tuple[Address, Address]]:
        """
        List what known code says outright that it jumps, branches or
        calls to.

        Returns:
            each known instruction's address and where it goes
        """
        self._follow()

        ret:list[tuple[Address, Address]] = list(self._references)

        return ret

    def starts(self) -> frozenset[Address]:
        """
        Give where every known instruction starts.

        Returns:
            them
        """
        self._follow()

        ret:frozenset[Address] = frozenset(self._starts)

        return ret

    def unfollowed(self) -> list[AddressRange]:
        """
        List the functions that could not all be followed: an indirect
        jump whose table is not said, bytes that do not decode, or a run
        off the function's end.

        Returns:
            their extents, in order
        """
        self._follow()

        ret:list[AddressRange] = sorted(
            self._unsure,
            key=lambda span: (str(span.start.bank), span.start.offset),
        )

        return ret

    def is_whole(self) -> bool:
        """
        Say whether every way on from every root was followed.

        Returns:
            True when nothing, in a function or in none, was left unsure
        """
        self._follow()

        ret:bool = ((len(self._unsure) == 0) and (not self._is_loose_unsure))

        return ret

    def state_at(self, address:Address) -> Any:
        """
        Give the state a known instruction was decoded in.

        Args:
            address: where it starts

        Returns:
            the state, once every way to it is joined

        Raises:
            KeyError: when no known instruction starts there
        """
        self._follow()

        ret:Any = self._decoded_in[address]

        return ret

    def _take_map(
        self,
        functions:Sequence[entries.Function],
        annotations:Sequence[entries.Annotation],
    ) -> None:
        """
        Keep what the map says that following needs.

        Args:
            functions: the map's functions
            annotations: the map's annotations
        """
        owners:set[str] = set()

        for annotation in annotations:
            kind:str = annotation["kind"]

            if (kind in DATA_KINDS):
                self._data.append(annotation["span"])

            if (kind == "no_return"):
                self._no_return.add(annotation["span"].start)

            if (kind == "jump_table"):
                owners.add(annotation["owner"])

        for function in functions:
            extent:AddressRange|None = function["found"]

            if (extent is not None):
                self._extents.append(extent)

                if (function["symbol"] in owners):
                    self._tabled.append(extent)

        self._extent_memo = {}
        self._tabled_memo = {}
        self._past_data_memo = {}

    def _follow(self) -> None:
        """
        Follow every root at once, the first time anything is asked.
        """
        if ((not self._is_followed) and (self.varies)):
            starts:dict[Address, tuple[Any, bool]] = {}

            for root in self._entered:
                if (self._is_readable(root)):
                    starts[root] = (
                        self._isa.initial_state(self._said.get(root)),
                        False,
                    )

            dirty:set[Address] = set()

            if (self._steps is not None):
                dirty = self._steps.dirty
                self._steps.dirty = set()

            found:Following = self._following
            found.settle(starts, self._next_places, self._joined, dirty)
            self._starts = set(found.starts)
            self._inside = set(found.inside)
            self._sure = set(found.sure)
            self._unsure = set(found.unsure)
            self._is_loose_unsure = (found.loose > 0)
            self._references = found.references()
            self._decoded_in = dict(found.decoded)

        self._is_followed = True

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

    def _next_places(
        self,
        here:Address,
        state:tuple[Any, bool],
    ) -> tuple[list[tuple[Address, tuple[Any, bool]]], list[Effect], Any]:
        """
        Say what is next after a place, and what it leaves in the graph.

        Args:
            here: the place
            state: what reaches it, and whether every way passed a call

        Returns:
            each next place and the state that goes to it, what the place
            leaves, and the state it was decoded in (None for data)
        """
        past_data:Address|None = None

        if (here in self._past_data_memo):
            past_data = self._past_data_memo[here]
        else:
            for span in self._data:
                if (span.contains(here)):
                    past_data = span.start.plus(span.length)

            self._past_data_memo[here] = past_data

        ret:tuple[
            list[tuple[Address, tuple[Any, bool]]],
            list[Effect],
            Any,
        ] = ([], [], None)

        if (past_data is not None):
            ret = ([(past_data, state)], [], None)
        else:
            ret = self._after_instruction(here, state)

        return ret

    def _after_instruction(
        self,
        here:Address,
        state:tuple[Any, bool],
    ) -> tuple[list[tuple[Address, tuple[Any, bool]]], list[Effect], Any]:
        """
        Note an instruction and say what is next after it.

        Args:
            here: where it is
            state: what reaches it, and whether every way passed a call

        Returns:
            each next place and the state that goes to it, what it leaves,
            and the state it was decoded in
        """
        after, has_called = state

        if (here in self._said):
            after = self._isa.next_state(
                self._isa.assumed(self._said[here]),
                after,
            )

        key:tuple[Address, Any, bool] = (here, after, has_called)
        step:Step|None = None

        if (self._steps is not None):
            step = self._steps.get(key)

        if (step is None):
            step = self._step(here, after, has_called)

            if (self._steps is not None):
                self._steps.keep(key, step)

        return step[0], step[1], after

    def _step(self, here:Address, after:Any, has_called:bool) -> Step:
        """
        Work out what is next after an instruction, and what it leaves.

        Args:
            here: where it is
            after: the state it is decoded in
            has_called: whether every way to it passed a call

        Returns:
            each next place with the state that goes to it, and the effects
        """
        ways:list[tuple[Address, tuple[Any, bool]]] = []
        effects:list[Effect] = []
        code:bytes|None = self._bytes_at(here)

        if (code is None):
            effects.append(self._loose(here))
        else:
            # What cannot be read proves nothing, and is not guessed past.
            try:
                node, length = self._isa.decode(
                    code,
                    here,
                    after,
                    lambda _: None,
                )
                self._note(here, node, length, has_called, effects)

                if (self._isa.is_call(node)):
                    has_called = True

                for place, left in self._ways_on(
                    here,
                    node,
                    length,
                    after,
                    effects,
                ):
                    ways.append((place, (left, has_called)))
            except (LookupError, ValueError):
                effects.append(self._loose(here))

        return ways, effects

    def _note(
        self,
        here:Address,
        node:ASTInstruction,
        length:int,
        has_called:bool,
        effects:list[Effect],
    ) -> None:
        """
        Say where an instruction is.

        Args:
            here: where it starts
            node: the instruction
            length: how long it is
            has_called: whether every way to it passed a call
            effects: where to put what it leaves
        """
        effects.append(("start", here))

        for distance in range(1, length):
            effects.append(("inside", here.plus(distance)))

            if (not has_called):
                effects.append(("sure", here.plus(distance)))

        if (
            (self._isa.is_indirect_jump(node)) and
            (not self._is_tabled(here))
        ):
            effects.append(self._loose(here))

    def _ways_on(
        self,
        here:Address,
        node:ASTInstruction,
        length:int,
        state:Any,
        effects:list[Effect],
    ) -> list[tuple[Address, Any]]:
        """
        Say where an instruction goes, and what it refers to.

        Args:
            here: where it is
            node: the instruction
            length: how long it is
            state: what is so there
            effects: where to put what it refers to

        Returns:
            each next place, and the state that goes to it
        """
        ret:list[tuple[Address, Any]] = []
        after:Any = self._isa.next_state(node, state)
        taken:AddressRange = AddressRange(here, here.offset + length)
        goes_on, _ = self._isa.following(node)

        for source, target in self._isa.direct_targets([taken], self._read):
            # Its operand's bytes are tried as well, and are not it.
            if (source == here):
                target = self._isa.settled(source, target, state)
                effects.append(("ref", source, target))

                if (target in self._no_return):
                    goes_on = False

                # Code that is not in the files is no one's to follow.
                if (self._is_readable(target)):
                    ret.append((target, after))

        if (goes_on):
            following:Address = here.plus(length)
            extent:AddressRange|None = self._extent_of(here)

            # Running off a function's end is a sign of a wrong width.
            if ((extent is not None) and (not extent.contains(following))):
                effects.append(("unsure", extent))
            else:
                ret.append((following, after))

        return ret

    def _bytes_at(self, here:Address) -> bytes|None:
        """
        Read as much of an instruction's longest length as there is.

        Args:
            here: where it starts

        Returns:
            the bytes, or None when not even one can be read
        """
        ret:bytes|None = None
        length:int = self._isa.longest

        while ((ret is None) and (length > 0)):
            ret = self._read(AddressRange(here, here.offset + length))
            length -= 1

        return ret

    def _is_readable(self, address:Address) -> bool:
        """
        Say whether a place is in the files.

        Args:
            address: the place

        Returns:
            True when its byte can be read
        """
        held:bytes|None = self._read(AddressRange(address, address.offset + 1))
        ret:bool = (held is not None)

        return ret

    def _extent_of(self, address:Address) -> AddressRange|None:
        """
        Find the mapped function a place is in.

        Args:
            address: the place

        Returns:
            its extent, or None when it is in none
        """
        ret:AddressRange|None = None

        if (address in self._extent_memo):
            ret = self._extent_memo[address]
        else:
            for extent in self._extents:
                if (extent.contains(address)):
                    ret = extent

            self._extent_memo[address] = ret

        return ret

    def _is_tabled(self, address:Address) -> bool:
        """
        Say whether a place's indirect jumps have their targets said.

        Args:
            address: the place

        Returns:
            True when it is in a function that owns a jump table
        """
        ret:bool = False

        if (address in self._tabled_memo):
            ret = self._tabled_memo[address]
        else:
            for extent in self._tabled:
                if (extent.contains(address)):
                    ret = True

            self._tabled_memo[address] = ret

        return ret

    def _loose(self, address:Address) -> Effect:
        """
        Say what it leaves that not every way on from a place could be
        followed.

        Args:
            address: the place

        Returns:
            that its function is unsure, or that code in no function is
        """
        extent:AddressRange|None = self._extent_of(address)
        ret:Effect = ("flag",)

        if (extent is not None):
            ret = ("unsure", extent)

        return ret

    def _is_unsure(self, address:Address) -> bool:
        """
        Say whether code around a place may go where it was not followed.

        Args:
            address: the place

        Returns:
            True when the function it is in, or the code in no function
            where it is in none, could not all be followed
        """
        extent:AddressRange|None = self._extent_of(address)
        ret:bool = self._is_loose_unsure

        if (extent is not None):
            ret = (extent in self._unsure)

        return ret
