"""
Tests of an access through a pair or through c (M7c, step 12): each address
goes to the routine of its class with what that routine needs, or is plain
memory, or stops, from a model written from the memory map.

Every address and byte is invented.
"""

from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
access = glorp.gbc.access
pointer = glorp.gbc.pointer
to_snes = glorp.gbc.to_snes

START:int = 0xC0F000
"""
Where the routine under test is laid out.
"""

STUBS:int = 0xC0F800
"""
Where the routines it jumps to are, each four bytes on from the last.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""

REGISTERS:list[int] = [0xFF00, 0xFF40, 0xFF44, 0xFF7F]
"""
The registers the made-up program has routines for: three named and one not.
"""

CLASSES:tuple[str, ...] = ("rom", "vram", "sram")
"""
The classes the routines go to.
"""


def names() -> list[str]:
    """
    Name every routine a pointer routine may jump to.

    Returns:
        the names, in the order they are placed
    """
    ret:list[str] = []

    for direction in ("read", "write"):
        for name in CLASSES:
            ret.append(f"gb_{direction}_{name}")

        for address in REGISTERS:
            ret.append(f"gb_{direction}_{access.register_name(address)}")

    return ret


def run(
    function:Any,
    pair:str,
    address:int,
    a:int,
    held:dict[int, int]|None=None,
) -> tuple[Any, list[tuple[Any, ...]]]:
    """
    Run a routine with the pair holding an address, each routine it may
    jump to a note of how it was reached.

    Args:
        function: the routine
        pair: bc, de, hl or c
        address: what the pair holds, or for c the whole address
        a: A
        held: bytes of work RAM, by Game Boy address

    Returns:
        the trace, and what each routine noted: its name, A and the two
        bytes at ADDRESS

    Raises:
        Stopped: where the processor was stopped
    """
    where:dict[str, int] = {
        name: STUBS + (number * 4) for number, name in enumerate(names())
    }
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target], symbols={
        name: Address("snes", None, at) for name, at in where.items()
    })
    layout.add(
        function,
        Address("snes", None, START),
        entry={"m": 1, "x": 1},
    )
    code:bytes = layout.build()[0]["code"]
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    ret.poke(START, code)
    ret.poke(WORK, bytes(0x100))
    ret.poke(WORK + 0xFF00, bytes(0x100))
    noted:list[tuple[Any, ...]] = []

    for place, value in (held or {}).items():
        ret.poke(WORK + place, bytes((value,)))

    def noting(name:str) -> Any:
        """
        Make a stub.

        Args:
            name: whose

        Returns:
            what the trace calls
        """
        def stub(running:Any) -> None:
            """
            Note the arrival and return to the caller, as a routine does.

            Args:
                running: the trace
            """
            noted.append((
                name,
                running.a & 0xFF,
                running.peek(access.ADDRESS, 1),
                running.peek(access.ADDRESS + 1, 1),
            ))
            running.back(False)

        return stub

    for name, at in where.items():
        ret.natives[ret.bus(at)] = noting(name)

    if (pair == "c"):
        ret.poke(to_snes.OFFSETS["c"], bytes((address & 0xFF,)))
    else:
        offset:int = to_snes.PAIR_OFFSETS[pair]
        ret.poke(offset, bytes((address & 0xFF, address >> 8)))

    ret.db = 0x7E
    ret.a = a
    ret.y = 0x5A
    ret.set_status(trace.M | trace.X)
    ret.push(START + len(code) - 1, 2)
    ret.run(START + len(code))

    assert (ret.y == 0x5A)

    return (ret, noted)


ADDRESSES:tuple[int, ...] = (
    0x0000, 0x00FF, 0x3FFF, 0x4000, 0x7FFF, 0x8000, 0x9ABC, 0x9FFF,
    0xA000, 0xB123, 0xBFFF, 0xFF00, 0xFF40, 0xFF44, 0xFF7F, 0xFF80,
    0xFFA5, 0xFFFE, 0xFFFF,
)
"""
Places across the classes that a pointer routine is called for, which
are all but plain work RAM.
"""


@pytest.mark.parametrize("pair", pointer.PAIRS)
@pytest.mark.parametrize("address", ADDRESSES)
@pytest.mark.parametrize("direction", ["read", "write"])
def test_an_access_through_a_pair_goes_where_its_class_does(
    pair:str,
    address:int,
    direction:str,
) -> None:
    """
    A class with a routine is jumped to, with the address copied to the
    two bytes and A as it was; a register is jumped to by its own name; high
    RAM is plain memory; an unprovided register stops.
    """
    function:Any = pointer.pair_function(direction, pair, REGISTERS)
    a:int = 0xC7

    running, noted = run(function, pair, address, a)

    if (address < 0x8000):
        expected:str = "rom"
    elif (address < 0xA000):
        expected = "vram"
    elif (address < 0xC000):
        expected = "sram"
    else:
        expected = access.register_name(address)

    if (address >= 0xFF80):
        assert (noted == [])

        if (direction == "write"):
            assert (running.peek(WORK + address, 1) == a)
    else:
        assert (len(noted) == 1)
        assert (noted[0][0] == f"gb_{direction}_{expected}")

        if (direction == "write"):
            assert (noted[0][1] == a)

        if (expected in CLASSES):
            assert (noted[0][2] == (address & 0xFF))
            assert (noted[0][3] == (address >> 8))


def test_a_read_through_a_pair_of_high_ram_gives_the_byte() -> None:
    """
    High RAM is read in place.
    """
    function:Any = pointer.pair_function("read", "hl", REGISTERS)
    running, noted = run(function, "hl", 0xFF90, 0, {0xFF90: 0x5E})

    assert (noted == [])
    assert (running.a == 0x5E)


@pytest.mark.parametrize("pair", pointer.PAIRS)
@pytest.mark.parametrize("direction", ["read", "write"])
def test_a_register_nobody_provided_stops(
    pair:str,
    direction:str,
) -> None:
    """
    An address in the registers' range with no routine is not done.
    """
    function:Any = pointer.pair_function(direction, pair, REGISTERS)

    with pytest.raises(trace.Stopped):
        run(function, pair, 0xFF03, 0)


@pytest.mark.parametrize("direction", ["read", "write"])
@pytest.mark.parametrize("low", [0x00, 0x03, 0x40, 0x44, 0x7F])
def test_an_access_through_c_goes_to_its_register(
    direction:str,
    low:int,
) -> None:
    """
    0xFF00 plus c goes to the register of that address, or stops.
    """
    function:Any = pointer.c_function(direction, REGISTERS)

    if ((0xFF00 + low) not in REGISTERS):
        with pytest.raises(trace.Stopped):
            run(function, "c", low, 0x3C)
    else:
        _, noted = run(function, "c", low, 0x3C)
        name:str = access.register_name(0xFF00 + low)

        assert (len(noted) == 1)
        assert (noted[0][0] == f"gb_{direction}_{name}")

        if (direction == "write"):
            assert (noted[0][1] == 0x3C)


def test_the_default_registers_are_the_named_ones() -> None:
    """
    Without a list, every named register of 0xFF00 to 0xFF7F has a routine.
    """
    found:list[int] = pointer.registers()

    assert (0xFF40 in found)
    assert (0xFF46 in found)
    assert (0xFFFF not in found)
    assert (0xFF03 not in found)
    assert (all(0xFF00 <= address < 0xFF80 for address in found))


def test_every_routine_is_made() -> None:
    """
    Both directions of the three pairs and of c.
    """
    made:list[str] = [
        function.name for function in pointer.all_functions()
    ]

    assert (sorted(made) == sorted(
        [f"gb_{d}_{p}" for d in ("read", "write")
         for p in ("bc", "de", "hl", "c")]
    ))


def test_a_direction_or_pair_that_is_not_is_refused() -> None:
    """
    Nothing is made for a pair that has no routine.
    """
    with pytest.raises(ValueError, match="sp"):
        pointer.pair_function("read", "sp")

    with pytest.raises(ValueError, match="peek"):
        pointer.pair_function("peek", "hl")
