"""
Tests of constants: worked out, checked, and put where they are used.
"""

from typing import Any

import pytest

from .. import context
from .isa import (
    spc700_test,
    w65816_test,
)
from .modules_test import read

glorp = context.glorp
ast = glorp.lexparse.ast
Address = glorp.address.Address


def folded(sources:dict[str, str]) -> dict[str, Any]:
    """
    Read modules, write their names in full and fold their constants.

    Args:
        sources: each module's text, by its full name

    Returns:
        each one, folded
    """
    ret:dict[str, Any] = read(sources)

    glorp.modules.resolve(ret, set())
    glorp.constants.fold(ret)

    return ret

def operands(tree:Any) -> list[Any]:
    """
    List the values in the operands of a module's first function.

    Args:
        tree: the module

    Returns:
        the values of each operand that has them, in order
    """
    ret:list[Any] = []

    for statement in tree.body[0].body:
        for operand in getattr(statement, "operands", []):
            ret.extend(getattr(operand, "values", []))

    return ret

def test_constants_are_put_in_as_numbers() -> None:
    """
    Checks that constants, worked out of each other in any order and across
    an import, are put in as numbers, with their type when they have one.
    """
    trees:dict[str, Any] = folded({
        "apu.ports": "@constant()\nPORT:UInt8 = 0xF4\n",
        "apu.driver": (
            "from .ports import PORT\n"
            "@constant()\nNEXT = PORT + STEP\n"
            "@constant()\nSTEP = 1 << 2\n"
            "@constant()\nMASK:UInt16 = ~STEP & 0xFFFF\n"
            "def f():\n"
            "    asm.mov(direct(PORT), reg.a)\n"
            "    asm.mov(direct(NEXT), reg.a)\n"
            "    asm.mov(reg.a, imm8(MASK >> 8))\n"
            "    asm.mov(direct(PORT + 1), reg.a)\n"
        ),
    })
    found:list[Any] = operands(trees["apu.driver"])

    assert ([value.value for value in found] == [
        0xF4, 0xF8, 0xFF, 0xF5,
    ])
    assert ([
        value.annotations.get(ast.CONSTANT_TYPE) for value in found
    ] == ["UInt8", None, "UInt16", "UInt8"])

def test_arithmetic_on_a_name_is_its_addend() -> None:
    """
    Checks that a name with numbers added or taken away is the name and its
    addend, and that a constant taken away counts too.
    """
    trees:dict[str, Any] = folded({
        "m": (
            "@constant()\nBACK = 3\n"
            "def f():\n"
            "    asm.mov(absolute(2 + table + 1 - BACK), reg.a)\n"
            "    asm.mov(absolute(low(table + 16)), reg.a)\n"
        ),
    })
    found:list[Any] = operands(trees["m"])

    assert ((found[0].name, found[0].addend) == ("table", 0))
    assert ((found[1].addend, found[1].part) == (16, ast.Part.LOW))

def test_data_is_worked_out() -> None:
    """
    Checks that arithmetic in data is worked out as in an operand.
    """
    trees:dict[str, Any] = folded({
        "m": (
            "@constant()\nV = 0x10\n"
            "def f():\n"
            "    data(\"uint\", 2, V + 1, V | 0x0F)\n"
        ),
    })

    assert ([value.value for value in trees["m"].body[0].body[0].values] == [
        0x11, 0x1F,
    ])

def test_a_portable_constant_keeps_its_arithmetic() -> None:
    """
    Checks that portable code has its constants put in, with their types,
    and its arithmetic left to wrap at run time.
    """
    trees:dict[str, Any] = folded({
        "m": (
            "@constant()\nLIMIT:UInt8 = 200\n"
            "def f(x:UInt8) -> UInt8:\n"
            "    if (x < LIMIT):\n"
            "        x = x + LIMIT\n"
            "    return LIMIT\n"
        ),
    })
    body:list[Any] = trees["m"].body[0].body

    assert (body[0].condition.right.value == 200)
    found:str = body[0].body[0].value.right.annotations[ast.CONSTANT_TYPE]

    assert (found == "UInt8")
    assert (isinstance(body[0].body[0].value, ast.ASTBinaryOperation))
    assert (body[1].value.value == 200)

@pytest.mark.parametrize("sources, message", [
    ({"m": "@constant()\nA:UInt8 = 0x100\n"}, "no UInt8"),
    ({"m": "@constant()\nA:Int8 = 128\n"}, "no Int8"),
    ({"m": "@constant()\nA = B\n@constant()\nB = A + 1\n"}, "each other"),
    ({"m": "@constant()\nA = A\n"}, "each other"),
    ({"m": "@constant()\nA = 1 << 65\n"}, "further"),
    ({"m": "@constant()\nA = 1 >> -1\n"}, "backwards"),
    ({"m": "@constant()\nA = 1\n", "n": "from m import A\n@constant()\nA = 2\n"}, "A is n.A and m.A"),
    ({"m": "@constant()\nA = table\n"}, "no constant"),
    ({"m": "@constant()\nA = 1\ndef f():\n    asm.mov(direct(low(A)), reg.a)\n"},
     "no parts"),
    ({"m": "def f():\n    asm.mov(direct(table & 1), reg.a)\n"},
     "only adding"),
    ({"m": "def f():\n    asm.mov(direct(1 - table), reg.a)\n"},
     "only adding"),
    ({"m": "def f():\n    asm.mov(direct(~table), reg.a)\n"},
     "only adding"),
    ({"m": "def f():\n    asm.mov(direct(low(table) + 1), reg.a)\n"},
     "around the sum"),
    ({"m": "@constant()\nA = 1\ndef f(x:UInt8) -> UInt8:\n    A = x\n" +
    "    return x\n"},
     "assigned"),
    ({"m": "@constant()\nA = 1\ndef f():\n    A()\n"}, "called"),
])
def test_bad_constants_are_refused(
    sources:dict[str, str],
    message:str,
) -> None:
    """
    Checks that a constant that does not fit, refers to itself, names what
    is no constant, or is assigned or called is refused, as is arithmetic
    on a place other than moving along from it.
    """
    with pytest.raises(ValueError, match=message):
        folded(sources)

