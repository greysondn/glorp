"""
Tests for struct layout: where each field is, how a child adds to its
parent, and how a field is packed into a pad.

Every name and number is invented.
"""

import pytest

from .. import context

glorp = context.glorp
lexparse = glorp.lexparse
structs = glorp.structs

ast = lexparse.ast
Lexer = lexparse.lexer.Lexer


def laid_out(
    *rows:str,
    constants:dict[str, int]|None=None,
) -> dict[str, structs.StructLayout]:
    """
    Read structs from text and work out their layouts.

    Args:
        rows: the lines of the text
        constants: the value of each constant, by name

    Returns:
        each struct's layout, by name
    """
    source:str = "".join(f"{row}\n" for row in rows)
    tree:ast.AST = lexparse.Parser().parse(
        Lexer().tokenize(source),
        namespace="main",
        main_isa="mips_i",
    )
    ret:dict[str, structs.StructLayout] = structs.layouts(
        tree.structs,
        constants,
    )

    return ret


def where(layout:structs.StructLayout) -> dict[str, int]:
    """
    List where each field of a layout is.

    Args:
        layout: the layout

    Returns:
        each field's offset, by name
    """
    ret:dict[str, int] = {}

    for field in layout.fields:
        ret[field.name] = field.offset

    return ret


def free(layout:structs.StructLayout) -> list[tuple[str, int, int]]:
    """
    List the free bytes of a layout's pads.

    Args:
        layout: the layout

    Returns:
        each piece's name, offset and size
    """
    ret:list[tuple[str, int, int]] = [
        (pad.name, pad.offset, pad.size) for pad in layout.pads
    ]

    return ret


def test_fields_go_in_order_each_after_the_one_before() -> None:
    """
    A field's offset is the sizes before it, and the struct is their sum.
    """
    made:dict[str, structs.StructLayout] = laid_out(
        "class Gizmo:",
        "    a:UInt8",
        "    b:UInt16",
        "    c:Int32",
        "    d:Bool",
        "    e:Char",
        "    f:UFixed16F8",
    )
    gizmo:structs.StructLayout = made["Gizmo"]

    assert (where(gizmo) == {"a": 0, "b": 1, "c": 3, "d": 7, "e": 8, "f": 9})
    assert (gizmo.size == 11)
    assert ([field.size for field in gizmo.fields] == [1, 2, 4, 1, 1, 2])
    assert (gizmo.parent is None)


def test_a_pad_takes_its_length_and_nothing_is_added() -> None:
    """
    There is no padding the author did not write.
    """
    gizmo:structs.StructLayout = laid_out(
        "class Gizmo:",
        "    a:UInt8",
        "    spare:Pad(3)",
        "    b:UInt8",
    )["Gizmo"]

    assert (where(gizmo) == {"a": 0, "b": 4})
    assert (gizmo.size == 5)
    assert (free(gizmo) == [("spare", 1, 3)])


def test_a_child_starts_after_the_whole_of_its_parent() -> None:
    """
    Its fields are appended, and it has its parent's too. The parent's
    pads are the child's pads.
    """
    made:dict[str, structs.StructLayout] = laid_out(
        "class Gizmo:",
        "    a:UInt8",
        "    spare:Pad(2)",
        "class Widget(Gizmo):",
        "    b:UInt16",
    )

    assert (where(made["Widget"]) == {"a": 0, "b": 3})
    assert (made["Widget"].size == 5)
    assert (made["Widget"].parent == "Gizmo")
    assert (free(made["Widget"]) == [("spare", 1, 2)])
    assert (made["Gizmo"].size == 3)


def test_a_child_may_come_before_its_parent_in_the_text() -> None:
    """
    Order of writing does not matter.
    """
    made:dict[str, structs.StructLayout] = laid_out(
        "class Widget(Gizmo):",
        "    b:UInt8",
        "class Gizmo:",
        "    a:UInt8",
    )

    assert (where(made["Widget"]) == {"a": 0, "b": 1})


