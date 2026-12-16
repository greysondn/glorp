"""
The patcher: one fold of patches over a game's files, in memory.

Nothing here writes a file. A list of patches comes out the same given at
once or one at a time, as each is checked against what is there when its
turn comes. See docs/design.md, "How it is run".
"""

import functools
from collections.abc import (
    Iterable,
    Mapping,
)
from typing import (
    NamedTuple,
    Optional,
    TypedDict,
)

from glorp import (
    condition,
    coverage,
    entries,
    free_space,
    image,
    jumps,
    layout,
    sites,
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
from glorp.lexparse.ast import ASTInstruction
from glorp.project import (
    Copied,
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

SITE:str = "site"
"""
The kind of a write that changes a site.
"""

COPIED:str = "copy"
"""
The kind of a write that copies a range from an image.
"""

GUARDED:tuple[str, ...] = (FUNCTION, SITE)
"""
The kinds of write whose middle nothing may jump into.
"""

RETURN_BY_CONVENTION:dict[str, str] = {"jsr": "rts", "jsl": "rtl"}
"""
How a function returns, by how it is called.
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


ACCEPT_POSSIBLE:str = (
    ". If you know that none is code, say accept_possible_jumps: true on " +
    "this patch"
)
"""
What an error adds where that would be enough.
"""

SHOWN_POSSIBLE:int = 6
"""
How many of what may be jumps an error lists.
"""

Candidate = tuple[Address, Address, jumps.Found]
"""
tuple[where a jump would be, where it would go, what it is found to be]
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


class Run(NamedTuple):
    """
    Bytes written into a file, at a place in it.

    Fields:
        offset: where in the file they start
        data: the bytes
    """

    offset:int
    data:bytes


class Step(TypedDict):
    """
    What became of one patch.

    Keys:
        patch: the project's name and the patch's
        release: the release it was read for
        outcome: applied, unchanged or skipped
        grade: the weakest free space its code was given, or None
        possible_jumps: how many of what may be jumps it accepted
    """

    patch:str
    release:str
    outcome:str
    grade:str|None
    possible_jumps:int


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

    def add(self, sha1:str, data:bytes) -> None:
        """
        Take a file that was not given, as an image that is made.

        Args:
            sha1: its checksum
            data: its bytes, as made
        """
        originals:dict[str, bytes] = dict(self.originals)
        originals[sha1] = data
        self.originals = originals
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


class Known:
    """
    What is learned of a project's originals, kept for the next build.

    The originals do not change, so what was followed in them and what
    the coverage gate said of them hold for every build over them.
    """

    def __init__(self) -> None:
        """
        Start knowing nothing.
        """
        self.graph:jumps.KnownCode|None = None
        self.is_covered:bool = False


def runs(state:State, sha1:str) -> list[Run]:
    """
    Give what a build wrote into one file, as runs of bytes.

    They are every byte written, the same as before or not, so that they
    can be laid over another build of the file. Runs that touch are one.

    Args:
        state: the build
        sha1: the file, by its original's checksum

    Returns:
        the runs, in the order of the file
    """
    ret:list[Run] = []
    spans:list[tuple[int, int]] = []

    for written in state.written:
        place:image.Place = written["place"]

        if (place["sha1"] == sha1):
            spans.append((place["start"], place["end"]))

    spans.sort()
    joined:list[list[int]] = []

    # Each is joined to the last when they touch or overlap.
    for start, end in spans:
        if ((len(joined) > 0) and (start <= joined[-1][1])):
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])

    for start, end in joined:
        ret.append(Run(start, bytes(state.current[sha1][start:end])))

    return ret