def test_a_constant_is_defined_once() -> None:
    """
    Checks that two constants of one name in a module are refused.
    """
    with pytest.raises(ValueError, match="twice"):
        folded({"m": "@constant()\nA = 1\n@constant()\nA = 2\n"})

def built(text:str) -> bytes:
    """
    Fold an SPC700 module's constants and lay its first function out.

    Args:
        text: the module's text

    Returns:
        the function's bytes
    """
    tree:Any = folded({"main": text})["main"]
    layout:Any = glorp.layout.Layout(
        [spc700_test.make_isa()],
        spc700_test.SYMBOLS,
    )

    layout.add(tree.body[0], Address("apu", None, spc700_test.START))
    ret:bytes = layout.build()[0]["code"]

    return ret

def test_a_constant_is_put_in_a_compare_and_branch_and_a_loop() -> None:
    """
    Checks that a constant in the operand of a compare and branch, or of the
    test of a loop, is a number as it is in an instruction.
    """
    assert (built(
        "@constant()\nTICK:UInt8 = 5\n"
        "def f():\n"
        "    label top\n"
        "    if (reg.a == imm8(TICK)):\n"
        "        goto top\n"
    ) == bytes.fromhex("6805f0fc"))
    assert (built(
        "@constant()\nTICK:UInt8 = 5\n"
        "def f():\n"
        "    while (reg.a != imm8(TICK)):\n"
        "        asm.nop()\n"
    ) == built(
        "def f():\n"
        "    while (reg.a != imm8(5)):\n"
        "        asm.nop()\n"
    ))

def test_a_typed_constant_fits_its_field() -> None:
    """
    Checks that a typed constant is built where its type fits the field,
    including a narrow type in a wide field.
    """
    assert (built(
        "@constant()\nTICK:UInt8 = 0x10\n"
        "@constant()\nWIDE:UInt16 = 0x1234\n"
        "def f():\n"
        "    asm.mov(reg.a, imm8(TICK))\n"
        "    asm.mov(reg.a, absolute(TICK))\n"
        "    asm.mov(reg.a, absolute(WIDE))\n"
        "    data(\"uint\", 2, TICK)\n"
    ) == bytes.fromhex("e810" + "e51000" + "e53412" + "1000"))

@pytest.mark.parametrize("line", [
    "asm.mov(reg.a, imm8(WIDE))",
    "asm.mov(reg.a, direct(WIDE))",
    "data(\"uint\", 1, WIDE)",
])
def test_a_typed_constant_is_refused_a_narrower_field(line:str) -> None:
    """
    Checks that a UInt16 constant is refused an 8-bit field even though its
    value fits, as its type says what it may be; an untyped one is not.
    """
    with pytest.raises(ValueError, match="wider than the 8-bit field"):
        built(f"@constant()\nWIDE:UInt16 = 0x10\ndef f():\n    {line}\n")

    assert (len(built(
        f"@constant()\nWIDE = 0x10\ndef f():\n    {line}\n"
    )) > 0)

def test_the_65816_checks_a_typed_constant_too() -> None:
    """
    Checks that the 65816's operands are checked against a typed constant's
    type as the SPC700's are.
    """
    def built_65816(text:str) -> bytes:
        """
        Fold a 65816 module and lay its function out with 8-bit A.

        Args:
            text: the module's text

        Returns:
            the function's bytes
        """
        trees:dict[str, Any] = {"main": glorp.lexparse.Parser().parse(
            glorp.lexparse.Lexer().tokenize(text),
            namespace="main",
            main_isa="w65816",
        )}

        glorp.modules.resolve(trees, set())
        glorp.constants.fold(trees)

        layout:Any = glorp.layout.Layout(
            [w65816_test.make_isa()],
            w65816_test.SYMBOLS,
        )

        layout.add(
            trees["main"].body[0],
            Address("snes", None, w65816_test.START),
            entry={"m": 1},
        )
        ret:bytes = layout.build()[0]["code"]

        return ret

    text:str = "@constant()\n{0} = 0x80\ndef f():\n    asm.lda(imm8(MASK))\n"

    assert (built_65816(text.format("MASK:UInt8")) == bytes.fromhex("a980"))

    with pytest.raises(ValueError, match="wider"):
        built_65816(text.format("MASK:UInt16"))

def test_a_constant_as_a_place_is_warned_of() -> None:
    """
    Checks that a constant worked out into a whole place is warned of, and
    that a constant as a value, a bit's number or a distance past a name is
    not.
    """
    trees:dict[str, Any] = read({"m": (
        "@constant()\nPORT = 0xF4\n"
        "@constant()\nBIT = 3\n"
        "def f():\n"
        "    asm.mov(direct(PORT), reg.a)\n"
        "    asm.mov(reg.a, imm8(PORT))\n"
        "    asm.set1(direct_bit(ports, BIT))\n"
        "    asm.mov(reg.a, absolute(table + PORT))\n"
    )})

    glorp.modules.resolve(trees, set())
    warnings:list[Any] = glorp.constants.fold(
        trees,
        {"spc700": spc700_test.make_isa().places},
    )

    assert (len(warnings) == 1)
    assert ("direct() is a place, and m.PORT is a constant" in (
        warnings[0].text
    ))
    assert (warnings[0].error_from == glorp.diagnostic.Level.ALL)

def test_text_and_truth_are_built() -> None:
    """
    Checks that text constants and text go in ascii data with bytes, that a
    char is its byte where a number goes, and that a bool is 0 or 1.
    """
    assert (built(
        "@constant()\nNAME:Str = \"SNESAI\"\n"
        "@constant()\nUNTYPED = \"AB\"\n"
        "@constant()\nLETTER:Char = \"A\"\n"
        "@constant()\nDEBUG:Bool = True\n"
        "def f():\n"
        "    data(\"ascii\", 7, NAME, 0)\n"
        "    data(\"ascii\", 4, UNTYPED, LETTER, 0)\n"
        "    data(\"ascii\", 2, \"hi\")\n"
        "    asm.mov(reg.a, imm8(LETTER))\n"
        "    asm.mov(reg.a, imm8(DEBUG))\n"
        "    asm.mov(reg.a, imm8(False))\n"
    ) == (
        b"SNESAI\0" + b"ABA\0" + b"hi" +
        bytes.fromhex("e841" + "e801" + "e800")
    ))