def test_a_field_packed_into_a_pad_does_not_change_the_size() -> None:
    """
    It goes where the pad started, and what is left stays a pad.
    """
    made:dict[str, structs.StructLayout] = laid_out(
        "class Gizmo:",
        "    a:UInt8",
        "    spare:Pad(3)",
        "    z:UInt8",
        "class Widget(Gizmo):",
        "    @pack_into(spare)",
        "    mode:UInt8",
    )
    widget:structs.StructLayout = made["Widget"]

    assert (widget.size == made["Gizmo"].size)
    assert (where(widget) == {"a": 0, "mode": 1, "z": 4})
    assert (free(widget) == [("spare", 2, 2)])
    assert (free(made["Gizmo"]) == [("spare", 1, 3)])


def test_fields_pack_in_the_order_written_from_the_start() -> None:
    """
    Each goes after the last, in the first place it fits.
    """
    widget:structs.StructLayout = laid_out(
        "class Gizmo:",
        "    spare:Pad(5)",
        "class Widget(Gizmo):",
        "    @pack_into(spare)",
        "    a:UInt8",
        "    @pack_into(spare)",
        "    b:UInt16",
        "    @pack_into(spare)",
        "    c:UInt8",
    )["Widget"]

    assert (where(widget) == {"a": 0, "b": 1, "c": 3})
    assert (free(widget) == [("spare", 4, 1)])


def test_an_offset_leaves_the_pad_in_two_pieces_of_one_name() -> None:
    """
    The offset is from where the pad started; what is before and after
    stays a pad.
    """
    widget:structs.StructLayout = laid_out(
        "class Gizmo:",
        "    spare:Pad(6)",
        "class Widget(Gizmo):",
        "    @pack_into(spare, 2)",
        "    a:UInt16",
    )["Widget"]

    assert (where(widget) == {"a": 2})
    assert (free(widget) == [("spare", 0, 2), ("spare", 4, 2)])


def test_a_later_field_fits_the_first_piece_that_is_long_enough() -> None:
    """
    With no offset a field goes in the first free stretch it fits, though
    an earlier stretch is shorter.
    """
    widget:structs.StructLayout = laid_out(
        "class Gizmo:",
        "    spare:Pad(6)",
        "class Widget(Gizmo):",
        "    @pack_into(spare, 1)",
        "    a:UInt8",
        "    @pack_into(spare)",
        "    b:UInt16",
        "    @pack_into(spare)",
        "    c:UInt8",
    )["Widget"]

    assert (where(widget) == {"a": 1, "b": 2, "c": 0})
    assert (free(widget) == [("spare", 4, 2)])


def test_a_pad_that_is_filled_is_gone() -> None:
    """
    A field wins over a pad, down to nothing.
    """
    widget:structs.StructLayout = laid_out(
        "class Gizmo:",
        "    spare:Pad(2)",
        "class Widget(Gizmo):",
        "    @pack_into(spare)",
        "    a:UInt16",
    )["Widget"]

    assert (free(widget) == [])
    assert (widget.size == 2)


def test_an_offset_may_be_a_constant() -> None:
    """
    Lengths, offsets, sizes and values are worked out of constants.
    """
    widget:structs.StructLayout = laid_out(
        "@size(HALF << 1)",
        "class Widget(Gizmo):",
        "    @pack_into(spare, HALF - 1)",
        "    a:UInt8 = LOW | 4",
        "class Gizmo:",
        "    spare:Pad(HALF << 1)",
        constants={"HALF": 3, "LOW": 1},
    )["Widget"]

    assert (where(widget) == {"a": 2})
    assert (widget.fields[0].default == 5)
    assert (widget.size == 6)