class Patcher:
    """
    Applies one project's patches to a state, all or none.
    """

    def __init__(
        self,
        project:Project,
        state:State,
        settings:Optional[Mapping[str, int]]=None,
        known:Optional[Known]=None,
    ) -> None:
        """
        Get ready to apply a project.

        Args:
            project: the project
            state: what it goes over, which is not changed
            settings: values for this build, over the project's own
            known: what an earlier build over the same project and
                   originals learned, which this one adds to, or None

        Raises:
            ValueError: when the two disagree about what is where
        """
        self._project:Project = project
        self._isa:InstructionSet = project.platform.instruction_set
        self._settings:dict[str, int] = dict(project.settings)

        if (settings is not None):
            self._settings.update(settings)

        self._state:State = state.copy()

        # An image that is made starts as made, in the first build it is in.
        for sha1, data in project.made.items():
            if (sha1 not in self._state.current):
                self._state.add(sha1, data)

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
        self._accepted:set[tuple[Address, Address]] = set()

        # Known code is followed on the bytes as they are, again after any
        # write.
        self._graph:jumps.KnownCode|None = None
        self._known:Known = Known()

        if (known is not None):
            self._known = known

        self._check_known_entries()
        self._check_coverage()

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
        self._accepted = set()

        if (when is None):
            raise ValueError(
                "its condition looks at memory, so it needs a running " +
                "game and cannot be built into files"
            )

        if (when):
            if (patch["site"] is not None):
                outcome = self._apply_site(patch, patch["site"])
            elif (patch["copied"] is not None):
                outcome = self._apply_copy(patch, patch["copied"])
            elif (patch["variable"] is not None):
                outcome = self._set_variable(patch, patch["variable"])
            else:
                outcome, grade = self._replace(patch, patch["function"])

        if (outcome == APPLIED):
            self._check_code()
            self._check_replaced()

        self._state.steps.append(Step(
            patch=self._titled(patch),
            release=self._project.release,
            outcome=outcome,
            grade=grade,
            possible_jumps=len(self._accepted),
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
            if ((other["kind"] in GUARDED) and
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
        self._check_jumps_out(patch, self._jumps_in_value(span))

        return ret

    def _apply_site(self, patch:Patch, site:sites.Site) -> str:
        """
        Change a site in place.

        Args:
            patch: the patch
            site: its site

        Returns:
            what became of it

        Raises:
            ValueError: when what is there is not what is expected, the
                        change does not fit, or something enters its middle
        """
        ret:str = UNCHANGED
        title:str = self._titled(patch)
        is_done:bool = False

        # Applied to this output already, it is not there to be expected.
        for other in self._state.written:
            if (
                (other["kind"] == SITE) and
                (other["patch"] == title) and
                (other["span"].start == site["address"])
            ):
                is_done = True

        if (not is_done):
            planned:sites.Planned = sites.plan(
                site,
                self._project.platform,
                self._current.read,
                self._settings,
                self._returns_at(site["address"]),
            )
            record:Written = Written(
                patch=title,
                kind=SITE,
                span=planned.span,
                place=self._place_of(planned.span),
                runs=[planned.span],
                entered=[],
                was=[planned.span],
                starts=[],
            )

            self._check_unwritten(record)
            self._check_not_entered(patch, None, planned.span)

            # Track checks, and changes nothing.
            if (site["change"] != "track"):
                ret = self._write(record, planned.code)
                self._check_jumps_out(
                    patch,
                    self._jumps_in_value(planned.span),
                )

        return ret

    def _apply_copy(self, patch:Patch, copied:Copied) -> str:
        """
        Copy a range of the user's copy of an image into free space.

        It is checked first: the range is all there, has the checksum it
        is said to have, and goes where the map says is free.

        Args:
            patch: the patch
            copied: what it copies, and where to

        Returns:
            what became of it

        Raises:
            LookupError: when the range is not all in what is loaded
            ValueError: when its checksum is not the one said, or where it
                        goes is not free
        """
        ret:str = UNCHANGED
        source:AddressRange = copied["source"]
        to:AddressRange = copied["to"]
        data:bytes|None = self._original.read(source)

        if (data is None):
            raise LookupError(f"{source} is not all in what is loaded")

        if (
            (copied["checksum"] is not None) and
            (image.checksum(data) != copied["checksum"])
        ):
            raise ValueError(
                f"{source} is not the range it was said to be: its " +
                "checksum differs, so this is another release or another " +
                "game"
            )

        room:int = free_space.room_after(
            self._project.free,
            to.start,
            patch["needs"],
        )

        if (room < to.length):
            raise ValueError(
                f"{to} is not all free, graded " +
                f"{patch['needs'].name.lower()} or surer: {room:#x} of its " +
                f"{to.length:#x} bytes are"
            )

        record:Written = Written(
            patch=self._titled(patch),
            kind=COPIED,
            span=to,
            place=self._place_of(to),
            runs=[to],
            entered=[],
            was=[to],
            starts=[],
        )

        if (self._current.read(to) != data):
            self._check_unwritten(record)
            ret = self._write(record, data)

        return ret

    def _returns_at(self, address:Address) -> str|None:
        """
        Say how the function a place is in returns.

        Args:
            address: the place

        Returns:
            rts or rtl, or None when no mapped function with a convention
            that says holds it
        """
        ret:str|None = None

        for function in self._project.functions:
            extent:AddressRange|None = function["found"]

            if ((extent is not None) and (extent.contains(address))):
                ret = RETURN_BY_CONVENTION.get(function["convention"] or "")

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
            self._check_offsets_kept(function, placed, code)
            self._check_unwritten(record)
            self._check_not_entered(patch, function, span)
            self._check_jumps_out(patch, _jumps_in_body(
                record,
                self._isa.direct_targets(
                    record["runs"],
                    layout.Memory(
                        [layout.Emitted(address=span.start, code=code)],
                        None,
                    ).read,
                ),
            ))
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

    def _check_offsets_kept(
        self,
        function:entries.Function,
        placed:layout.Placement,
        code:bytes,
    ) -> None:
        """
        Refuse a body whose indirect jumps may land where code moved.

        A jump through a register goes where its table, or the code before
        it, says. Those places are the user's copy's, so the instruction
        there has to be where it was. Moving them with the body is M6's.

        Args:
            function: what is replaced
            placed: the body, laid out
            code: its bytes, fill and all

        Raises:
            ValueError: when such a place moved or changed
        """
        extent:AddressRange = function["found"]
        lengths:dict[Address, int] = {}
        is_indirect:bool = False

        # Find where its instructions start, and whether one is indirect.
        for statement in placed.statements:
            node:object = statement["node"]

            if (
                (isinstance(node, ASTInstruction)) and
                (statement["length"] > 0)
            ):
                lengths[statement["address"]] = statement["length"]

                if (self._isa.is_indirect_jump(node)):
                    is_indirect = True

        if (is_indirect):
            targets:list[Address]|None = self._own_table_targets(function)
            original:bytes|None = self._original.read(extent)

            if (original is None):
                raise LookupError(
                    f"{extent} of the user's copy cannot be read"
                )

            if (targets is None):
                if (code[:len(original)] != original):
                    raise ValueError(
                        f"{function['where']} jumps through a register to " +
                        "places nobody said, and the body changes its " +
                        "code, so where that lands may have moved. Say its " +
                        "targets with a jump_table it owns, or keep the " +
                        "code as it was"
                    )
            else:
                for target in targets:
                    self._check_target_kept(
                        function,
                        target,
                        lengths,
                        code,
                        original,
                    )

    def _own_table_targets(
        self,
        function:entries.Function,
    ) -> list[Address]|None:
        """
        Read where the jump tables a function owns point, inside it.

        Args:
            function: the function

        Returns:
            each target in its extent, or None when it owns no table

        Raises:
            LookupError: when a table cannot be read
        """
        ret:list[Address]|None = None
        extent:AddressRange = function["found"]

        for table in self._project.annotations:
            if (
                (table["kind"] == "jump_table") and
                (table["owner"] == function["symbol"])
            ):
                held:bytes|None = self._current.read(table["span"])

                if (held is None):
                    raise LookupError(f"{table['where']} cannot be read")

                if (ret is None):
                    ret = []

                for target in self._pointed_at(held):
                    if (extent.contains(target)):
                        ret.append(target)

        return ret

    def _check_target_kept(
        self,
        function:entries.Function,
        target:Address,
        lengths:Mapping[Address, int],
        code:bytes,
        original:bytes,
    ) -> None:
        """
        Refuse a body that does not have a table's target where it was.

        Args:
            function: what is replaced
            target: where the table points
            lengths: each of the body's instructions, by where it starts
            code: the body's bytes
            original: the function's bytes in the user's copy

        Raises:
            ValueError: when the same instruction is not there
        """
        start:int = target.offset - function["found"].start.offset
        length:int = lengths.get(target, 0)
        now:bytes = code[start:start + length]

        if ((length == 0) or (now != original[start:start + length])):
            raise ValueError(
                f"{function['where']}'s jump table points to {target}, and " +
                "the body does not have the same instruction there, so a " +
                "jump through the table would land elsewhere. Moving what " +
                "a table points to is not built yet"
            )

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

        An earlier patch may have accepted as possible what this map knows
        to be a jump. Its word does not cover that.

        Raises:
            ValueError: when it does
        """
        for written in self._state.written:
            if (written["kind"] in GUARDED):
                for address, where in self._entry_points():
                    if (_is_inside(address, written["span"])):
                        raise ValueError(
                            f"{where} is entered at {address}, inside " +
                            f"what {written['patch']} replaced"
                        )

                self._check_tables_into(written)

                # With one length, none was ever only possible.
                if (self._known_code().varies):
                    self._check_known_jumps(written)

    def _check_coverage(self) -> None:
        """
        Refuse a map whose watched ranges have accesses nobody accounted
        for, or accounts with no access.

        It looks at the user's copy, as accounts are of the game's own code.

        Raises:
            ValueError: when the gate does not pass, saying why and how
                        much could not be judged
        """
        watched:list[coverage.Watched] = []
        accounted:dict[Address, str] = {}
        data:list[AddressRange] = []

        for annotation in self._project.annotations:
            match annotation["kind"]:
                case "watched":
                    watched.append(coverage.Watched(
                        name=annotation["label"] or annotation["where"],
                        span=annotation["span"],
                        where=annotation["where"],
                    ))
                case "accounted":
                    accounted[annotation["span"].start] = annotation["where"]
                case kind if (kind in jumps.DATA_KINDS):
                    data.append(annotation["span"])
                case _:
                    # The rest say nothing to the gate.
                    pass

        is_asked:bool = ((len(watched) > 0) or (len(accounted) > 0))

        if ((is_asked) and (not self._known.is_covered)):
            look_in:list[AddressRange] = []

            for segment in self._state.segments:
                look_in.append(segment["span"])

            found:list[coverage.Finding] = coverage.Coverage(
                self._project.platform,
                self._original_code(),
                self._original.read,
                look_in,
                data,
            ).findings(watched)
            sited:set[Address] = set()

            for patch in self._project.patches:
                if (patch["site"] is not None):
                    sited.add(patch["site"]["address"])

            problems:list[str] = coverage.faults(
                found,
                watched,
                accounted,
                sited,
            )

            if (len(problems) > 0):
                raise ValueError(
                    "the coverage gate refuses: " + "; ".join(problems) +
                    f". Besides, {coverage.unjudged(found)} accesses " +
                    "through pointers or unknown banks could not be " +
                    "judged: only a running game can clear those"
                )

            self._known.is_covered = True

    def _check_replaced(self) -> None:
        """
        Refuse what a write made a known jump into what is replaced.

        A value written into code can shift where instructions start, so
        that bytes once inside one are a jump now.

        Raises:
            ValueError: when it did
        """
        if (self._known_code().varies):
            for written in self._state.written:
                if (written["kind"] in GUARDED):
                    self._check_known_jumps(written)

    def _check_tables_into(self, written:Written) -> None:
        """
        Refuse a jump table that points into the middle of what is replaced.

        A table owned by what was replaced goes with it.

        Args:
            written: what is replaced

        Raises:
            LookupError: when a table cannot be read
            ValueError: when one does
        """
        for table in self._project.annotations:
            if (
                (table["kind"] == "jump_table") and
                (self._owner_start(table) != written["span"].start)
            ):
                held:bytes|None = self._current.read(table["span"])

                if (held is None):
                    raise LookupError(
                        f"{table['where']} cannot be read, and may point " +
                        f"into what {written['patch']} replaced"
                    )

                for target in self._pointed_at(held):
                    if (_is_inside(target, written["span"])):
                        raise ValueError(
                            f"{table['where']} points to {target}, inside " +
                            f"what {written['patch']} replaced"
                        )

    def _owner_start(self, table:entries.Annotation) -> Address|None:
        """
        Find where the function that owns a jump table starts.

        Args:
            table: the table

        Returns:
            its entry, or None when it has no owner the map places
        """
        ret:Address|None = None

        for function in self._project.functions:
            if (
                (function["symbol"] == table["owner"]) and
                (function["found"] is not None)
            ):
                ret = function["found"].start

        return ret

    def _known_code(self) -> jumps.KnownCode:
        """
        Give the graph of known code, following it again if bytes changed.

        Returns:
            it
        """
        # Nothing written, the bytes are the originals, which are known.
        if ((self._graph is None) and (len(self._state.written) == 0)):
            self._graph = self._original_code()
        elif (self._graph is None):
            self._graph = jumps.KnownCode(
                self._isa,
                self._current.read,
                self._project.functions,
                self._project.annotations,
                self._project.entry_states,
                self._known_entered(),
            )

        ret:jumps.KnownCode = self._graph

        return ret

    def _original_code(self) -> jumps.KnownCode:
        """
        Give the graph of known code in the originals, once per project.

        Returns:
            it
        """
        if (self._known.graph is None):
            self._known.graph = jumps.KnownCode(
                self._isa,
                self._original.read,
                self._project.functions,
                self._project.annotations,
                self._project.entry_states,
                self._known_entered(),
            )

        ret:jumps.KnownCode = self._known.graph

        return ret

    def _check_known_jumps(self, written:Written) -> None:
        """
        Refuse a map that knows of a jump into what is replaced already.

        Args:
            written: what is replaced

        Raises:
            ValueError: when it does
        """
        for source, target, found in self._jumps_into(written["span"]):
            if ((found == jumps.Found.JUMP) and (not self._is_data(source))):
                raise ValueError(
                    f"what is at {source} is known to jump to {target}, " +
                    f"inside what {written['patch']} replaced"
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

        # The header's entries are known by definition.
        for sha1, data in self._state.current.items():
            ret.extend(self._project.platform.entries(
                bytes(data),
                self._project.bank_of(sha1),
            ))

        return ret

    def _known_entered(self) -> set[Address]:
        """
        List every place the map says is entered, jump tables' too.

        Returns:
            them
        """
        ret:set[Address] = set()

        for address, _ in self._entry_points():
            ret.add(address)

        for table in self._project.annotations:
            if (table["kind"] == "jump_table"):
                held:bytes|None = self._current.read(table["span"])

                # One that cannot be read is refused where it would matter.
                if (held is not None):
                    ret.update(self._pointed_at(held))

        return ret

    def _pointed_at(self, held:bytes) -> list[Address]:
        """
        Read a jump table's bytes as addresses.

        Args:
            held: the bytes

        Returns:
            each address
        """
        ret:list[Address] = []
        width:int = self._project.platform.pointer_bytes

        for start in range(0, len(held), width):
            number:int = int.from_bytes(
                held[start:start + width],
                self._isa.byte_order,
            )
            ret.append(self._project.platform.address(number))

        return ret

    def _check_not_entered(
        self,
        patch:Patch,
        function:entries.Function|None,
        span:AddressRange,
    ) -> None:
        """
        Refuse to write over a place that is entered from outside.

        Args:
            patch: the patch
            function: the function being replaced, or None for a site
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

        possible:list[Candidate] = []

        for candidate in self._jumps_into(span):
            source, target, found = candidate

            if (self._is_data(source)):
                # The map says that it is no instruction.
                pass
            elif (found == jumps.Found.JUMP):
                faults.append(
                    f"the jump or branch at {source} enters at {target} " +
                    "(if that is data, say inline_data there)"
                )
            else:
                possible.append(candidate)

        if (patch["accepts_possible"]):
            self._accept(possible)
        elif (len(possible) > 0):
            said:str = _possible_said(possible)

            # Offered only where it would be enough.
            if (len(faults) == 0):
                said += ACCEPT_POSSIBLE

            faults.append(said)
        else:
            # There is nothing to answer for.
            pass

        if (len(faults) > 0):
            raise ValueError(
                f"{span} is entered in the middle, so it cannot be " +
                "replaced whole: " + "; ".join(faults)
            )

    def _table_targets(
        self,
        function:entries.Function|None,
        span:AddressRange,
    ) -> list[tuple[Address, str]]:
        """
        Read where the jump tables that outlive a function point.

        Args:
            function: the function being replaced, or None for a site
            span: all that would be written

        Returns:
            each target and which table's it is

        Raises:
            LookupError: when a table cannot be read
        """
        ret:list[tuple[Address, str]] = []

        for table in self._project.annotations:
            place:AddressRange = table["span"]

            if (
                (table["kind"] == "jump_table") and
                (
                    (function is None) or
                    (table["owner"] != function["symbol"])
                ) and
                (not place.overlaps(span))
            ):
                held:bytes|None = self._current.read(place)

                if (held is None):
                    raise LookupError(
                        f"{table['where']} cannot be read, and may point " +
                        "into what is being replaced"
                    )

                for target in self._pointed_at(held):
                    ret.append((target, table["where"]))

        return ret

    def _jumps_into(self, span:AddressRange) -> list[Candidate]:
        """
        List what is or may be a jump into a range from outside it, as it
        now is.

        Args:
            span: the range

        Returns:
            each, less what is known to be inside an instruction
        """
        ret:list[Candidate] = []

        for source, target in self._original_jumps():
            if (_enters(source, target, span)):
                if (not self._is_written(source)):
                    found:jumps.Found = self._known_code().found_at(source)

                    if (found != jumps.Found.INSIDE):
                        ret.append((source, target, found))

        for number, written in enumerate(self._state.written):
            for candidate in self._jumps_written(number, written):
                if (_enters(candidate[0], candidate[1], span)):
                    ret.append(candidate)

        ret.extend(self._known_jumps_into(span, ret))

        return ret

    def _known_jumps_into(
        self,
        span:AddressRange,
        already:list[Candidate],
    ) -> list[Candidate]:
        """
        List the jumps known code makes into a range from outside it.

        They are found by following, on the bytes as they now are, so a
        jump is found that the bytes as they were did not have.

        Args:
            span: the range
            already: what was found otherwise, not to be said twice

        Returns:
            each that is not in already
        """
        ret:list[Candidate] = []
        said:set[tuple[Address, Address]] = set()

        for source, target, _ in already:
            said.add((source, target))

        for source, target in self._known_code().references():
            if (
                (_enters(source, target, span)) and
                ((source, target) not in said) and
                (not self._is_replaced(source))
            ):
                ret.append((source, target, jumps.Found.JUMP))
                said.add((source, target))

        return ret

    def _is_replaced(self, address:Address) -> bool:
        """
        Say whether a place is in a function a patch replaced.

        What a body jumps to is checked with the body.

        Args:
            address: the place

        Returns:
            True when it is
        """
        ret:bool = False

        for written in self._state.written:
            if (
                (written["kind"] == FUNCTION) and
                (written["span"].contains(address))
            ):
                ret = True

        return ret

    def _original_jumps(self) -> list[tuple[Address, Address]]:
        """
        List what is or may be a jump in the user's copy.

        Returns:
            each one's address and where it goes
        """
        # The whole game is looked through once, then only what changed.
        if (self._jumps is None):
            spans:list[AddressRange] = []

            for segment in self._state.segments:
                spans.append(segment["span"])

            self._jumps = self._isa.direct_targets(spans, self._original.read)

        ret:list[tuple[Address, Address]] = self._jumps

        return ret

    def _ways_in(self, written:Written) -> list[AddressRange]:
        """
        List the jumps and calls of the game's own code into what is
        replaced, each with the slot after it.

        Callers that a patch wrote are checked with what they wrote.

        Args:
            written: what is replaced

        Returns:
            each, as a run of two instructions' room
        """
        ret:list[AddressRange] = []
        places:set[Address] = set(written["entered"])
        places.add(written["span"].start)
        room:int = 2 * self._isa.alignment

        for source, target in self._original_jumps():
            if (
                (target in places) and
                (not written["span"].contains(source)) and
                (not self._is_written(source))
            ):
                ret.append(AddressRange(source, source.offset + room))

        return ret

    def _jumps_written(self, number:int, written:Written) -> list[Candidate]:
        """
        List what is or may be a jump in what one patch wrote.

        Args:
            number: which write
            written: the write

        Returns:
            each
        """
        ret:list[Candidate] = []

        if (written["kind"] == FUNCTION):
            # Nothing can be written over a replaced function again.
            if (number not in self._jumps_of):
                self._jumps_of[number] = self._isa.direct_targets(
                    written["runs"],
                    self._current.read,
                )

            ret = _jumps_in_body(written, self._jumps_of[number])
        else:
            ret = self._jumps_in_value(written["span"])

        return ret

    def _jumps_in_value(self, span:AddressRange) -> list[Candidate]:
        """
        List what is or may be a jump in and around a value as it now is.

        Args:
            span: the value

        Returns:
            each
        """
        ret:list[Candidate] = []

        for source, target in self._isa.direct_targets(
            [self._words_of(span)],
            self._current.read,
        ):
            found:jumps.Found = self._known_code().found_in_value(source, span)
            ret.append((source, target, found))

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

    def _check_jumps_out(
        self,
        patch:Patch,
        candidates:Iterable[Candidate],
    ) -> None:
        """
        Refuse what jumps, or may, into the middle of a replaced function.

        Args:
            patch: the patch
            candidates: what it writes that is or may be a jump

        Raises:
            ValueError: when one does, or may and the patch does not
                        accept that
        """
        possible:list[Candidate] = []

        for candidate in candidates:
            source, target, found = candidate

            for other in self._state.written:
                if ((other["kind"] in GUARDED) and
                    (_enters(source, target, other["span"]))):
                    if (found == jumps.Found.JUMP):
                        raise ValueError(
                            f"the jump at {source} goes to {target}, " +
                            f"inside what {other['patch']} replaced"
                        )

                    possible.append(candidate)

        if (patch["accepts_possible"]):
            self._accept(possible)
        elif (len(possible) > 0):
            raise ValueError(
                "what is written would lead inside what is replaced: " +
                _possible_said(possible) +
                ACCEPT_POSSIBLE
            )
        else:
            # There is nothing to answer for.
            pass

    def _accept(self, possible:Iterable[Candidate]) -> None:
        """
        Keep what the patch being applied accepts, for its step.

        Args:
            possible: what may be jumps
        """
        for source, target, _ in possible:
            self._accepted.add((source, target))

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
            # Before the first write the bytes are the originals, known.
            if ((self._graph is None) and (len(self._state.written) == 0)):
                self._graph = self._original_code()

            # Asked before the bytes change, as the graph may read them.
            is_code:bool = (
                (self._graph is None) or
                (self._graph.changes_code(record["span"]))
            )
            data[place["start"]:place["end"]] = code

            # Bytes no known code is in change nothing followed, unless
            # they say where code is entered.
            if (
                (is_code) or
                (self._graph is None) or
                (self._graph.roots() != frozenset(self._known_entered()))
            ):
                self._graph = None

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
                ways_in:list[AddressRange] = self._ways_in(written)

                # A caller's last slot runs just before the new first word.
                for problem in layout.new_problems(
                    self._isa,
                    written["runs"] + ways_in,
                    written["entered"],
                    functools.partial(self._read_for, number),
                    written["was"] + ways_in,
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

def _jumps_in_body(
    record:Written,
    scanned:Iterable[tuple[Address, Address]],
) -> list[Candidate]:
    """
    Keep what layout says are the jumps of a body that glorp wrote.

    Args:
        record: what was written
        scanned: what the scan found in it

    Returns:
        each that starts an instruction, or all where alignment says
    """
    starts:set[Address] = set()
    ret:list[Candidate] = []

    for distance in record["starts"]:
        starts.add(record["span"].start.plus(distance))

    for source, target in scanned:
        if ((len(starts) == 0) or (source in starts)):
            ret.append((source, target, jumps.Found.JUMP))

    return ret

def _possible_said(possible:list[Candidate]) -> str:
    """
    Say what may be jumps, for an error.

    Args:
        possible: them

    Returns:
        how many there are, and the first few
    """
    shown:list[str] = []

    for source, target, _ in possible[:SHOWN_POSSIBLE]:
        shown.append(f"{source} to {target}")

    if (len(possible) > SHOWN_POSSIBLE):
        shown.append("and so on")

    ret:str = (
        f"{len(possible)} of what may be jumps, if those bytes are code (" +
        ", ".join(shown) +
        "). Where one is data, say inline_data there. Where it is in a " +
        "function, map that with its entry_state, and it can be known"
    )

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