@pytest.mark.parametrize("text, message", [
    ("@constant()\nA:Char = \"AB\"\n", "one character, not 2"),
    ("@constant()\nA:UInt8 = \"A\"\n", "is text, which is no UInt8"),
    ("@constant()\nA:Str = 1\n", "is a number, which is no Str"),
    ("@constant()\nA:Bool = 2\n", "no Bool"),
    ("@constant()\nA = \"A\" + 1\n", "no arithmetic on text"),
    ("@constant()\nA = ~\"A\"\n", "no arithmetic on text"),
    ("@constant()\nA = \"AB\"\ndef f():\n    asm.mov(reg.a, imm8(A))\n", "goes in data"),
    ("@constant()\nA = \"AB\"\ndef f():\n    data(\"uint\", 1, A)\n", "goes in data"),
    ("@constant()\nA = \"AB\"\ndef f():\n    data(\"ascii\", 3, A)\n",
     "2 bytes, not the 3"),
    ("def f():\n    data(\"ascii\", 1, 256)\n", "does not fit|not in"),
    ("@constant()\nA = \"\u00e9\"\ndef f():\n    data(\"ascii\", 1, A)\n", "not all ascii"),
])
def test_bad_text_is_refused(text:str, message:str) -> None:
    """
    Checks that text is refused where its type, its length or its place
    says it cannot be.
    """
    with pytest.raises(ValueError, match=message):
        if ("def f" not in text):
            text += "def f():\n    asm.nop()\n"

        built(text)

CHARSET:str = (
    "class Text:\n"
    "    @static\n"
    "    CHARS = \"ABC 0\"\n"
    "    @static\n"
    "    CODES:UInt8[5] = [0x80, 0x81, 0x82, 0xFF, 0x10]\n\n"
    "class Plain:\n"
    "    @static\n"
    "    CHARS = \"xyz\"\n\n"
)

def test_a_charset_class_gives_text_and_characters_their_bytes() -> None:
    """
    Checks that data names a charset as its format, and that a charset
    called on a character is a byte where a number goes; a charset with no
    codes uses each character's place.
    """
    assert (built(
        CHARSET +
        "def f():\n"
        "    data(\"Text\", 5, \"CAB\", \" \", \"0\")\n"
        "    data(\"Plain\", 4, \"zyx\", 7)\n"
        "    asm.mov(reg.a, imm8(Text(\"B\")))\n"
        "    asm.mov(reg.a, imm8(Plain(\"y\")))\n"
    ) == (
        bytes.fromhex("82808" + "1ff10") + bytes.fromhex("02010007") +
        bytes.fromhex("e881" + "e801")
    ))

@pytest.mark.parametrize("text, message", [
    ("def f():\n    data(\"Text\", 1, \"Z\")\n", "not in the charset Text"),
    ("def f():\n    data(\"Text\", 3, \"AB\")\n", "do not make|bytes"),
    ("def f():\n    asm.mov(reg.a, imm8(Text(\"AB\")))\n",
     "2 characters"),
    ("def f():\n    asm.mov(reg.a, imm8(Text(\"?\")))\n",
     "not in the charset Text"),
])
def test_a_character_outside_the_charset_is_refused(
    text:str,
    message:str,
) -> None:
    """
    Checks that a character the charset lacks, or text where one character
    goes, is an error.
    """
    with pytest.raises(ValueError, match=message):
        built(CHARSET + text)

@pytest.mark.parametrize("operand, byte", [
    ("Text(\"B\") + 1", "82"),
    ("1 + Text(\"B\")", "82"),
    ("Text(\"C\") - Text(\"A\")", "02"),
    ("~Text(\"A\") & 0xFF", "7f"),
    ("(Text(\"A\") | 1) << 0", "81"),
    ("SHIFTED", "82"),
])
def test_arithmetic_on_a_character_is_worked_out(
    operand:str,
    byte:str,
) -> None:
    """
    Checks that a looked up character is a number in arithmetic, in an
    operand and in a constant.
    """
    assert (built(
        CHARSET +
        "@constant()\nSHIFTED = Text(\"B\") + 1\n" +
        f"def f():\n    asm.mov(reg.a, imm8({operand}))\n"
    ) == bytes.fromhex("e8" + byte))

def test_a_remainder_of_constants_is_worked_out() -> None:
    """
    Checks that % is worked out in a constant and in an operand, with the
    dividend's sign, and that dividing by zero is refused.
    """
    assert (built(
        "@constant()\nLEFT = 17 % 5\n"
        "@constant()\nBELOW = -7 % 2\n"
        "def f():\n"
        "    asm.mov(reg.a, imm8(LEFT))\n"
        "    asm.mov(reg.a, imm8((BELOW + 3) % 8))\n"
    ) == bytes.fromhex("e802" + "e802"))

    with pytest.raises(ValueError, match="Nothing divides by zero"):
        built("@constant()\nA = 1 % 0\ndef f():\n    asm.nop()\n")

def test_arithmetic_on_a_word_that_is_no_charset_is_refused() -> None:
    """
    Checks that text in brackets after another word is no number to add to,
    and that the error names the word.
    """
    with pytest.raises(ValueError, match="Nothing is no charset"):
        built(
            CHARSET +
            "def f():\n    asm.mov(reg.a, imm8(Nothing(\"B\") + 1))\n"
        )

def test_fixed_point_constants_are_their_bits() -> None:
    """
    Checks that a fixed-point constant is its value times two to its
    fraction bits, in the type it is held in, worked out exactly from
    others.
    """
    assert (built(
        "@constant()\nRATE:UFixed16F8 = 1.5\n"
        "@constant()\nSTEP:UFixed8F4 = 0.25\n"
        "@constant()\nNEG:Fixed16F8 = -RATE\n"
        "@constant()\nSUM:UFixed16F8 = RATE + 0.125 - 1\n"
        "@constant()\nWHOLE:UFixed8F4 = 2\n"
        "def f():\n"
        "    data(\"uint\", 2, RATE)\n"
        "    data(\"uint\", 1, STEP)\n"
        "    data(\"int\", 2, NEG)\n"
        "    data(\"uint\", 2, SUM)\n"
        "    asm.mov(reg.a, imm8(WHOLE))\n"
    ) == bytes.fromhex("8001" + "04" + "80fe" + "a000" + "e820"))