def test_a_grandchild_packs_into_the_pads_of_each_ancestor() -> None:
    """
    A pad is found up the whole chain, and a child's own pad may be packed
    into by its children.
    """
    made:dict[str, structs.StructLayout] = laid_out(
        "class Gizmo:",
        "    old:Pad(2)",
        "class Widget(Gizmo):",
        "    fresh:Pad(2)",
        "class Thing(Widget):",
        "    @pack_into(old)",
        "    a:UInt8",
        "    @pack_into(fresh)",
        "    b:UInt8",
    )
    thing:structs.StructLayout = made["Thing"]

    assert (where(thing) == {"a": 0, "b": 2})
    assert (free(thing) == [("old", 1, 1), ("fresh", 3, 1)])
    assert (free(made["Widget"]) == [("old", 0, 2), ("fresh", 2, 2)])


def test_siblings_do_not_share_what_one_packs() -> None:
    """
    Packing in one child leaves the parent and the other child as they
    were.
    """
    made:dict[str, structs.StructLayout] = laid_out(
        "class Gizmo:",
        "    spare:Pad(2)",
        "class Left(Gizmo):",
        "    @pack_into(spare)",
        "    a:UInt16",
        "class Right(Gizmo):",
        "    @pack_into(spare)",
        "    b:UInt8",
    )

    assert (where(made["Right"]) == {"b": 0})
    assert (free(made["Right"]) == [("spare", 1, 1)])
    assert (free(made["Gizmo"]) == [("spare", 0, 2)])


def test_a_reserved_pad_is_never_packed_into() -> None:
    """
    It is a pad, and shows as one, but a child may not take it.
    """
    source:tuple[str, ...] = (
        "class Gizmo:",
        "    @reserved",
        "    gap:Pad(2)",
        "class Widget(Gizmo):",
        "    @pack_into(gap)",
        "    a:UInt8",
    )
    gizmo:structs.StructLayout = laid_out(*source[:3])["Gizmo"]

    assert (gizmo.pads[0].reserved)

    with pytest.raises(ValueError, match="reserved by Gizmo"):
        laid_out(*source)


@pytest.mark.parametrize(
    "rows, message",
    [
        (
            [
                "class Ant:",
                "    x:UInt8",
                "class Bee(Ant):",
                "    @pack_into(y)",
                "    z:UInt8",
            ],
            "no pad of Bee's parents",
        ),
        (
            [
                "class Ant:",
                "    x:UInt8",
                "class Bee(Ant):",
                "    @pack_into(x)",
                "    z:UInt8",
            ],
            "no pad of Bee's parents",
        ),
        (
            ["class Ant:", "    x:UInt8", "class Bee(Ant):", "    p:Pad(2)",
             "    @pack_into(p)", "    z:UInt8"],
            "which Bee wrote",
        ),
        (
            ["class Ant:", "    p:Pad(1)", "class Bee(Ant):",
             "    @pack_into(p)", "    z:UInt16"],
            "no stretch of p is that long",
        ),
        (
            ["class Ant:", "    p:Pad(4)", "class Bee(Ant):",
             "    @pack_into(p, 3)", "    z:UInt16"],
            "not wholly inside p",
        ),
        (
            ["class Ant:", "    p:Pad(4)", "class Bee(Ant):",
             "    @pack_into(p, 2)", "    a:UInt16",
             "    @pack_into(p, 1)", "    b:UInt16"],
            "over bytes of p that are taken",
        ),
        (
            ["class Ant:", "    p:Pad(4)", "class Bee(Ant):",
             "    @pack_into(p, 5)", "    a:UInt8"],
            "not wholly inside p",
        ),
        (
            ["class Ant:", "    x:UInt8", "class Bee(Ant):", "    x:UInt8"],
            "already used",
        ),
        (
            ["class Ant:", "    p:Pad(1)", "class Bee(Ant):", "    p:UInt8"],
            "already used",
        ),
        (["class Ant:", "    x:UInt8", "class Ant:", "    y:UInt8"], "twice"),
        (["class Bee(Ant):", "    x:UInt8"], "which is no struct"),
        (
            ["class Ant(Bee):", "    x:UInt8", "class Bee(Ant):", " " +
            "   y:UInt8"],
            "its own ancestor: Ant > Bee > Ant",
        ),
        (["class Ant:", "    p:Pad(0)"], "at least one"),
        (
            ["@size(3)", "class Ant:", "    x:UInt16"],
            "is 2 bytes, and says it is 3",
        ),
        (["class Ant:", "    x:UInt8 = 256"], "cannot hold"),
        (["class Ant:", "    x:Int8 = -129"], "cannot hold"),
        (["class Ant:", "    x:Int8 = 128"], "cannot hold"),
        (["class Ant:", "    x:Int16 = 32768"], "cannot hold"),
        (["class Ant:", "    x:UInt8 = -1"], "cannot hold"),
        (["class Ant:", "    x:Bool = 2"], "cannot hold"),
        (["class Ant:", "    x:UInt8 = MISSING"], "no constant given"),
        (["class Ant:", "    x:UInt8 = 1 << 99"], "past 64"),
        (
            ["class Ant:", "    x:UInt8 = 1.5"],
            "not worked out of whole numbers",
        ),
        (["class Ant:", "    x:UFixed16F8 = 0.001"], "cannot hold exactly"),
    ],
)
def test_a_layout_that_cannot_be_made_says_why(
    rows:list[str],
    message:str,
) -> None:
    """
    Each refusal says which and why.

    Args:
        rows: the lines of the structs
        message: part of what the error says
    """
    with pytest.raises(ValueError, match=message):
        laid_out(*rows)


