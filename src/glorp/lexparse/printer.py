"""
The glorp printer: turns a syntax tree back into text.

It needs to know nothing of any machine, and it does not fail on a tree the
nodes let be built. Parsing what it prints, given the same entries, gives a
tree with the same meaning.
"""

from fractions import Fraction

from . import lexer
from .ast import (
    ASM_ROOT,
    AST,
    ASTAssignment,
    ASTImport,
    ASTBinaryOperation,
    ASTConstant,
    ASTVariable,
    ANNOTATED_WORD,
    ANNOTATE_WORD,
    ASTList,
    ASTMember,
    ASTSubscript,
    CONSTANT_WORD,
    ASTDecimal,
    ASTData,
    ASTField,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTIf,
    ASTInstruction,
    ASTBranch,
    ASTCompareBranch,
    ASTRegisterOperation,
    ASTGoto,
    ASTLabel,
    ASTLoop,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
    ASTReturn,
    ASTClass,
    ASTText,
    ASTUnaryOperation,
    ASTRepeat,
    ASTWhile,
    BINARY_BINDING,
    COMPARISONS,
    DATA_WORD,
    GOTO_WORD,
    LABEL_WORD,
    MIRROR_WORD,
    ORIGIN,
    Operator,
    Part,
    REGISTER_ROOT,
    SOURCE_WORD,
    ENV_IF_WORD,
    INLINE_WORD,
    PACK_INTO_WORD,
    RESERVED_WORD,
    RECEIVER,
    STATIC_WORD,
    SIZE_WORD,
    SPELLING,
    TRUTHS,
    REFERENCE_MARK,
    REFERENCE_WORD,
    STAR_MARK,
    STAR_WORD,
    UNARY_BINDING,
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

ATOM_BINDING:int = 12
"""
How tightly a name, number or call binds, which is tighter than any
operator.
"""


def _until(condition:ASTNode) -> ASTNode:
    """
    Give the condition after an until, from the one a repeat goes round on.

    Args:
        condition: the condition for going round

    Returns:
        its reverse: the condition inside a not, or that condition in one
    """
    if (
        (isinstance(condition, ASTUnaryOperation)) and
        (condition.operator == Operator.NOT)
    ):
        ret:ASTNode = condition.operand
    else:
        ret = ASTUnaryOperation(Operator.NOT, condition)

    return ret


def _is_bare(node:ASTNode) -> bool:
    """
    Say whether a condition is one thing that is read, which goes bare.

    Args:
        node: the condition

    Returns:
        whether it is a name, an element, a field, a literal or a call
    """
    is_sum:bool = (
        (isinstance(node, ASTReference)) and (node.addend != 0)
    )
    ret:bool = (
        (not is_sum) and
        (isinstance(
            node,
            (ASTReference, ASTSubscript, ASTMember, ASTNumber,
             ASTFunctionCall),
        ))
    )

    return ret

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
        sections:list[str] = []
        functions:list[str] = []

        if (tree.doc is not None):
            sections.append("\n".join(self._doc(tree.doc, "")) + "\n")

        imports:str = ""
        constants:str = ""
        structs:list[str] = []

        for imported in tree.imports:
            imports += f"{self._import(imported)}\n"

        for constant in tree.constants:
            constants += f"{self._constant(constant)}\n"

        variables:str = ""

        for variable in tree.variables:
            variables += f"{self._variable(variable)}\n"

        for struct in tree.structs:
            structs.append(self._struct(struct))

        # Each function is a run of whole lines.
        for function in tree.body:
            functions.append(self._function(function))

        # One blank line goes between each part that is there.
        for section in (imports, constants, variables):
            if (section != ""):
                sections.append(section)

        sections.extend(structs)
        sections.extend(functions)
        ret:str = "\n".join(sections)

        return ret

    def _constant(self, node:ASTConstant) -> str:
        """
        Print one constant.

        Args:
            node: the constant

        Returns:
            its line, with no line break
        """
        name:str = node.name

        if (node.type is not None):
            name = f"{name}:{self._annotated(node.type, node.annotated)}"

        ret:str = f"{name} = {self._worked_out(node.value, 0)}"

        if (node.marked):
            ret = f"@{CONSTANT_WORD}()\n{ret}"

        return ret

    @staticmethod
    def _annotated(type_:str, annotated:tuple[str, ...]) -> str:
        """
        Print a type with its annotations.

        Args:
            type_: the type as it is printed
            annotated: the words, which may be none

        Returns:
            the type, or Annotated(type, words)
        """
        ret:str = type_

        if (len(annotated) > 0):
            words:str = ", ".join(f"\"{word}\"" for word in annotated)
            ret = f"{ANNOTATED_WORD}({type_}, {words})"

        return ret

    @staticmethod
    def _annotate(annotated:tuple[str, ...]) -> list[str]:
        """
        Print the decorator of a whole unit's annotations.

        Args:
            annotated: the words, which may be none

        Returns:
            its line, or nothing
        """
        ret:list[str] = []

        if (len(annotated) > 0):
            words:str = ", ".join(f"\"{word}\"" for word in annotated)
            ret.append(f"@{ANNOTATE_WORD}({words})")

        return ret

    def _variable(self, node:ASTVariable) -> str:
        """
        Print one variable of the module.

        Args:
            node: the variable

        Returns:
            its line, with no line break
        """
        ret:str = f"{node.name}:{self._annotated(node.type, node.annotated)}"

        if (node.value is not None):
            ret = f"{ret} = {self._worked_out(node.value, 0)}"

        return ret

    def _import(self, node:ASTImport) -> str:
        """
        Print one import.

        Args:
            node: the import

        Returns:
            its line, with no line break
        """
        ret:str = f"import {node.module}"

        if (node.alias is not None):
            ret += f" as {node.alias}"

        if (node.names is not None):
            taken:list[str] = []

            for name, alias in node.names:
                if (alias is None):
                    taken.append(name)
                else:
                    taken.append(f"{name} as {alias}")

            ret = (
                f"from {'.' * node.level}{node.module} import " +
                ", ".join(taken)
            )

        return ret

    def print_first_line(self, node:ASTNode) -> str:
        """
        Print the first line of a statement, as what a comment can quote.

        Args:
            node: the statement

        Returns:
            its line, with no indentation, comment or line break
        """
        ret:str = ""

        match node:
            case ASTIf():
                ret = f"if {self._condition(node.condition)}:"
            case ASTLoop():
                ret = f"while {self._test(node.test)}:"
            case ASTRepeat():
                ret = "repeat:"
            case ASTWhile():
                ret = f"while {self._condition(node.condition)}:"
            case _:
                ret = self._statement(node)

        return ret

    def _struct(self, struct:ASTClass) -> str:
        """
        Print one struct.

        Args:
            struct: the struct

        Returns:
            its lines, each with its line break
        """
        lines:list[str] = self._comments(struct, "")
        name:str = struct.name
        lines.extend(self._annotate(struct.annotated))

        if (struct.size is not None):
            lines.append(
                f"@{SIZE_WORD}({self._worked_out(struct.size, 0)})"
            )

        if (len(struct.bases) > 0):
            name = f"{name}({', '.join(struct.bases)})"

        lines.append(f"class {name}:")

        if (struct.doc is not None):
            lines.extend(self._doc(struct.doc, INDENT))

        for field in struct.fields:
            lines.extend(self._field(field))

        for static in struct.statics:
            lines.append(f"{INDENT}@{STATIC_WORD}")
            lines.append(f"{INDENT}{self._constant(static)}")

        for function in struct.static_functions:
            lines.append(f"{INDENT}@{STATIC_WORD}")
            lines.extend(self._indented(self._function(function)))

        for function in struct.methods:
            lines.extend(self._indented(self._function(function)))

        # A struct with nothing in it has only its doc comment.
        ret:str = "\n".join(lines) + "\n"

        return ret

    @staticmethod
    def _indented(text:str) -> list[str]:
        """
        Put a function's lines inside a class.

        Args:
            text: the lines of a function, each with its line break

        Returns:
            them, each one more level in, without line breaks
        """
        ret:list[str] = [
            f"{INDENT}{line}" if (line != "") else ""
            for line in text.rstrip("\n").split("\n")
        ]

        return ret

    def _field(self, field:ASTField) -> list[str]:
        """
        Print one field, its decorators and its doc comment.

        Args:
            field: the field

        Returns:
            its lines, without line breaks
        """
        ret:list[str] = []

        if (field.pack_into is not None):
            where:str = field.pack_into

            if (field.offset is not None):
                where += f", {self._worked_out(field.offset, 0)}"

            ret.append(f"{INDENT}@{PACK_INTO_WORD}({where})")

        if (field.reserved):
            ret.append(f"{INDENT}@{RESERVED_WORD}")

        type_:str = field.type

        if (field.length is not None):
            type_ += f"({self._worked_out(field.length, 0)})"

        for count in field.dims:
            type_ += f"[{'' if count is None else self._worked_out(count, 0)}]"

        line:str = (
            f"{INDENT}{field.name}:" +
            self._annotated(type_, field.annotated)
        )

        if (field.default is not None):
            line += f" = {self._worked_out(field.default, 0)}"

        ret.append(line)

        if (field.doc is not None):
            ret.extend(self._doc(field.doc, INDENT))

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

        # Decorators come before the def, annotations and then inline first.
        lines.extend(self._annotate(function.annotated))

        if (function.inline):
            lines.append(f"@{INLINE_WORD}")

        if (function.env_if is not None):
            lines.append(
                f"@{ENV_IF_WORD}({self._expression(function.env_if)})"
            )

        lines.append(f"def {function.name}{self._signature(function)}:")

        if (function.doc is not None):
            lines.extend(self._doc(function.doc, INDENT))

        # A doc comment is a body of its own, with nothing to pass.
        if ((function.doc is None) or (len(function.body) > 0)):
            lines.extend(self._block(function.body, INDENT))

        ret:str = "\n".join(lines) + "\n"

        return ret

    def _doc(self, text:str, indent:str) -> list[str]:
        """
        Print a doc comment: the quotes each on a line of their own and the
        text between them, a line at a time, with no space on a blank line.

        Args:
            text: the cleaned text
            indent: what goes before each line

        Returns:
            the lines
        """
        ret:list[str] = [f"{indent}{lexer.DOC_QUOTES}"]

        for line in text.split("\n"):
            if (line == ""):
                ret.append("")
            else:
                ret.append(f"{indent}{line}")

        ret.append(f"{indent}{lexer.DOC_QUOTES}")

        return ret

    def _signature(self, function:ASTFunctionDef) -> str:
        """
        Print what a function takes and gives, as far as it says.

        Args:
            function: the function

        Returns:
            its brackets, and any arrow after them
        """
        texts:list[str] = []

        for parameter in function.parameters:
            if (parameter.type is None):
                texts.append(parameter.name)
            else:
                texts.append(
                    f"{parameter.name}:" +
                    self._annotated(parameter.type, parameter.annotated)
                )

        ret:str = f"({', '.join(texts)})"

        if (function.result is not None):
            result:str = self._annotated(
                function.result, function.result_annotated,
            )
            ret = f"{ret} -> {result}"

        return ret

    def _block(self, body:list[ASTNode], indent:str) -> list[str]:
        """
        Print the statements of a block.

        Args:
            body: the statements
            indent: what goes before each

        Returns:
            their lines
        """
        ret:list[str] = []

        # Python has no empty block, so "pass" stands for one.
        if (len(body) == 0):
            ret.append(f"{indent}pass")

        for statement in body:
            ret.extend(self._comments(statement, indent))

            match statement:
                case ASTConstant():
                    for line in self._constant(statement).split("\n"):
                        ret.append(f"{indent}{line}")
                case ASTVariable():
                    ret.append(f"{indent}{self._variable(statement)}")
                case ASTIf():
                    ret.extend(self._if(statement, indent, "if"))
                case ASTCompareBranch():
                    ret.append(
                        f"{indent}if {self._test(statement)}:"
                    )
                    ret.append(
                        f"{indent}{INDENT}{GOTO_WORD} " +
                        statement.target.name
                    )
                case ASTRegisterOperation():
                    ret.append(
                        f"{indent}{REGISTER_ROOT}.{statement.register} = " +
                        f"{REGISTER_ROOT}.{statement.source} " +
                        f"{statement.operator} " +
                        self._values([statement.operand])
                    )
                case ASTBranch():
                    ret.append(f"{indent}if {self._test(statement)}:")
                    ret.append(
                        f"{indent}{INDENT}{GOTO_WORD} " +
                        statement.target.name
                    )
                case ASTLoop():
                    ret.append(f"{indent}while {self._test(statement.test)}:")
                    ret.extend(self._block(statement.body, indent + INDENT))
                case ASTRepeat():
                    ret.append(f"{indent}repeat:")
                    ret.extend(self._block(statement.body, indent + INDENT))
                    ret.append(
                        f"{indent}until " +
                        f"{self._condition(_until(statement.condition))}"
                    )
                case ASTWhile():
                    ret.append(
                        f"{indent}while " +
                        f"{self._condition(statement.condition)}:"
                    )
                    ret.extend(self._block(statement.body, indent + INDENT))
                case _:
                    ret.append(f"{indent}{self._statement(statement)}")

        return ret

    def _if(self, node:ASTIf, indent:str, word:str) -> list[str]:
        """
        Print an if, and what it does otherwise.

        Args:
            node: the if
            indent: what goes before it
            word: "if", or "elif" for one that is all of another's else

        Returns:
            its lines
        """
        ret:list[str] = [
            f"{indent}{word} {self._condition(node.condition)}:",
        ]
        ret.extend(self._block(node.body, indent + INDENT))

        otherwise:list[ASTNode] = node.otherwise
        is_elif:bool = False

        if (len(otherwise) == 1):
            is_elif = isinstance(otherwise[0], ASTIf)

        if (is_elif):
            ret.extend(self._comments(otherwise[0], indent))
            ret.extend(self._if(otherwise[0], indent, "elif"))
        elif (len(otherwise) > 0):
            ret.append(f"{indent}else:")
            ret.extend(self._block(otherwise, indent + INDENT))
        else:
            # There is no else to print.
            pass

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
                ret = f"{LABEL_WORD} {node.name}"
            case ASTGoto():
                ret = f"{GOTO_WORD} {node.target.name}"
            case ASTData():
                ret = self._data(node)
            case ASTFunctionCall():
                ret = self._call(node)
            case ASTAssignment():
                target:str = self._expression(node.target)

                if (node.type is not None):
                    target = (
                        f"{target}:" +
                        self._annotated(node.type, node.annotated)
                    )

                ret = f"{target} = {self._expression(node.value)}"
            case ASTReturn():
                ret = "return"

                if (node.value is not None):
                    ret = f"return {self._expression(node.value)}"
            case _:
                raise TypeError(f"{type(node).__name__} is not a statement")

        return ret

    def _call(self, node:ASTFunctionCall) -> str:
        """
        Print a call.

        Args:
            node: the call

        Returns:
            its text
        """
        texts:list[str] = []

        if (node.name == REFERENCE_WORD):
            return f"{REFERENCE_MARK}{self._expression(node.arguments[0])}"

        if (node.name == STAR_WORD):
            inner:str = self._expression(node.arguments[0], ATOM_BINDING)

            return f"{STAR_MARK}{inner}"

        # A load or a store says its type first, as it is, not as a value.
        if (node.type is not None):
            texts.append(node.type)

        # Each argument is in brackets of its own already.
        for argument in node.arguments:
            texts.append(self._expression(argument))

        name:str = node.name

        if (RECEIVER in node.annotations):
            name = f"{self._expression(node.annotations[RECEIVER])}.{name}"

        ret:str = f"{name}({', '.join(texts)})"

        return ret

    def _expression(self, node:ASTNode, loosest:int=0) -> str:
        """
        Print an expression, with brackets only where they are needed.

        Args:
            node: the expression
            loosest: the loosest that can stand here without brackets

        Returns:
            its text

        Raises:
            TypeError: when it is no expression, which nodes do not allow
        """
        ret:str = ""
        binding:int = ATOM_BINDING

        match node:
            case ASTText():
                ret = f"\"{node.text}\""
            case ASTDecimal():
                ret = self._decimal(node)
            case ASTList():
                ret = "[" + ", ".join(
                    self._expression(element) for element in node.elements
                ) + "]"
            case ASTSubscript():
                ret = (
                    f"{self._expression(node.base, ATOM_BINDING)}" +
                    f"[{self._expression(node.index)}]"
                )
            case ASTMember():
                ret = (
                    f"{self._expression(node.base, ATOM_BINDING)}." +
                    f"{node.member}"
                )
            case ASTNumber():
                ret = self._number(node, node.value)
            case ASTReference():
                ret = node.name
            case ASTFunctionCall():
                ret = self._call(node)
            case ASTUnaryOperation():
                binding = UNARY_BINDING[node.operator]
                ret = self._unary(node, binding)
            case ASTBinaryOperation():
                binding = BINARY_BINDING[node.operator]
                before:int = binding

                # Comparisons do not chain, so neither side may be one.
                if (node.operator in COMPARISONS):
                    before = binding + 1

                ret = (
                    f"{self._expression(node.left, before)} " +
                    f"{node.operator.value} " +
                    f"{self._expression(node.right, binding + 1)}"
                )
            case _:
                raise TypeError(f"{type(node).__name__} is not a value")

        if (binding < loosest):
            ret = f"({ret})"

        return ret

    def _unary(self, node:ASTUnaryOperation, binding:int) -> str:
        """
        Print an operator that goes before one value.

        Args:
            node: the operation
            binding: how tightly it binds

        Returns:
            its text
        """
        inner:str = self._expression(node.operand, binding)
        gap:str = ""

        # A minus straight before a number would read as its sign.
        if (
            (node.operator == Operator.SUBTRACT) and
            (isinstance(node.operand, ASTNumber))
        ):
            inner = f"({inner})"

        if (node.operator == Operator.NOT):
            gap = " "

        ret:str = f"{node.operator.value}{gap}{inner}"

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

    def _condition(self, node:ASTNode) -> str:
        """
        Print the condition of an if or a while: in parentheses, but for one
        thing that is read.

        Args:
            node: the condition

        Returns:
            its text
        """
        ret:str = self._terms(node)

        if (not _is_bare(node)):
            ret = f"({ret})"

        return ret

    def _terms(self, node:ASTNode) -> str:
        """
        Print what is inside a condition's parentheses, with each term in
        its own.

        Args:
            node: the condition, or a term of one

        Returns:
            its text
        """
        ret:str = ""

        if (
            (isinstance(node, ASTBinaryOperation)) and
            (node.operator in (Operator.AND, Operator.OR))
        ):
            left:str = self._terms(node.left)
            is_run:bool = (
                (isinstance(node.left, ASTBinaryOperation)) and
                (node.left.operator == node.operator)
            )

            if (not is_run):
                left = f"({left})"

            ret = f"{left} {node.operator.value} ({self._terms(node.right)})"
        elif (
            (isinstance(node, ASTUnaryOperation)) and
            (node.operator == Operator.NOT)
        ):
            operand:str = self._terms(node.operand)

            if (not _is_bare(node.operand)):
                operand = f"({operand})"

            ret = f"not {operand}"
        else:
            ret = self._expression(node)

        return ret

    def _test(self, node:ASTNode) -> str:
        """
        Print what a branch or a loop tests.

        Args:
            node: a branch or a compare and branch

        Returns:
            the condition, as it follows `if` or `while`
        """
        if (isinstance(node, ASTCompareBranch)):
            ret:str = (
                f"({REGISTER_ROOT}.{node.register} {node.operator} " +
                f"{self._values([node.operand])})"
            )
        elif (" " in node.condition):
            ret = f"({node.condition})"
        else:
            # A flag is one thing that is read.
            ret = node.condition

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
            case ASTUnaryOperation() | ASTBinaryOperation() | ASTSubscript() | ASTMember():
                ret = self._worked_out(node, 0)
            case ASTDecimal():
                ret = self._decimal(node)
            case ASTText():
                # Only where a string is text is text written.
                ret = f"\"{node.text}\""
            case _:
                raise TypeError(f"{type(node).__name__} is not a value")

        return ret

    def _worked_out(self, node:ASTNode, loosest:int) -> str:
        """
        Print a value's arithmetic, with brackets only where needed.

        Args:
            node: the arithmetic, or a value in it
            loosest: the loosest that can stand here without brackets

        Returns:
            its text
        """
        ret:str = ""
        binding:int = ATOM_BINDING

        match node:
            case ASTText():
                ret = f"\"{node.text}\""
            case ASTList():
                ret = "[" + ", ".join(
                    self._worked_out(element, 0) for element in node.elements
                ) + "]"
            case ASTSubscript():
                ret = (
                    f"{self._worked_out(node.base, ATOM_BINDING)}" +
                    f"[{self._worked_out(node.index, 0)}]"
                )
            case ASTMember():
                ret = (
                    f"{self._worked_out(node.base, ATOM_BINDING)}." +
                    f"{node.member}"
                )
            case ASTUnaryOperation():
                binding = UNARY_BINDING[node.operator]
                ret = (
                    f"{node.operator.value}" +
                    f"{self._worked_out(node.operand, binding)}"
                )
            case ASTBinaryOperation():
                binding = BINARY_BINDING[node.operator]
                ret = (
                    f"{self._worked_out(node.left, binding)} " +
                    f"{node.operator.value} " +
                    f"{self._worked_out(node.right, binding + 1)}"
                )
            case ASTReference() if (node.addend != 0):
                # Its addend is a sum already, so it binds as one.
                binding = BINARY_BINDING[Operator.ADD]
                ret = self._value(node)
            case _:
                ret = self._value(node)

        if (binding < loosest):
            ret = f"({ret})"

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

        # The addend's sign is written as the operator.
        if (node.addend != 0):
            sign:str = "+"

            if (node.addend < 0):
                sign = "-"

            ret = f"{ret} {sign} {self._number(node, abs(node.addend))}"

        # The sum is seen through the bank, and the part is of that.
        if (node.mirror is not None):
            ret = f"{MIRROR_WORD}({ret}, {node.mirror:#04x})"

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
        elif (TRUTHS.get(spelling) == value):
            ret = spelling

        return ret

    def _decimal(self, node:ASTDecimal) -> str:
        """
        Print a number with a fraction as it was written, if that is still
        true, or else in as many decimal places as it needs.

        Args:
            node: the number

        Returns:
            its text
        """
        spelling:str = str(node.annotations.get(SPELLING, ""))
        ret:str = spelling

        # Written decimals end, so a power of ten makes it whole.
        digits:str = spelling.removeprefix("-")

        if (lexer.DECIMAL_NUMBER.fullmatch(digits) is None):
            ret = _decimal_text(node.value)
        elif (Fraction(spelling.replace("_", "")) != node.value):
            ret = _decimal_text(node.value)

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


def _decimal_text(value:Fraction) -> str:
    """
    Write a number with a fraction in decimal, exactly where it can be.

    Args:
        value: the number

    Returns:
        its text, with at least one digit after the dot
    """
    places:int = 1

    # The node allows only a fraction that ends in decimal.
    while ((value * (10 ** places)).denominator != 1):
        places += 1

    whole:int = round(abs(value) * (10 ** places))
    digits:str = str(whole).rjust(places + 1, "0")
    ret:str = f"{digits[:-places]}.{digits[-places:]}"

    if (value < 0):
        ret = f"-{ret}"

    return ret
