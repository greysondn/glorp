"""
Tests for the instruction set tables.

The expected numbers here come from the processors' own manuals, not from
the code: the counts of opcodes and mnemonics are what the manufacturers
documented, and each opcode checked is one that is well known.
"""

import pytest

from ... import context

isa = context.glorp.isa
snes = context.glorp.snes

AddressMode = isa.m65xx.AddressMode
Sm83Mode = isa.sm83.Sm83Mode

MOS6502 = isa.mos6502.ISA
W65816 = isa.w65816.ISA
SM83 = isa.sm83.ISA


def test_6502_has_the_documented_opcodes() -> None:
    """
    Checks the 6502 table has the 151 documented opcodes and 56 mnemonics.
    """
    assert (len(MOS6502.operations) == 151)
    assert (len(MOS6502.mnemonics()) == 56)


def test_6502_known_opcodes() -> None:
    """
    Checks a handful of 6502 opcodes: byte, length and cycles.
    """
    lda:isa.base.Operation = MOS6502.find(
        "lda",
        mode=AddressMode.IMMEDIATE,
    )
    jmp:isa.base.Operation = MOS6502.find(
        "jmp",
        mode=AddressMode.ABSOLUTE_INDIRECT,
    )
    lda_x:isa.base.Operation = MOS6502.find(
        "lda",
        mode=AddressMode.ABSOLUTE_INDEXED_BY_X,
    )
    bne:isa.base.Operation = MOS6502.find("bne", mode=AddressMode.RELATIVE)

    assert ((lda["opcode"], lda["length"], lda["cycles"]) == (0xA9, 2, 2))
    assert ((jmp["opcode"], jmp["length"], jmp["cycles"]) == (0x6C, 3, 5))
    assert (lda_x["opcode"] == 0xBD)
    assert (lda_x["adds_page_cycle"])
    assert (
        (bne["opcode"], bne["cycles"], bne["cycles_taken"]) ==
        (0xD0, 2, 3)
    )
    assert (MOS6502.operation(0x00)["mnemonic"] == "brk")


def test_6502_refuses_an_undocumented_opcode() -> None:
    """
    Checks that an opcode the 6502 does not document is not in the table.
    """
    with pytest.raises(ValueError):
        MOS6502.operation(0x02)


def test_65816_defines_every_opcode() -> None:
    """
    Checks the 65816 table has 256 opcodes, none twice, and 92 mnemonics.
    """
    opcodes:set[int] = set()

    for operation in W65816.operations:
        opcodes.add(operation["opcode"])

    assert (len(W65816.operations) == 256)
    assert (len(opcodes) == 256)
    assert (len(W65816.mnemonics()) == 92)


def test_65816_known_opcodes() -> None:
    """
    Checks the 65816 opcodes the SNES start-up code needs.
    """
    rep:isa.base.Operation = W65816.find("rep", mode=AddressMode.IMMEDIATE)
    sep:isa.base.Operation = W65816.find("sep", mode=AddressMode.IMMEDIATE)
    xce:isa.base.Operation = W65816.find("xce", mode=AddressMode.IMPLIED)
    jml:isa.base.Operation = W65816.find(
        "jml",
        mode=AddressMode.ABSOLUTE_LONG,
    )
    sta:isa.base.Operation = W65816.find(
        "sta",
        mode=AddressMode.ABSOLUTE_LONG,
    )
    mvn:isa.base.Operation = W65816.find("mvn", mode=AddressMode.BLOCK_MOVE)

    assert ((rep["opcode"], rep["length"]) == (0xC2, 2))
    assert ((sep["opcode"], sep["length"]) == (0xE2, 2))
    assert (xce["opcode"] == 0xFB)
    assert ((jml["opcode"], jml["length"]) == (0x5C, 4))
    assert (sta["opcode"] == 0x8F)
    assert ((mvn["opcode"], mvn["length"]) == (0x54, 3))


def test_65816_wide_immediates_are_one_byte_longer() -> None:
    """
    Checks that the immediates which follow a width flag grow by one byte
    when asked, and the fixed ones do not.
    """
    # LDA # follows the accumulator width, LDX # the index width, REP # is
    # always one byte.
    assert (W65816.length_of(0xA9) == 2)
    assert (W65816.length_of(0xA9, wide_operand=True) == 3)
    assert (W65816.length_of(0xA2, wide_operand=True) == 3)
    assert (W65816.length_of(0xC2, wide_operand=True) == 2)


def test_compiler_opcodes_agree_with_the_table() -> None:
    """
    Checks that every opcode the SNES compiler knows is the one the 65816
    table gives for the same mnemonic and mode.
    """
    compiler = snes.compiler

    for mnemonic, modes in compiler.OPS_BY_MNEMONIC_THEN_MODE.items():
        for mode, opcode in modes.items():
            operation:isa.base.Operation = W65816.operation(opcode)

            assert (operation["mnemonic"] == mnemonic)
            assert (operation["mode"].name.startswith(mode.name))