@pytest.mark.parametrize("text, message", [
    ("@constant()\nA:UFixed16F8 = 1.001\n", "not exact in UFixed16F8: " +
    "it is a multiple of 1/256"),
    ("@constant()\nA:UFixed8F4 = 16\n", "no UFixed8F4"),
    ("@constant()\nA = 1.5\n", "give it a fixed-point type"),
    ("@constant()\nA:UInt16 = 1.5\n", "give it a fixed-point type"),
    ("@constant()\nA:UFixed16F8 = 1.5 << 1\n", "only \\+ and -"),
    ("@constant()\nA:UFixed16F8 = ~1.5\n", "only \\+ and -"),
    ("def f():\n    asm.mov(reg.a, imm8(1.5))\n", "constant of a fixed"),
    ("@constant()\nA:UFixed16F8 = 1.5\ndef f():\n    asm.mov(reg.a, " +
    "imm8(A))\n",
     "wider than the 8-bit field"),
])
def test_bad_fixed_point_is_refused(text:str, message:str) -> None:
    """
    Checks that a fixed-point constant that is not exact or does not fit is
    refused, as is a fraction with no fixed-point type to be held in.
    """
    with pytest.raises(ValueError, match=message):
        if ("def f" not in text):
            text += "def f():\n    asm.nop()\n"

        built(text)

STRUCTS:str = (
    "class Channel:\n"
    "    duty:UInt8 = 0\n"
    "    spare:Pad(PADDING)\n"
    "    volume:UInt16\n"
    "class Voice(Channel):\n"
    "    pitch:UInt16\n"
)
"""
Two structs, the second a child of the first, with a pad as long as a
constant says.
"""

def test_a_structs_fields_and_size_are_constants() -> None:
    """
    Checks that where a field is, as `Channel.duty`, and how big a struct is,
    `Channel.SIZE`, are put in as numbers where they are used, for a child
    after its parent's whole size.
    """
    trees:dict[str, Any] = folded({
        "apu.driver": (
            "@constant()\nPADDING = 2\n" +
            STRUCTS +
            "def f():\n"
            "    asm.mov(direct(Channel.duty), reg.a)\n"
            "    asm.mov(direct(Channel.volume), reg.a)\n"
            "    asm.mov(direct(Channel.SIZE), reg.a)\n"
            "    asm.mov(direct(Voice.volume), reg.a)\n"
            "    asm.mov(direct(Voice.pitch), reg.a)\n"
            "    asm.mov(direct(Voice.SIZE + 1), reg.a)\n"
        ),
    })

    assert [item.value for item in operands(trees["apu.driver"])] == [
        0, 3, 5, 3, 5, 8,
    ]

def test_a_struct_is_used_across_an_import() -> None:
    """
    Checks that a struct taken by name or through its module gives its fields
    to the importing module, and its pad is as long as its own constant says.
    """
    trees:dict[str, Any] = folded({
        "apu.chan": "@constant()\nPADDING = 3\n" + STRUCTS,
        "apu.driver": (
            "from .chan import Channel\n"
            "from . import chan\n"
            "def f():\n"
            "    asm.mov(direct(Channel.volume), reg.a)\n"
            "    asm.mov(direct(chan.Voice.pitch), reg.a)\n"
        ),
    })

    assert [item.value for item in operands(trees["apu.driver"])] == [4, 6]

def test_a_struct_name_is_no_constant_to_work_a_constant_out_of() -> None:
    """
    Checks that a constant worked out of a struct's field is refused, with
    the reason, until that is built.
    """
    with pytest.raises(ValueError, match="where a struct's field is"):
        folded({
            "apu.driver": (
                "@constant()\nPADDING = 1\n" +
                STRUCTS +
                "@constant()\nNEXT = Channel.duty + 1\n"
                "def f():\n"
                "    asm.mov(direct(NEXT), reg.a)\n"
            ),
        })

def test_a_structs_field_cannot_be_assigned_to() -> None:
    """
    Checks that a field's offset is a constant, so it cannot be assigned to.
    """
    with pytest.raises(ValueError, match="is a constant"):
        folded({
            "apu.driver": (
                "@constant()\nPADDING = 1\n" +
                STRUCTS +
                "def f():\n"
                "    Channel.duty = 1\n"
            ),
        })

def folded_with(
    sources:dict[str, str],
    instances:dict[str, tuple[str, int, str]],
) -> dict[str, Any]:
    """
    Read modules, write their names in full and fold their constants, with
    some of the map's variables instances of structs.

    Args:
        sources: each module's text, by its full name
        instances: see `constants.fold`

    Returns:
        each one, folded
    """
    ret:dict[str, Any] = read(sources)

    glorp.modules.resolve(ret, {"game"})
    glorp.constants.fold(ret, None, instances)

    return ret

def test_an_instances_field_is_its_address_and_the_offset() -> None:
    """
    Checks that a field of a map variable that is an instance of a struct,
    `game.voice.pitch`, is the variable with the field's offset as an addend.
    """
    trees:dict[str, Any] = folded_with(
        {
            "apu.chan": "@constant()\nPADDING = 2\n" + STRUCTS,
            "apu.driver": (
                "import game\n"
                "def f():\n"
                "    asm.mov(absolute(game.voice.pitch), reg.a)\n"
                "    asm.mov(absolute(game.voice.duty), reg.a)\n"
                "    asm.mov(absolute(game.voice), reg.a)\n"
            ),
        },
        {"game.voice": ("apu::chan::Voice", 7, "voice")},
    )
    found:list[Any] = operands(trees["apu.driver"])

    assert [(item.name, item.addend) for item in found] == [
        ("game.voice", 5), ("game.voice", 0), ("game.voice", 0),
    ]

