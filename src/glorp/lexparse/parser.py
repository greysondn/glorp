"""
The glorp parser: turns a list of tokens into a syntax tree.
"""

import re
from typing import Optional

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
    PART_BY_WORD,
    Part,
    REGISTER_ROOT,
    SOURCE_WORD,
    SPELLING,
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

class Parser:
    """
    Turns tokens into a syntax tree.

    All of the machine level is understood, and as much of the portable
    level as a call with no arguments. Anything else is an error, and is
    never passed over. The text is described in
    docs/intermediate-language.md.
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
        """
        # Start from a clean slate, so one parser can be used many times.
        self._reset()
        self.source = source

        # Take what the text does not say.
        self.namespace = namespace
        self.main_isa = main_isa

        if (isas is not None):
            self.isas = dict(isas)

        # Start eating tokens.
        while (self.position < len(self.source)):
            if (self.current_token.type == TokenType.DEF):
                # This leaves the position just after the definition.
                self._handle_def()
            elif (self.current_token.type == TokenType.EOF):
                # We can just throw that away, reckon.
                self._expect(TokenType.EOF)
            else:
                # A module holds definitions and nothing else.
                raise ValueError(
                    "Only definitions may be at the top level, found " +
                    self._describe_current()
                )

        return self.ast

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

    def _handle_def(self) -> None:
        """
        Read a function definition and add it to the tree.

        Raises:
            NotImplementedError: on a token the body cannot hold yet
            ValueError: when the definition is not shaped as expected
        """
        # We expect the def to be where we're at, so ingest it.
        self._expect(TokenType.DEF)

        # The name is next.
        name:str = self._take(TokenType.IDENTIFIER).value

        # The entry says which processor and namespace, if anything does.
        definition:ASTFunctionDef = ASTFunctionDef(
            name,
            namespace=self.namespace,
            isa=self.isas.get(name, self.main_isa),
        )

        # We don't do args, so we just expect three symbols and a newline.
        # TODO: Do args, duh.
        self._expect(TokenType.LPAREN)
        self._expect(TokenType.RPAREN)
        self._expect(TokenType.COLON)
        self._expect(TokenType.NEWLINE)

        # An indent comes here, and its dedent will have the same value.
        body_indent:str = self._take(TokenType.INDENT).value

        # Read the body.
        self._handle_body(definition)

        # It has to be the dedent that closes this body.
        self._expect(TokenType.DEDENT, value=body_indent)

        # We finally built this node, so send it out.
        self.ast.add_node(definition)

    def _handle_body(self, definition:ASTFunctionDef) -> None:
        """
        Read the statements of a body, up to but not over its dedent.

        Args:
            definition: the function whose body it is

        Raises:
            NotImplementedError: on a statement a body cannot hold yet
            ValueError: on a statement that is not shaped as expected
        """
        # A lone "pass" is how a body with nothing in it is written.
        if (self.current_token.type == TokenType.PASS):
            self._expect(TokenType.PASS)
            self._expect(TokenType.NEWLINE)
        else:
            while (self.current_token.type != TokenType.DEDENT):
                if (self.current_token.type == TokenType.IDENTIFIER):
                    self._handle_statement(definition)
                else:
                    raise NotImplementedError(
                        "Not supported in a body yet: " +
                        self._describe_current()
                    )

    def _handle_statement(self, definition:ASTFunctionDef) -> None:
        """
        Read one statement and add it to its function.

        Args:
            definition: the function it is in

        Raises:
            NotImplementedError: on a statement not written yet
            ValueError: on a bad statement, saying which line it is on
        """
        line:int = self.current_token.line

        # The nodes do their own checking and cannot know of lines, so the
        # line is put on their errors here.
        try:
            definition.add_node(self._read_statement(definition))
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"{error} (in the statement at line {line})"
            ) from error

    def _read_statement(self, definition:ASTFunctionDef) -> ASTNode:
        """
        Read an instruction, label, data or call, and the end of its line.

        Args:
            definition: the function it is in

        Returns:
            the statement's node

        Raises:
            NotImplementedError: on a call with arguments
            ValueError: when it is not shaped as one of those
        """
        ret:ASTNode|None = None

        # The first words say which it is.
        words:list[str] = self._read_dotted()

        if (words[0] == ASM_ROOT):
            ret = self._read_instruction(words, definition)
        elif (words == [LABEL_WORD]):
            self._expect(TokenType.LPAREN)
            ret = ASTLabel(self._read_text())
            self._expect(TokenType.RPAREN)
        elif (words == [DATA_WORD]):
            ret = self._read_data()
        else:
            ret = self._read_call(words)

        # A statement ends its line.
        self._expect(TokenType.NEWLINE)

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

        # What follows is written values, or the one range.
        values:list[ASTNode] = self._read_to_close()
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
            NotImplementedError: when it has arguments
            ValueError: when the name cannot be called
        """
        # Check the name first, as a bad one is wrong whatever follows it.
        ret:ASTFunctionCall = ASTFunctionCall(ASTReference(".".join(words)))
        self._expect(TokenType.LPAREN)

        # TODO: Handle args, with the rest of the portable level.
        if (self.current_token.type != TokenType.RPAREN):
            raise NotImplementedError(
                "Arguments to a call are not supported yet: " +
                self._describe_current()
            )

        self._expect(TokenType.RPAREN)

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
            ret.append(self._read_value())

            if (self.current_token.type != TokenType.RPAREN):
                self._expect(TokenType.COMMA)

        self._expect(TokenType.RPAREN)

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
            case TokenType.NUMBER | TokenType.MINUS:
                ret = self._read_number()
            case TokenType.STRING:
                ret = self._read_addend(ASTLabelReference, self._read_text())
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

            ret = self._read_worded(words[0])
        elif (words[0] == REGISTER_ROOT):
            if (len(words) != 2):
                raise ValueError(f"A register is {REGISTER_ROOT}.name")

            ret = ASTRegister(words[1])
        else:
            ret = self._read_addend(ASTReference, ".".join(words))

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

    def _read_addend(
        self,
        node_class:type[ASTReference],
        name:str,
    ) -> ASTReference:
        """
        Make a reference, reading its addend if one follows.

        Args:
            node_class: which kind of reference it is
            name: the name already read

        Returns:
            the reference

        Raises:
            ValueError: when what follows a sign is not a number
        """
        addend:int = 0
        spelling:str|None = None

        # One sign and one number, as more would be arithmetic.
        if (self.current_token.type in (TokenType.PLUS, TokenType.MINUS)):
            sign:Token = self.current_token
            self._advance()
            spelling = self._take(TokenType.NUMBER).value
            addend = int(spelling, 0)

            if (sign.type == TokenType.MINUS):
                addend = -addend

        # Keep how it was written, for printing.
        ret:ASTReference = node_class(name, addend)

        if (spelling is not None):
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
