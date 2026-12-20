"""
The coverage gate: every access to a watched range of memory is accounted
for, and every account is of an access.

Accesses are found in the code that is known, by following it (the graph in
glorp.jumps), and in the rest by sweeping it straight through, which finds
data that only looks like code. What the map says is data is passed over.
A direct access, or a block move, that nothing accounts for is refused, and
so is an account where there is no access. What is reached through a
pointer cannot be judged from bytes. It is reported, and only a running
game, which this project does not have, can clear it.

Built for the 65816. See docs/internals/layout.md, "The coverage gate".
"""

from collections.abc import (
    Collection,
    Mapping,
    Sequence,
)
from typing import (
    Any,
    Optional,
    TypedDict,
)

from glorp import jumps
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    Platform,
    Read,
)
from glorp.isa.w65816 import accesses
from glorp.isa.w65816.definitions import Definition

FOLLOWED:str = "followed"
"""
How an access in known code was found.
"""

SWEPT:str = "swept"
"""
How an access in the rest was found.
"""

SWEEP_FACTS:dict[str, int] = {"m": 1, "x": 1}
"""
What a sweep takes widths to be where nothing says: bytes, which is what
code starts in after reset. A sweep is a search, not a proof.
"""

JUDGED:tuple[str, ...] = (accesses.DIRECT, accesses.MOVE)
"""
The kinds the gate refuses when nothing accounts for them.
"""


class Finding(TypedDict):
    """
    One access to a watched range, or one that cannot be judged.

    Keys:
        address: where the instruction is
        kind: direct, move, indirect or unbanked
        target: where it goes, for a direct access, else None
        how: followed or swept
        mnemonic: what the instruction is
    """

    address:Address
    kind:str
    target:Address|None
    how:str
    mnemonic:str


class Watched(TypedDict):
    """
    A range whose accesses are gated.

    Keys:
        name: what it is called
        span: the range
        where: where it was written
    """

    name:str
    span:AddressRange
    where:str


class Coverage:
    """
    Finds the accesses in some code to watched ranges.
    """

    def __init__(
        self,
        platform:Platform,
        graph:jumps.KnownCode,
        read:Read,
        look_in:Sequence[AddressRange],
        data:Sequence[AddressRange],
        sweep_facts:Mapping[str, int]|None=None,
    ) -> None:
        """
        Get ready to look.

        Args:
            platform: the machine, which says which addresses are one place
            graph: the known code
            read: reads the bytes looked through
            look_in: where code may be
            data: what the map says is not code
            sweep_facts: the widths a sweep takes, or None for bytes

        Raises:
            NotImplementedError: for a processor it is not built for
        """
        if (platform.instruction_set.name != "w65816"):
            raise NotImplementedError(
                "the coverage gate is built for the 65816 only"
            )

        self._platform:Platform = platform
        self._isa:Any = platform.instruction_set
        self._graph:jumps.KnownCode = graph
        self._read:Read = read
        self._look_in:Sequence[AddressRange] = look_in
        self._data:Sequence[AddressRange] = data
        self._sweep_state:Any = self._isa.initial_state(
            sweep_facts or SWEEP_FACTS,
        )

    def findings(self, watched:Sequence[Watched]) -> list[Finding]:
        """
        List each access to a watched range, and each that cannot be judged.

        Args:
            watched: the ranges

        Returns:
            the findings, followed code first, each in address order
        """
        ret:list[Finding] = []
        starts:frozenset[Address] = self._graph.starts()

        # Known code, in the state that reaches it.
        for start in sorted(starts, key=_offset):
            if (self._is_looked_in(start)):
                self._note(
                    ret,
                    watched,
                    start,
                    self._graph.state_at(start),
                    FOLLOWED,
                )

        # The rest, straight through.
        for run in self._look_in:
            self._sweep(ret, watched, run, starts)

        return ret

    def _sweep(
        self,
        found:list[Finding],
        watched:Sequence[Watched],
        run:AddressRange,
        starts:Collection[Address],
    ) -> None:
        """
        Read what following did not reach, one instruction after another.

        Args:
            found: where findings go
            watched: the ranges
            run: what to read
            starts: where known instructions start
        """
        known:set[Address] = set(starts)

        for start in starts:
            length:int = self._length_at(start, self._graph.state_at(start))

            for distance in range(1, length):
                known.add(start.plus(distance))

        distance:int = 0

        while (distance < run.length):
            here:Address = run.start.plus(distance)
            step:int = 1

            if ((here not in known) and (not self._is_data(here))):
                length = self._length_at(here, self._sweep_state)

                if (length > 0):
                    self._note(found, watched, here, self._sweep_state, SWEPT)
                    step = length

            distance += step

    def _note(
        self,
        found:list[Finding],
        watched:Sequence[Watched],
        here:Address,
        state:Any,
        how:str,
    ) -> None:
        """
        Keep what one instruction reaches, when it matters.

        Args:
            found: where findings go
            watched: the ranges
            here: where it is
            state: what is known there
            how: followed or swept
        """
        decoded:tuple[Definition, bytes]|None = self._decoded(here, state)

        if (decoded is not None):
            definition, operand = decoded
            reached:accesses.Access|None = accesses.access_of(
                definition,
                here,
                operand,
                state,
            )

            if (
                (reached is not None) and
                (self._matters(reached, watched, here.bank))
            ):
                target:Address|None = None

                if (reached.kind == accesses.DIRECT):
                    target = self._target_of(reached.target, here.bank)

                found.append(Finding(
                    address=here,
                    kind=reached.kind,
                    target=target,
                    how=how,
                    mnemonic=definition.mnemonic,
                ))

    def _target_of(self, number:int, bank:str|None) -> Address:
        """
        Place what code in an image reaches, in that image where it loads.

        Args:
            number: the address reached, on the bus
            bank: the image the code is in, or None

        Returns:
            the address in the image's bank where the image loads it, else
            in none, as memory that is not the image's is everyone's
        """
        ret:Address = self._platform.address(number)

        if (bank is not None):
            banked:Address = self._platform.address(number, bank=bank)

            for span in self._look_in:
                if (span.contains(banked)):
                    ret = banked

        return ret

    def _matters(
        self,
        reached:accesses.Access,
        watched:Sequence[Watched],
        bank:str|None,
    ) -> bool:
        """
        Say whether an access is to be found.

        Args:
            reached: the access
            watched: the ranges
            bank: the image the code is in, or None

        Returns:
            True when it is in a watched range, or cannot be judged
        """
        ret:bool = False

        match reached.kind:
            case accesses.DIRECT:
                target:Address = self._target_of(reached.target, bank)

                for each in watched:
                    if (each["span"].contains(target)):
                        ret = True
            case accesses.MOVE:
                for moved in reached.banks:
                    banked:AddressRange = AddressRange(
                        self._target_of(moved << 16, bank),
                        (moved << 16) + accesses.BANK_BYTES,
                    )

                    for each in watched:
                        if (each["span"].overlaps(banked)):
                            ret = True
            case _:
                # Indirect and unbanked cannot be judged, so are all told.
                ret = True

        return ret

    def _decoded(
        self,
        here:Address,
        state:Any,
    ) -> tuple[Definition, bytes]|None:
        """
        Read the instruction at a place.

        Args:
            here: where
            state: what is known there

        Returns:
            what it is and its operand, or None when it is none
        """
        ret:tuple[Definition, bytes]|None = None
        length:int = self._length_at(here, state)

        if (length > 0):
            held:bytes|None = self._read(
                AddressRange(here, here.offset + length),
            )

            if (held is not None):
                definition:Definition = self._isa.registry.find(held[0])
                ret = (definition, held[1:])

        return ret

    def _length_at(self, here:Address, state:Any) -> int:
        """
        Say how long the instruction at a place is.

        Args:
            here: where
            state: what is known there

        Returns:
            its length, or 0 when it does not decode
        """
        ret:int = 0
        held:bytes|None = None
        length:int = self._isa.longest

        while ((held is None) and (length > 0)):
            held = self._read(AddressRange(here, here.offset + length))
            length -= 1

        if (held is not None):
            # What does not decode is not an instruction, here.
            try:
                _, ret = self._isa.decode(held, here, state, lambda _: None)
            except (LookupError, ValueError):
                ret = 0

        return ret

    def _is_data(self, address:Address) -> bool:
        """
        Say whether the map says a place is not code.

        Args:
            address: the place

        Returns:
            True when it does
        """
        ret:bool = False

        for span in self._data:
            if (span.contains(address)):
                ret = True

        return ret

    def _is_looked_in(self, address:Address) -> bool:
        """
        Say whether a place is in what is looked through.

        Args:
            address: the place

        Returns:
            True when it is
        """
        ret:bool = False

        for run in self._look_in:
            if (run.contains(address)):
                ret = True

        return ret


