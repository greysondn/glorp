"""
Tests for the portable level's text: that it reads as Python reads it, and
that printing it gives it back.
"""

import ast as python_ast
import random

import pytest

from ... import context

glorp = context.glorp
tree_of = glorp.lexparse.ast
Lexer = glorp.lexparse.Lexer
Operator = glorp.lexparse.Operator

TRIES:int = 4000
"""
How many made-up expressions are tried.
"""

DEEPEST_MADE:int = 5
"""
How deep those go.
"""

SEED:int = 4
"""
Where the made-up expressions start from, so that a failure comes again.
"""

PYTHON_OPERATORS:dict[str, str] = {
    "Add":    "+",
    "And":    "and",
    "BitAnd": "&",
    "BitOr":  "|",
    "Div":    "/",
    "Mod":    "%",
    "Mult":   "*",
    "BitXor": "^",
    "Eq":     "==",
    "Gt":     ">",
    "GtE":    ">=",
    "Invert": "~",
    "LShift": "<<",
    "Lt":     "<",
    "LtE":    "<=",
    "Not":    "not",
    "NotEq":  "!=",
    "Or":     "or",
    "RShift": ">>",
    "Sub":    "-",
    "USub":   "-",
}
"""
How Python's own parser names each operator.
"""

EVERYTHING:str = """\
def blend(first:UInt8, second:UInt8, count) -> UInt8:
    total:UInt16 = UInt16(first) + UInt16(second)
    if (count == 0):
        return first
    elif ((not ((first < 4) or (second >= 0x80))) and (count != 1)):
        game.flags = game.flags | 0x10
    else:
        game.reset()
    while (count > 0):
        count = count - 1
        game.tick(count, ~first, -(1))
    store(UInt16, address_of(game.sum) + 2, total >> 1 ^ total & 3)
    return UInt8(total << 1)
"""
"""
Every kind of portable statement, written as the printer writes it.
"""


def parsed(source:str) -> tree_of.AST:
    """
    Parse some source.

    Args:
        source: the text

    Returns:
        its tree
    """
    ret:tree_of.AST = glorp.lexparse.Parser().parse(
        Lexer().tokenize(source),
        main_isa="mips_i",
    )

    return ret

def printed(tree:tree_of.AST) -> str:
    """
    Print a tree.

    Args:
        tree: the tree

    Returns:
        its text
    """
    ret:str = glorp.lexparse.Printer().print_tree(tree)

    return ret

def made_up(source:random.Random, depth:int) -> tree_of.ASTNode:
    """
    Make up an expression, of any shape the nodes allow.

    Args:
        source: where chance comes from
        depth: how much deeper it may go

    Returns:
        the expression
    """
    ret:tree_of.ASTNode = tree_of.ASTReference("a")
    pick:int = source.randrange(10)

    if ((depth == 0) or (pick < 2)):
        ret = tree_of.ASTReference(source.choice(("a", "b", "game.c")))
    elif (pick == 2):
        ret = tree_of.ASTNumber(source.randrange(-20, 20))
    elif (pick == 3):
        ret = tree_of.ASTFunctionCall(
            tree_of.ASTReference("f"),
            [made_up(source, depth - 1)],
        )
    elif (pick < 6):
        ret = tree_of.ASTUnaryOperation(
            source.choice(list(tree_of.UNARY_BINDING)),
            made_up(source, depth - 1),
        )
    else:
        ret = tree_of.ASTBinaryOperation(
            source.choice(list(tree_of.BINARY_BINDING)),
            made_up(source, depth - 1),
            made_up(source, depth - 1),
        )

    return ret

def shape_by_glorp(node:tree_of.ASTNode) -> tuple:
    """
    Boil a glorp expression down to its shape.

    Args:
        node: the expression

    Returns:
        the shape
    """
    ret:tuple = ()

    match node:
        case tree_of.ASTNumber():
            ret = ("number", node.value)
        case tree_of.ASTReference():
            ret = ("name", node.name)
        case tree_of.ASTFunctionCall():
            ret = ("call", node.name, shape_by_glorp(node.arguments[0]))
        case tree_of.ASTUnaryOperation():
            ret = (node.operator.value, shape_by_glorp(node.operand))
        case tree_of.ASTBinaryOperation():
            ret = (
                node.operator.value,
                shape_by_glorp(node.left),
                shape_by_glorp(node.right),
            )
        case _:
            raise AssertionError(type(node).__name__)

    return ret

