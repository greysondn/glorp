"""
The glorp parser: turns a list of tokens into a syntax tree.
"""

from typing import Optional

from .ast import (
    AST,
    ASTFunctionCall,
    ASTFunctionDef,
)
from .token import (
    Token,
    TokenType,
)


class Parser:
    """
    Turns tokens into a syntax tree.

    Only function definitions with no parameters, holding calls with no
    arguments, are understood so far. Anything else is an error, and is
    never passed over.
    """

    def __init__(self) -> None:
        """
        Make a parser with nothing to read yet.
        """
        self.source:list[Token] = []
        self.position:int = 0
        self.ast:AST = AST()

    def parse(self, source:list[Token]) -> AST:
        """
        Turn a list of tokens into a syntax tree.

        Args:
            source: the tokens, as the lexer made them

        Returns:
            the tree

        Raises:
            NotImplementedError: on a statement a body cannot hold yet
            ValueError: on anything outside a definition, or a definition
                        or call that is not shaped as expected
        """
        # Start from a clean slate, so one parser can be used many times.
        self._reset()
        self.source = source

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

    def _handle_def(self) -> None:
        """
        Read a function definition and add it to the tree.

        Raises:
            NotImplementedError: on a token the body cannot hold yet
            ValueError: when the definition is not shaped as expected
        """
        # Set up the function definition.
        definition:ASTFunctionDef = ASTFunctionDef()

        # We expect the def to be where we're at, so ingest it.
        self._expect(TokenType.DEF)

        # The name is next.
        name_token:Token = self.current_token
        self._expect(TokenType.IDENTIFIER)

        # That leaves us with the identifier, if the expect didn't fail.
        definition.name = name_token.value

        # We don't do args, so we just expect three symbols and a newline.
        # TODO: Do args, duh.
        self._expect(TokenType.LPAREN)
        self._expect(TokenType.RPAREN)
        self._expect(TokenType.COLON)
        self._expect(TokenType.NEWLINE)

        # An indent comes here, so we pull it into our function.
        indent_token:Token = self.current_token
        self._expect(TokenType.INDENT)
        definition.body_indent = int(indent_token.value)

        # Read the body until its dedent.
        is_inside:bool = True

        while (is_inside):
            if (self.current_token.type == TokenType.IDENTIFIER):
                self._handle_call(definition)
            elif (self.current_token.type == TokenType.DEDENT):
                # It has to be the dedent that closes this body.
                self._expect(
                    TokenType.DEDENT,
                    value=str(definition.body_indent),
                )
                is_inside = False
            else:
                raise NotImplementedError(
                    f"Not supported in a body yet: {self._describe_current()}"
                )

        # We finally built this node, so send it out.
        self.ast.add_node(definition)

    def _handle_call(self, parent:ASTFunctionDef) -> None:
        """
        Read a function call inside a body and add it to its parent.

        We don't know if it's a function or a var yet, but we assume it's a
        function because that's all we're doing for now.
        TODO: handle vars, classes, whatever here.

        Args:
            parent: the definition whose body holds the call
        """
        swp:ASTFunctionCall = ASTFunctionCall()

        # We can just set the name and advance.
        swp.name = self.current_token.value
        self._expect(TokenType.IDENTIFIER)

        # No args, so we expect two symbols here.
        # TODO: Handle args.
        self._expect(TokenType.LPAREN)
        self._expect(TokenType.RPAREN)

        # A call is a statement, so it ends its line.
        self._expect(TokenType.NEWLINE)

        # Inject into the body.
        parent.add_node(swp)