def test_sm83_has_the_documented_opcodes() -> None:
    """
    Checks the SM83 has 244 opcodes on the first page, the CB prefix, 11
    holes, and 256 on the CB page.
    """
    first_page:list[int] = []
    cb_page:list[int] = []

    for operation in SM83.operations:
        if (operation["opcode"] < 0x100):
            first_page.append(operation["opcode"])
        else:
            cb_page.append(operation["opcode"])

    assert (len(first_page) == 244)
    assert (len(cb_page) == 256)
    assert (len(SM83.illegal_opcodes) == 11)

    # Every byte is an opcode, a hole, or the prefix.
    for opcode in range(256):
        is_known:bool = (
            (opcode in first_page) or
            (opcode in SM83.illegal_opcodes) or
            (opcode == isa.sm83.CB_PREFIX)
        )

        assert (is_known)


def test_sm83_first_page_opcodes() -> None:
    """
    Checks well known SM83 opcodes: byte, length and cycles.
    """
    ld_bc:isa.base.Operation = SM83.find("ld", operands="b,c")
    ld_hl_b:isa.base.Operation = SM83.find("ld", operands="(hl),b")
    halt:isa.base.Operation = SM83.find("halt", operands="")
    call:isa.base.Operation = SM83.find("call", operands="a16")
    call_nz:isa.base.Operation = SM83.find("call", operands="nz,a16")
    ret_nz:isa.base.Operation = SM83.find("ret", operands="nz")
    rst:isa.base.Operation = SM83.find("rst", operands="38h")
    ld_sp:isa.base.Operation = SM83.find("ld", operands="(a16),sp")

    assert (ld_bc["opcode"] == 0x41)
    assert ((ld_hl_b["opcode"], ld_hl_b["cycles"]) == (0x70, 8))
    assert (halt["opcode"] == 0x76)
    assert ((call["opcode"], call["length"], call["cycles"]) == (0xCD, 3, 24))
    assert (
        (call_nz["opcode"], call_nz["cycles"], call_nz["cycles_taken"]) ==
        (0xC4, 12, 24)
    )
    assert (
        (ret_nz["opcode"], ret_nz["cycles"], ret_nz["cycles_taken"]) ==
        (0xC0, 8, 20)
    )
    assert (rst["opcode"] == 0xFF)
    assert ((ld_sp["opcode"], ld_sp["cycles"]) == (0x08, 20))


def test_sm83_cb_page_opcodes() -> None:
    """
    Checks well known opcodes behind the CB prefix.
    """
    swap_a:isa.base.Operation = SM83.find("swap", operands="a")
    bit_7_h:isa.base.Operation = SM83.find("bit", operands="7,h")
    bit_0_hl:isa.base.Operation = SM83.find("bit", operands="0,(hl)")
    res_0_b:isa.base.Operation = SM83.find("res", operands="0,b")
    set_7_a:isa.base.Operation = SM83.find("set", operands="7,a")
    rlc_hl:isa.base.Operation = SM83.find("rlc", operands="(hl)")

    assert (swap_a["opcode"] == 0xCB37)
    assert ((bit_7_h["opcode"], bit_7_h["cycles"]) == (0xCB7C, 8))
    assert ((bit_0_hl["opcode"], bit_0_hl["cycles"]) == (0xCB46, 12))
    assert (res_0_b["opcode"] == 0xCB80)
    assert (set_7_a["opcode"] == 0xCBFF)
    assert ((rlc_hl["opcode"], rlc_hl["cycles"]) == (0xCB06, 16))
    assert (SM83.length_of(0xCB37) == 2)


def test_find_needs_a_shape() -> None:
    """
    Checks that find refuses to guess when given only a mnemonic.
    """
    with pytest.raises(ValueError):
        MOS6502.find("lda")


def test_find_reports_what_is_missing() -> None:
    """
    Checks that find raises for a combination the processor does not have.
    """
    with pytest.raises(ValueError):
        MOS6502.find("lda", mode=AddressMode.ABSOLUTE_LONG)


def test_a_table_cannot_define_an_opcode_twice() -> None:
    """
    Checks that building a set from two operations with one opcode fails.
    """
    operation:isa.base.Operation = SM83.operation(0x00)

    with pytest.raises(ValueError):
        isa.base.InstructionSet("bad", [operation, operation], [])


def test_sm83_mode_enum_is_used() -> None:
    """
    Checks that the modes on the SM83 table are its own, not the 65xx's.
    """
    assert (SM83.operation(0xCD)["mode"] == Sm83Mode.ADDRESS_16)
    assert (SM83.operation(0x18)["mode"] == Sm83Mode.RELATIVE)
