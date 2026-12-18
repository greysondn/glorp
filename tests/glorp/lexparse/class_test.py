"""
Tests for classes in the language: how they lex, parse and print, and what
the tree refuses.

Every name and word is invented.
"""

import pytest

from ... import context

glorp = context.glorp
lexparse = glorp.lexparse

ast = lexparse.ast
Lexer = lexparse.lexer.Lexer


def parse(source:str) -> ast.AST:
    """
    Lex and parse source whose functions are for the MIPS I.

    Args:
        source: the program text

    Returns:
        the tree
    """
    ret:ast.AST = lexparse.Parser().parse(
        Lexer().tokenize(source),
        namespace="main",
        main_isa="mips_i",
    )

    return ret

def printed(tree:ast.AST) -> str:
    """
    Print a tree.

    Args:
        tree: the tree

    Returns:
        its text
    """
    ret:str = lexparse.Printer().print_tree(tree)

    return ret

CLASS:str = (
    "class Voice(Base, Other):\n"
    "    pitch:U16\n"
    "    @static\n"
    "    LIMIT = 3\n"
    "    @static\n"
    "    def make(x:U8):\n"
    "        pass\n"
    "    def set(self, x:U8):\n"
    "        self.pitch = x\n"
    "    def get(self) -> U8:\n"
    "        return self.pitch\n"
)
"""
A class with a field, a static constant, a static function and two methods,
after two bases.
"""

def test_a_class_reads_and_prints_back() -> None:
    """
    Checks that a class, its bases, fields, statics and methods are read
    and written back as they were.
    """
    tree:ast.AST = parse(CLASS)
    cls:ast.ASTClass = tree.structs[0]

    assert isinstance(cls, ast.ASTClass)
    assert cls.bases == ["Base", "Other"]
    assert cls.parent == "Base"
    assert [method.name for method in cls.methods] == ["set", "get"]
    assert [method.name for method in cls.static_functions] == ["make"]
    assert len(tree.body) == 0
    assert printed(tree) == CLASS
    assert printed(parse(printed(tree))) == CLASS

def test_a_class_is_a_struct_that_has_a_list_of_bases() -> None:
    """
    Checks that a struct has its parent as its one base.
    """
    tree:ast.AST = parse("struct Voice(Base):\n    pitch:U16\n")

    assert tree.structs[0].bases == ["Base"]
    assert not isinstance(tree.structs[0], ast.ASTClass)

def test_a_class_may_have_only_methods() -> None:
    """
    Checks that a class with no field is one.
    """
    text:str = "class Mute:\n    def go(self):\n        pass\n"

    assert printed(parse(text)) == text

@pytest.mark.parametrize("source, message", [
    ("class Voice:\n    def set():\n        pass\n", "first parameter"),
    ("class Voice:\n    @static\n    def set(self):\n        pass\n",
     "has no self"),
    ("class Voice:\n    def set(self):\n        pass\n" +
     "    def set(self):\n        pass\n", "twice"),
    ("class Voice:\n    pitch:U8\n    def pitch(self):\n        pass\n",
     "a field and a method"),
    ("class Voice:\n    def pitch(self):\n        pass\n    pitch:U8\n",
     "a field and a method"),
    ("class Voice(Voice):\n    pitch:U8\n", "its own parent"),
    ("class Voice(Base, Base):\n    pitch:U8\n", "twice"),
    ("class Voice:\n    @inline\n    def set(self):\n        pass\n",
     "no decorator of a method"),
    ("class voice:\n    pitch:U8\n", "no struct name|no class name|name"),
])
def test_a_class_that_cannot_be_is_refused(
    source:str,
    message:str,
) -> None:
    """
    Checks the shapes a class refuses, each with its reason.
    """
    with pytest.raises(ValueError, match=message):
        parse(source)

def test_a_method_of_an_element_is_called_and_printed() -> None:
    """
    Checks that `voices[2].reset(1)` is read as a call of reset on the
    element, in a statement and in an expression, and printed as written.
    """
    text:str = (
        "def f(i:U32) -> U32:\n"
        "    voices[2].reset(1)\n"
        "    x:U32 = voices[i].main.get()\n"
        "    return x\n"
    )
    tree:ast.AST = parse(text)
    call:ast.ASTFunctionCall = tree.body[0].body[0]

    assert call.name == "reset"
    assert isinstance(call.annotations[ast.RECEIVER], ast.ASTSubscript)
    assert printed(tree) == text