def test_an_instance_must_be_as_long_as_its_struct() -> None:
    """
    Checks that a variable of the wrong length for its struct is refused,
    and so is a type that is no struct.
    """
    sources:dict[str, str] = {"apu.chan": "@constant()\nPADDING = 2\n" + STRUCTS}

    with pytest.raises(ValueError, match="is 7 bytes and the variable is 4"):
        folded_with(sources, {"game.v": ("apu::chan::Voice", 4, "v")})

    with pytest.raises(ValueError, match="is no struct"):
        folded_with(sources, {"game.v": ("apu::chan::Nope", 4, "v")})

def test_a_static_constant_belongs_to_the_struct() -> None:
    """
    Checks that a `@static` constant in a struct is `Channel.NAME` where it
    is used, may be worked out of constants, is a number and may be read
    from a child as its own name.
    """
    trees:dict[str, Any] = folded({
        "apu.driver": (
            "@constant()\nBASE = 3\n"
            "class Channel:\n"
            "    duty:UInt8 = 0\n"
            "    @static\n"
            "    DEFAULT_DUTY = BASE + 1\n"
            "    @static\n"
            "    LIMIT:UInt16 = Channel.DEFAULT_DUTY << 2\n"
            "def f():\n"
            "    asm.mov(direct(Channel.DEFAULT_DUTY), reg.a)\n"
            "    asm.mov(direct(Channel.LIMIT), reg.a)\n"
            "    asm.mov(direct(Channel.SIZE), reg.a)\n"
        ),
    })

    assert [item.value for item in operands(trees["apu.driver"])] == [
        4, 16, 1,
    ]

def test_a_constant_in_a_struct_needs_static() -> None:
    """
    Checks that an upper-case name in a struct with no `@static` is refused
    with the reason, and so is `@static` on a field or the same name twice.
    """
    with pytest.raises(ValueError, match="marked @static"):
        read({"m": "class Box:\n    LIMIT = 1\n"})

    with pytest.raises(ValueError, match="twice"):
        read({"m": (
            "class Box:\n    @static\n    LIMIT = 1\n"
            "    @static\n    LIMIT = 2\n"
        )})

    with pytest.raises(ValueError):
        read({"m": "class Box:\n    @static\n    duty = 1\n"})


def test_an_array_constant_is_checked_where_it_is_worked_out() -> None:
    """
    Checks that array constants of both forms, a nested one, one worked out
    of other constants and one with its length from its list are accepted,
    even when nothing uses them.
    """
    for text in (
        "@constant()\nT:UInt8[3] = [1, 2, 3]\n",
        "@constant()\nT:UInt8[4] = 7\n",
        "@constant()\nT:UInt16[2][2] = [[1, 2], [3, 4]]\n",
        "@constant()\nA = 2\n@constant()\nT:UInt8[] = [A, A + 1]\n",
        "@constant()\nT:UFixed16F8[2] = [1.5, 2]\n",
    ):
        built(text + "def f():\n    asm.nop()\n")

@pytest.mark.parametrize("text, message", [
    ("@constant()\nT:UInt8[3] = [1, 2]\n", "no padding and no zero fill"),
    ("@constant()\nT:UInt8[2] = [1, 256]\n", "which is no UInt8"),
    ("@constant()\nT:UInt8[2][2] = [1, 2]\n", "different depth"),
    ("@constant()\nT:UInt8[2] = [[1], [2]]\n", "different depth"),
    ("@constant()\nT:UInt8[] = 0\n", "known in advance"),
    ("@constant()\nT = [1, 2]\n", "could not be inferred, please declare it"),
    ("@constant()\nT:UInt8[2] = [1, 2]\n@constant()\nU:UInt8 = T\n", "is " +
    "an array, so it is no number"),
    ("@constant()\nT:UInt8[2] = [1, MISSING]\n", "MISSING"),
])
def test_a_bad_array_constant_says_why(text:str, message:str) -> None:
    """
    Checks that a wrong length, depth, value, a fill with no length, an array
    with no type and an array used as a number are each refused.
    """
    with pytest.raises(ValueError, match=message):
        built(text + "def f():\n    asm.nop()\n")

TABLES:str = (
    "class Physics:\n"
    "    mode:UInt8\n"
    "    force:UInt8[3]\n"
    "    grid:UInt16[2][3]\n"
    "    last:UInt8\n"
)
"""
A struct with a one dimensional array and a two dimensional one.
"""

def test_an_array_constants_elements_are_numbers() -> None:
    """
    Checks that an element of an array constant is its number where one goes,
    in an operand and in a constant, for one and two dimensions.
    """
    trees:dict[str, Any] = folded({"m": (
        "@constant()\nT:UInt8[3] = [5, 6, 7]\n"
        "@constant()\nG:UInt8[2][2] = [[1, 2], [3, 4]]\n"
        "@constant()\nF:UInt8[3] = 9\n"
        "@constant()\nI = 1\n"
        "@constant()\nBOTH = T[I] + G[1][0]\n"
        "def f():\n"
        "    asm.mov(direct(T[0]), reg.a)\n"
        "    asm.mov(direct(T[I + 1]), reg.a)\n"
        "    asm.mov(direct(G[1][1]), reg.a)\n"
        "    asm.mov(direct(F[2]), reg.a)\n"
        "    asm.mov(direct(BOTH), reg.a)\n"
    )})

    assert [item.value for item in operands(trees["m"])] == [5, 7, 4, 9, 9]

@pytest.mark.parametrize("text, message", [
    ("T[3]", "index 3 of m.T is out of range: it has 3 elements"),
    ("T[-1]", "index -1 of m.T is out of range"),
    ("G[2][0]", "index 2 of m.G is out of range"),
    ("G[0][2]", "index 2 of m.G is out of range"),
    ("G[0]", "2 dimensions and is given 1 indexes"),
    ("T[0][0]", "1 dimensions and is given 2 indexes"),
    ("T[reg.a]", "not a portable value"),
    ("NOPE[0]", "no array known when building"),
])
def test_an_index_past_the_end_is_an_error_when_building(
    text:str,
    message:str,
) -> None:
    """
    Checks the index error, and the wrong number of indexes, and an index or
    a name that is not known when building.
    """
    with pytest.raises((ValueError, SyntaxError, TypeError), match=message):
        folded({"m": (
            "@constant()\nT:UInt8[3] = [5, 6, 7]\n"
            "@constant()\nG:UInt8[2][2] = [[1, 2], [3, 4]]\n"
            f"def f():\n    asm.mov(direct({text}), reg.a)\n"
        )})

