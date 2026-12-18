"""
Tests of the machine's routines as one whole (M7c, step 13): every routine
is made once, all of them lay out in one bank and call only each other and
the program's entry, and each register that a program may reach has both its
routines.

Every address and name is invented.
"""

from typing import Any

import pytest

from ... import context

glorp = context.glorp
Address = glorp.address.Address
access = glorp.gbc.access
runtime = glorp.gbc.runtime

START:int = 0xC00000
"""
Where the routines are laid out.
"""

ENTRY:Address = Address("snes", None, 0xC18000)
"""
Where the made-up program's entry is.
"""


def made(board:str="mbc1") -> list[Any]:
    """
    Make every routine for a made-up board.

    Args:
        board: the board

    Returns:
        the functions
    """
    ret:list[Any] = runtime.all_functions("entry", board, 0xC0)

    return ret


def test_no_routine_is_made_twice() -> None:
    """
    Each name is one routine.
    """
    names:list[str] = [function.name for function in made()]

    assert (len(names) == len(set(names)))


@pytest.mark.parametrize("board", ["none", "mbc1", "mbc3", "mbc5"])
def test_every_routine_lays_out_and_calls_only_what_is_made(
    board:str,
) -> None:
    """
    With the entry bound, nothing is unbound, no branch is out of range and
    no routine leaves the bank.
    """
    functions:list[Any] = made(board)
    layout, where = runtime.place(functions, START, {"entry": ENTRY})
    built:list[Any] = layout.build()

    assert (len(built) == len(functions))
    assert (len(set(where.values())) == len(functions))
    assert (max(where.values()) >> 16 == START >> 16)


def test_the_routines_are_laid_end_to_end() -> None:
    """
    Each routine starts where the one before it ends, so that the bank is
    not wasted.
    """
    functions:list[Any] = made()
    layout, where = runtime.place(functions, START, {"entry": ENTRY})
    built:list[Any] = layout.build()
    at:int = START

    for function, emitted in zip(functions, built):
        assert (where[function.name] == at)
        at += len(emitted["code"])


def test_a_program_that_is_not_bound_is_refused() -> None:
    """
    The boot's entry is the program's, so without it the build says so.
    """
    layout, _ = runtime.place(made(), START, {"entry": ENTRY})
    functions:list[Any] = made()

    with pytest.raises(LookupError, match="entry"):
        runtime.place(functions, START, {})


def test_too_many_routines_for_a_bank_are_refused() -> None:
    """
    Starting near the bank's end, they do not fit.
    """
    with pytest.raises(ValueError, match="bank"):
        runtime.place(made(), START + 0xFF00, {"entry": ENTRY})


def test_every_register_a_pointer_reaches_has_both_routines() -> None:
    """
    A register in the list that the pointer routines test has a read and a
    write of its own.
    """
    names:set[str] = {function.name for function in made()}

    for address in runtime.registers():
        register:str = access.register_name(address)

        assert (f"gb_read_{register}" in names)
        assert (f"gb_write_{register}" in names)

    assert (0xFF00 in runtime.registers())
    assert (0xFF26 in runtime.registers())
    assert (0xFF3F in runtime.registers())
    assert (0xFF40 in runtime.registers())


def test_the_boot_and_the_vertical_blank_are_entered_as_they_are() -> None:
    """
    The reset is in emulation mode, the vertical blank in native mode, and
    the rest called from translated code with bytes for registers.
    """
    assert (runtime.entry_facts("gb_boot") == {"e": 1})
    assert (runtime.entry_facts("gb_nmi") == {"e": 0})
    assert (runtime.entry_facts("gb_read_hl") == {"m": 1, "x": 1})


def test_a_driver_adds_the_upload_and_the_boot_calls_it() -> None:
    """
    Given a table of blocks the upload is made once and everything still
    lays out; without one it is not made.
    """
    with_driver:list[Any] = runtime.all_functions(
        "entry", "none", 0xC0, 0xC10000,
    )
    names:list[str] = [function.name for function in with_driver]
    layout, _ = runtime.place(with_driver, START, {"entry": ENTRY})

    assert (names.count("gb_spc_upload") == 1)
    assert (len(layout.build()) == len(with_driver))
    assert ("gb_spc_upload" not in [function.name for function in made()])
