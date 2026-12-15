"""
The patcher: one fold of patches over a game's files, in memory.

Nothing here writes a file. A list of patches comes out the same given at
once or one at a time, as each is checked against what is there when its
turn comes. See docs/design.md, "How it is run".
"""

import functools
from collections.abc import (
    Collection,
    Iterable,
    Mapping,
)
from typing import (
    Optional,
    TypedDict,
)

from glorp import (
    condition,
    decoder,
    entries,
    free_space,
    image,
    layout,
    values,
)
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    InstructionSet,
    Read,
)
from glorp.project import (
    Patch,
    Project,
)

VARIABLE:str = "variable"
"""
The kind of a write that sets a variable.
"""

FUNCTION:str = "function"
"""
The kind of a write that replaces a function.
"""

APPLIED:str = "applied"
"""
What became of a patch that wrote.
"""

UNCHANGED:str = "unchanged"
"""
What became of a patch that was already so.
"""

SKIPPED:str = "skipped"
"""
What became of a patch whose condition is never.
"""


Word = tuple[str, int]
"""
tuple[a file's checksum, which of its words]
"""


class Written(TypedDict):
    """
    What one patch wrote: where, and never the bytes.

    Keys:
        patch: the project's name and the patch's
        kind: a variable or a function
        span: the addresses
        place: the same in the files
        runs: a function's runs of instructions
        entered: its labels' addresses
        was: what was code there in the user's copy
        starts: how far in each instruction starts, where alignment does
                not say, or none
    """

    patch:str
    kind:str
    span:AddressRange
    place:image.Place
    runs:list[AddressRange]
    entered:list[Address]
    was:list[AddressRange]
    starts:list[int]


class Step(TypedDict):
    """
    What became of one patch.

    Keys:
        patch: the project's name and the patch's
        release: the release it was read for
        outcome: applied, unchanged or skipped
        grade: the weakest free space its code was given, or None
    """

    patch:str
    release:str
    outcome:str
    grade:str|None


class State:
    """
    A game's files partway through being patched.
    """

    def __init__(
        self,
        originals:Mapping[str, bytes],
        current:Optional[Mapping[str, bytes|bytearray]]=None,
    ) -> None:
        """
        Start from some files.

        Args:
            originals: the files as they came, by checksum
            current: the same as patched so far, or None if they are not
        """
        self.originals:Mapping[str, bytes] = originals
        self.current:dict[str, bytearray] = {}
        self.segments:list[image.Segment] = []
        self.written:list[Written] = []
        self.steps:list[Step] = []

        for sha1, data in originals.items():
            self.current[sha1] = bytearray(data)

        if (current is not None):
            for sha1, data in current.items():
                self.current[sha1] = bytearray(data)

    def copy(self) -> "State":
        """
        Make one that can be changed without changing this.

        Returns:
            the copy
        """
        ret:State = State(self.originals, self.current)
        ret.segments.extend(self.segments)
        ret.written.extend(self.written)
        ret.steps.extend(self.steps)

        return ret


