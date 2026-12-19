"""
Tests of the primitive classes: the integers as classes with parents, and the
operators as calls of reserved methods.
"""

import pytest

from .. import context
from glorp import primitives
from glorp.lexparse.ast import (
    INTEGER_TYPES,
    Operator,
)
from glorp.portable import integers

def test_every_integer_type_is_a_class() -> None:
    """
    Check that the registry and the parser's list of integer types say the
    same names, so neither can drift from the other.
    """
    named:set[str] = {
        name for name in primitives.PRIMITIVES if primitives.is_integer(name)
    }

    assert named == set(INTEGER_TYPES)

@pytest.mark.parametrize("name", INTEGER_TYPES)
def test_integer_helpers_agree_with_the_class(name:str) -> None:
    """
    Check that the width and sign the integer helpers give are the class's.

    Args:
        name: an integer type
    """
    expected_bits:int = int(name.removeprefix("UInt").removeprefix("Int"))

    assert integers.bits(name) == expected_bits
    assert integers.byte_count(name) == expected_bits // 8
    assert integers.is_signed(name) == (not name.startswith("UInt"))

def test_a_width_is_a_child_of_its_sign() -> None:
    """
    Check that UInt8 is a child of UInt and Int16 of Int, and that the common
    class is searched after the child.
    """
    assert primitives.order("UInt8") == ["UInt8", "UInt"]
    assert primitives.order("Int16") == ["Int16", "Int"]

def test_the_parent_has_no_size_and_the_child_does() -> None:
    """
    Check that a parent such as UInt is no type of values and refuses a size.
    """
    assert primitives.byte_count("UInt32") == 4

    with pytest.raises(ValueError, match="no primitive class with a size"):
        primitives.byte_count("UInt")

def test_a_method_is_found_in_the_parent() -> None:
    """
    Check that a child inherits the parent's methods and that a class with no
    such method says so.
    """
    assert primitives.method_of("UInt8", "add") == "UInt"
    assert primitives.method_of("Int32", "less") == "Int"
    assert primitives.method_of("Bool", "add") is None
    assert primitives.method_of("Char", "less") == "Char"

def test_an_unknown_class_is_refused() -> None:
    """
    Check that a name that is no primitive's gives an error, not a guess.
    """
    with pytest.raises(ValueError, match="is not a primitive class"):
        primitives.order("Pair")

def test_each_operator_is_a_method_an_integer_has() -> None:
    """
    Check that every binary operator written for integers names a method an
    integer is given, so no operator is left with nothing to call.
    """
    for operator, method in primitives.OPERATOR_METHODS.items():
        assert primitives.method_of("UInt16", method.name) == "UInt", operator

    for operator, name in primitives.UNARY_METHODS.items():
        assert primitives.method_of("Int8", name) == "Int", operator

def test_comparisons_are_made_of_two_methods() -> None:
    """
    Check that the four comparisons with no method of their own are made of
    `is_eq` and `less` by swapping the operands, negating the answer, or both.
    """
    table:dict[Operator, tuple[str, bool, bool]] = {
        Operator.NOT_EQUAL:     ("is_eq", False, True),
        Operator.GREATER:       ("less", True, False),
        Operator.LESS_EQUAL:    ("less", True, True),
        Operator.GREATER_EQUAL: ("less", False, True),
    }

    for operator, expected in table.items():
        found:primitives.OperatorMethod = primitives.OPERATOR_METHODS[operator]

        assert (found.name, found.swapped, found.negated) == expected

def test_an_operator_resolves_to_the_parents_method() -> None:
    """
    Check that `a + b` on a UInt8 calls `add` as the class UInt supplies it,
    that a comparison made of `less` says it swaps and negates, and that a
    name which is no primitive is left undecided.
    """
    found = primitives.resolve_operator("UInt8", Operator.ADD)

    assert found is not None
    assert found[0] == "UInt"
    assert found[1].name == "add"

    unary = primitives.resolve_operator("Int16", Operator.SUBTRACT, True)

    assert unary is not None
    assert unary[1].name == "neg"

    ordered = primitives.resolve_operator("Int8", Operator.LESS_EQUAL)

    assert ordered is not None
    assert (ordered[1].name, ordered[1].swapped, ordered[1].negated) == (
        "less", True, True,
    )
    assert primitives.resolve_operator("Pair", Operator.ADD) is None

def test_an_operator_with_no_method_is_refused() -> None:
    """
    Check that a primitive class without the method gives an error that
    names the class and the method.
    """
    with pytest.raises(ValueError, match="Bool has no method add"):
        primitives.resolve_operator("Bool", Operator.ADD)

def test_multiplying_and_dividing_are_methods_of_an_integer() -> None:
    """
    Checks that * and / call `mult` and `div`, which every integer has from
    its parent, and that a Bool has neither.
    """
    for operator, name in ((Operator.MULTIPLY, "mult"), (Operator.DIVIDE, "div")):
        found = primitives.resolve_operator("Int32", operator)

        assert found is not None
        assert (found[0], found[1].name) == ("Int", name)

        with pytest.raises(ValueError, match=f"Bool has no method {name}"):
            primitives.resolve_operator("Bool", operator)


def test_the_floating_point_widths_are_children_of_float() -> None:
    assert primitives.order("Float32") == ["Float32", "Float"]
    assert primitives.byte_count("Float32") == 4
    assert primitives.byte_count("Float64") == 8
    assert primitives.method_of("Float64", "mult") == "Float"
    assert primitives.method_of("Float32", "neg") == "Float"


def test_a_float_has_no_bit_operations_and_is_no_integer() -> None:
    assert primitives.method_of("Float32", "bit_and") is None
    assert primitives.method_of("Float32", "mod") is None
    assert not primitives.is_integer("Float32")

    with pytest.raises(ValueError, match="no method bit_and"):
        primitives.resolve_operator("Float32", Operator.BIT_AND)


@pytest.mark.parametrize("name, root, size, fraction, signed", [
    ("UFixed16F8", "UFixed", 2, 8, False),
    ("Fixed16F8", "Fixed", 2, 8, True),
    ("UFixed8F3", "UFixed", 1, 3, False),
    ("Fixed32F16", "Fixed", 4, 16, True),
])
def test_a_fixed_point_class_is_made_as_it_is_asked_for(
    name:str,
    root:str,
    size:int,
    fraction:int,
    signed:bool,
) -> None:
    found:primitives.Primitive|None = primitives.lookup(name)

    assert found is not None
    assert found.bases == (root,)
    assert found.size == size
    assert found.fraction == fraction
    assert primitives.is_signed(name) == signed
    assert not primitives.is_integer(name)


def test_a_fixed_point_class_finds_the_methods_of_its_integer() -> None:
    assert primitives.order("UFixed16F8") == ["UFixed16F8", "UFixed", "UInt"]
    assert primitives.method_of("UFixed16F8", "add") == "UInt"
    assert primitives.method_of("Fixed8F2", "less") == "Int"


def test_a_fixed_point_name_that_is_no_type_is_no_class() -> None:
    assert primitives.lookup("UFixed16F17") is None
    assert primitives.lookup("UFixed12F3") is None
    assert primitives.lookup("U16F8") is None