def faults(
    findings:Sequence[Finding],
    watched:Sequence[Watched],
    accounted:Mapping[Address, str],
    sited:Optional[Collection[Address]]=None,
) -> list[str]:
    """
    Say what the gate refuses.

    Args:
        findings: what was found
        watched: the ranges
        accounted: each place an access is accounted for, and where
                   that was written
        sited: where sites are, which account for an access there and
               need not be at one

    Returns:
        each fault, or none
    """
    ret:list[str] = []
    judged:set[Address] = set()

    for finding in findings:
        if (finding["kind"] in JUDGED):
            judged.add(finding["address"])

            if (
                (finding["address"] not in accounted) and
                (finding["address"] not in (sited or ()))
            ):
                ret.append(
                    f"the {finding['mnemonic']} at {finding['address']} " +
                    f"({finding['how']}) reaches " +
                    f"{_watched_name(finding, watched)}" +
                    " and nothing accounts for it. If it is data, say " +
                    "inline_data there"
                )

    for address, where in accounted.items():
        if (address not in judged):
            ret.append(
                f"{where} accounts for an access at {address}, and none " +
                "to a watched range is there"
            )

    return ret

def unjudged(findings:Sequence[Finding]) -> int:
    """
    Count what could not be judged.

    Args:
        findings: what was found

    Returns:
        how many are indirect or unbanked
    """
    ret:int = 0

    for finding in findings:
        if (finding["kind"] not in JUDGED):
            ret += 1

    return ret

def _watched_name(finding:Finding, watched:Sequence[Watched]) -> str:
    """
    Name the watched range a finding reaches.

    Args:
        finding: the finding
        watched: the ranges

    Returns:
        its name, or every name for a block move
    """
    names:list[str] = []

    for each in watched:
        if (
            (finding["target"] is None) or
            (each["span"].contains(finding["target"]))
        ):
            names.append(each["name"])

    ret:str = " or ".join(names)

    return ret

def _offset(address:Address) -> int:
    """
    Give what addresses are sorted by.

    Args:
        address: the address

    Returns:
        its number
    """
    ret:int = address.offset

    return ret