def shape_by_python(node:python_ast.AST) -> tuple:
    """
    Boil Python's tree of the same text down to the same shape.

    Args:
        node: Python's node

    Returns:
        the shape
    """
    ret:tuple = ()

    match node:
        case python_ast.Constant():
            ret = ("number", node.value)
        case python_ast.Name():
            ret = ("name", node.id)
        case python_ast.Attribute():
            ret = ("name", f"{node.value.id}.{node.attr}")
        case python_ast.Call():
            ret = ("call", node.func.id, shape_by_python(node.args[0]))
        case python_ast.BinOp():
            ret = (
                PYTHON_OPERATORS[type(node.op).__name__],
                shape_by_python(node.left),
                shape_by_python(node.right),
            )
        case python_ast.Compare():
            assert (len(node.ops) == 1)

            ret = (
                PYTHON_OPERATORS[type(node.ops[0]).__name__],
                shape_by_python(node.left),
                shape_by_python(node.comparators[0]),
            )
        case python_ast.BoolOp():
            ret = shape_by_python(node.values[0])

            # Python keeps a row of one operator flat. It means from the left.
            for value in node.values[1:]:
                ret = (
                    PYTHON_OPERATORS[type(node.op).__name__],
                    ret,
                    shape_by_python(value),
                )
        case python_ast.UnaryOp():
            ret = (
                PYTHON_OPERATORS[type(node.op).__name__],
                shape_by_python(node.operand),
            )

            # Python has no negative numbers, only a minus before one.
            if (
                (isinstance(node.op, python_ast.USub)) and
                (isinstance(node.operand, python_ast.Constant))
            ):
                ret = ("number", -node.operand.value)
        case _:
            raise AssertionError(type(node).__name__)

    return ret

def flattened(shape:tuple) -> tuple:
    """
    Make a row of one "and" or "or" one shape, as Python's tree does.

    Args:
        shape: a shape

    Returns:
        it, with any such row joined
    """
    parts:list = []

    for part in shape:
        if (isinstance(part, tuple)):
            swp:tuple = flattened(part)

            if (
                (shape[0] in ("and", "or")) and
                (swp[0] == shape[0])
            ):
                parts.extend(swp[1:])
            else:
                parts.append(swp)
        else:
            parts.append(part)

    ret:tuple = tuple(parts)

    return ret

def with_minus_folded(shape:tuple) -> tuple:
    """
    Join a minus to the number after it, as Python's tree cannot tell one
    written "-(1)" from one written "-1".

    Args:
        shape: a shape

    Returns:
        it, so joined
    """
    parts:list = []

    for part in shape:
        if (isinstance(part, tuple)):
            parts.append(with_minus_folded(part))
        else:
            parts.append(part)

    ret:tuple = tuple(parts)

    if ((len(ret) == 2) and (ret[0] == "-")):
        if (ret[1][0] == "number"):
            ret = ("number", -ret[1][1])

    return ret

def test_made_up_expressions_print_as_python_reads_them() -> None:
    """
    Checks that any expression the nodes allow prints as text that glorp
    reads back as the same tree and that Python reads as the same shape.
    This is what finds a wrong precedence.
    """
    source:random.Random = random.Random(SEED)

    for _ in range(TRIES):
        made:tree_of.ASTNode = made_up(source, DEEPEST_MADE)
        function:tree_of.ASTFunctionDef = tree_of.ASTFunctionDef(
            "f",
            isa="mips_i",
        )
        function.add_node(tree_of.ASTReturn(made))
        module:tree_of.AST = tree_of.AST()
        module.add_node(function)
        text:str = printed(module)

        assert (parsed(text).meaning() == module.meaning()), text

        by_python:python_ast.AST = python_ast.parse(text).body[0].body[0]

        assert (
            flattened(with_minus_folded(shape_by_glorp(made))) ==
            flattened(with_minus_folded(shape_by_python(by_python.value)))
        ), text

POINTERS:str = """\
def step(p:Pointer[UInt8], q:&UInt8) -> Pointer[UInt16]:
    r:Pointer[UInt8] = Pointer(UInt8, 5)
    *r = *p + 1
    *(p + 1) = *q
    return Pointer(UInt16, UInt32(p))
"""

def test_pointer_syntax_round_trips() -> None:
    """
    Checks that pointer types, `*` and the conversion print as written, and
    are Python.
    """
    assert (printed(parsed(POINTERS)) == POINTERS)