def test_an_index_error_is_an_index_error() -> None:
    """
    Checks that it can be caught as either kind, so no caller misses it.
    """
    with pytest.raises(IndexError):
        folded({"m": (
            "@constant()\nT:UInt8[3] = [5, 6, 7]\n"
            "def f():\n    asm.mov(direct(T[3]), reg.a)\n"
        )})

def test_an_array_fields_elements_are_places_in_the_field() -> None:
    """
    Checks that an element of an array field of an instance is the variable
    with the field's offset and the index times the element's size as its
    addend, for one and two dimensions, and that a row is where it starts.
    """
    trees:dict[str, Any] = folded_with(
        {
            "apu.chan": TABLES,
            "apu.driver": (
                "import game\n"
                "def f():\n"
                "    asm.mov(absolute(game.p.force[0]), reg.a)\n"
                "    asm.mov(absolute(game.p.force[2]), reg.a)\n"
                "    asm.mov(absolute(game.p.grid[1][2]), reg.a)\n"
                "    asm.mov(absolute(game.p.grid[1]), reg.a)\n"
                "    asm.mov(absolute(game.p.last), reg.a)\n"
            ),
        },
        {"game.p": ("apu::chan::Physics", 17, "p")},
    )
    found:list[Any] = operands(trees["apu.driver"])

    # mode 0, force 1 to 3, grid 4 to 15 in rows of three words, last 16.
    assert [(item.name, item.addend) for item in found] == [
        ("game.p", 1), ("game.p", 3), ("game.p", 14), ("game.p", 10),
        ("game.p", 16),
    ]

def test_an_array_field_of_a_struct_is_an_offset() -> None:
    """
    Checks that an element of an array field named through the struct is the
    number of its offset, and that its index is checked.
    """
    trees:dict[str, Any] = folded({
        "apu.driver": (
            TABLES +
            "def f():\n"
            "    asm.mov(direct(Physics.force[2]), reg.a)\n"
            "    asm.mov(direct(Physics.grid[1][0]), reg.a)\n"
        ),
    })

    assert [item.value for item in operands(trees["apu.driver"])] == [3, 10]

    with pytest.raises(IndexError, match="out of range"):
        folded({"apu.driver": (
            TABLES +
            "def f():\n    asm.mov(direct(Physics.force[3]), reg.a)\n"
        )})

def test_a_constant_array_is_read_in_portable_code_by_a_number() -> None:
    """
    Checks that an element at a constant index is a number in portable code
    too, with the index checked, and that a local array is left for the
    checker.
    """
    trees:dict[str, Any] = folded({"m": (
        "@constant()\nT:UInt8[3] = [5, 6, 7]\n"
        "def f() -> UInt8:\n    return T[1]\n"
    )})
    value:Any = trees["m"].body[0].body[0].value

    assert (isinstance(value, glorp.lexparse.ast.ASTNumber))
    assert (value.value == 6)

    with pytest.raises(IndexError, match="out of range"):
        folded({"m": (
            "@constant()\nT:UInt8[3] = [5, 6, 7]\n"
            "def f() -> UInt8:\n    return T[3]\n"
        )})

def test_a_map_variable_may_say_it_is_an_array() -> None:
    """
    Checks that a variable whose map type is an array's, as UInt8[7] or
    UInt16[3][2], is subscripted as an array field is, with its first length
    worked out from its own when left out.
    """
    sources:dict[str, str] = {"apu.driver": (
        "import game\n"
        "def f():\n"
        "    asm.mov(absolute(game.t[0]), reg.a)\n"
        "    asm.mov(absolute(game.t[6]), reg.a)\n"
        "    asm.mov(absolute(game.g[2][1]), reg.a)\n"
        "    asm.mov(absolute(game.g[1]), reg.a)\n"
        "    asm.mov(absolute(game.h[3]), reg.a)\n"
        "    asm.mov(absolute(game.t), reg.a)\n"
    )}
    trees:dict[str, Any] = folded_with(sources, {
        "game.t": ("UInt8[7]", 7, "t"),
        "game.g": ("UInt16[3][2]", 12, "g"),
        "game.h": ("UInt16[]", 8, "h"),
    })
    found:list[Any] = operands(trees["apu.driver"])

    assert [(item.name, item.addend) for item in found] == [
        ("game.t", 0), ("game.t", 6), ("game.g", 10), ("game.g", 4),
        ("game.h", 6), ("game.t", 0),
    ]

@pytest.mark.parametrize("written, length, message", [
    ("UInt8[7]", 6, "is 7 bytes and the variable is 6"),
    ("UInt16[]", 7, "no whole number of rows"),
    ("UInt8[2][]", 4, "only the first length"),
    ("UInt8[0]", 0, "at least one element"),
    ("Nope[4]", 4, "no type of an array's element"),
    ("Pad[4]", 4, "no type of an array's element"),
    ("apu::chan::Voice[4]", 27, "is 28 bytes and the variable is 27"),
    ("apu::chan::Nope[4]", 28, "is no struct"),
])
def test_a_map_array_that_cannot_be_is_refused(
    written:str,
    length:int,
    message:str,
) -> None:
    """
    Checks that a variable whose length is not its array's, whose element is
    no type of one, or is a struct, is refused.
    """
    with pytest.raises(ValueError, match=message):
        folded_with(
            {"apu.chan": "@constant()\nPADDING = 2\n" + STRUCTS},
            {"game.v": (written, length, "v")},
        )

def test_an_index_past_the_end_of_a_map_array_is_an_error() -> None:
    """
    Checks that the index error holds for a map variable as for any array.
    """
    with pytest.raises(IndexError, match="index 7 of game.t is out of range"):
        folded_with(
            {"apu.driver": (
                "import game\n"
                "def f():\n    asm.mov(absolute(game.t[7]), reg.a)\n"
            )},
            {"game.t": ("UInt8[7]", 7, "t")},
        )

