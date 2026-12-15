"""
The glorp printer: turns a syntax tree back into text.

It needs to know nothing of any machine, and it does not fail on a tree the
nodes let be built. Parsing what it prints, given the same entries, gives a
tree with the same meaning.
"""

from . import lexer
from .ast import (
    ASM_ROOT,
    AST,
    ASTData,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTInstruction,
    ASTLabel,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
    DATA_WORD,
    LABEL_WORD,
    ORIGIN,
    Part,
    REGISTER_ROOT,
    SOURCE_WORD,
    SPELLING,
)

INDENT:str = "    "
"""
One level of indentation.
"""

DECIMAL_BELOW:int = 10
"""
Numbers nearer zero than this print in decimal when nothing says how they
were written. The rest print in hex, as most are masks or addresses.
"""


class Printer:
    """
    Turns a syntax tree into the Pythonic text.

    A number prints as it was written while that still says its value. An
    origin prints as a comment over its statement or function. No other
    annotation prints.
    """

    def print_tree(self, tree:AST) -> str:
        """
        Turn a tree into text.

        Args:
            tree: the module

        Returns:
            its source, or nothing if the module is empty
        """
        ret:str = ""
        functions:list[str] = []

        # Each function is a run of whole lines.
        for function in tree.body:
            functions.append(self._function(function))

        # One blank line goes between them.
        ret = "\n".join(functions)

        return ret

    def _function(self, function:ASTFunctionDef) -> str:
        """
        Print one function.

        Args:
            function: the function

        Returns:
            its lines, each with its line break
        """
        lines:list[str] = self._comments(function, "")
        lines.append(f"def {function.name}():")

        # Python has no empty body, so "pass" stands for one.
        if (len(function.body) == 0):
            lines.append(f"{INDENT}pass")

        for statement in function.body:
            lines.extend(self._comments(statement, INDENT))
            lines.append(f"{INDENT}{self._statement(statement)}")

        ret:str = "\n".join(lines) + "\n"

        return ret

    def _comments(self, node:ASTNode, indent:str) -> list[str]:
        """
        Print a node's origin as comments.

        Args:
            node: the node
            indent: what to put before each

        Returns:
            the comment lines, or none if no origin is noted
        """
        ret:list[str] = []

        # Every kind of line break ends a comment, so each gets a new one.
        if (ORIGIN in node.annotations):
            for line in str(node.annotations[ORIGIN]).splitlines():
                text:str = line

                for symbol in lexer.REFUSED_SYMBOLS:
                    text = text.replace(symbol, "?")

                ret.append(f"{indent}# {text}")

        return ret

    def _statement(self, node:ASTNode) -> str:
        """
        Print one statement.

        Args:
            node: the statement

        Returns:
            its text, without indentation or line break

        Raises:
            TypeError: when it is no statement, which nodes do not allow
        """
        ret:str = ""

        # Each kind has one spelling.
        match node:
            case ASTInstruction():
                operands:str = self._values(node.operands)
                ret = f"{ASM_ROOT}.{node.spelled}({operands})"
            case ASTLabel():
                ret = f"{LABEL_WORD}(\"{node.name}\")"
            case ASTData():
                ret = self._data(node)
            case ASTFunctionCall():
                ret = f"{node.name}()"
            case _:
                raise TypeError(f"{type(node).__name__} is not a statement")

        return ret

    def _data(self, node:ASTData) -> str:
        """
        Print data. A range of the user's copy prints as the range.

        Args:
            node: the data

        Returns:
            its text
        """
        contents:str = ""

        # It is values or a range, and the bytes in a range are never seen.
        if (node.source is None):
            contents = self._values(node.values)
        else:
            start, end = node.source
            contents = f"{SOURCE_WORD}({start:#x}, {end:#x})"

        ret:str = (
            f"{DATA_WORD}(\"{node.format}\", " +
            f"{self._plain_number(node.length)}, {contents})"
        )

        return ret

    def _values(self, values:list[ASTNode]) -> str:
        """
        Print values with commas between.

        Args:
            values: the values

        Returns:
            their text
        """
        texts:list[str] = []

        # In the order they are held, which is the order they are written.
        for value in values:
            texts.append(self._value(value))

        ret:str = ", ".join(texts)

        return ret

    def _value(self, node:ASTNode) -> str:
        """
        Print one value.

        Args:
            node: the value

        Returns:
            its text

        Raises:
            TypeError: when it is no value, which nodes do not allow
        """
        ret:str = ""

        # Each kind has one spelling.
        match node:
            case ASTNumber():
                ret = self._number(node, node.value)
            case ASTRegister():
                ret = f"{REGISTER_ROOT}.{node.name}"
            case ASTReference():
                ret = self._reference(node)
            case ASTOperand():
                ret = self._operand(node)
            case _:
                raise TypeError(f"{type(node).__name__} is not a value")

        return ret

    def _operand(self, node:ASTOperand) -> str:
        """
        Print an operand, with its width on the end of its kind.

        Args:
            node: the operand

        Returns:
            its text
        """
        word:str = node.kind

        # Kinds never end in a digit, so this reads back as it was.
        if (node.width is not None):
            word = f"{word}{node.width}"

        ret:str = f"{word}({self._values(node.values)})"

        return ret

    def _reference(self, node:ASTReference) -> str:
        """
        Print a reference: its name, then its addend, inside its part.

        Args:
            node: the reference

        Returns:
            its text
        """
        ret:str = node.name

        # A label is told from a name by its quotes.
        if (isinstance(node, ASTLabelReference)):
            ret = f"\"{ret}\""

        # The addend's sign is written as the operator.
        if (node.addend != 0):
            sign:str = "+"

            if (node.addend < 0):
                sign = "-"

            ret = f"{ret} {sign} {self._number(node, abs(node.addend))}"

        # The part is of the sum, so it goes round both.
        if (node.part != Part.ALL):
            ret = f"{node.part.value}({ret})"

        return ret

    def _number(self, node:ASTNode, value:int) -> str:
        """
        Print a number as it was written, if that is still true.

        Args:
            node: the node that may note a spelling
            value: the number to print

        Returns:
            its text
        """
        ret:str = self._plain_number(value)
        spelling:str = str(node.annotations.get(SPELLING, ""))

        # An annotation must not change meaning, so it is checked: it has to
        # be a number and nothing else, and this number.
        digits:str = spelling.removeprefix("-")

        if (lexer.WHOLE_NUMBER.fullmatch(digits) is not None):
            if (int(spelling, 0) == value):
                ret = spelling

        return ret

    def _plain_number(self, value:int) -> str:
        """
        Print a number that nothing says how to write.

        Args:
            value: the number

        Returns:
            it in decimal if it is small, and in hex if not
        """
        ret:str = ""

        # Small counts read best in decimal, all else in hex.
        if (abs(value) < DECIMAL_BELOW):
            ret = f"{value:d}"
        else:
            ret = f"{value:#x}"

        return ret