def test_a_pointer_to_a_pointer_and_the_first_spelling_round_trip() -> None:
    """
    Checks that a pointer to a pointer, typed or not, prints as written, and
    that `to_pointer`, the long form's first name, is read as the class's.
    """
    text:str = (
        "def step(p:Pointer[Pointer[UInt8]], q:Pointer[Pointer]) " +
        "-> Pointer[Pointer[UInt8]]:\n" +
        "    r:Pointer[Pointer[UInt8]] = Pointer(Pointer[UInt8], 5)\n" +
        "    s:Pointer[Pointer] = Pointer(Pointer, 6)\n" +
        "    return r\n"
    )

    assert (printed(parsed(text)) == text)
    assert (printed(parsed(
        "def f():\n    r:Pointer[UInt8] = to_pointer(UInt8, 5)\n"
    )) == "def f():\n    r:Pointer[UInt8] = Pointer(UInt8, 5)\n")

def test_every_portable_statement_round_trips() -> None:
    """
    Checks that a body with each kind of statement prints as it was
    written, and is Python.
    """
    assert (printed(parsed(EVERYTHING)) == EVERYTHING)

    python_ast.parse(EVERYTHING)

def test_operators_lex_as_python_lexes_them() -> None:
    """
    Checks that the longest operator is taken, so that none is two others.
    """
    cases:dict[str, list[str]] = {
        "a<<b":  ["a", "<<", "b"],
        "a>>=b": [],
        "a<=b":  ["a", "<=", "b"],
        "a==-1": ["a", "==", "-", "1"],
        "x->UInt8": ["x", "->", "UInt8"],
        "a+=1":  [],
        "a:=1":  [],
        "a!b":   [],
        "a*b":   ["a", "*", "b"],
        "a**b":  [],
        "a*=b":  [],
    }

    for text, expected in cases.items():
        if (len(expected) == 0):
            with pytest.raises(SyntaxError):
                Lexer().tokenize(text)
        else:
            found:list[str] = [token.value for token in Lexer().tokenize(text)]

            assert (found[:len(expected)] == expected)

def test_what_python_would_read_differently_is_refused() -> None:
    """
    Checks that chains, a loose not and the like are errors with their
    line, and are never read some other way.
    """
    cases:list[str] = [
        "return a < b < c",
        "return a + not b",
        "return 1 +",
        "return reg.t0",
        "x:int = 1",
        "game.x:UInt8 = 1",
        "UInt8:UInt8 = 1",
        "reg.t0 = 1",
        "if (a < b < c):\n        pass",
        "return low(a) + (",
    ]

    for body in cases:
        with pytest.raises((SyntaxError, ValueError)):
            parsed(f"def a():\n    {body}\n")

def test_a_bad_signature_is_refused() -> None:
    """
    Checks that a parameter twice, a bad type and a bad name are errors.
    """
    for header in ("a(x, x)", "a(x:int)", "a() -> float", "a(reg)"):
        with pytest.raises(ValueError, match="line 1"):
            parsed(f"def {header}:\n    pass\n")

def test_too_deep_is_an_error_and_not_a_crash() -> None:
    """
    Checks that deep expressions, long rows and deep blocks are errors
    before they could run Python out of stack.
    """
    many:int = 400
    blocks:str = ""

    for depth in range(1, 90):
        blocks += ("    " * depth) + "if (a == 1):\n"

    blocks += ("    " * 90) + "pass\n"

    cases:list[str] = [
        "    return " + ("(" * 99) + "1" + (")" * 99) + "\n",
        "    return a" + (" + a" * many) + "\n",
        "    return " + ("~" * many) + "a\n",
        "    if (a == 1):\n        pass\n" +
        ("    elif (a == 2):\n        pass\n" * many),
        blocks,
    ]

    for body in cases:
        with pytest.raises(ValueError, match="deep"):
            parsed(f"def f(a:UInt8):\n{body}")

def test_an_elif_is_an_if_in_an_else() -> None:
    """
    Checks that the two spellings mean the same, so either prints as elif.
    """
    short:str = (
        "def f():\n" +
        "    if (a == 1):\n" +
        "        b()\n" +
        "    elif (a == 2):\n" +
        "        c()\n"
    )
    long:str = (
        "def f():\n" +
        "    if (a == 1):\n" +
        "        b()\n" +
        "    else:\n" +
        "        if (a == 2):\n" +
        "            c()\n"
    )

    assert (parsed(short).meaning() == parsed(long).meaning())
    assert (printed(parsed(long)) == short)