def test_an_array_of_structs_gives_the_places_of_its_fields() -> None:
    """
    Checks that a map variable typed as an array of structs is indexed by
    the struct's size, a field of an element adds the field's offset, and an
    array field of an element is indexed in turn.
    """
    trees:dict[str, Any] = folded_with(
        {
            "apu.chan": TABLES,
            "apu.driver": (
                "import game\n"
                "def f():\n"
                "    asm.mov(absolute(game.ps[2].mode), reg.a)\n"
                "    asm.mov(absolute(game.ps[1].force[2]), reg.a)\n"
                "    asm.mov(absolute(game.ps[1].grid[1][2]), reg.a)\n"
                "    asm.mov(absolute(game.ps[2]), reg.a)\n"
                "    asm.mov(absolute(game.ps[0].last), reg.a)\n"
                "    asm.mov(absolute(game.ps[1].grid[1]), reg.a)\n"
            ),
        },
        {"game.ps": ("apu::chan::Physics[3]", 51, "ps")},
    )
    found:list[Any] = operands(trees["apu.driver"])

    assert [(item.name, item.addend) for item in found] == [
        ("game.ps", 34), ("game.ps", 20), ("game.ps", 31), ("game.ps", 34),
        ("game.ps", 16), ("game.ps", 27),
    ]

@pytest.mark.parametrize("text, error, message", [
    ("game.ps[3].mode", IndexError, "index 3 of game.ps is out of range"),
    ("game.ps[0].force[3]", IndexError, "index 3 of game.ps is out of range"),
    ("game.ps[0].nope", ValueError, "Physics has no field nope"),
    ("game.ps[0].mode[0]", ValueError, "an index is where no array is"),
    ("game.ps[0].mode.last", ValueError, "is where no struct is"),
    ("game.t[0].mode", ValueError, "is where no struct is"),
])
def test_a_bad_field_or_index_of_an_array_of_structs_is_refused(
    text:str,
    error:type,
    message:str,
) -> None:
    """
    Checks the index error, a field the struct lacks, and an index or field
    where there is no array or struct.
    """
    with pytest.raises(error, match=message):
        folded_with(
            {
                "apu.chan": TABLES,
                "apu.driver": (
                    "import game\n"
                    f"def f():\n    asm.mov(absolute({text}), reg.a)\n"
                ),
            },
            {
                "game.ps": ("apu::chan::Physics[3]", 51, "ps"),
                "game.t": ("UInt8[4]", 4, "t"),
            },
        )

HELD:str = (
    "class Voice:\n"
    "    pitch:UInt16\n"
    "    volume:UInt8\n"
    "    table:UInt8[2]\n"
    "class Channel:\n"
    "    mode:UInt8\n"
    "    main:Voice\n"
    "    backing:Voice[2]\n"
    "    last:UInt8\n"
)
"""
A struct that holds a struct once and in an array.
"""

def test_a_held_structs_fields_are_constants() -> None:
    """
    Checks that where a field of a held struct is, `Channel.main.volume`, is
    a number where it is used, and an element of an array of them is reached
    through the index and field.
    """
    trees:dict[str, Any] = folded({"apu.driver": (
        HELD +
        "def f():\n"
        "    asm.mov(direct(Channel.main.volume), reg.a)\n"
        "    asm.mov(direct(Channel.main.table[1]), reg.a)\n"
        "    asm.mov(direct(Channel.SIZE), reg.a)\n"
    )})

    # mode 0; main 1 to 5 (pitch 1, volume 3, table 4 and 5);
    # backing 6 to 15; last 16.
    assert [item.value for item in operands(trees["apu.driver"])] == [
        3, 5, 17,
    ]

def test_the_fields_of_a_held_struct_of_an_instance_are_places() -> None:
    """
    Checks that, in a map variable that is an instance, a held struct's
    fields, its arrays and the elements of an array of structs are places.
    """
    trees:dict[str, Any] = folded_with(
        {
            "apu.chan": HELD,
            "apu.driver": (
                "import game\n"
                "def f():\n"
                "    asm.mov(absolute(game.c.main.pitch), reg.a)\n"
                "    asm.mov(absolute(game.c.main.table[1]), reg.a)\n"
                "    asm.mov(absolute(game.c.backing[1].volume), reg.a)\n"
                "    asm.mov(absolute(game.c.backing[0].table[1]), reg.a)\n"
                "    asm.mov(absolute(game.c.backing[1]), reg.a)\n"
                "    asm.mov(absolute(game.c.last), reg.a)\n"
            ),
        },
        {"game.c": ("apu::chan::Channel", 17, "c")},
    )
    found:list[Any] = operands(trees["apu.driver"])

    # backing is at 6, each voice 5 bytes.
    assert [(item.name, item.addend) for item in found] == [
        ("game.c", 1), ("game.c", 5), ("game.c", 13), ("game.c", 10),
        ("game.c", 11), ("game.c", 16),
    ]

@pytest.mark.parametrize("text, error, message", [
    ("game.c.backing[2].volume", IndexError, "index 2 of game.c.backing"),
    ("game.c.backing[0].table[2]", IndexError, "index 2 of game.c.backing"),
    ("game.c.backing[0].nope", ValueError, "has no field nope"),
    ("game.c.main[0]", ValueError, "no array known when building"),
])
def test_a_bad_element_of_a_held_struct_is_refused(
    text:str,
    error:type,
    message:str,
) -> None:
    """
    Checks the index error and the missing field for a held struct.
    """
    with pytest.raises(error, match=message):
        folded_with(
            {
                "apu.chan": HELD,
                "apu.driver": (
                    "import game\n"
                    f"def f():\n    asm.mov(absolute({text}), reg.a)\n"
                ),
            },
            {"game.c": ("apu::chan::Channel", 17, "c")},
        )

VOICES:str = (
    "class Voice:\n"
    "    pitch:UInt16\n"
    "    volume:UInt8\n"
    "    table:UInt8[2]\n"
)
"""
A struct for another module to hold.
"""

CHANNELS:str = (
    "from .voice import Voice\n"
    "from . import voice\n"
    "class Channel:\n"
    "    mode:UInt8\n"
    "    main:Voice\n"
    "    backing:voice.Voice[2]\n"
    "    last:UInt8\n"
)
"""
A struct that holds another module's struct, by the name it imported and by
its module's.
"""