def test_a_value_may_be_taken_away_or_inverted() -> None:
    """
    - and ~ are worked out as arithmetic is.
    """
    gizmo:structs.StructLayout = laid_out(
        "class Gizmo:",
        "    a:Int8 = -ONE",
        "    b:UInt8 = ~ONE & 0xFF",
        constants={"ONE": 1},
    )["Gizmo"]

    assert ([field.default for field in gizmo.fields] == [-1, 254])


def test_a_size_that_is_right_is_accepted() -> None:
    """
    The size a struct says is checked, not set.
    """
    gizmo:structs.StructLayout = laid_out(
        "@size(3)",
        "class Gizmo:",
        "    a:UInt8",
        "    b:UInt16",
    )["Gizmo"]

    assert (gizmo.size == 3)


def test_offsets_are_named_by_struct_and_field() -> None:
    """
    As Gizmo.a, for use as constants.
    """
    made:dict[str, structs.StructLayout] = laid_out(
        "class Gizmo:",
        "    a:UInt8",
        "    b:UInt16",
        "class Widget(Gizmo):",
        "    c:UInt8",
    )

    assert (structs.offsets(made["Widget"]) == {
        "Widget.a": 0,
        "Widget.b": 1,
        "Widget.c": 3,
    })


def test_the_bytes_of_a_struct_as_it_starts() -> None:
    """
    Each field its value or zero, pads zero, in the byte order asked for.
    """
    gizmo:structs.StructLayout = laid_out(
        "class Gizmo:",
        "    a:UInt8 = 7",
        "    b:UInt16 = 0x1234",
        "    c:Int16 = -2",
        "    spare:Pad(2)",
        "    d:UInt8",
        "    e:UFixed16F8 = 1.5",
        "    f:Bool = True",
    )["Gizmo"]

    assert (structs.initial(gizmo) == bytes([
        7, 0x34, 0x12, 0xFE, 0xFF, 0, 0, 0, 0x80, 0x01, 1,
    ]))
    assert (structs.initial(gizmo, "big") == bytes([
        7, 0x12, 0x34, 0xFF, 0xFE, 0, 0, 0, 0x01, 0x80, 1,
    ]))


def test_a_packed_field_has_its_value_in_the_pad() -> None:
    """
    The bytes are in the pad, where the layout puts the field.
    """
    widget:structs.StructLayout = laid_out(
        "class Gizmo:",
        "    a:UInt8",
        "    spare:Pad(2)",
        "class Widget(Gizmo):",
        "    @pack_into(spare, 1)",
        "    b:UInt8 = 9",
    )["Widget"]

    assert (structs.initial(widget) == bytes([0, 0, 9]))


