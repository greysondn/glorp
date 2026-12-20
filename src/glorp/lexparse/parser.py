"""
The glorp parser: turns a list of tokens into a syntax tree.
"""

import copy
import re
from fractions import Fraction
from typing import Optional

from . import lexer
from .position import locate
from .ast import (
    ARITHMETIC,
    ASM_ROOT,
    AST,
    ASTAssignment,
    ASTImport,
    ASTBinaryOperation,
    ASTConstant,
    ASTDecimal,
    ASTField,
    ASTData,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTIf,
    ASTDoWhile,
    ASTInstruction,
    ASTBranch,
    ASTLoop,
    ASTCompareBranch,
    ASTRegisterOperation,
    ASTGoto,
    ASTLabel,
    ASTLabelReference,
    ASTList,
    ASTMember,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTParameter,
    ASTReference,
    ASTRegister,
    ASTReturn,
    ASTClass,
    ASTSubscript,
    ASTText,
    ASTVariable,
    ANNOTATED_WORD,
    ANNOTATE_WORD,
    ENV_IF_WORD,
    FREE_REGISTERS_WORD,
    INLINE_WORD,
    PACK_INTO_WORD,
    PAD_TYPE,
    RESERVED_WORD,
    SIZE_WORD,
    RECEIVER,
    STATIC_WORD,
    ASTUnaryOperation,
    ACCESS_WORDS,
    CONSTANT_WORD,
    ASTWhile,
    BINARY_BINDING,
    COMPARISONS,
    DATA_WORD,
    DEEPEST_BLOCKS,
    DEEPEST_EXPRESSION,
    LINE,
    MIRROR_WORD,
    Operator,
    PART_BY_WORD,
    Part,
    TEXT_FORMATS,
    TRUTHS,
    REGISTER_ROOT,
    SOURCE_WORD,
    spelled_before,
    SPELLING,
    OLD_POINTER_WORD,
    POINTER_TYPE,
    POINTER_WORD,
    REFERENCE_MARK,
    REFERENCE_WORD,
    STAR_WORD,
    UNARY_BINDING,
)
from .token import (
    Token,
    TokenType,
)

KIND_WITH_WIDTH:re.Pattern[str] = re.compile(r"(.*[^0-9])([1-9][0-9]*)")
"""
An operand's word that ends in its width in bits, such as "imm8". The
kind has to end in what is not a digit, which also keeps the match linear.
"""

BINARY_OPERATOR:dict[str, Operator] = {
    operator.value: operator for operator in BINARY_BINDING
}
"""
The operators that go between two, by their spelling.
"""

UNARY_OPERATOR:dict[str, Operator] = {
    operator.value: operator for operator in UNARY_BINDING
}
"""
The operators that go before one, by their spelling.
"""


BLOCK_ENDS:tuple[TokenType, ...] = (TokenType.DEDENT, TokenType.EOF)
"""
What ends the statements of a block.
"""

def _named_under(part:ASTNode, prefix:str) -> str|None:
    """
    Name what a node refers to, where it is a plain reference under a prefix.

    Args:
        part: the node
        prefix: what the name starts with, such as "flags."

    Returns:
        the name, or None when the node is not such a reference
    """
    ret:str|None = None

    if (
        (isinstance(part, ASTReference)) and
        (part.name.startswith(prefix)) and
        (part.addend == 0)
    ):
        ret = part.name

    return ret


def _machine_condition(node:ASTNode) -> str|None:
    """
    Write an if's condition as a branch's, where it is one: a flag, a flag
    that is not set, or two registers equal or not.

    Args:
        node: the condition

    Returns:
        its text, or None when it is no such condition
    """
    ret:str|None = None

    if (_named_under(node, "flags.") is not None):
        ret = _named_under(node, "flags.")
    elif (
        (isinstance(node, ASTUnaryOperation)) and
        (node.operator == Operator.NOT) and
        (_named_under(node.operand, "flags.") is not None)
    ):
        ret = f"not {_named_under(node.operand, 'flags.')}"
    elif (
        (isinstance(node, ASTBinaryOperation)) and
        (node.operator in (Operator.EQUAL, Operator.NOT_EQUAL)) and
        (_named_under(node.left, "reg.") is not None) and
        (_named_under(node.right, "reg.") is not None)
    ):
        ret = (
            f"{_named_under(node.left, 'reg.')} {node.operator.value} " +
            f"{_named_under(node.right, 'reg.')}"
        )

    return ret


BRACKETED:str = "bracketed"
"""
The annotation that says an expression was written in parentheses, which a
condition has to be.
"""

MATCH_ANY:str = "_"
"""
The name of the case of a match that holds for anything.
"""

WRAPPING:str = (
    "A condition is written in parentheses, as `if (a < 1):`, and so is " +
    "each side of an `and` or an `or`, and what a `not` is on unless it is " +
    "a name or a call"
)
"""
What a condition that is not written so is refused with.
"""