def test_a_struct_of_another_module_is_a_field() -> None:
    """
    Checks that a field may be of a struct of an imported module, by its own
    name or through the module, and is laid out as a struct of the same
    module is.
    """
    trees:dict[str, Any] = folded({
        "apu.voice": VOICES,
        "apu.chan": CHANNELS + (
            "def f():\n"
            "    asm.mov(direct(Channel.main.volume), reg.a)\n"
            "    asm.mov(direct(Channel.main.table[1]), reg.a)\n"
            "    asm.mov(direct(Channel.SIZE), reg.a)\n"
        ),
    })

    # mode 0; main 1 to 5; backing 6 to 15; last 16.
    assert [item.value for item in operands(trees["apu.chan"])] == [
        3, 5, 17,
    ]

def test_the_fields_of_a_struct_of_another_module_are_places() -> None:
    """
    Checks that in a map variable that is an instance, the fields of a held
    struct of another module, and the elements of an array of them, are
    places.
    """
    trees:dict[str, Any] = folded_with(
        {
            "apu.voice": VOICES,
            "apu.chan": CHANNELS,
            "apu.driver": (
                "import game\n"
                "def f():\n"
                "    asm.mov(absolute(game.c.main.pitch), reg.a)\n"
                "    asm.mov(absolute(game.c.backing[1].volume), reg.a)\n"
                "    asm.mov(absolute(game.c.backing[0].table[1]), reg.a)\n"
            ),
        },
        {"game.c": ("apu::chan::Channel", 17, "c")},
    )
    found:list[Any] = operands(trees["apu.driver"])

    assert [(item.name, item.addend) for item in found] == [
        ("game.c", 1), ("game.c", 13), ("game.c", 10),
    ]

def test_a_struct_of_another_module_that_is_not_imported_is_refused() -> None:
    """
    Checks that a field of a struct that is not imported, or not there, is
    refused with that said.
    """
    with pytest.raises(ValueError, match="not imported"):
        folded({
            "apu.voice": VOICES,
            "apu.chan": "class Channel:\n    main:voice.Voice\n",
        })

    with pytest.raises(ValueError, match="no struct of this module"):
        folded({
            "apu.voice": VOICES,
            "apu.chan": (
                "from .voice import Voice\n"
                "class Channel:\n    main:Nope\n"
            ),
        })

def test_a_struct_of_another_module_may_hold_its_own_modules() -> None:
    """
    Checks that a struct of another module that holds a struct of its own
    module is laid out, and a parent of its own module is too.
    """
    trees:dict[str, Any] = folded({
        "apu.voice": (
            "class Wave:\n    shape:UInt8\n"
            "class Voice(Wave):\n    pitch:UInt16\n    inner:Wave\n"
        ),
        "apu.chan": (
            "from .voice import Voice\n"
            "class Channel:\n    main:Voice\n    last:UInt8\n"
            "def f():\n"
            "    asm.mov(direct(Channel.main.inner.shape), reg.a)\n"
            "    asm.mov(direct(Channel.SIZE), reg.a)\n"
        ),
    })

    # Voice: shape 0, pitch 1 and 2, inner 3: 4 bytes; last 4.
    assert [item.value for item in operands(trees["apu.chan"])] == [3, 5]

CLASSES:str = (
    "class Base:\n"
    "    kind:UInt8\n"
    "    wide:UInt16\n"
    "class Other:\n"
    "    wide:UInt16\n"
    "    extra:UInt8\n"
    "class Child(Base, Other):\n"
    "    own:UInt8\n"
)
"""
A class with two bases that both have a field called wide.
"""

def test_a_class_puts_its_later_bases_after_the_first() -> None:
    """
    Checks that the first base's offsets hold in a class, a later base is
    placed after it, a name taken by an earlier base is written with the
    later base's name in front, and the class's own fields come last.
    """
    trees:dict[str, Any] = folded({"apu.driver": (
        CLASSES +
        "def f():\n"
        "    asm.mov(direct(Child.kind), reg.a)\n"
        "    asm.mov(direct(Child.wide), reg.a)\n"
        "    asm.mov(direct(Child.Other.wide), reg.a)\n"
        "    asm.mov(direct(Child.extra), reg.a)\n"
        "    asm.mov(direct(Child.own), reg.a)\n"
        "    asm.mov(direct(Child.SIZE), reg.a)\n"
        "    asm.mov(direct(Other.wide), reg.a)\n"
    )})

    # Base: kind 0, wide 1, 3 bytes. Other: wide 3, extra 5, 3 bytes. own 6.
    assert [item.value for item in operands(trees["apu.driver"])] == [
        0, 1, 3, 5, 6, 7, 0,
    ]

def test_a_class_of_another_module_is_a_base() -> None:
    """
    Checks that a class may inherit from an imported module's class.
    """
    trees:dict[str, Any] = folded({
        "apu.base": "class Base:\n    kind:UInt8\n    wide:UInt16\n",
        "apu.driver": (
            "from .base import Base\n"
            "class Child(Base):\n    own:UInt8\n"
            "def f():\n"
            "    asm.mov(direct(Child.wide), reg.a)\n"
            "    asm.mov(direct(Child.own), reg.a)\n"
        ),
    })

    assert [item.value for item in operands(trees["apu.driver"])] == [1, 3]

def test_a_product_and_a_quotient_of_constants_are_worked_out() -> None:
    """
    Checks that * and / are worked out in a constant and in an operand, the
    quotient rounding toward zero, and that dividing by zero is refused.
    """
    assert (built(
        "@constant()\nQUOTIENT = 17 / 5\n"
        "@constant()\nBELOW = -7 / 2\n"
        "@constant()\nPRODUCT = QUOTIENT * 4\n"
        "def f():\n"
        "    asm.mov(reg.a, imm8(QUOTIENT))\n"
        "    asm.mov(reg.a, imm8(BELOW + 8))\n"
        "    asm.mov(reg.a, imm8(PRODUCT + 6 / 3 * 2))\n"
    ) == bytes.fromhex("e803" + "e805" + "e810"))

    with pytest.raises(ValueError, match="Nothing divides by zero"):
        built("@constant()\nA = 1 / 0\ndef f():\n    asm.nop()\n")
