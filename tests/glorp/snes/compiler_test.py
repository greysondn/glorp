"""
Tests for the SNES compiler.
"""

from ... import context

compiler = context.glorp.snes.compiler
ram = context.glorp.snes.ram

SnesCompiler = compiler.SnesCompiler
SnesProcessStatusRegister = ram.SnesProcessStatusRegister

CODE_START:int = 0x8000


def emitted(snes:SnesCompiler, count:int) -> list[int]:
    """
    Read back the bytes a compiler has written from the code start.

    Args:
        snes: the compiler
        count: how many bytes to read

    Returns:
        the bytes
    """
    ret:list[int] = list(snes.rom._bin[CODE_START:CODE_START + count])

    return ret


def test_reorder_bytes_is_little_endian() -> None:
    """
    Checks that a value splits into the bytes the SNES reads: low first.
    """
    snes:SnesCompiler = SnesCompiler()

    assert (snes.helper_reorder_bytes(0x00FF, 2) == [0xFF, 0x00])
    assert (snes.helper_reorder_bytes(0x123456, 3) == [0x56, 0x34, 0x12])
    assert (snes.helper_reorder_bytes(0x7E, 1) == [0x7E])


def test_one_byte_instructions_assemble() -> None:
    """
    Checks the one byte instructions that used to call a method that does
    not exist.
    """
    snes:SnesCompiler = SnesCompiler()
    snes.rom.current_address = CODE_START

    snes.asm_sec()
    snes.asm_sei()
    snes.asm_tcd()
    snes.asm_xce()

    assert (emitted(snes, 4) == [0x38, 0x78, 0x5B, 0xFB])


def test_rep_and_sep_have_different_opcodes() -> None:
    """
    Checks that REP is 0xC2 and SEP is 0xE2. They were once both 0xE2.
    """
    snes:SnesCompiler = SnesCompiler()
    snes.rom.current_address = CODE_START

    snes.asm_rep(0x30)
    snes.asm_sep(0x20)

    assert (emitted(snes, 4) == [0xC2, 0x30, 0xE2, 0x20])


def test_sta_long_opcode() -> None:
    """
    Checks that STA long is 0x8F: 0xAF is LDA long.
    """
    snes:SnesCompiler = SnesCompiler()
    snes.rom.current_address = CODE_START

    snes.asm_assemble_absolute_long(
        mnemonic="sta",
        mode=compiler.SnesAddressMode.ABSOLUTE_LONG,
        address=0x0200,
        bank=0x7E,
    )

    assert (emitted(snes, 4) == [0x8F, 0x00, 0x02, 0x7E])


def test_status_register_round_trips() -> None:
    """
    Checks that every flag survives being set from a byte and read back.
    """
    status:SnesProcessStatusRegister = SnesProcessStatusRegister()

    for value in (0x00, 0xFF, 0x20, 0x10, 0xA5):
        status.set(value)

        assert (status.get() == value)
