"""
Tests of computed jumps in translated Game Boy code (M7c, step 11): jp hl
goes through a dispatch made from the places the program is known to jump
to, and stops where it finds none; rst is a call by name.

Every address and byte is invented.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace
from . import to_snes_test as base

glorp = context.glorp
Address = glorp.address.Address
dispatch = glorp.gbc.dispatch

TARGETS:dict[int, str] = {
    0x0150: "place_a",
    0x0242: "place_b",
    0x4000: "place_c",
    0x00FF: "place_d",
    0xC0DE: "place_e",
}
"""
The places the made-up program jumps to, by their Game Boy addresses.
"""

PLACE_START:int = 0xC0F800
"""
Where the made-up places are, each four bytes on from the last.
"""

DISPATCH_START:int = 0xC0F400
"""
Where the dispatch is.
"""


def built(targets:dict[int, str]) -> tuple[bytes, bytes, dict[str, int]]:
    """
    Translate a jp hl, make its dispatch, and lay both out.

    Args:
        targets: the places

    Returns:
        the translation's bytes, the dispatch's, and where each place is
    """
    result, _ = base.translated(bytes.fromhex("e9"))
    target:Any = glorp.snes.platform.Platform().instruction_set
    where:dict[str, int] = {}
    symbols:dict[str, Any] = {}

    for number, name in enumerate(targets.values()):
        where[name] = PLACE_START + (number * 4)
        symbols[name] = Address("snes", None, where[name])

    layout:Any = glorp.layout.Layout([target], symbols=symbols)
    layout.add(
        result.function,
        base.TARGET_START,
        entry=base.TARGET_FACTS,
    )
    layout.add(
        dispatch.dispatch_function(targets),
        Address("snes", None, DISPATCH_START),
        entry=base.TARGET_FACTS,
    )
    first, second = layout.build()

    return (first["code"], second["code"], where)


def run(
    hl:int,
    state:Any,
    main:bytes,
    chosen:bytes,
    where:dict[str, int],
) -> Any:
    """
    Run the jump from a state, with each place a routine that notes how it
    was reached and returns.

    Args:
        hl: where it jumps to
        state: the rest of the SM83's state
        main: the translation's bytes
        chosen: the dispatch's
        where: where each place is

    Returns:
        what each place saw, by name, with the trace
    """
    ret:Any = trace.Trace(base.TARGET_START.offset, 0x1FFF, trace.hirom_spot)
    seen:dict[str, Any] = {}
    ret.poke(base.TARGET_START.offset, main)
    ret.poke(DISPATCH_START, chosen)
    ret.poke(0, bytes(16))
    ret.db = base.DATA_BANK
    state.registers["h"] = hl >> 8
    state.registers["l"] = hl & 0xFF

    for name, offset in glorp.gbc.to_snes.OFFSETS.items():
        ret.poke(offset, bytes((state.registers[name],)))

    def place(name:str) -> Any:
        """
        Make one place.

        Args:
            name: which

        Returns:
            what the trace calls
        """
        def arrived(running:Any) -> None:
            """
            Note how it was reached, and return.

            Args:
                running: the trace
            """
            seen[name] = (
                running.a,
                running.has(trace.Z),
                running.has(trace.C),
                running.peek(4, 1) | (running.peek(5, 1) << 8),
            )
            running.back(False)

        return arrived

    for name, address in where.items():
        ret.natives[ret.bus(address)] = place(name)

    ret.push(base.TARGET_START.offset + len(main) - 1, 2)
    ret.a = state.registers["a"]
    ret.set_status(trace.M | trace.X)
    ret.set_flag(trace.Z, state.flags["z"] == 1)
    ret.set_flag(trace.C, state.flags["c"] == 1)
    ret.run(base.TARGET_START.offset + len(main))
    ret.seen_places = seen

    return ret


def test_jp_hl_jumps_to_where_hl_says() -> None:
    """
    From each place the dispatch knows, jp hl arrives there with a, Z, C and
    hl as they were, whatever the flags and a were.
    """
    main, chosen, where = built(TARGETS)
    random_:random.Random = random.Random("dispatch")

    for address, name in TARGETS.items():
        for _ in range(8):
            state:Any = base.state_of(random_, "")
            got:Any = run(address, state, main, chosen, where)

            assert (list(got.seen_places) == [name]), hex(address)
            assert (got.seen_places[name] == (
                state.registers["a"],
                state.flags["z"] == 1,
                state.flags["c"] == 1,
                address,
            ))


@pytest.mark.parametrize("address", [0x0000, 0x0151, 0x0250, 0x4001, 0xFFFF])
def test_a_jump_to_where_nothing_was_found_stops(address:int) -> None:
    """
    An address the dispatch does not know stops the processor, and nothing
    runs.
    """
    main, chosen, where = built(TARGETS)
    state:Any = base.state_of(random.Random(address), "")

    with pytest.raises(trace.Stopped):
        run(address, state, main, chosen, where)


def test_a_jump_with_no_places_always_stops() -> None:
    """
    A dispatch with nothing to jump to is a stop.
    """
    function:Any = dispatch.dispatch_function({})
    mnemonics:list[str] = [node.mnemonic for node in function.body]

    assert (mnemonics == ["php", "stp"])


def test_jp_hl_and_rst_call_routines_by_name() -> None:
    """
    jp hl is a jump to the dispatch and each rst a call to a routine named
    for where it goes, so that an unbound name is an error at build.
    """
    jump, _ = base.translated(bytes.fromhex("e9"))
    restarts:list[str] = []

    for vector in range(8):
        opcode:bytes = bytes((0xC7 + (vector * 8),))
        result, _ = base.translated(opcode + base.LIVE_TAIL)
        restarts += base.routines_used(result.function)

    assert (base.routines_used(jump.function) == ["gb_jump_hl"])
    assert (restarts == [f"gb_rst_{vector * 8:02x}" for vector in range(8)])


def test_an_address_off_the_bus_is_refused() -> None:
    """
    A place that is not an address of the Game Boy is not one the dispatch
    can compare with.
    """
    with pytest.raises(ValueError, match="not an address"):
        dispatch.dispatch_function({0x10000: "somewhere"})