def _is_read_directly(node:ASTNode) -> bool:
    """
    Say whether a condition is one thing that is read, which may go bare.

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

def _check_wrapped(node:ASTNode) -> None:
    """
    Refuse a condition whose terms are not in their own parentheses.

    Args:
        node: the condition, or a term of one

    Raises:
        ValueError: when a term is bare that may not be
    """
    needed:list[ASTNode] = []
    joined:list[ASTNode] = []

    if (
        (isinstance(node, ASTBinaryOperation)) and
        (node.operator in (Operator.AND, Operator.OR))
    ):
        for side in (node.left, node.right):
            # A run of one of them is one list of terms.
            is_run:bool = (
                (isinstance(side, ASTBinaryOperation)) and
                (side.operator == node.operator) and
                (side is node.left) and
                (not side.annotations.get(BRACKETED, False))
            )

            if (is_run):
                joined.append(side)
            else:
                needed.append(side)
    elif (
        (isinstance(node, ASTUnaryOperation)) and
        (node.operator == Operator.NOT)
    ):
        if (_is_read_directly(node.operand)):
            joined.append(node.operand)
        else:
            needed.append(node.operand)
    else:
        # What else a condition is has no terms.
        pass

    for term in needed:
        if (not term.annotations.get(BRACKETED, False)):
            raise ValueError(WRAPPING)

    for term in needed + joined:
        _check_wrapped(term)


class Parser:
    """
    Turns tokens into a syntax tree.

    All of the machine level is understood, and the portable level's first
    version. Anything else is an error, and is never passed over. The text
    is described in
    docs/internals/tree-and-passes.md.
    """

    def __init__(self) -> None:
        """
        Make a parser with nothing to read yet.
        """
        self.source:list[Token] = []
        self.position:int = 0
        self.ast:AST = AST()
        self.namespace:str = ""
        self.main_isa:str|None = None
        self.isas:dict[str, str] = {}
        self._depth:int = 0
        self._blocks:int = 0
        self._strings_are_text:bool = False
        self._labels:set[str] = set()

    def parse(
        self,
        source:list[Token],
        namespace:str="",
        main_isa:Optional[str]=None,
        isas:Optional[dict[str, str]]=None,
    ) -> AST:
        """
        Turn a list of tokens into a syntax tree.

        The text does not say which processor "asm" is or what namespace it
        is in. The functions' entries in the data do, so they are given.

        Args:
            source: the tokens, as the lexer made them
            namespace: the namespace of the file's functions
            main_isa: the machine's main processor, which a function is for
                      when its entry names none
            isas: the processor of each function whose entry names one, by
                  the function's name

        Returns:
            the tree

        Raises:
            NotImplementedError: on a statement a body cannot hold yet
            ValueError: on anything outside a definition, a definition or
                        statement that is not shaped as expected, or machine
                        level text with no isa to belong to

        Each error has source_line and source_column, as glorp.lexparse.
        position says.
        """
        # Start from a clean slate, so one parser can be used many times.
        self._reset()
        self.source = source

        # Take what the text does not say.
        self.namespace = namespace
        self.main_isa = main_isa

        if (isas is not None):
            self.isas = dict(isas)

        # Whatever goes wrong, say where.
        try:
            self._read_module()
        except Exception as error:
            self._locate(error)
            raise

        return self.ast

    def _locate(self, error:Exception) -> None:
        """
        Put on an error where in the source it is.

        Args:
            error: the error
        """
        line:int = 1
        column:int|None = None

        # Past the last token, it is the last token's line.
        if (len(self.source) > 0):
            token:Token = self.source[min(self.position, len(self.source) - 1)]
            line = token.line
            column = token.column

        locate(error, line, column)

    def _read_module(self) -> None:
        """
        Read what is at the top level, to the end of the source.

        Raises:
            NotImplementedError: as parse does
            ValueError: as parse does
        """
        while (self.position < len(self.source)):
            if (self.current_token.type == TokenType.DOC):
                self._handle_module_doc()
            elif (self.current_token.type == TokenType.DEF):
                # This leaves the position just after the definition.
                self._handle_def()
            elif (self.current_token.type == TokenType.AT):
                self._handle_decorated()
            elif (self.current_token.type == TokenType.STRUCT):
                self._refuse_struct()
            elif (self.current_token.type == TokenType.CLASS):
                self._handle_class()
            elif (self.current_token.type == TokenType.IMPORT):
                self._handle_import()
            elif (self.current_token.type == TokenType.FROM):
                self._handle_from()
            elif (self._at_constant()):
                self._handle_variable()
            elif (self.current_token.type == TokenType.NEWLINE):
                self._advance()
            elif (self.current_token.type == TokenType.EOF):
                # We can just throw that away, reckon.
                self._expect(TokenType.EOF)
            else:
                # A module holds imports and definitions, nothing else.
                raise ValueError(
                    "Only imports, constants and definitions may be at the " +
                    "top level, " +
                    "found " +
                    self._describe_current()
                )

    @property
    def current_token(self) -> Token:
        """
        The token the parser is looking at.

        Returns:
            the token at the current position
        """
        ret:Token = self.source[self.position]

        return ret

    def _reset(self) -> None:
        """
        Put every instance variable back to its starting value.
        """
        self.source = []
        self.position = 0
        self.ast = AST()
        self.namespace = ""
        self.main_isa = None
        self.isas = {}
        self._depth = 0
        self._blocks = 0
        self._before:list[ASTNode] = []
        self._strings_are_text = False

    def _advance(self) -> None:
        """
        Move on to the next token.
        """
        self.position += 1

    def _describe_current(self) -> str:
        """
        Say what the current token is and where, for an error.

        Returns:
            the token's type, line and column as text
        """
        ret:str = (
            f"{self.current_token.type.name} at " +
            f"line {self.current_token.line}, " +
            f"column {self.current_token.column}"
        )

        return ret

    def _expect(
        self,
        type_:TokenType,
        value:Optional[str]=None,
    ) -> None:
        """
        Eat the current token if it is the one asked for.

        Args:
            type_: the type the current token must have
            value: the value the current token must have, or None to accept
                   any value

        Raises:
            ValueError: when the current token is not the one asked for
        """
        # We are going to try to invalidate this.
        is_correct_token:bool = True

        # Wrong type.
        if (self.current_token.type != type_):
            is_correct_token = False

        # Wrong value.
        if (value is not None):
            if (self.current_token.value != value):
                is_correct_token = False

        if (is_correct_token):
            self._advance()
        else:
            raise ValueError(
                f"Expected symbol of type [{type_.name}] with value " +
                f"[{value}] at {self.current_token.line}:" +
                f"{self.current_token.column}"
            )

    def _take(self, type_:TokenType) -> Token:
        """
        Eat the current token if it is of the type asked for, and give it.

        Args:
            type_: the type the current token must have

        Returns:
            the token eaten

        Raises:
            ValueError: when the current token is of another type
        """
        ret:Token = self.current_token

        # Expecting it is what checks it and moves past it.
        self._expect(type_)

        return ret

    def _read_subscripts(self, base:ASTNode, worked_out:bool) -> ASTNode:
        """
        Read the indexes after a name, as `[3]` or `[row][column]`.

        Args:
            base: the name
            worked_out: whether each index is arithmetic worked out when
                        building (an operand's), and not any expression

        Returns:
            the name, or the subscript of it
        """
        ret:ASTNode = base

        while (self.current_token.type == TokenType.LBRACKET):
            self._advance()

            if (worked_out):
                index:ASTNode = self._read_worked_out()
            else:
                index = self._read_expression()

            self._expect(TokenType.RBRACKET)
            ret = ASTSubscript(ret, index)

            # A field of the element, then perhaps an index of that.
            while (self.current_token.type == TokenType.DOT):
                self._advance()
                member:str = self._take(TokenType.IDENTIFIER).value

                # A call of a method of the element.
                if (
                    (not worked_out) and
                    (self.current_token.type == TokenType.LPAREN)
                ):
                    call:ASTFunctionCall = self._read_call([member])
                    call.annotations[RECEIVER] = ret

                    return call

                ret = ASTMember(ret, member)

        return ret

    def _read_dims(self) -> list[ASTNode|None]:
        """
        Read the lengths that follow a type, as [3][4], or [] for one a list
        gives.

        Returns:
            each length, outermost first, with None for one left empty; none
            when no bracket follows
        """
        ret:list[ASTNode|None] = []

        while (self.current_token.type == TokenType.LBRACKET):
            self._advance()

            if (self.current_token.type == TokenType.RBRACKET):
                ret.append(None)
            else:
                ret.append(self._read_worked_out())

            self._expect(TokenType.RBRACKET)

        return ret

    def _read_list(self, worked_out:bool=True) -> ASTList:
        """
        Read an array written out, as [1, 2, 3] or [[1, 2], [3, 4]].

        Args:
            worked_out: whether each element is arithmetic worked out when
                        building (a constant's), and not any expression

        Returns:
            the list

        Raises:
            ValueError: when it is empty or an element is not a value
        """
        elements:list[ASTNode] = []

        self._expect(TokenType.LBRACKET)

        # A comma may trail, as in Python.
        while (self.current_token.type != TokenType.RBRACKET):
            if (self.current_token.type == TokenType.LBRACKET):
                elements.append(self._read_list(worked_out))
            elif (worked_out):
                elements.append(self._read_worked_out())
            else:
                elements.append(self._read_expression())

            if (self.current_token.type != TokenType.RBRACKET):
                self._expect(TokenType.COMMA)

        self._expect(TokenType.RBRACKET)
        ret:ASTList = ASTList(elements)

        return ret

    def _take_type(self, arrays:bool=True, reference:bool=False) -> str:
        """
        Eat a type's name, and give it, with the lengths of an array after it
        as [3][4], or [] for one a value gives.

        Args:
            arrays: whether lengths may follow (a struct's field reads its
                    own)
            reference: whether it may start with & (a parameter's type may,
                       and is then a reference to the type after it)

        Returns:
            the name, as written

        Raises:
            ValueError: when it is a name that types had before they took a
                        capital
        """
        prefix:str = ""

        if ((reference) and (self.current_token.type == TokenType.AMPERSAND)):
            self._advance()
            prefix = REFERENCE_MARK

        ret:str = self._take(TokenType.IDENTIFIER).value
        found:str|None = spelled_before(ret)

        if (found is not None):
            raise ValueError(f"{ret} is no type, now written {found}")

        # A type of another module is its module's name, a dot, and its own.
        while (self.current_token.type == TokenType.DOT):
            self._advance()
            ret += "." + self._take(TokenType.IDENTIFIER).value

        # A pointer says what it points at, in square brackets, as a name.
        if (
            (ret == POINTER_TYPE) and
            (self.current_token.type == TokenType.LBRACKET) and
            (self.source[self.position + 1].type == TokenType.IDENTIFIER)
        ):
            self._advance()
            inner:str = self._take_type(False)
            self._expect(TokenType.RBRACKET)
            ret = f"{POINTER_TYPE}[{inner}]"

        ret = prefix + ret

        while ((arrays) and (self.current_token.type == TokenType.LBRACKET)):
            self._advance()
            count:str = ""

            if (self.current_token.type == TokenType.NUMBER):
                count = str(self._read_number().value)

            self._expect(TokenType.RBRACKET)
            ret += f"[{count}]"

        return ret

    def _handle_module_doc(self) -> None:
        """
        Read the module's doc comment, which has to be the first thing in
        the file, and be there only once.

        Raises:
            ValueError: when something came before it, or its text could
                        not be kept
        """
        token:Token = self._take(TokenType.DOC)
        first:bool = (
            (self.ast.doc is None) and
            (len(self.ast.imports) == 0) and
            (len(self.ast.constants) == 0) and
            (len(self.ast.structs) == 0) and
            (len(self.ast.body) == 0)
        )

        if (not first):
            raise ValueError(
                "A doc comment on a module has to be the first thing in " +
                f"it (line {token.line})"
            )

        try:
            self.ast.set_doc(token.value[3:-3])
        except ValueError as error:
            raise ValueError(f"{error} (line {token.line})") from error

    def _handle_import(self) -> None:
        """
        Read an import of a module, as import a.b or import a.b as c.

        Raises:
            ValueError: when it is not shaped so
        """
        self._expect(TokenType.IMPORT)
        module:str = ".".join(self._read_dotted())
        alias:str|None = self._read_alias()

        self._end_import()
        self.ast.imports.append(ASTImport(module, alias=alias))

    def _handle_from(self) -> None:
        """
        Read an import of names, as from a.b import c, or from . import c.

        Raises:
            ValueError: when it is not shaped so, or imports every name
        """
        self._expect(TokenType.FROM)
        level:int = 0
        module:str = ""

        while (self.current_token.type == TokenType.DOT):
            level += 1
            self._advance()

        if (self.current_token.type == TokenType.IDENTIFIER):
            module = ".".join(self._read_dotted())

        self._expect(TokenType.IMPORT)

        # The lexer refuses import *, as it refuses every star.
        taken:list[tuple[str, str|None]] = []
        bracketed:bool = (self.current_token.type == TokenType.LPAREN)

        if (bracketed):
            self._advance()

        name:str = self._take(TokenType.IDENTIFIER).value
        taken.append((name, self._read_alias()))

        while (self.current_token.type == TokenType.COMMA):
            self._advance()

            # A bracketed list may end in a comma.
            if (self.current_token.type == TokenType.IDENTIFIER):
                name = self._take(TokenType.IDENTIFIER).value
                taken.append((name, self._read_alias()))

        if (bracketed):
            self._expect(TokenType.RPAREN)

        self._end_import()
        self.ast.imports.append(ASTImport(module, level, taken))

    def _read_alias(self) -> str|None:
        """
        Read what an import renames to, if it says.

        Returns:
            the name after as, or None
        """
        ret:str|None = None

        if (self.current_token.type == TokenType.AS):
            self._advance()
            ret = self._take(TokenType.IDENTIFIER).value

        return ret

    def _end_import(self) -> None:
        """
        Eat the end of an import's line.

        Raises:
            ValueError: when more follows on it
        """
        if (self.current_token.type == TokenType.NEWLINE):
            self._advance()
        elif (self.current_token.type != TokenType.EOF):
            raise ValueError(
                "An import ends its line, found " + self._describe_current()
            )

    def _at_constant(self) -> bool:
        """
        Say whether a constant starts here: a name, then a colon or =.

        Returns:
            True if one does
        """
        ret:bool = False

        # Tokens may be given without an EOF, so the next is looked for.
        if (
            (self.current_token.type == TokenType.IDENTIFIER) and
            (self.position + 1 < len(self.source))
        ):
            ret = (self.source[self.position + 1].type in (
                TokenType.ASSIGN,
                TokenType.COLON,
            ))

        return ret

    def _handle_variable(self) -> None:
        """
        Read a variable of the module, as NAME:type or NAME:type = value.

        Raises:
            ValueError: when it is not shaped so, saying which line
        """
        line:int = self.current_token.line

        try:
            name:str = self._take(TokenType.IDENTIFIER).value

            if (self.current_token.type != TokenType.COLON):
                raise ValueError(
                    f"{name} is a variable, so say its type, as " +
                    f"{name}:UInt8, or mark it @{CONSTANT_WORD}() " +
                    f"if it is a " +
                    "constant"
                )

            self._advance()
            type_, annotated = self._take_annotated_type()
            value:ASTNode|None = None

            if (self.current_token.type == TokenType.ASSIGN):
                self._advance()
                self._strings_are_text = True
                value = (
                    self._read_list()
                    if (self.current_token.type == TokenType.LBRACKET)
                    else self._read_worked_out()
                )
                self._strings_are_text = False

            variable:ASTVariable = ASTVariable(name, type_, value, annotated)

            if (self.current_token.type == TokenType.NEWLINE):
                self._advance()
            elif (self.current_token.type != TokenType.EOF):
                raise ValueError(
                    "A variable ends its line, found " +
                    self._describe_current()
                )
        except (TypeError, ValueError) as error:
            self._strings_are_text = False

            raise ValueError(
                f"{error} (in the variable at line {line})"
            ) from error

        self.ast.variables.append(variable)

    def _handle_constant(self, marked:bool=False) -> None:
        """
        Read a constant, as NAME = value or NAME:type = value.

        Args:
            marked: whether @constant() was written above it

        Raises:
            ValueError: when it is not shaped so, saying which line
        """
        line:int = self.current_token.line
        type_:str|None = None
        annotated:tuple[str, ...] = ()

        # The node checks the name and value, but cannot know of lines.
        try:
            name:str = self._take(TokenType.IDENTIFIER).value

            if (self.current_token.type == TokenType.COLON):
                self._advance()
                type_, annotated = self._take_annotated_type()

            # A label means nothing in a constant, so a string is text.
            self._expect(TokenType.ASSIGN)
            self._strings_are_text = True
            value:ASTNode = (
                self._read_list()
                if (self.current_token.type == TokenType.LBRACKET)
                else self._read_worked_out()
            )
            constant:ASTConstant = ASTConstant(name, value, type_, marked)
            constant.annotated = annotated
            self._strings_are_text = False

            if (self.current_token.type == TokenType.NEWLINE):
                self._advance()
            elif (self.current_token.type != TokenType.EOF):
                raise ValueError(
                    "A constant ends its line, found " +
                    self._describe_current()
                )
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"{error} (in the constant at line {line})"
            ) from error

        self.ast.constants.append(constant)

    def _read_annotate(self, annotated:tuple[str, ...]) -> tuple[str, ...]:
        """
        Read what follows @annotate: its strings in brackets.

        Args:
            annotated: what an earlier one said

        Returns:
            the words

        Raises:
            ValueError: when there was one already, or it names nothing
        """
        if (len(annotated) > 0):
            raise ValueError(
                f"@{ANNOTATE_WORD} is there twice at line " +
                f"{self.current_token.line}: give it every word at once"
            )

        self._expect(TokenType.LPAREN)
        ret:list[str] = [self._read_text()]

        while (self.current_token.type == TokenType.COMMA):
            self._advance()
            ret.append(self._read_text())

        self._expect(TokenType.RPAREN)

        return tuple(ret)

    def _handle_decorated(self) -> None:
        """
        Read decorators, each on its own line, then the definition they are
        of.

        Raises:
            ValueError: when one is not @inline, @env_if(condition) or
                        @size(bytes), is there twice, is not of what follows,
                        or nothing follows
        """
        inline:bool = False
        free_registers:bool = False
        env_if:ASTNode|None = None
        size:ASTNode|None = None
        marked:bool = False
        annotated:tuple[str, ...] = ()
        line:int = self.current_token.line

        while (self.current_token.type == TokenType.AT):
            self._advance()
            word:str = self._take(TokenType.IDENTIFIER).value

            if ((word == INLINE_WORD) and (not inline)):
                inline = True
            elif ((word == FREE_REGISTERS_WORD) and (not free_registers)):
                free_registers = True
            elif ((word == ENV_IF_WORD) and (env_if is None)):
                self._expect(TokenType.LPAREN)
                env_if = self._read_expression()
                self._expect(TokenType.RPAREN)
            elif ((word == CONSTANT_WORD) and (not marked)):
                self._expect(TokenType.LPAREN)
                self._expect(TokenType.RPAREN)
                marked = True
            elif ((word == SIZE_WORD) and (size is None)):
                self._expect(TokenType.LPAREN)
                size = self._read_worked_out()
                self._expect(TokenType.RPAREN)
            elif (word == ANNOTATE_WORD):
                annotated = self._read_annotate(annotated)
            else:
                raise ValueError(
                    f"@{word} at line {line} is no decorator, or is there " +
                    f"twice: they are @{INLINE_WORD}, " +
                    f"@{FREE_REGISTERS_WORD}, " +
                    f"@{ENV_IF_WORD}(condition), @{SIZE_WORD}(bytes), " +
                    f"@{ANNOTATE_WORD}(word) and @{CONSTANT_WORD}()"
                )

            self._expect(TokenType.NEWLINE)
            line = self.current_token.line

        if (marked):
            if (
                (inline) or
                (free_registers) or
                (env_if is not None) or
                (size is not None) or
                (len(annotated) > 0)
            ):
                raise ValueError(
                    f"@{CONSTANT_WORD}() goes alone: it is of an assignment"
                )

            if (not self._at_constant()):
                raise ValueError(
                    f"@{CONSTANT_WORD}() is of an assignment, found " +
                    self._describe_current()
                )

            self._handle_constant(True)
        elif (self.current_token.type in (TokenType.STRUCT, TokenType.CLASS)):
            if ((inline) or (free_registers) or (env_if is not None)):
                raise ValueError(
                    f"@{INLINE_WORD}, @{FREE_REGISTERS_WORD} and " +
                    f"@{ENV_IF_WORD} are of a function, " +
                    f"not the struct at line {self.current_token.line}"
                )

            if (self.current_token.type == TokenType.STRUCT):
                self._refuse_struct()

            self._handle_class(size)
            self.ast.structs[-1].annotated = annotated
        elif (self.current_token.type == TokenType.DEF):
            if (size is not None):
                raise ValueError(
                    f"@{SIZE_WORD} is of a struct, not the function at " +
                    f"line {self.current_token.line}"
                )

            self._handle_def(
                inline, env_if, free_registers=free_registers,
            ).annotated = annotated
        else:
            raise ValueError(
                "A decorator is of a definition, found " +
                self._describe_current()
            )

    def _refuse_struct(self) -> None:
        """
        Refuse the old word for a class.

        Raises:
            ValueError: always, saying which line
        """
        raise ValueError(
            f"struct is now written class (at line {self.current_token.line})"
        )

    def _handle_class(self, size:ASTNode|None=None) -> None:
        """
        Read a class, as class Name(A, B): and its indented fields, static
        constants, methods and static functions, and add it to the tree,
        among the structs.

        Args:
            size: the size its decorators say it comes to, or None

        Raises:
            ValueError: when it is not shaped as expected, saying which line
        """
        self._expect(TokenType.CLASS)
        name_token:Token = self._take(TokenType.IDENTIFIER)
        bases:list[str] = []

        if (self.current_token.type == TokenType.LPAREN):
            self._advance()
            bases.append(self._take_type(False))

            while (self.current_token.type == TokenType.COMMA):
                self._advance()
                bases.append(self._take_type(False))

            self._expect(TokenType.RPAREN)

        try:
            cls:ASTClass = ASTClass(name_token.value, bases, size)
        except ValueError as error:
            raise ValueError(
                f"{error} (in the class at line {name_token.line})"
            ) from error

        cls.annotations[LINE] = name_token.line
        self._expect(TokenType.COLON)
        self._expect(TokenType.NEWLINE)
        indent:str = self._take(TokenType.INDENT).value

        if (self.current_token.type == TokenType.DOC):
            token:Token = self._take(TokenType.DOC)

            try:
                cls.set_doc(token.value[3:-3])
            except ValueError as error:
                raise ValueError(
                    f"{error} (in the doc comment at line {token.line})"
                ) from error

            self._expect(TokenType.NEWLINE)

        while (self.current_token.type not in BLOCK_ENDS):
            if (self._method_ahead()):
                self._read_method(cls)
            else:
                self._read_field(cls)

        self._expect(TokenType.DEDENT, value=indent)
        self.ast.structs.append(cls)

    def _method_ahead(self) -> bool:
        """
        Say whether what is next in a class is a method: a def, maybe after
        decorators.

        Returns:
            whether it is
        """
        index:int = self.position

        # Each decorator is a line of its own, however long.
        while (
            (index < len(self.source)) and
            (self.source[index].type == TokenType.AT)
        ):
            while (
                (index < len(self.source)) and
                (self.source[index].type != TokenType.NEWLINE)
            ):
                index += 1

            index += 1

        ret:bool = (
            (index < len(self.source)) and
            (self.source[index].type == TokenType.DEF)
        )

        return ret

    def _read_method(self, cls:ASTClass) -> None:
        """
        Read a method, or a static function, of a class.

        Args:
            cls: the class it is of

        Raises:
            ValueError: when it is not shaped as expected, or is one the
                        class cannot have
        """
        static:bool = False
        inline:bool = False
        annotated:tuple[str, ...] = ()
        line:int = self.current_token.line

        while (self.current_token.type == TokenType.AT):
            self._advance()
            word:str = self._take(TokenType.IDENTIFIER).value

            if ((word == STATIC_WORD) and (not static)):
                static = True
            elif ((word == INLINE_WORD) and (not inline)):
                inline = True
            elif (word == ANNOTATE_WORD):
                annotated = self._read_annotate(annotated)
            else:
                raise ValueError(
                    f"@{word} at line {line} is no decorator of a method, " +
                    f"or is there twice: they are @{STATIC_WORD}, " +
                    f"@{INLINE_WORD}, and " +
                    f"@{ANNOTATE_WORD}(word)"
                )

            self._expect(TokenType.NEWLINE)
            line = self.current_token.line

        method:ASTFunctionDef = self._handle_def(inline, attach=False)
        method.annotated = annotated

        try:
            cls.add_method(method, static)
        except ValueError as error:
            raise ValueError(
                f"{error} (in the method at line {line})"
            ) from error

    def _read_field(self, struct:ASTClass) -> None:
        """
        Read a field of a struct, with the decorators before it and the doc
        comment after it, and add it.

        Args:
            struct: the struct it is a field of

        Raises:
            ValueError: when it is not shaped as expected, saying which line
        """
        pack_into:str|None = None
        offset:ASTNode|None = None
        reserved:bool = False
        static:bool = False
        line:int = self.current_token.line

        while (self.current_token.type == TokenType.AT):
            self._advance()
            word:str = self._take(TokenType.IDENTIFIER).value

            if ((word == PACK_INTO_WORD) and (pack_into is None)):
                self._expect(TokenType.LPAREN)
                pack_into = self._take(TokenType.IDENTIFIER).value

                if (self.current_token.type == TokenType.COMMA):
                    self._advance()
                    offset = self._read_worked_out()

                self._expect(TokenType.RPAREN)
            elif ((word == RESERVED_WORD) and (not reserved)):
                reserved = True
            elif ((word == STATIC_WORD) and (not static)):
                static = True
            else:
                raise ValueError(
                    f"@{word} at line {line} is no decorator of a field, " +
                    f"or is there twice: they are @{PACK_INTO_WORD}(pad) " +
                    f"or @{PACK_INTO_WORD}(pad, offset), and " +
                    f"@{RESERVED_WORD}, and @{STATIC_WORD} of a constant"
                )

            self._expect(TokenType.NEWLINE)
            line = self.current_token.line

        if (self.current_token.type == TokenType.DOC):
            raise ValueError(
                "A doc comment is the first thing in a struct, or right " +
                f"after a field (line {line})"
            )

        if (static):
            if ((pack_into is not None) or (reserved)):
                raise ValueError(
                    f"@{STATIC_WORD} is of a constant, which is not packed " +
                    f"or reserved (line {line})"
                )

            self._read_static(struct, line)

            return

        if (self._is_static_by_case()):
            raise ValueError(
                f"{self.current_token.value} at line {line} is a constant: " +
                f"what belongs to the struct itself is marked @{STATIC_WORD}"
            )

        name:str = self._take(TokenType.IDENTIFIER).value
        self._expect(TokenType.COLON)
        opened:bool = self._open_annotated()
        type_:str = self._take_type(False)
        length:ASTNode|None = None
        default:ASTNode|None = None

        if (type_ == PAD_TYPE):
            self._expect(TokenType.LPAREN)
            length = self._read_worked_out()
            self._expect(TokenType.RPAREN)

        dims:list[ASTNode|None] = self._read_dims()
        annotated:tuple[str, ...] = self._close_annotated(opened)

        if (self.current_token.type == TokenType.ASSIGN):
            self._advance()

            # A string is text only as the whole value or in a list.
            self._strings_are_text = (self.current_token.type in (
                TokenType.STRING,
                TokenType.LBRACKET,
            ))

            if (self.current_token.type == TokenType.LBRACKET):
                default = self._read_list()
            else:
                default = self._read_worked_out()

            self._strings_are_text = False

        try:
            field:ASTField = ASTField(
                name,
                type_,
                default,
                length,
                pack_into,
                offset,
                reserved,
                dims,
            )
            field.annotated = annotated
            struct.add_field(field)
        except ValueError as error:
            raise ValueError(
                f"{error} (in the field at line {line})"
            ) from error

        field.annotations[LINE] = line
        self._expect(TokenType.NEWLINE)

        if (self.current_token.type == TokenType.DOC):
            token:Token = self._take(TokenType.DOC)

            try:
                field.set_doc(token.value[3:-3])
            except ValueError as error:
                raise ValueError(
                    f"{error} (in the doc comment at line {token.line})"
                ) from error

            self._expect(TokenType.NEWLINE)

    def _is_static_by_case(self) -> bool:
        """
        Say whether the next name is a constant's, where a field is wanted.

        Returns:
            True when the name is in upper case and an = follows it
        """
        ret:bool = False

        if (
            (self.current_token.type == TokenType.IDENTIFIER) and
            (self.current_token.value.isupper()) and
            (self.position + 1 < len(self.source))
        ):
            ret = (
                self.source[self.position + 1].type == TokenType.ASSIGN
            )

        return ret

    def _read_static(self, struct:ASTClass, line:int) -> None:
        """
        Read a static constant of a struct: NAME = value, or NAME:type = value.

        Args:
            struct: the struct it belongs to
            line: the line of its decorators

        Raises:
            ValueError: when it is not shaped as expected, saying which line
        """
        type_:str|None = None
        annotated:tuple[str, ...] = ()

        try:
            name:str = self._take(TokenType.IDENTIFIER).value

            if (self.current_token.type == TokenType.COLON):
                self._advance()
                type_, annotated = self._take_annotated_type()

            self._expect(TokenType.ASSIGN)
            self._strings_are_text = True
            constant:ASTConstant = ASTConstant(
                name,
                (
                    self._read_list()
                    if (self.current_token.type == TokenType.LBRACKET)
                    else self._read_worked_out()
                ),
                type_,
            )
            self._strings_are_text = False
            constant.annotated = annotated
            struct.add_static(constant)
        except (TypeError, ValueError) as error:
            self._strings_are_text = False

            raise ValueError(
                f"{error} (in the static at line {line})"
            ) from error

        constant.annotations[LINE] = line
        self._expect(TokenType.NEWLINE)

    def _handle_def(
        self,
        inline:bool=False,
        env_if:ASTNode|None=None,
        attach:bool=True,
        free_registers:bool=False,
    ) -> ASTFunctionDef:
        """
        Read a function definition and add it to the tree.

        Args:
            inline: whether its decorators say it is inline
            env_if: the condition its decorators say it is kept on, or None
            attach: whether to add it to the tree; a method is read and
                    given to its class instead
            free_registers: whether its decorators say it leaves A, X and Y
                    as it likes

        Returns:
            the definition

        Raises:
            NotImplementedError: on a token the body cannot hold yet
            ValueError: when the definition is not shaped as expected
        """
        # We expect the def to be where we're at, so ingest it.
        self._expect(TokenType.DEF)

        # The name is next, then what it takes and gives.
        name_token:Token = self._take(TokenType.IDENTIFIER)
        name:str = name_token.value
        definition:ASTFunctionDef|None = None

        try:
            parameters:list[ASTParameter] = self._read_parameters()
            result:str|None = None
            result_annotated:tuple[str, ...] = ()

            if (self.current_token.type == TokenType.ARROW):
                self._advance()
                result, result_annotated = self._take_annotated_type()

            # The entry says which processor and namespace, if anything does.
            definition = ASTFunctionDef(
                name,
                namespace=self.namespace,
                isa=self.isas.get(name, self.main_isa),
                parameters=parameters,
                result=result,
                inline=inline,
                env_if=env_if,
                free_registers=free_registers,
            )
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"{error} (in the definition at line {name_token.line})"
            ) from error

        definition.result_annotated = result_annotated
        definition.annotations[LINE] = name_token.line
        self._labels = self._labels_ahead()

        # Read the body, and only then is it known to have nested well.
        for line, statement in self._read_block(definition, True):
            try:
                definition.add_node(statement)
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"{error} (in the statement at line {line})"
                ) from error

        self._labels = set()

        # We finally built this node, so send it out.
        if (attach):
            self.ast.add_node(definition)

        return definition

    def _labels_ahead(self) -> set[str]:
        """
        Find the labels a function declares, from its colon to where its
        body ends, so that a name used before its label is read as one.

        Returns:
            the names after each `label` in the body
        """
        ret:set[str] = set()
        depth:int = 0
        opened:bool = False
        index:int = self.position

        while (index < len(self.source)):
            token:Token = self.source[index]

            if (token.type == TokenType.INDENT):
                depth += 1
                opened = True
            elif (token.type == TokenType.DEDENT):
                depth -= 1
            elif (
                (token.type == TokenType.LABEL) and
                (index + 1 < len(self.source)) and
                (self.source[index + 1].type == TokenType.IDENTIFIER)
            ):
                ret.add(self.source[index + 1].value)
            elif (self._is_table_at(index)):
                # A table in a body is a label too: past "constant", the
                # brackets and the line's end is its name.
                ret.add(self.source[index + 5].value)

            if ((opened) and (depth <= 0)):
                break

            index += 1

        return ret

    def _is_table_at(self, index:int) -> bool:
        """
        Say whether a table of a body starts at a token.

        Args:
            index: the token's place

        Returns:
            True when @constant() and a name are there
        """
        ret:bool = False

        if (index + 5 < len(self.source)):
            ret = (
                (self.source[index].type == TokenType.AT) and
                (self.source[index + 1].value == CONSTANT_WORD) and
                (self.source[index + 5].type == TokenType.IDENTIFIER)
            )

        return ret

    def _read_parameters(self) -> list[ASTParameter]:
        """
        Read a definition's parameters, brackets and all.

        Returns:
            the parameters, in order

        Raises:
            ValueError: when they are not names, each maybe with a type
        """
        ret:list[ASTParameter] = []
        self._expect(TokenType.LPAREN)

        while (self.current_token.type != TokenType.RPAREN):
            name:str = self._take(TokenType.IDENTIFIER).value
            type_:str|None = None
            annotated:tuple[str, ...] = ()

            if (self.current_token.type == TokenType.COLON):
                self._advance()
                type_, annotated = self._take_annotated_type(reference=True)

            parameter:ASTParameter = ASTParameter(name, type_)
            parameter.annotated = annotated
            ret.append(parameter)

            if (self.current_token.type != TokenType.RPAREN):
                self._expect(TokenType.COMMA)

        self._expect(TokenType.RPAREN)

        return ret

    def _read_block(
        self,
        definition:ASTFunctionDef,
        takes_doc:bool=False,
    ) -> list[tuple[int, ASTNode]]:
        """
        Read an indented block from the colon before it.

        Args:
            definition: the function it is in
            takes_doc: whether the block may start with a doc comment,
                       which is then the function's, as the body of a
                       function may and no other block may

        Returns:
            each statement and the line it is on. A "pass" is none.

        Raises:
            NotImplementedError: on a statement a block cannot hold yet
            ValueError: on a statement or block that is not shaped as
                        expected, or blocks nested too deep
        """
        ret:list[tuple[int, ASTNode]] = []

        self._expect(TokenType.COLON)
        self._expect(TokenType.NEWLINE)

        # An indent comes here, and its dedent will have the same value.
        indent:str = self._take(TokenType.INDENT).value

        if ((takes_doc) and (self.current_token.type == TokenType.DOC)):
            token:Token = self._take(TokenType.DOC)

            try:
                definition.set_doc(token.value[3:-3])
            except ValueError as error:
                raise ValueError(
                    f"{error} (in the doc comment at line {token.line})"
                ) from error

            self._expect(TokenType.NEWLINE)

        while (self.current_token.type not in BLOCK_ENDS):
            line:int = self.current_token.line
            statement:ASTNode|None = self._read_any_statement(definition)

            # A for puts its start before itself.
            for earlier in self._before:
                ret.append((line, earlier))

            self._before = []

            if (statement is not None):
                ret.append((line, statement))

        # It has to be the dedent that closes this block.
        self._expect(TokenType.DEDENT, value=indent)

        return ret

    def _read_any_statement(self, definition:ASTFunctionDef) -> ASTNode|None:
        """
        Read whatever statement is next, with any blocks it has.

        Args:
            definition: the function it is in

        Returns:
            the statement, or None for a "pass"

        Raises:
            NotImplementedError: on a statement not in the language yet
            ValueError: on a bad statement, saying which line it is on
        """
        ret:ASTNode|None = None
        line:int = self.current_token.line

        match self.current_token.type:
            case TokenType.IF | TokenType.WHILE | TokenType.DO:
                ret = self._read_compound(definition)
            case TokenType.FOR:
                ret = self._read_for(definition)
            case TokenType.MATCH:
                ret = self._read_match(definition)
            case (
                TokenType.IDENTIFIER |
                TokenType.STAR |
                TokenType.AT |
                TokenType.RETURN |
                TokenType.PASS |
                TokenType.LABEL |
                TokenType.GOTO
            ):
                # The nodes do their own checking and cannot know of lines,
                # so the line is put on their errors here.
                try:
                    ret = self._read_statement(definition)
                except (TypeError, ValueError) as error:
                    raise ValueError(
                        f"{error} (in the statement at line {line})"
                    ) from error
            case TokenType.ELIF | TokenType.ELSE:
                raise ValueError(
                    f"There is no if for {self._describe_current()}"
                )
            case TokenType.CASE:
                raise ValueError(
                    f"There is no match for {self._describe_current()}"
                )
            case TokenType.DOC:
                raise ValueError(
                    "A doc comment has to be the first thing in a " +
                    f"function (line {line})"
                )
            case _:
                raise NotImplementedError(
                    "Not supported in a body yet: " +
                    self._describe_current()
                )

        if (ret is not None):
            ret.annotations[LINE] = line

        return ret

    def _read_compound(self, definition:ASTFunctionDef) -> ASTNode:
        """
        Read an if, a while or a do while, or an if from its elif.

        Args:
            definition: the function it is in

        Returns:
            the statement, its blocks filled

        Raises:
            ValueError: when it is misshapen or nested too deep
        """
        ret:ASTNode|None = None
        word:Token = self.current_token

        if (self._blocks >= DEEPEST_BLOCKS):
            raise ValueError(
                f"Blocks more than {DEEPEST_BLOCKS} deep, counting each " +
                f"elif, at line {word.line}"
            )

        self._advance()

        if (word.type == TokenType.DO):
            self._expect(TokenType.WHILE)

        # Only the line's own errors get its line: a block's have theirs.
        try:
            registers:str|tuple[str, str, ASTNode]|None = None

            registers, is_wrapped = self._read_wrapped_registers()

            if (registers is not None):
                # What is held is its text: it is no expression.
                condition:ASTNode = ASTNumber(1)
            else:
                condition = self._read_expression()
                is_wrapped = (
                    (condition.annotations.get(BRACKETED, False)) or
                    (_is_read_directly(condition))
                )

                _check_wrapped(condition)

            if (not is_wrapped):
                raise ValueError(WRAPPING)

            if (word.type == TokenType.DO):
                ret = ASTDoWhile(condition)
            elif (word.type == TokenType.WHILE):
                ret = ASTWhile(condition)
            else:
                ret = ASTIf(condition)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"{error} (in the statement at line {word.line})"
            ) from error

        ret.annotations[LINE] = word.line
        self._blocks += 1

        for _, statement in self._read_block(definition):
            ret.add_node(statement)

        if (isinstance(ret, ASTIf)):
            if (self.current_token.type == TokenType.ELIF):
                ret.add_otherwise(self._read_compound(definition))
            elif (self.current_token.type == TokenType.ELSE):
                self._advance()

                for _, statement in self._read_block(definition):
                    ret.add_otherwise(statement)
            else:
                # With neither, there is nothing to do otherwise.
                pass

        self._blocks -= 1

        if (isinstance(ret, ASTIf)):
            ret = self._branch_of(ret, registers, word.line)
        elif (type(ret) is ASTWhile):
            ret = self._loop_of(ret, registers)

        return ret

    def _enter_block(self, word:Token) -> None:
        """
        Count one more block of nesting, for a statement that has blocks.

        Args:
            word: the statement's first token

        Raises:
            ValueError: when blocks nest too deep
        """
        if (self._blocks >= DEEPEST_BLOCKS):
            raise ValueError(
                f"Blocks more than {DEEPEST_BLOCKS} deep, counting each " +
                f"elif, at line {word.line}"
            )

        self._blocks += 1

    def _read_going_round(self) -> ASTNode:
        """
        Read the condition of a for or an until, which has to be in
        parentheses of its own.

        Returns:
            the condition

        Raises:
            ValueError: when it is not wrapped
        """
        ret:ASTNode = self._read_expression()
        is_wrapped:bool = (
            (ret.annotations.get(BRACKETED, False)) or
            (_is_read_directly(ret))
        )

        _check_wrapped(ret)

        if (not is_wrapped):
            raise ValueError(WRAPPING)

        return ret

    def _read_step(self, definition:ASTFunctionDef) -> ASTNode:
        """
        Read the start or the step of a for: an assignment or a call, with
        no end of line.

        Args:
            definition: the function it is in

        Returns:
            the statement

        Raises:
            ValueError: when it is neither
        """
        ret:ASTNode|None = self._read_worded_statement(definition)

        if (not isinstance(ret, (ASTAssignment, ASTFunctionCall))):
            raise ValueError(
                "The start and the step of a for are an assignment or a call"
            )

        return ret

    def _read_for(self, definition:ASTFunctionDef) -> ASTNode:
        """
        Read `for (start; condition; step):` and its block, as the start and
        then a while whose block ends in the step.

        Args:
            definition: the function it is in

        Returns:
            the while; its start is held for the block it is in to put first

        Raises:
            ValueError: when it is misshapen or nested too deep
        """
        word:Token = self.current_token
        start:ASTNode|None = None
        step:ASTNode|None = None

        self._enter_block(word)
        self._advance()

        try:
            self._expect(TokenType.LPAREN)

            if (self.current_token.type != TokenType.SEMICOLON):
                start = self._read_step(definition)

            self._expect(TokenType.SEMICOLON)
            condition:ASTNode = self._read_going_round()
            self._expect(TokenType.SEMICOLON)

            if (self.current_token.type != TokenType.RPAREN):
                step = self._read_step(definition)

            self._expect(TokenType.RPAREN)
            ret:ASTWhile = ASTWhile(condition)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"{error} (in the statement at line {word.line})"
            ) from error

        ret.annotations[LINE] = word.line

        for _, statement in self._read_block(definition):
            ret.add_node(statement)

        for part in (start, step):
            if (part is not None):
                part.annotations[LINE] = word.line

        if (step is not None):
            ret.add_node(step)

        self._blocks -= 1

        if (start is not None):
            self._before.append(start)

        return ret

    def _read_case(
        self,
        subject:ASTNode,
        definition:ASTFunctionDef,
    ) -> tuple[ASTNode|None, list[tuple[int, ASTNode]], int]:
        """
        Read one case of a match: `case a, b:` or `case _:`, and its block.

        Args:
            subject: what is matched, which each test is made of a copy of
            definition: the function it is in

        Returns:
            the condition, or None for `_`; the block; the line

        Raises:
            ValueError: when it is misshapen
        """
        line:int = self.current_token.line
        condition:ASTNode|None = None

        self._expect(TokenType.CASE)

        if (
            (self.current_token.type == TokenType.IDENTIFIER) and
            (self.current_token.value == MATCH_ANY)
        ):
            self._advance()
        else:
            while (True):
                test:ASTNode = ASTBinaryOperation(
                    Operator.EQUAL,
                    copy.deepcopy(subject),
                    self._read_expression(),
                )
                condition = (
                    test
                    if (condition is None)
                    else ASTBinaryOperation(Operator.OR, condition, test)
                )

                if (self.current_token.type != TokenType.COMMA):
                    break

                self._advance()

        return condition, self._read_block(definition), line

    def _read_match(self, definition:ASTFunctionDef) -> ASTNode:
        """
        Read `match (subject):` and its cases, as an if with an elif for
        each case, tried in order, the first that holds done alone. The
        case `_` is the else, and is last.

        Args:
            definition: the function it is in

        Returns:
            the if

        Raises:
            ValueError: when it is misshapen or nested too deep
        """
        word:Token = self.current_token
        cases:list[tuple[ASTNode, list[tuple[int, ASTNode]], int]] = []
        otherwise:list[tuple[int, ASTNode]] = []
        has_default:bool = False

        self._enter_block(word)
        self._advance()

        try:
            subject:ASTNode = self._read_going_round()

            if (isinstance(subject, ASTFunctionCall)):
                raise ValueError(
                    "A match is on a name, an element or a field, as it is " +
                    "tested again for each case: give a call's result to a " +
                    "variable first"
                )

            self._expect(TokenType.COLON)
            self._expect(TokenType.NEWLINE)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"{error} (in the statement at line {word.line})"
            ) from error

        indent:str = self._take(TokenType.INDENT).value

        while (self.current_token.type == TokenType.CASE):
            if (has_default):
                raise ValueError(
                    f"The case _ is last, at line {self.current_token.line}"
                )

            test, block, line = self._read_case(subject, definition)

            if (test is None):
                has_default = True
                otherwise = block
            else:
                cases.append((test, block, line))

        self._expect(TokenType.DEDENT, value=indent)
        self._blocks -= 1

        if (len(cases) == 0):
            raise ValueError(
                f"A match has a case before any case _ (line {word.line})"
            )

        return self._chain_of(cases, otherwise)

    def _chain_of(
        self,
        cases:list[tuple[ASTNode, list[tuple[int, ASTNode]], int]],
        otherwise:list[tuple[int, ASTNode]],
    ) -> ASTIf:
        """
        Make the if and elifs of the cases of a match.

        Args:
            cases: each case's condition, block and line
            otherwise: the block of the case _, which may be empty

        Returns:
            the if
        """
        rest:list[ASTNode] = [statement for _, statement in otherwise]
        ret:ASTIf|None = None

        for condition, block, line in reversed(cases):
            ret = ASTIf(condition)
            ret.annotations[LINE] = line

            for _, statement in block:
                ret.add_node(statement)

            for statement in rest:
                ret.add_otherwise(statement)

            rest = [ret]

        return ret

    def _loop_of(
        self,
        node:ASTWhile,
        registers:str|tuple[str, str, ASTNode]|None,
    ) -> ASTNode:
        """
        Make a loop of a while that is one: its condition is flags, two
        registers or a register compared, and not an expression.

        Args:
            node: the while, its block read
            registers: its condition where it is of a register, or None

        Returns:
            the loop, or the while as it was
        """
        ret:ASTNode = node
        label:ASTLabelReference = ASTLabelReference(ASTLoop.TARGET)
        test:ASTNode|None = None

        if (isinstance(registers, tuple)):
            test = ASTCompareBranch(*registers, label)
        else:
            condition:str|None = registers or _machine_condition(
                node.condition,
            )

            if (condition is not None):
                test = ASTBranch(condition, label)

        if (test is not None):
            ret = ASTLoop(test)
            ret.annotations.update(node.annotations)

            for statement in node.body:
                ret.add_node(statement)

        return ret

    def _compare_branch_of(
        self,
        node:ASTIf,
        compared:tuple[str, str, ASTNode],
        line:int,
    ) -> ASTNode:
        """
        Make a compare and branch of an if on a register and an operand.

        Args:
            node: the if
            compared: the register, how it compares and the operand
            line: the line it is on

        Returns:
            the compare and branch

        Raises:
            ValueError: when the if holds more than a goto
        """
        if (not (
            (len(node.body) == 1) and
            (isinstance(node.body[0], ASTGoto)) and
            (len(node.otherwise) == 0)
        )):
            raise ValueError(
                "A compare and branch holds only a goto, and has no else " +
                f"(in the statement at line {line})"
            )

        ret:ASTNode = ASTCompareBranch(*compared, node.body[0].target)
        ret.annotations.update(node.annotations)

        return ret

    def _read_wrapped_registers(
        self,
    ) -> tuple[str|tuple[str, str, ASTNode]|None, bool]:
        """
        Read a condition of a register, with any parentheses round it.

        Returns:
            what _read_register_condition gives, and whether it was in
            parentheses
        """
        start:int = self.position
        is_wrapped:bool = (self.current_token.type == TokenType.LPAREN)

        if (is_wrapped):
            self._advance()

        ret:str|tuple[str, str, ASTNode]|None = self._read_register_condition()

        if ((is_wrapped) and (ret is not None)):
            self._expect(TokenType.RPAREN)
        elif (is_wrapped):
            # The parenthesis opens an expression.
            self.position = start
        else:
            # There is nothing to close.
            pass

        return (ret, is_wrapped)

    def _read_register_condition(
        self,
    ) -> str|tuple[str, str, ASTNode]|None:
        """
        Read a condition of a register, if one is next: two registers
        equal, `reg.a == reg.b`, or a register compared with an operand,
        `reg.a >= imm8(5)`. Registers are not portable values, so it is not
        read as an expression.

        Returns:
            the condition's text for two registers, the register, how it
            compares and the operand for a compare, or None with nothing
            read
        """
        ret:str|tuple[str, str, ASTNode]|None = None
        start:int = self.position
        words:list[str]|None = None

        try:
            if (
                (self.current_token.type == TokenType.IDENTIFIER) and
                (self.current_token.value == REGISTER_ROOT)
            ):
                words = self._read_dotted()
        except ValueError:
            words = None

        if ((words is not None) and (len(words) == 2)):
            sign:str = self.current_token.value

            if (sign in ASTCompareBranch.OPERATORS):
                self._advance()
                other:list[str] = []

                if (
                    (self.current_token.type == TokenType.IDENTIFIER) and
                    (self.current_token.value == REGISTER_ROOT) and
                    (sign in ("==", "!="))
                ):
                    other = self._read_dotted()
                    if (len(other) == 2):
                        ret = (
                            f"{REGISTER_ROOT}.{words[1]} {sign} " +
                            f"{REGISTER_ROOT}.{other[1]}"
                        )
                elif (
                    (self.current_token.type == TokenType.IDENTIFIER) and
                    (self.current_token.value != REGISTER_ROOT)
                ):
                    ret = (words[1], sign, self._read_value())

        if (ret is None):
            self.position = start

        return ret

    def _branch_of(
        self,
        node:ASTIf,
        registers:str|tuple[str, str, ASTNode]|None,
        line:int,
    ) -> ASTNode:
        """
        Make a branch or a compare and branch of an if that is one.

        Args:
            node: the if
            registers: its condition where it is of a register, or None
            line: the line it is on

        Returns:
            the branch, or the if as it was

        Raises:
            ValueError: when a condition of a register holds more than a goto
        """
        if (isinstance(registers, tuple)):
            ret:ASTNode = self._compare_branch_of(node, registers, line)
        else:
            ret = self._flag_branch_of(node, registers, line)

        return ret

    def _flag_branch_of(
        self,
        node:ASTIf,
        registers:str|None,
        line:int,
    ) -> ASTNode:
        """
        Make a branch of an if that is one: a condition of flags or
        registers, holding only a goto, with nothing otherwise.

        Args:
            node: the if
            registers: its condition's text where it is of registers, which
                       can be nothing else, or None
            line: the line it is on

        Returns:
            a branch, or the if as it was

        Raises:
            ValueError: when a condition of registers holds more than a goto
        """
        ret:ASTNode = node

        condition:str|None = registers or _machine_condition(node.condition)

        if (
            (registers is not None) and
            (not (
                (len(node.body) == 1) and
                (isinstance(node.body[0], ASTGoto)) and
                (len(node.otherwise) == 0)
            ))
        ):
            raise ValueError(
                "A branch on registers holds only a goto, and has no " +
                f"else (in the statement at line {line})"
            )

        if (
            (condition is not None) and
            (len(node.body) == 1) and
            (isinstance(node.body[0], ASTGoto)) and
            (len(node.otherwise) == 0)
        ):
            ret = ASTBranch(condition, node.body[0].target)
            ret.annotations.update(node.annotations)

        return ret

    def _read_statement(self, definition:ASTFunctionDef) -> ASTNode|None:
        """
        Read a statement that is one line, and the end of that line.

        Args:
            definition: the function it is in

        Returns:
            the statement's node, or None for a "pass"

        Raises:
            ValueError: when it is not shaped as any
        """
        ret:ASTNode|None = None
        first:Token = self.current_token

        match first.type:
            case TokenType.PASS:
                self._advance()
            case TokenType.RETURN:
                self._advance()
                ret = self._read_return()
            case TokenType.LABEL:
                self._advance()
                ret = ASTLabel(self._take(TokenType.IDENTIFIER).value)
            case TokenType.GOTO:
                self._advance()
                ret = ASTGoto(ASTLabelReference(
                    self._take(TokenType.IDENTIFIER).value,
                ))
            case TokenType.STAR:
                ret = self._read_starred_statement()
            case TokenType.AT:
                ret = self._read_table()
            case _:
                ret = (
                    self._read_declaration()
                    if (self._at_declaration())
                    else self._read_worded_statement(definition)
                )

        # A statement ends its line, which a table has done for itself.
        if (first.type != TokenType.AT):
            self._expect(TokenType.NEWLINE)

        return ret

    def _open_annotated(self) -> bool:
        """
        Eat "Annotated(" where it is next.

        Returns:
            True when it was
        """
        ret:bool = (
            (self.current_token.value == ANNOTATED_WORD) and
            (self.position + 1 < len(self.source)) and
            (self.source[self.position + 1].type == TokenType.LPAREN)
        )

        if (ret):
            self._advance()
            self._advance()

        return ret

    def _close_annotated(self, opened:bool) -> tuple[str, ...]:
        """
        Eat what follows the type in an Annotated: the words and the bracket.

        Args:
            opened: whether there was an Annotated

        Returns:
            the words, or none where there was none

        Raises:
            ValueError: when an Annotated names no annotation
        """
        ret:list[str] = []

        if (opened):
            while (self.current_token.type == TokenType.COMMA):
                self._advance()
                ret.append(self._read_text())

            self._expect(TokenType.RPAREN)

            if (len(ret) == 0):
                raise ValueError(
                    f"{ANNOTATED_WORD} takes a type and then what is said " +
                    "of it"
                )

        return tuple(ret)

    def _take_annotated_type(
        self,
        reference:bool=False,
    ) -> tuple[str, tuple[str, ...]]:
        """
        Eat a type, which may be Annotated(type, word, ...).

        Args:
            reference: whether it may start with &

        Returns:
            the type, and the words of its annotations
        """
        opened:bool = self._open_annotated()
        type_:str = self._take_type(reference=reference)
        ret:tuple[str, tuple[str, ...]] = (
            type_,
            self._close_annotated(opened),
        )

        return ret

    def _at_declaration(self) -> bool:
        """
        Say whether a line declares a variable and gives it nothing: a name,
        a colon and a type, with no =.

        Returns:
            True when it does
        """
        ret:bool = (
            (self.current_token.type == TokenType.IDENTIFIER) and
            (self.position + 1 < len(self.source)) and
            (self.source[self.position + 1].type == TokenType.COLON)
        )
        index:int = self.position

        while ((ret) and (index < len(self.source))):
            kind:TokenType = self.source[index].type

            if (kind == TokenType.ASSIGN):
                ret = False
            elif (kind in (TokenType.NEWLINE, TokenType.EOF)):
                break

            index += 1

        return ret

    def _read_declaration(self) -> ASTVariable:
        """
        Read a variable declared in a body, NAME:type.

        Returns:
            the variable
        """
        name:str = self._take(TokenType.IDENTIFIER).value
        self._expect(TokenType.COLON)
        type_, annotated = self._take_annotated_type()
        ret:ASTVariable = ASTVariable(name, type_, annotated=annotated)

        return ret

    def _read_table(self) -> ASTConstant:
        """
        Read a constant in a function's body, which is data there: the
        @constant() line, then NAME:type = value.

        Returns:
            the constant

        Raises:
            ValueError: when it is not that
        """
        self._expect(TokenType.AT)

        if (self._take(TokenType.IDENTIFIER).value != CONSTANT_WORD):
            raise ValueError(
                f"Only @{CONSTANT_WORD}() marks a statement of a body"
            )

        self._expect(TokenType.LPAREN)
        self._expect(TokenType.RPAREN)
        self._expect(TokenType.NEWLINE)

        # It is read as a module's is, and then is the body's.
        self._handle_constant(True)
        ret:ASTConstant = self.ast.constants.pop()

        return ret

    def _read_starred_statement(self) -> ASTAssignment:
        """
        Read an assignment to what a pointer points at, `*p = value`.

        Returns:
            the assignment

        Raises:
            ValueError: when it is no assignment
        """
        self._expect(TokenType.STAR)
        target:ASTFunctionCall = ASTFunctionCall(
            ASTReference(STAR_WORD),
            [self._read_primary()],
        )
        self._expect(TokenType.ASSIGN)

        ret:ASTAssignment = ASTAssignment(target, self._read_expression())

        return ret

    def _read_return(self) -> ASTReturn:
        """
        Read what is after a "return".

        Returns:
            the return

        Raises:
            ValueError: when what is there is no expression
        """
        value:ASTNode|None = None

        if (self.current_token.type != TokenType.NEWLINE):
            value = self._read_given()

        ret:ASTReturn = ASTReturn(value)

        return ret

    def _read_worded_statement(self, definition:ASTFunctionDef) -> ASTNode:
        """
        Read a statement that starts with a name.

        Args:
            definition: the function it is in

        Returns:
            an instruction, label, data, assignment or call

        Raises:
            ValueError: when it is not shaped as one of those
        """
        ret:ASTNode|None = None

        # The first words say which it is, and what follows them.
        words:list[str] = self._read_dotted()
        following:TokenType = self.current_token.type

        if (words[0] == ASM_ROOT):
            ret = self._read_instruction(words, definition)
        elif (
            (words[0] == REGISTER_ROOT) and
            (len(words) == 2) and
            (following == TokenType.ASSIGN)
        ):
            ret = self._read_register_operation(words[1])
        elif (following in (
            TokenType.ASSIGN,
            TokenType.COLON,
            TokenType.LBRACKET,
        )):
            ret = self._read_assignment(words)
        elif (words == [DATA_WORD]):
            ret = self._read_data()
        else:
            ret = self._read_call(words)

        return ret

    def _read_register_operation(self, register:str) -> ASTRegisterOperation:
        """
        Read a register set to another worked on by an operand, from its
        `=`: `reg.a = reg.a + 5`, or `reg.t0 = reg.t1 + reg.t2`. Where the
        processor's instruction works on the register itself, it is on both
        sides.

        Args:
            register: the register assigned to

        Returns:
            the operation

        Raises:
            ValueError: when it is not shaped so
        """
        self._expect(TokenType.ASSIGN)
        again:list[str] = []

        if (
            (self.current_token.type == TokenType.IDENTIFIER) and
            (self.current_token.value == REGISTER_ROOT)
        ):
            again = self._read_dotted()

        if ((len(again) != 2) or (again[0] != REGISTER_ROOT)):
            raise ValueError(
                f"A register is worked on as {REGISTER_ROOT}.{register} = " +
                f"{REGISTER_ROOT}.another + an operand"
            )

        operator:str = self.current_token.value

        if (operator not in ASTRegisterOperation.OPERATORS):
            raise ValueError(
                f"A register is worked on with " +
                ", ".join(ASTRegisterOperation.OPERATORS) +
                f", not {self._describe_current()}"
            )

        self._advance()
        ret:ASTRegisterOperation = ASTRegisterOperation(
            register,
            operator,
            self._read_value(),
            again[1],
        )

        return ret

    def _read_assignment(
        self,
        words:list[str],
    ) -> ASTAssignment|ASTFunctionCall:
        """
        Read an assignment from after its target.

        Args:
            words: the dotted words assigned to

        Returns:
            the assignment, or when it is a method of an element that is
            called, the call

        Raises:
            ValueError: when it is misshapen
        """
        type_:str|None = None
        annotated:tuple[str, ...] = ()
        target:ASTNode = ASTReference(".".join(words))

        # A colon declares a local, and brackets give an element.
        if (self.current_token.type == TokenType.COLON):
            self._advance()
            type_, annotated = self._take_annotated_type()
        elif (self.current_token.type == TokenType.LBRACKET):
            target = self._read_subscripts(target, False)

            if (isinstance(target, ASTFunctionCall)):
                return target

        self._expect(TokenType.ASSIGN)

        ret:ASTAssignment = ASTAssignment(
            target,
            self._read_assigned(),
            type_,
        )
        ret.annotated = annotated

        return ret

    def _read_assigned(self) -> ASTNode:
        """
        Read what is assigned: an expression, or text or a list with text in
        it, for an array of a charset.

        Returns:
            the value

        Raises:
            ValueError: when it is none of those
        """
        ret:ASTNode|None = None
        before:bool = self._strings_are_text

        if (self.current_token.type == TokenType.STRING):
            ret = ASTText(self._read_text())
        else:
            self._strings_are_text = (
                before or (self.current_token.type == TokenType.LBRACKET)
            )
            ret = self._read_expression()
            self._strings_are_text = before

        return ret

    def _read_given(self) -> ASTNode:
        """
        Read what is given to a call or given back: an expression, or text
        as the whole of it, for a Char.

        Returns:
            the value

        Raises:
            ValueError: when it is neither
        """
        ret:ASTNode|None = None

        if (self.current_token.type == TokenType.STRING):
            ret = ASTText(self._read_text())
        else:
            ret = self._read_expression()

        return ret

    def _read_instruction(
        self,
        words:list[str],
        definition:ASTFunctionDef,
    ) -> ASTInstruction:
        """
        Read an instruction from after its name.

        Args:
            words: the dotted words that named it
            definition: the function it is in

        Returns:
            the instruction

        Raises:
            ValueError: when it is misshapen or there is no isa
        """
        # It is asm, a dot and a mnemonic, and "asm" has to mean something.
        if ((len(words) != 2) or (definition.entry_isa is None)):
            raise ValueError(
                f"An instruction is {ASM_ROOT}.mnemonic(...), in a function " +
                "that has an isa"
            )

        # A keyword was given an underscore to make it a name.
        mnemonic:str = words[1]

        if (
            (mnemonic.endswith("_")) and
            (not lexer.is_name(mnemonic[:-1]))
        ):
            mnemonic = mnemonic[:-1]

        # Everything in its brackets is an operand.
        ret:ASTInstruction = ASTInstruction(
            definition.entry_isa,
            mnemonic,
            self._read_arguments(),
        )

        return ret

    def _read_data(self) -> ASTData:
        """
        Read data from after its word: a format, a length, then values or
        a source range.

        Returns:
            the data

        Raises:
            ValueError: when it is not shaped like that
        """
        # The format and length always come first.
        self._expect(TokenType.LPAREN)
        format_:str = self._read_text()
        self._expect(TokenType.COMMA)
        length:int = self._read_number().value
        self._expect(TokenType.COMMA)

        # What follows is written values, or the one range. In a format of
        # text, a string is text, not a label.
        # A capital makes the format a charset's name, whose text is bytes.
        self._strings_are_text = (
            (format_ in TEXT_FORMATS) or (format_[:1].isupper())
        )
        values:list[ASTNode] = self._read_to_close()
        self._strings_are_text = False
        source:tuple[int, int]|None = None

        if ((len(values) == 1) and (isinstance(values[0], ASTOperand))):
            source = self._range_of(values[0])
            values = []

        ret:ASTData = ASTData(format_, length, values=values, source=source)

        return ret

    def _range_of(self, operand:ASTOperand) -> tuple[int, int]:
        """
        Take the range out of what was read as "source(start, end)".

        Args:
            operand: what was read

        Returns:
            the start and the exclusive end

        Raises:
            ValueError: when it is anything else
        """
        # Two numbers under that word, and nothing more.
        is_range:bool = (
            (operand.kind == SOURCE_WORD) and
            (operand.width is None) and
            (len(operand.values) == 2)
        )

        for value in operand.values:
            if (not isinstance(value, ASTNumber)):
                is_range = False

        if (not is_range):
            raise ValueError(
                f"Expected {SOURCE_WORD}(start, end), with two numbers"
            )

        ret:tuple[int, int] = (
            operand.values[0].value,
            operand.values[1].value,
        )

        return ret

    def _read_call(self, words:list[str]) -> ASTFunctionCall:
        """
        Read a portable call from after its name.

        Args:
            words: the dotted words that named it

        Returns:
            the call

        Raises:
            ValueError: when the name cannot be called, or an argument is
                        no expression
        """
        # Check the name first, as a bad one is wrong whatever follows it.
        name:str = ".".join(words)
        found:str|None = spelled_before(name)

        if (name == OLD_POINTER_WORD):
            name = POINTER_WORD

        if (found is not None):
            raise ValueError(f"{name} is now written {found}")

        if (name == REFERENCE_WORD):
            raise ValueError(f"{name!r} cannot be called: write & before a name")

        reference:ASTReference = ASTReference(name)
        arguments:list[ASTNode] = []
        type_:str|None = None

        self._expect(TokenType.LPAREN)

        # A capital is a charset's name, and what is in its brackets is
        # text to look up.
        before:bool = self._strings_are_text
        self._strings_are_text = (before or name[:1].isupper())

        # A load or store says its type first, raw, then the rest.
        if (name in ACCESS_WORDS):
            type_ = self._take_type()

            if (self.current_token.type != TokenType.RPAREN):
                self._expect(TokenType.COMMA)

        # A comma may trail, as in Python.
        while (self.current_token.type != TokenType.RPAREN):
            arguments.append(self._read_given())

            if (self.current_token.type != TokenType.RPAREN):
                self._expect(TokenType.COMMA)

        self._strings_are_text = before
        self._expect(TokenType.RPAREN)
        ret:ASTFunctionCall = ASTFunctionCall(reference, arguments, type_)

        return ret

    def _read_expression(self, loosest:int=0) -> ASTNode:
        """
        Read an expression, by how tightly each operator binds.

        Args:
            loosest: the loosest operator that is still part of it

        Returns:
            the expression

        Raises:
            ValueError: when it is none, chains comparisons or nests too
                        deep
        """
        # This is all that recurses, so here is where depth is counted.
        self._depth += 1

        if (self._depth > DEEPEST_EXPRESSION + 1):
            raise ValueError(
                f"An expression more than {DEEPEST_EXPRESSION} deep"
            )

        ret:ASTNode = self._read_prefixed(loosest)
        operator:Operator|None = self._operator_between(loosest)

        while (operator is not None):
            self._advance()
            binding:int = BINARY_BINDING[operator]
            right:ASTNode

            if (
                (operator in COMPARISONS) and
                (self.current_token.type == TokenType.STRING)
            ):
                right = ASTText(self._read_text())
            else:
                right = self._read_expression(binding + 1)

            ret = ASTBinaryOperation(operator, ret, right)

            following:Operator|None = self._operator_between(loosest)

            # Python would read a chain as two joined by "and".
            if ((operator in COMPARISONS) and (following in COMPARISONS)):
                raise ValueError(
                    "Comparisons do not chain: join two with and"
                )

            operator = following

        self._depth -= 1

        return ret

    def _operator_between(self, loosest:int) -> Operator|None:
        """
        Find the operator that carries an expression on, if one does.

        Args:
            loosest: the loosest that is still part of it

        Returns:
            the operator, or None
        """
        ret:Operator|None = None

        # A string's value keeps its quotes, so it never looks like one.
        found:Operator|None = BINARY_OPERATOR.get(self.current_token.value)

        if (found is not None):
            if (BINARY_BINDING[found] >= loosest):
                ret = found

        return ret

    def _read_prefixed(self, loosest:int) -> ASTNode:
        """
        Read a value and whatever operators are before it.

        Args:
            loosest: the loosest operator that may be here

        Returns:
            the expression

        Raises:
            ValueError: when it is none, or a "not" is where Python has none
        """
        ret:ASTNode|None = None
        token:Token = self.current_token
        operator:Operator|None = UNARY_OPERATOR.get(token.value)

        if (token.type == TokenType.STAR):
            # Before a value it is no operator: it points at it, or follows
            # a pointer, as the type of what comes after says.
            self._advance()
            ret = ASTFunctionCall(
                ASTReference(STAR_WORD),
                [self._read_primary()],
            )
        elif (token.type == TokenType.AMPERSAND):
            # Before a value it is no operator: it gives the variable itself.
            self._advance()
            operand:ASTNode

            # What a pointer points at is a place, and is given by
            # reference as any is.
            if (self.current_token.type == TokenType.STAR):
                self._advance()
                operand = ASTFunctionCall(
                    ASTReference(STAR_WORD),
                    [self._read_primary()],
                )
            else:
                operand = self._read_primary()

            ret = ASTFunctionCall(ASTReference(REFERENCE_WORD), [operand])
        elif (operator is None):
            ret = self._read_primary()
        elif (
            (token.type == TokenType.MINUS) and
            (self.source[self.position + 1].type == TokenType.NUMBER)
        ):
            # A minus straight before a number is the number's sign.
            ret = self._read_number()
        else:
            binding:int = UNARY_BINDING[operator]

            if ((operator == Operator.NOT) and (loosest > binding)):
                raise ValueError("A not here needs brackets round it")

            self._advance()
            ret = ASTUnaryOperation(operator, self._read_expression(binding))

        return ret

    def _read_primary(self) -> ASTNode:
        """
        Read a number, a name, a call or what is in brackets.

        Returns:
            the expression

        Raises:
            ValueError: when it is none of those
        """
        ret:ASTNode|None = None

        match self.current_token.type:
            case TokenType.NUMBER:
                ret = self._read_number()
            case TokenType.TRUE | TokenType.FALSE:
                ret = self._read_truth()
            case TokenType.STRING if (self._strings_are_text):
                ret = ASTText(self._read_text())
            case TokenType.DECIMAL:
                # What it is for is known when the types are.
                ret = self._read_decimal()
            case TokenType.LBRACKET:
                ret = self._read_list(False)
            case TokenType.LPAREN:
                self._advance()
                ret = self._read_expression()
                self._expect(TokenType.RPAREN)
                ret.annotations[BRACKETED] = True
            case TokenType.IDENTIFIER:
                words:list[str] = self._read_dotted()

                if (self.current_token.type == TokenType.LPAREN):
                    ret = self._read_call(words)
                else:
                    ret = self._read_subscripts(
                        ASTReference(".".join(words)),
                        False,
                    )
            case _:
                raise ValueError(
                    f"Expected a value, found {self._describe_current()}"
                )

        return ret

    def _read_arguments(self) -> list[ASTNode]:
        """
        Read values in brackets.

        Returns:
            the values, in order

        Raises:
            ValueError: when they are not values with commas between
        """
        # The bracket, then everything up to its partner.
        self._expect(TokenType.LPAREN)
        ret:list[ASTNode] = self._read_to_close()

        return ret

    def _read_to_close(self) -> list[ASTNode]:
        """
        Read values up to and over the bracket that closes them.

        Returns:
            the values, in order

        Raises:
            ValueError: when they are not values with commas between
        """
        ret:list[ASTNode] = []

        # A comma may trail, as in Python.
        while (self.current_token.type != TokenType.RPAREN):
            ret.append(self._read_worked_out())

            if (self.current_token.type != TokenType.RPAREN):
                self._expect(TokenType.COMMA)

        self._expect(TokenType.RPAREN)

        return ret

    def _read_worked_out(self, loosest:int=0) -> ASTNode:
        """
        Read a value that may be arithmetic, worked out when building.

        Args:
            loosest: the loosest operator that is still part of it

        Returns:
            the value, or the arithmetic of values

        Raises:
            ValueError: when it is none, or is too deep
        """
        ret:ASTNode = self._read_inverted()
        operator:Operator|None = self._arithmetic_between(loosest)

        while (operator is not None):
            self._advance()
            ret = self._summed(
                operator,
                ret,
                self._read_worked_out(BINARY_BINDING[operator] + 1),
            )
            operator = self._arithmetic_between(loosest)

        return ret

    def _read_inverted(self) -> ASTNode:
        """
        Read one value of arithmetic, with a ~ or - before it or brackets
        about it.

        Returns:
            the value

        Raises:
            ValueError: when there are too many ~ in a row
        """
        ret:ASTNode|None = None

        # A minus before a number is its sign, and before anything else
        # takes it away from nothing.
        operator:Operator|None = None

        if (self.current_token.value == Operator.INVERT.value):
            operator = Operator.INVERT
        elif (
            (self.current_token.type == TokenType.MINUS) and
            (self.source[self.position + 1].type not in (
                TokenType.NUMBER,
                TokenType.DECIMAL,
            ))
        ):
            operator = Operator.SUBTRACT

        # Brackets are as deep as the lexer lets them be, but ~ is not.
        if (operator is not None):
            self._depth += 1

            if (self._depth > DEEPEST_EXPRESSION + 1):
                raise ValueError(
                    f"An expression more than {DEEPEST_EXPRESSION} deep"
                )

            self._advance()
            ret = ASTUnaryOperation(operator, self._read_inverted())
            self._depth -= 1
        elif (self.current_token.type == TokenType.LPAREN):
            self._advance()
            ret = self._read_worked_out()
            self._expect(TokenType.RPAREN)
        else:
            ret = self._read_value()

        return ret

    def _summed(
        self,
        operator:Operator,
        left:ASTNode,
        right:ASTNode,
    ) -> ASTNode:
        """
        Join two values by an operator, as a reference's addend if it is one.

        A name and one number added or taken away is the reference's own
        addend, as the tree has always held it; anything else is arithmetic.

        Args:
            operator: the operator
            left: the value before it
            right: the value after it

        Returns:
            the reference with its addend, or the arithmetic
        """
        ret:ASTNode = ASTBinaryOperation(operator, left, right)
        is_addend:bool = (
            (operator in (Operator.ADD, Operator.SUBTRACT)) and
            (isinstance(left, ASTReference)) and
            (isinstance(right, ASTNumber))
        )

        if (is_addend):
            is_addend = (
                (left.part == Part.ALL) and
                (left.addend == 0) and
                (right.value >= 0)
            )

        # Keep how the number was written, for printing.
        if (is_addend):
            left.addend = right.value

            if (operator == Operator.SUBTRACT):
                left.addend = -right.value

            if (SPELLING in right.annotations):
                left.annotations[SPELLING] = right.annotations[SPELLING]

            ret = left

        return ret

    def _arithmetic_between(self, loosest:int) -> Operator|None:
        """
        Find the operator that carries a value's arithmetic on, if one does.

        Args:
            loosest: the loosest that is still part of it

        Returns:
            the operator, or None
        """
        ret:Operator|None = None
        found:Operator|None = BINARY_OPERATOR.get(self.current_token.value)

        if ((found in ARITHMETIC) and (BINARY_BINDING[found] >= loosest)):
            ret = found

        return ret

    def _read_value(self) -> ASTNode:
        """
        Read one value: a number, register, reference or operand.

        Returns:
            the value's node

        Raises:
            ValueError: when what is there is none of those
        """
        ret:ASTNode|None = None

        # The first token says which.
        match self.current_token.type:
            case TokenType.MINUS if (
                self.source[self.position + 1].type == TokenType.DECIMAL
            ):
                ret = self._read_decimal()
            case TokenType.DECIMAL:
                ret = self._read_decimal()
            case TokenType.NUMBER | TokenType.MINUS:
                ret = self._read_number()
            case TokenType.TRUE | TokenType.FALSE:
                ret = self._read_truth()
            case TokenType.STRING if (self._strings_are_text):
                ret = ASTText(self._read_text())
            case TokenType.STRING:
                raise ValueError(
                    "A label is written as its name, with no quotes: " +
                    f"{self.current_token.value}"
                )
            case TokenType.IDENTIFIER:
                ret = self._read_named_value()
            case _:
                raise ValueError(
                    f"Expected a value, found {self._describe_current()}"
                )

        return ret

    def _read_named_value(self) -> ASTNode:
        """
        Read a value that starts with a name.

        Returns:
            a register, reference or operand

        Raises:
            ValueError: when the name is not shaped as any of them
        """
        ret:ASTNode|None = None
        words:list[str] = self._read_dotted()

        # Brackets make it a kind or a part, "reg" a register.
        if (self.current_token.type == TokenType.LPAREN):
            if (len(words) != 1):
                raise ValueError(
                    f"An operand's kind is one word, not {'.'.join(words)}"
                )

            # A capital is a charset's name, and what is in its brackets is
            # text to look up.
            before:bool = self._strings_are_text
            self._strings_are_text = (before or words[0][:1].isupper())

            try:
                ret = self._read_worded(words[0])
            finally:
                self._strings_are_text = before
        elif (words[0] == REGISTER_ROOT):
            if (len(words) != 2):
                raise ValueError(f"A register is {REGISTER_ROOT}.name")

            ret = ASTRegister(words[1])
        elif ((len(words) == 1) and (words[0] in self._labels)):
            ret = ASTLabelReference(words[0])
        else:
            ret = self._read_subscripts(ASTReference(".".join(words)), True)

        return ret

    def _read_worded(self, word:str) -> ASTNode:
        """
        Read a value written as a word and brackets.

        Args:
            word: the word

        Returns:
            a part of a reference, or an operand of that kind

        Raises:
            ValueError: when a part is not of one whole reference
        """
        ret:ASTNode|None = None
        values:list[ASTNode] = self._read_arguments()

        # A part's word is never a kind's.
        if (word in PART_BY_WORD):
            ret = self._part_of(PART_BY_WORD[word], values)
        elif (word == MIRROR_WORD):
            ret = self._mirror_of(values)
        else:
            kind:str = word
            width:int|None = None
            found:re.Match[str]|None = KIND_WITH_WIDTH.fullmatch(word)

            # Digits on the end are the width.
            if (found is not None):
                kind = found.group(1)
                width = int(found.group(2))

            ret = ASTOperand(kind, values, width)

        return ret

    def _mirror_of(self, values:list[ASTNode]) -> ASTReference:
        """
        Make a reference to the same place seen through another bank.

        Args:
            values: what was in the brackets: a reference, then the bank

        Returns:
            the reference

        Raises:
            ValueError: when that was not a whole reference and a number
        """
        is_shaped:bool = (
            (len(values) == 2) and
            (isinstance(values[0], ASTReference)) and
            (not isinstance(values[0], ASTLabelReference)) and
            (isinstance(values[1], ASTNumber))
        )

        if (is_shaped):
            is_shaped = (
                (values[0].part == Part.ALL) and
                (values[0].mirror is None) and
                (values[1].value >= 0)
            )

        if (not is_shaped):
            raise ValueError(
                f"{MIRROR_WORD}() is written of a name and a bank, as " +
                f"{MIRROR_WORD}(name, 0x00), and a part goes round it"
            )

        # It is the same reference, seen through the bank said.
        ret:ASTReference = values[0]
        ret.mirror = values[1].value

        return ret

    def _part_of(self, part:Part, values:list[ASTNode]) -> ASTReference:
        """
        Make a reference to part of what was read.

        Args:
            part: the part
            values: what was in the brackets

        Returns:
            the reference

        Raises:
            ValueError: when that was not one whole reference
        """
        # Anything else would be arithmetic the tree does not have.
        is_whole:bool = False

        if ((len(values) == 1) and (isinstance(values[0], ASTReference))):
            is_whole = (values[0].part == Part.ALL)

        if ((not is_whole) or (part == Part.ALL)):
            raise ValueError(
                f"{part.value}() cannot be written of that: a part is of " +
                "one whole reference, and all of it is just its name"
            )

        # It is the same reference, with the part said.
        ret:ASTReference = values[0]
        ret.part = part

        return ret

    def _read_decimal(self) -> ASTDecimal:
        """
        Read a number with a fraction, which may have one minus before it.

        Returns:
            the number, exactly, noting how it was written
        """
        spelling:str = ""

        if (self.current_token.type == TokenType.MINUS):
            spelling = self._take(TokenType.MINUS).value

        spelling += self._take(TokenType.DECIMAL).value

        ret:ASTDecimal = ASTDecimal(Fraction(spelling.replace("_", "")))
        ret.annotations[SPELLING] = spelling

        return ret

    def _read_truth(self) -> ASTNumber:
        """
        Read True or False, which are 1 and 0, as in Python.

        Returns:
            the number, noting how it was written
        """
        spelling:str = self.current_token.value
        self._advance()

        ret:ASTNumber = ASTNumber(TRUTHS[spelling])
        ret.annotations[SPELLING] = spelling

        return ret

    def _read_number(self) -> ASTNumber:
        """
        Read a number, which may have one minus before it.

        Returns:
            the number, noting how it was written

        Raises:
            ValueError: when it is not a number
        """
        spelling:str = ""

        # The lexer has no negative numbers, so the sign is read here.
        if (self.current_token.type == TokenType.MINUS):
            spelling = self._take(TokenType.MINUS).value

        spelling += self._take(TokenType.NUMBER).value

        # Base 0 takes the base from the spelling.
        ret:ASTNumber = ASTNumber(int(spelling, 0))
        ret.annotations[SPELLING] = spelling

        return ret

    def _read_text(self) -> str:
        """
        Read a string.

        Returns:
            what is inside its quotes

        Raises:
            ValueError: when it is not a string
        """
        # There are no escapes, so inside the quotes is the text.
        ret:str = self._take(TokenType.STRING).value[1:-1]

        return ret

    def _read_dotted(self) -> list[str]:
        """
        Read names with dots between.

        Returns:
            the names, in order

        Raises:
            ValueError: when a name is missing
        """
        ret:list[str] = [self._take(TokenType.IDENTIFIER).value]

        # Each dot needs a name after it.
        while (self.current_token.type == TokenType.DOT):
            self._advance()
            ret.append(self._take(TokenType.IDENTIFIER).value)

        return ret
