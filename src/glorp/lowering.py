"""
A project's portable bodies, each checked and lowered for where it goes.

It knows a processor only by glorp.contract. See docs/internals/lowering.md.
"""

from collections.abc import (
    Mapping,
    Sequence,
)
from typing import (
    Any,
    TypedDict,
)

from glorp import (
    entries,
    names,
    values,
)
from glorp.address import Address
from glorp.contract import InstructionSet
from glorp.lexparse.ast import ASTFunctionDef
from glorp.portable import (
    Checked,
    Checker,
    Declared,
    Scope,
)


class Replacement(TypedDict):
    """
    One body over one function.

    Keys:
        body: the body's full name in source
        function: the function it replaces
        where: where that was asked
    """

    body:str
    function:entries.Function
    where:str


class Lowering:
    """
    Lowers all of one project's replacements, as soon as it is made.
    """

    def __init__(
        self,
        instruction_set:InstructionSet,
        symbols:Mapping[str, Address],
        variables:Sequence[values.Variable],
        functions:Sequence[entries.Function],
        bodies:Mapping[str, ASTFunctionDef],
        replacements:Sequence[Replacement],
        defaults:Mapping[str, Any],
        entry_states:Mapping[Address, Mapping[str, Any]],
        ancestors:Mapping[str, tuple[str, ...]]|None=None,
    ) -> None:
        """
        Check and lower every replacement that needs it.

        Args:
            instruction_set: the processor
            symbols: where each name in source is
            variables: the map's variables
            functions: the map's functions
            bodies: every body, by its full name in source
            replacements: what goes over what
            defaults: meta's defaults
            entry_states: the facts said of places

        Raises:
            LookupError: when a body uses what is not there
            NotImplementedError: when one needs what is not built
            ValueError: when one breaks a rule, or they recurse
        """
        self._isa:InstructionSet = instruction_set
        self._bodies:Mapping[str, ASTFunctionDef] = bodies
        self._replacements:Sequence[Replacement] = replacements
        self._defaults:Mapping[str, Any] = defaults
        self._declared:dict[str, Declared] = self._declarations(functions)
        self._lowered:dict[tuple[str, str], ASTFunctionDef] = {}
        self._checked:dict[tuple[str, str], Checked] = {}
        self._said:Mapping[Address, Mapping[str, Any]] = entry_states
        self._entries:dict[Address, Mapping[str, Any]|None] = dict(
            entry_states,
        )

        for replacement in replacements:
            if (bodies[replacement["body"]].needs_lowering):
                # What is lowered sets up the state it wants for itself.
                self._entries[replacement["function"]["found"].start] = None

        by_symbol:dict[str, values.Variable] = {}

        for variable in variables:
            by_symbol[variable["symbol"]] = variable

        self._scope:Scope = Scope(
            symbols,
            by_symbol,
            self._callable_names(symbols),
            instruction_set.byte_order,
            instruction_set.pointer_type,
        )
        self._scope.ancestors = ancestors or {}

        for replacement in replacements:
            if (bodies[replacement["body"]].needs_lowering):
                self._lower(replacement)

        self._check_recursion()

    def machine_body(
        self,
        body:str,
        function:entries.Function,
    ) -> ASTFunctionDef:
        """
        Give what is laid out for a body over a function.

        Args:
            body: the body's full name in source
            function: the function it replaces

        Returns:
            the lowered body, or the body itself where it is all asm
        """
        ret:ASTFunctionDef = self._bodies[body]
        key:tuple[str, str] = (body, function["symbol"])

        if (key in self._lowered):
            ret = self._lowered[key]

        return ret

    def _declarations(
        self,
        functions:Sequence[entries.Function],
    ) -> dict[str, Declared]:
        """
        Gather what is said of each function.

        Args:
            functions: the map's

        Returns:
            it, by the function's name in source
        """
        replacing:dict[str, set[str]] = {}
        ret:dict[str, Declared] = {}

        for replacement in self._replacements:
            replacing.setdefault(
                replacement["function"]["symbol"],
                set(),
            ).add(replacement["body"])

        for function in functions:
            body:ASTFunctionDef|None = None
            offered:set[str] = replacing.get(function["symbol"], set())

            # With more than one, only the entry speaks for them all.
            if (len(offered) == 1):
                body = self._bodies[next(iter(offered))]

            ret[function["symbol"]] = Declared(
                args=function["args"],
                returns=function["returns"],
                convention=function["convention"],
                defaults=self._defaults,
                body=body,
                where=function["where"],
                registers=function.get("registers"),
                answer=function.get("answer"),
            )

        return ret

    def _callable_names(
        self,
        symbols:Mapping[str, Address],
    ) -> dict[str, Declared]:
        """
        Say what each name that can be called is.

        Args:
            symbols: where each name in source is

        Returns:
            functions by their names, and by their bodies' where bound
        """
        ret:dict[str, Declared] = dict(self._declared)

        for replacement in self._replacements:
            function:entries.Function = replacement["function"]
            body:str = replacement["body"]

            if (
                (body not in ret) and
                (body in symbols) and
                (symbols[body] == function["found"].start)
            ):
                ret[body] = self._declared[function["symbol"]]

        return ret

    def _lower(self, replacement:Replacement) -> None:
        """
        Check and lower one body for the function it replaces.

        Args:
            replacement: which over which

        Raises:
            LookupError: when it uses what is not there
            NotImplementedError: when it needs what is not built
            ValueError: when it breaks a rule
        """
        function:entries.Function = replacement["function"]
        key:tuple[str, str] = (replacement["body"], function["symbol"])
        where:str = replacement["where"]

        if (key not in self._lowered):
            try:
                checked:Checked = Checker(
                    self._bodies[replacement["body"]],
                    self._scope,
                    self._isa.pointer_type,
                    self._declared[function["symbol"]],
                ).check()

                self._lowered[key] = self._isa.lower(
                    checked,
                    self._entries,
                    self._said.get(function["found"].start),
                )
                self._checked[key] = checked
            except LookupError as error:
                raise LookupError(f"{where}: {error}") from error
            except NotImplementedError as error:
                raise NotImplementedError(f"{where}: {error}") from error
            except ValueError as error:
                raise ValueError(f"{where}: {error}") from error

    def _check_recursion(self) -> None:
        """
        Refuse portable bodies that can come back round to themselves.

        A body that calls what it replaces is one, as the original is gone.

        Raises:
            ValueError: when they can
        """
        calls:dict[Address, set[Address]] = {}

        for replacement in self._replacements:
            function:entries.Function = replacement["function"]
            key:tuple[str, str] = (replacement["body"], function["symbol"])

            if (key in self._checked):
                calls.setdefault(function["found"].start, set()).update(
                    self._checked[key].called()
                )

        for replacement in self._replacements:
            start:Address = replacement["function"]["found"].start

            if (start in _reached(start, calls)):
                body:ASTFunctionDef = self._bodies[replacement["body"]]

                raise ValueError(
                    f"{replacement['where']}: " +
                    f"{names.qualified(body.namespace, body.name)} can " +
                    "come back round to itself by its calls, and recursion " +
                    "is not in the portable level. To call what it " +
                    "replaces is that too, as the original is written over"
                )

def _reached(
    start:Address,
    calls:Mapping[Address, set[Address]],
) -> set[Address]:
    """
    Find everything that can be called from a place.

    Args:
        start: the place
        calls: what each place calls

    Returns:
        all of it, which has the place itself only if it comes back
    """
    ret:set[Address] = set()
    waiting:list[Address] = list(calls.get(start, ()))

    while (len(waiting) > 0):
        found:Address = waiting.pop()

        if (found not in ret):
            ret.add(found)
            waiting.extend(calls.get(found, ()))

    return ret