def test_a_field_keeps_its_doc_and_where_it_was_written() -> None:
    """
    The slot says which struct wrote it, and its doc.
    """
    made:dict[str, structs.StructLayout] = laid_out(
        "class Gizmo:",
        "    a:UInt8",
        '    """',
        "    The first.",
        '    """',
        "class Widget(Gizmo):",
        "    b:UInt8",
    )
    first:structs.Slot = made["Widget"].fields[0]
    second:structs.Slot = made["Widget"].fields[1]

    assert (first.owner == "Gizmo")
    assert (first.doc == "The first.")
    assert (second.owner == "Widget")
    assert (second.doc is None)


def test_an_array_field_takes_its_length_times_its_element() -> None:
    """
    Checks that an array is dense, its field is where its first element is,
    and the field after it follows the whole of it.
    """
    layout:structs.StructLayout = laid_out(
        "class Physics:",
        "    mode:UInt8",
        "    force:UInt8[3]",
        "    grid:UInt16[2][2]",
        "    last:UInt8",
    )["Physics"]

    assert (where(layout) == {"mode": 0, "force": 1, "grid": 4, "last": 12})
    assert (layout.size == 13)
    assert (layout.fields[1].dims == (3,))
    assert (layout.fields[2].dims == (2, 2))
    assert (layout.fields[2].size == 8)

def test_an_array_starts_as_its_list_or_as_its_fill() -> None:
    """
    Checks the bytes of arrays written both ways, a length given by the list,
    and a length worked out of a constant.
    """
    layout:structs.StructLayout = laid_out(
        "class Physics:",
        "    force:UInt8[3] = [1, 2, 3]",
        "    grid:UInt16[2][2] = [[1, 2], [3, 4]]",
        "    rest:UInt8[COUNT] = 7",
        "    auto:UInt8[] = [9, 8]",
        constants={"COUNT": 2},
    )["Physics"]

    assert (structs.initial(layout).hex() == "010203" + "01000200" +
            "03000400" + "0707" + "0908")
    assert (structs.initial(layout, "big").hex()[6:22] == "0001000200030004")

@pytest.mark.parametrize("rows, message", [
    (["    a:UInt8[3] = [1, 2]"], "no padding and no zero fill"),
    (["    a:UInt8[2] = [1, 2, 3]"], "no padding and no zero fill"),
    (["    a:UInt8[2][2] = [[1, 2], [3]]"], "no padding and no zero fill"),
    (["    a:UInt8[2][2] = [1, 2]"], "different depth"),
    (["    a:UInt8[2] = [[1], [2]]"], "different depth"),
    (["    a:UInt8[0]"], "at least one"),
    (["    a:UInt8[2] = [1, 256]"], "cannot hold"),
    (["    a:UInt8[2] = 256"], "cannot hold"),
    (["    a:UInt8[]"], "no list to give it one"),
    (["    a:UInt8[] = 0"], "no list to give it one"),
    (["    a:UInt8[2][] = [[1], [2]]"], "only the first length"),
    (["    a:Pad(2)[3]"], "no array's element"),
    (["    a:UInt8 = [1]"], "no array"),
])
def test_an_array_that_cannot_be_made_says_why(
    rows:list[str],
    message:str,
) -> None:
    """
    Checks that a wrong length, depth, value or shape is an error that says
    which.
    """
    with pytest.raises(ValueError, match=message):
        laid_out("class Box:", *rows)

def test_an_array_may_be_packed_into_a_pad() -> None:
    """
    Checks that an array goes in a pad by its whole size.
    """
    layout:structs.StructLayout = laid_out(
        "class Base:",
        "    head:UInt8",
        "    spare:Pad(5)",
        "class Child(Base):",
        "    @pack_into(spare)",
        "    table:UInt8[4] = [1, 2, 3, 4]",
    )["Child"]

    assert (layout.size == 6)
    assert (where(layout)["table"] == 1)
    assert (free(layout) == [("spare", 5, 1)])