class Patcher:
    """
    Applies one project's patches to a state, all or none.
    """

    def __init__(self, project:Project, state:State) -> None:
        """
        Get ready to apply a project.

        Args:
            project: the project
            state: what it goes over, which is not changed

        Raises:
            ValueError: when the two disagree about what is where
        """
        self._project:Project = project
        self._isa:InstructionSet = project.platform.instruction_set
        self._state:State = state.copy()
        self._starts_of:dict[AddressRange, set[Address]] = {}

        image.add_segments(self._state.segments, project.segments)

        self._original:image.Image = image.Image(
            self._state.originals,
            self._state.segments,
        )
        self._current:image.Image = image.Image(
            self._state.current,
            self._state.segments,
        )
        self._jumps:list[tuple[Address, Address]]|None = None
        self._jumps_of:dict[int, list[tuple[Address, Address]]] = {}

        # What each check read, so that only what could change is done again.
        self._readers:dict[Word, set[int]] = {}
        self._checked:set[int] = set()

        self._check_known_entries()

    def apply(self, chosen:Optional[Iterable[str]]=None) -> State:
        """
        Apply patches, in order.

        Args:
            chosen: their names in the order wanted, or None for all

        Returns:
            the new state. The one given is as it was.

        Raises:
            LookupError: when something needed is not to be had
            NotImplementedError: when it needs what is not built
            ValueError: when one cannot be applied, so that none is
        """
        for patch in self._chosen(chosen):
            # What fails inside does not know which patch it was for.
            try:
                self._apply_one(patch)
            except LookupError as error:
                raise LookupError(f"{self._titled(patch)}: {error}") from error
            except ValueError as error:
                raise ValueError(f"{self._titled(patch)}: {error}") from error

        ret:State = self._state

        return ret

    def _chosen(self, chosen:Iterable[str]|None) -> list[Patch]:
        """
        Find the patches asked for.

        Args:
            chosen: their names, or None for all

        Returns:
            the patches, in the order asked

        Raises:
            LookupError: when a name is not one
        """
        ret:list[Patch] = []
        by_name:dict[str, Patch] = {}

        for patch in self._project.patches:
            by_name[patch["name"]] = patch

        if (chosen is None):
            ret.extend(self._project.patches)
        else:
            for name in chosen:
                if (name not in by_name):
                    raise LookupError(
                        f"{self._project.title} has no patch {name!r}. It " +
                        f"has {', '.join(by_name) or 'none'}"
                    )

                ret.append(by_name[name])

        return ret

    def _titled(self, patch:Patch) -> str:
        """
        Write a patch's name with its project's.

        Args:
            patch: the patch

        Returns:
            the two
        """
        ret:str = f"{self._project.title}: {patch['name']}"

        return ret

    def _apply_one(self, patch:Patch) -> None:
        """
        Apply one patch to the state.

        Args:
            patch: the patch

        Raises:
            ValueError: when its condition cannot be known from files
        """
        outcome:str = SKIPPED
        grade:str|None = None
        when:bool|None = condition.holds(patch["when"], condition.unknown)

        if (when is None):
            raise ValueError(
                "its condition looks at memory, so it needs a running " +
                "game and cannot be built into files"
            )

        if (when):
            if (patch["variable"] is not None):
                outcome = self._set_variable(patch, patch["variable"])
            else:
                outcome, grade = self._replace(patch, patch["function"])

        if (outcome == APPLIED):
            self._check_code()

        self._state.steps.append(Step(
            patch=self._titled(patch),
            release=self._project.release,
            outcome=outcome,
            grade=grade,
        ))

    def _set_variable(self, patch:Patch, variable:values.Variable) -> str:
        """
        Set a variable.

        Args:
            patch: the patch
            variable: the variable

        Returns:
            what became of it

        Raises:
            ValueError: when a guard does not hold or code is there
        """
        for guard in variable["guards"]:
            allowed:bool|None = condition.holds(guard, condition.unknown)

            if (allowed is None):
                raise ValueError(
                    f"{variable['name']}'s guard looks at memory, so it " +
                    "needs a running game and cannot be built into files"
                )

            if (not allowed):
                raise ValueError(
                    f"{variable['name']}'s guard says it is never written"
                )

        span:AddressRange = variable["span"]
        place:image.Place = self._place_of(span)

        for other in self._state.written:
            if ((other["kind"] == FUNCTION) and
                (image.overlaps(place, other["place"]))):
                raise ValueError(
                    f"{span} is inside what {other['patch']} replaced"
                )

        code:bytes = self._value_of(patch, span)
        record:Written = Written(
            patch=self._titled(patch),
            kind=VARIABLE,
            span=span,
            place=place,
            runs=[],
            entered=[],
            was=[],
            starts=[],
        )
        ret:str = self._write(record, code)

        # A value that is an instruction can be a jump.
        self._check_jumps_out([self._words_of(span)], self._current.read)

        return ret

    def _value_of(self, patch:Patch, span:AddressRange) -> bytes:
        """
        Find the bytes a variable is to be.

        Args:
            patch: the patch
            span: the variable

        Returns:
            the bytes, from the user's copy for "original"

        Raises:
            LookupError: when the copy cannot be read there
        """
        found:bytes|None = patch["value"]

        if (found is None):
            found = self._original.read(span)

        if (found is None):
            raise LookupError(f"{span} of the user's copy cannot be read")

        ret:bytes = found

        return ret

    def _replace(
        self,
        patch:Patch,
        function:entries.Function,
    ) -> tuple[str, str|None]:
        """
        Put a body over a function and fill what is left of it.

        Args:
            patch: the patch
            function: the function

        Returns:
            what became of it, and the grade of any free space used

        Raises:
            ValueError: when it does not fit or cannot go there
        """
        extent:AddressRange = function["found"]
        laid:layout.Layout = layout.Layout(
            [self._isa],
            self._project.symbols,
            self._original.read,
            self._current.read,
        )
        placed:layout.Placement = laid.add(
            self._project.lowered.machine_body(patch["body"], function),
            extent.start,
            extent,
            self._project.entry_states.get(extent.start),
        )

        if (placed.span.length == 0):
            raise ValueError(
                f"{self._titled(patch)}: {patch['body']} has no code, so " +
                "whoever called it would run into the fill. A function " +
                "that does nothing is pass"
            )

        self._check_room(patch, extent, placed.span.length)

        code:bytes = laid.build()[0]["code"]

        if (len(code) < extent.length):
            code += self._isa.fill(extent.length - len(code))

        span:AddressRange = AddressRange(
            extent.start,
            extent.start.offset + len(code),
        )
        record:Written = Written(
            patch=self._titled(patch),
            kind=FUNCTION,
            span=span,
            place=self._place_of(span),
            runs=placed.code_runs(),
            entered=sorted(placed.labels.values(), key=_offset_of),
            was=placed.found_code(),
            starts=placed.instruction_starts(),
        )
        outcome:str = UNCHANGED

        if (not self._is_already(record, code)):
            self._check_unwritten(record)
            self._check_not_entered(function, span)
            self._check_jumps_out(
                record["runs"],
                layout.Memory(
                    [layout.Emitted(address=span.start, code=code)],
                    None,
                ).read,
                _starts_in(record),
            )
            outcome = self._write(record, code)

        grade:str|None = None

        if (span.end > extent.end):
            used:free_space.Grade|None = free_space.weakest_used(
                self._project.free,
                AddressRange(extent.start.plus(extent.length), span.end),
                patch["needs"],
            )

            if (used is not None):
                grade = used.name.lower()

        ret:tuple[str, str|None] = (outcome, grade)

        return ret

    def _check_room(
        self,
        patch:Patch,
        extent:AddressRange,
        length:int,
    ) -> None:
        """
        Refuse a body that does not fit.

        Args:
            patch: the patch
            extent: what it replaces
            length: how long it is

        Raises:
            ValueError: when it does not, saying by how much
        """
        after:Address = extent.start.plus(extent.length)
        needs:free_space.Grade = patch["needs"]
        stretches:list[free_space.Free] = self._project.free
        room:int = extent.length + free_space.room_after(
            stretches,
            after,
            needs,
        )

        if (length > room):
            message:str = (
                f"{patch['body']} is {length} bytes and there is room for " +
                f"{room}, so it is {length - room} bytes short. Room is the " +
                "function and what is free directly after it, graded " +
                f"{needs.name.lower()} or surer"
            )

            raise ValueError(message + self._accept_hint(
                patch,
                after,
                length - extent.length,
            ))

    def _accept_hint(self, patch:Patch, after:Address, wanted:int) -> str:
        """
        Say whether weaker free space would be room enough.

        Args:
            patch: the patch
            after: where the room starts
            wanted: how much is needed

        Returns:
            the surest grade that would do, as a hint, or nothing
        """
        ret:str = ""

        # Weakest first, so the surest that would do is the last word.
        for weaker in sorted(free_space.Grade):
            if (weaker < patch["needs"]):
                more:int = free_space.room_after(
                    self._project.free,
                    after,
                    weaker,
                )

                if (more >= wanted):
                    ret = f". It would fit with accept: {weaker.name.lower()}"

        return ret

    def _is_already(self, record:Written, code:bytes) -> bool:
        """
        Say whether a function is replaced by just this already.

        Args:
            record: what would be written
            code: its bytes

        Returns:
            True when it is
        """
        ret:bool = False

        for other in self._state.written:
            if ((other["kind"] == FUNCTION) and
                (other["place"] == record["place"])):
                ret = (self._current.read(record["span"]) == code)

        return ret

    def _check_unwritten(self, record:Written) -> None:
        """
        Refuse to replace what another patch wrote.

        Args:
            record: what would be written

        Raises:
            ValueError: when another is there
        """
        for other in self._state.written:
            if (image.overlaps(record["place"], other["place"])):
                raise ValueError(
                    f"{record['span']} is already written by " +
                    f"{other['patch']}. To change that, build again from " +
                    "the originals without it"
                )

    def _check_known_entries(self) -> None:
        """
        Refuse a map that enters the middle of what is replaced already.

        Raises:
            ValueError: when it does
        """
        for written in self._state.written:
            if (written["kind"] == FUNCTION):
                for address, where in self._entry_points():
                    if (_is_inside(address, written["span"])):
                        raise ValueError(
                            f"{where} is entered at {address}, inside " +
                            f"what {written['patch']} replaced"
                        )

    def _entry_points(self) -> list[tuple[Address, str]]:
        """
        List the places the map says are entered.

        Returns:
            each and where that is written
        """
        ret:list[tuple[Address, str]] = []

        for function in self._project.functions:
            if (function["found"] is not None):
                ret.append((function["found"].start, function["where"]))

        for annotation in self._project.annotations:
            if (annotation["kind"] in ("inner_entry", "no_return")):
                ret.append((annotation["span"].start, annotation["where"]))

        return ret

    def _check_not_entered(
        self,
        function:entries.Function,
        span:AddressRange,
    ) -> None:
        """
        Refuse to write over a place that is entered from outside.

        Args:
            function: the function being replaced
            span: all that would be written

        Raises:
            ValueError: when there is one, saying how it is known
        """
        faults:list[str] = []
        known:list[tuple[Address, str]] = self._entry_points()
        known.extend(self._table_targets(function, span))

        for address, where in known:
            if (_is_inside(address, span)):
                faults.append(f"{where} enters at {address}")

        for source, target in self._jumps_into(span):
            if (not self._is_data(source)):
                faults.append(
                    f"the jump or branch at {source} enters at {target} " +
                    "(if that is data, say inline_data there)"
                )

        if (len(faults) > 0):
            raise ValueError(
                f"{span} is entered in the middle, so it cannot be " +
                "replaced whole: " + "; ".join(faults)
            )

    def _table_targets(
        self,
        function:entries.Function,
        span:AddressRange,
    ) -> list[tuple[Address, str]]:
        """
        Read where the jump tables that outlive a function point.

        Args:
            function: the function being replaced
            span: all that would be written

        Returns:
            each target and which table's it is

        Raises:
            LookupError: when a table cannot be read
        """
        ret:list[tuple[Address, str]] = []
        width:int = self._project.platform.pointer_bytes

        for table in self._project.annotations:
            place:AddressRange = table["span"]

            if (
                (table["kind"] == "jump_table") and
                (table["owner"] != function["symbol"]) and
                (not place.overlaps(span))
            ):
                held:bytes|None = self._current.read(place)

                if (held is None):
                    raise LookupError(
                        f"{table['where']} cannot be read, and may point " +
                        "into what is being replaced"
                    )

                for start in range(0, len(held), width):
                    number:int = int.from_bytes(
                        held[start:start + width],
                        self._isa.byte_order,
                    )
                    ret.append((
                        self._project.platform.address(number),
                        table["where"],
                    ))

        return ret

    def _jumps_into(
        self,
        span:AddressRange,
    ) -> list[tuple[Address, Address]]:
        """
        List the direct jumps into a range from outside it, as it now is.

        Args:
            span: the range

        Returns:
            each one's address and target
        """
        ret:list[tuple[Address, Address]] = []

        # The whole game is looked through once, then only what changed.
        if (self._jumps is None):
            spans:list[AddressRange] = []

            for segment in self._state.segments:
                spans.append(segment["span"])

            self._jumps = self._isa.direct_targets(spans, self._original.read)

        for source, target in self._jumps:
            if (_enters(source, target, span)):
                if (
                    (not self._is_written(source)) and
                    (not self._is_inside_instruction(source))
                ):
                    ret.append((source, target))

        for number, written in enumerate(self._state.written):
            found:list[tuple[Address, Address]] = []

            if (written["kind"] == FUNCTION):
                # Nothing can be written over a replaced function again.
                if (number not in self._jumps_of):
                    self._jumps_of[number] = self._isa.direct_targets(
                        written["runs"],
                        self._current.read,
                    )

                starts:set[Address] = _starts_in(written)
                found = []

                for source, target in self._jumps_of[number]:
                    if ((len(starts) == 0) or (source in starts)):
                        found.append((source, target))
            else:
                found = self._isa.direct_targets(
                    [self._words_of(written["span"])],
                    self._current.read,
                )

            for source, target in found:
                if (_enters(source, target, span)):
                    ret.append((source, target))

        return ret

    def _words_of(self, span:AddressRange) -> AddressRange:
        """
        Widen a range to whole instructions.

        Args:
            span: the range

        Returns:
            the widened one
        """
        size:int = self._isa.alignment

        # One can begin before what was written and end after it.
        around:int = self._isa.longest - size
        back:int = min(around, span.start.offset)
        first:Address = span.start.plus(-back)
        start:Address = first.plus(-(first.offset % size))
        end:int = span.end + around
        end += (-end) % size

        for segment in self._state.segments:
            held:AddressRange = segment["span"]

            # Past a segment's edge there is nothing to be read.
            if ((held.contains(span.start)) and (span.end <= held.end)):
                if (start.offset < held.start.offset):
                    start = held.start

                end = min(end, held.end)
        ret:AddressRange = AddressRange(start, end)

        return ret

    def _is_written(self, address:Address) -> bool:
        """
        Say whether a word has been patched.

        Args:
            address: the word

        Returns:
            True when some of it has
        """
        ret:bool = False
        word:AddressRange = AddressRange(
            address,
            address.offset + self._isa.alignment,
        )
        place:image.Place|None = self._original.place_of(word)

        if (place is not None):
            for written in self._state.written:
                if (image.overlaps(place, written["place"])):
                    ret = True

        return ret

    def _is_data(self, address:Address) -> bool:
        """
        Say whether the map says a word is not an instruction.

        Args:
            address: the word

        Returns:
            True when it does
        """
        ret:bool = False

        for annotation in self._project.annotations:
            if (annotation["kind"] in ("inline_data", "jump_table")):
                if (annotation["span"].contains(address)):
                    ret = True

        return ret

    def _is_inside_instruction(self, address:Address) -> bool:
        """
        Say whether the map shows that no instruction starts at a place.

        It does where the place is in a function that decodes whole, with
        nothing said to enter it between two of its instructions. Where
        that cannot be known, the place may be a jump.

        Args:
            address: the place

        Returns:
            True when none does
        """
        ret:bool = False

        varies:bool = (self._isa.longest > self._isa.alignment)

        for function in self._project.functions:
            extent:AddressRange|None = function["found"]

            if (
                (varies) and
                (extent is not None) and
                (extent.contains(address))
            ):
                if (extent not in self._starts_of):
                    self._starts_of[extent] = self._decoded(extent)

                starts:set[Address] = self._starts_of[extent]
                ret = ((len(starts) > 0) and (address not in starts))

        return ret

    def _decoded(self, extent:AddressRange) -> set[Address]:
        """
        Find where instructions start in a function of the user's copy.

        Args:
            extent: the function

        Returns:
            each place, or none where that cannot be known
        """
        data:list[AddressRange] = []

        for annotation in self._project.annotations:
            if (annotation["kind"] in ("inline_data", "jump_table")):
                if (extent.contains(annotation["span"].start)):
                    data.append(annotation["span"])

        reading:decoder.Decoder = decoder.Decoder(
            self._isa,
            self._original.read,
        )
        ret:set[Address] = set()

        # One that does not decode just proves nothing.
        try:
            reading.decode(
                "read",
                extent,
                inline_data=data,
                said=self._project.entry_states,
            )
            ret = reading.starts
        except (LookupError, ValueError):
            ret = set()

        for address, _ in self._entry_points():
            if ((extent.contains(address)) and (address not in ret)):
                ret = set()

        return ret

    def _check_jumps_out(
        self,
        runs:list[AddressRange],
        read:Read,
        starts:Collection[Address]=(),
    ) -> None:
        """
        Refuse what jumps into the middle of a replaced function.

        Args:
            runs: what is being written
            read: gives its bytes
            starts: where its instructions start, or none where any
                    candidate may be one

        Raises:
            ValueError: when it does
        """
        for source, target in self._isa.direct_targets(runs, read):
            is_jump:bool = ((len(starts) == 0) or (source in starts))

            for other in self._state.written:
                if ((is_jump) and
                    (other["kind"] == FUNCTION) and
                    (_enters(source, target, other["span"]))):
                    raise ValueError(
                        f"the jump at {source} goes to {target}, inside " +
                        f"what {other['patch']} replaced"
                    )

    def _place_of(self, span:AddressRange) -> image.Place:
        """
        Find where a range is in the files given.

        Args:
            span: the range

        Returns:
            its place

        Raises:
            LookupError: when it is not in them
        """
        found:image.Place|None = self._current.place_of(span)

        if (found is None):
            raise LookupError(
                f"{span} is in no file, as RAM the game fills when it runs " +
                "is not, so it cannot be built into files"
            )

        if (found["sha1"] not in self._state.current):
            raise LookupError(
                f"{span} is in the file with SHA-1 {found['sha1']}, which " +
                "was not given"
            )

        if (found["end"] > len(self._state.current[found["sha1"]])):
            raise LookupError(f"{span} runs off the end of its file")

        ret:image.Place = found

        return ret

    def _write(self, record:Written, code:bytes) -> str:
        """
        Write into the state's copy and note who did.

        Args:
            record: what is written
            code: the bytes

        Returns:
            what became of it
        """
        place:image.Place = record["place"]
        data:bytearray = self._state.current[place["sha1"]]
        held:bytes = bytes(data[place["start"]:place["end"]])
        ret:str = APPLIED

        if ((record in self._state.written) and (held == code)):
            ret = UNCHANGED
        else:
            data[place["start"]:place["end"]] = code

            # A check that read any of this is no longer true.
            for word in self._file_words(place):
                self._checked.difference_update(self._readers.get(word, ()))

            if (record not in self._state.written):
                self._state.written.append(record)

        return ret

    def _check_code(self) -> None:
        """
        Check all that was replaced against memory as it now is.

        Raises:
            ValueError: when a processor's rule is broken
        """
        faults:list[str] = []

        for number, written in enumerate(self._state.written):
            if ((written["kind"] == FUNCTION) and
                (number not in self._checked)):
                for problem in layout.new_problems(
                    self._isa,
                    written["runs"],
                    written["entered"],
                    functools.partial(self._read_for, number),
                    written["was"],
                    self._original.read,
                ):
                    faults.append(f"{written['patch']}: {problem['message']}")

                self._checked.add(number)

        if (len(faults) > 0):
            raise ValueError("\n".join(faults))

    def _read_for(self, number:int, span:AddressRange) -> bytes|None:
        """
        Read for the check of one write, noting what it depended on.

        Args:
            number: which write is being checked
            span: what it reads

        Returns:
            the bytes as they now are, or None
        """
        place:image.Place|None = self._current.place_of(span)

        if (place is not None):
            for word in self._file_words(place):
                self._readers.setdefault(word, set()).add(number)

        ret:bytes|None = self._current.read(span)

        return ret

    def _file_words(self, place:image.Place) -> list[Word]:
        """
        List the words of a file that a run touches.

        Args:
            place: the run

        Returns:
            each word
        """
        size:int = self._isa.alignment
        ret:list[Word] = []

        for number in range(
            place["start"] // size,
            ((place["end"] - 1) // size) + 1,
        ):
            ret.append((place["sha1"], number))

        return ret

def _offset_of(address:Address) -> int:
    """
    Give what addresses are sorted by.

    Args:
        address: the address

    Returns:
        its number
    """
    ret:int = address.offset

    return ret

def _shares_bank(first:Address, second:Address) -> bool:
    """
    Say whether two could be loaded as one, so that a number means both.

    Args:
        first: one address
        second: the other

    Returns:
        True unless they are in two different banks
    """
    ret:bool = (
        (first.bank is None) or
        (second.bank is None) or
        (first.bank == second.bank)
    )

    return ret

def _is_within(address:Address, span:AddressRange) -> bool:
    """
    Say whether a number is in a range.

    Args:
        address: the address
        span: the range

    Returns:
        True when it is
    """
    ret:bool = (
        (address.offset >= span.start.offset) and
        (address.offset < span.end)
    )

    return ret

def _is_inside(address:Address, span:AddressRange) -> bool:
    """
    Say whether an address may be past a range's first byte and in it.

    Code in no bank can jump into one, so a bank left out matches any.

    Args:
        address: the address
        span: the range

    Returns:
        True when it may be
    """
    ret:bool = (
        (address.space == span.start.space) and
        (_shares_bank(address, span.start)) and
        (_is_within(address, span)) and
        (address.offset != span.start.offset)
    )

    return ret

def _starts_in(record:Written) -> set[Address]:
    """
    Say where a written function's instructions start.

    Args:
        record: what was written

    Returns:
        each place, or none where alignment says them
    """
    ret:set[Address] = set()

    for distance in record["starts"]:
        ret.add(record["span"].start.plus(distance))

    return ret

def _enters(source:Address, target:Address, span:AddressRange) -> bool:
    """
    Say whether a jump goes into the middle of a range from outside it.

    Args:
        source: the jump
        target: where it goes
        span: the range

    Returns:
        True when it does
    """
    from_outside:bool = (
        (not _shares_bank(source, span.start)) or
        (not _is_within(source, span))
    )
    ret:bool = ((from_outside) and (_is_inside(target, span)))

    return ret