NESTED:list[str] = [
    "class Voice:",
    "    pitch:UInt16 = 0x0102",
    "    volume:UInt8 = 5",
    "class Channel:",
    "    mode:UInt8 = 1",
    "    main:Voice",
    "    backing:Voice[2]",
    "    grid:Voice[2][2]",
    "    last:UInt8 = 9",
]
"""
A struct that holds one struct, an array of them and an array of arrays.
"""

def test_a_struct_holds_another_by_its_whole_size() -> None:
    """
    Checks that a struct field takes the other struct's size, and an array of
    them its size times the length, and the field after follows.
    """
    layout:structs.StructLayout = laid_out(*NESTED)["Channel"]

    assert (where(layout) == {
        "mode": 0, "main": 1, "backing": 4, "grid": 10, "last": 22,
    })
    assert (layout.size == 23)
    assert (layout.fields[1].size == 3)
    assert (layout.fields[2].dims == (2,))
    assert (layout.fields[3].dims == (2, 2))
    assert (layout.fields[3].size == 12)

def test_a_held_struct_starts_as_its_own_values() -> None:
    """
    Checks that the bytes of a held struct, and of each element of an array
    of them, are what that struct starts as.
    """
    layout:structs.StructLayout = laid_out(*NESTED)["Channel"]
    voice:str = "0201" + "05"

    assert (structs.initial(layout).hex() == (
        "01" + voice + voice * 2 + voice * 4 + "09"
    ))

def test_a_held_structs_fields_are_named_down() -> None:
    """
    Checks that a struct held once has its fields named after it, in the
    outer struct's offsets, and one held in an array has only the array's.
    """
    found:dict[str, int] = structs.offsets(laid_out(*NESTED)["Channel"])

    assert (found["Channel.main"] == 1)
    assert (found["Channel.main.pitch"] == 1)
    assert (found["Channel.main.volume"] == 3)
    assert (found["Channel.backing"] == 4)
    assert ("Channel.backing.pitch" not in found)

def test_a_child_holds_its_parents_held_structs() -> None:
    """
    Checks that a held struct comes down to a child, and a child may be what
    is held.
    """
    layouts:dict[str, structs.StructLayout] = laid_out(
        "class Voice:",
        "    pitch:UInt16",
        "class Loud(Voice):",
        "    gain:UInt8",
        "class Base:",
        "    first:Loud",
        "class Child(Base):",
        "    second:Voice",
    )

    assert (layouts["Loud"].size == 3)
    assert (where(layouts["Child"]) == {"first": 0, "second": 3})
    assert (layouts["Child"].size == 5)

@pytest.mark.parametrize("rows, message", [
    (["class Box:", "    a:Nope"], "no struct of this module"),
    (["class Box:", "    a:Box"], "holds a Box, which holds it"),
    (
        ["class Ant:", "    b:Bee", "class Bee:", "    a:Ant"],
        "which holds it: Ant > Bee > Ant",
    ),
    (["class Voice:", "    p:UInt8", "class Box:", "    a:Voice = 1"],
     "takes no value of its own"),
    (["class Voice:", "    p:UInt8", "class Box:", "    a:Voice[] = [1]"],
     "takes no value|no array|different depth"),
    (["class Voice:", "    p:UInt8", "class Box:", "    a:Voice[]"],
     "no length, and no list"),
])
def test_a_struct_that_cannot_be_held_says_why(
    rows:list[str],
    message:str,
) -> None:
    """
    Checks a field of no struct, one that holds itself directly or through
    another, a value given to a struct, and an array with no length.
    """
    with pytest.raises(ValueError, match=message):
        laid_out(*rows)

def test_a_held_struct_may_be_packed_into_a_pad() -> None:
    """
    Checks that a struct goes in a pad by its whole size.
    """
    layout:structs.StructLayout = laid_out(
        "class Voice:",
        "    pitch:UInt16",
        "class Base:",
        "    head:UInt8",
        "    spare:Pad(4)",
        "class Child(Base):",
        "    @pack_into(spare)",
        "    held:Voice",
    )["Child"]

    assert (layout.size == 5)
    assert (where(layout)["held"] == 1)
    assert (free(layout) == [("spare", 3, 2)])
