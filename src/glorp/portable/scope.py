"""
What a portable body can see: names, and what the data says of functions.

A signature comes from the function's entry, from the body's own text or
from both, and where both say it they have to agree.
"""

from collections.abc import Mapping
from typing import (
    Any,
    TypedDict,
)

from glorp import (
    fields,
    names,
    values,
)
from glorp.address import Address
from glorp.lexparse.ast import (
    ASTFunctionDef,
    pointer_to,
)
from glorp.portable import integers

VALUE_KEYS:tuple[str, ...] = (
    "byte_order",
    "description",
    "doc",
    "docstring",
    "format",
    "in",
    "length",
    "name",
    "type",
)
"""
The keys of an argument or a result in data.
"""


class Declared(TypedDict):
    """
    What is said of one function, as it was written.

    Keys:
        args: the entry's arguments, or None when it does not say
        returns: the entry's result, or None when it does not say
        convention: its calling convention, or None for the usual one
        defaults: meta's defaults
        body: the one body that is to be there, or None
        where: where it was written
        registers: the register each argument is in, or None
        answer: the register the result is in, or None
    """

    args:list[Any]|None
    returns:Any
    convention:str|None
    defaults:Mapping[str, Any]
    body:ASTFunctionDef|None
    where:str
    registers:list[str|None]|None
    answer:str|None


class Signature(TypedDict):
    """
    What a function takes and gives, as types.

    Keys:
        parameters: each one's type, or None when nobody says
        result: the result's type, or None for none that is said
    """

    parameters:list[str]|None
    result:str|None


class Scope:
    """
    The names that bodies can use.
    """

    def __init__(
        self,
        symbols:Mapping[str, Address],
        variables:Mapping[str, values.Variable],
        functions:Mapping[str, Declared],
        byte_order:str,
        pointer_type:str|None=None,
    ) -> None:
        """
        Make one.

        Args:
            symbols: where each name in source is
            variables: the map's variables, by name in source
            functions: what is said of each function, by name in source
            byte_order: the processor's, which values have to be in
            pointer_type: the type of an address, which a pointer is, or
                          None where the processor has none
        """
        self.symbols:Mapping[str, Address] = symbols
        self.variables:Mapping[str, values.Variable] = variables
        self.functions:Mapping[str, Declared] = functions
        self.byte_order:str = byte_order
        self.pointer_type:str|None = pointer_type
        # For each annotated class, those whose fields are at its start, so
        # that it can be passed where one of them is taken.
        self.ancestors:Mapping[str, tuple[str, ...]] = {}

    def resolve(self, namespace:str, name:str) -> str|None:
        """
        Find the full name that a name means in a namespace.

        It is the rule glorp.layout binds by.

        Args:
            namespace: the namespace it is written in
            name: the name as written

        Returns:
            the full name in source, or None if nothing has it
        """
        ret:str|None = None
        own:str = names.qualified(namespace, name)

        # A name with no dot is in the function's own namespace first.
        if (("." not in name) and (own in self.symbols)):
            ret = own
        elif (name in self.symbols):
            ret = name
        else:
            ret = None

        return ret

    def type_of_variable(self, variable:values.Variable) -> str:
        """
        Find a variable's type.

        Args:
            variable: the variable

        Returns:
            the type

        Raises:
            NotImplementedError: when the portable level has none for it
        """
        ret:str = integers.type_of(
            variable["format"],
            variable["span"].length,
            variable["where"],
        )

        self._check_order(ret, variable["byte_order"], variable["where"])

        return ret

    def held(self, type_:str) -> str:
        """
        Say what holds a type: a pointer is held by an address.

        Args:
            type_: a type as written

        Returns:
            the address's type for a pointer's, else the type
        """
        ret:str = type_

        if ((pointer_to(type_) is not None) and (self.pointer_type)):
            ret = self.pointer_type

        return ret

    def signature_of_callee(self, declared:Declared|None) -> Signature:
        """
        Find what a caller has to know of what it calls.

        Args:
            declared: what is said of it, or None when nothing is

        Returns:
            as much of its signature as is known
        """
        parameters:list[str]|None = None
        result:str|None = None

        if (declared is not None):
            parameters, result = self._of_entry(declared)
            body:ASTFunctionDef|None = declared["body"]

            # What the entry leaves out, the body to be there may say.
            if (body is not None):
                if (parameters is None):
                    parameters = _of_text(body)

                    if (parameters is not None):
                        parameters = [self.held(each) for each in parameters]

                if (result is None):
                    result = body.result

                    if (result is not None):
                        result = self.held(result)

        ret:Signature = Signature(parameters=parameters, result=result)

        return ret

    def signature_of_body(
        self,
        body:ASTFunctionDef,
        declared:Declared|None,
    ) -> Signature:
        """
        Find the signature of a body in the place it is to go.

        Args:
            body: the body
            declared: what is said of the function it stands for, or None

        Returns:
            the signature, all of it known

        Raises:
            ValueError: when a type is said by nobody, or the two disagree
        """
        listed:list[str]|None = None
        result:str|None = None
        where:str = "the entry"

        if (declared is not None):
            listed, result = self._of_entry(declared)
            where = declared["where"]

        if (listed is not None):
            if (len(listed) != len(body.parameters)):
                raise ValueError(
                    f"{body.name} takes {len(body.parameters)} and " +
                    f"{where} says there are {len(listed)} args"
                )

        parameters:list[str] = []

        for place, parameter in enumerate(body.parameters):
            known:str|None = None

            if (listed is not None):
                known = listed[place]

            parameters.append(
                _agreed(parameter.type, known, parameter.name, where)
            )

        if ((body.result is not None) or (result is not None)):
            result = _agreed(body.result, result, "the result", where)

        ret:Signature = Signature(parameters=parameters, result=result)

        return ret

    def _of_entry(
        self,
        declared:Declared,
    ) -> tuple[list[str]|None, str|None]:
        """
        Read the types an entry gives.

        Args:
            declared: what is said of the function

        Returns:
            the arguments' types and the result's, None where not said
        """
        parameters:list[str]|None = None
        result:str|None = None

        if (declared["args"] is not None):
            parameters = []

            for number, written in enumerate(declared["args"], start=1):
                parameters.append(self._type_of_value(
                    written,
                    declared["defaults"],
                    f"{declared['where']}, argument {number}",
                ))

        if (declared["returns"] is not None):
            result = self._type_of_value(
                declared["returns"],
                declared["defaults"],
                f"{declared['where']}, returns",
            )

        ret:tuple[list[str]|None, str|None] = (parameters, result)

        return ret

    def _type_of_value(
        self,
        written:Any,
        defaults:Mapping[str, Any],
        where:str,
    ) -> str:
        """
        Read one argument's or result's type from data.

        Args:
            written: what was written
            defaults: meta's defaults
            where: where it was written

        Returns:
            the type

        Raises:
            NotImplementedError: when the portable level has none for it
            ValueError: when it is misshapen
        """
        block:dict[Any, Any] = fields.mapping(written, where)
        fields.known_keys(block, VALUE_KEYS, where)

        # A type says it all.
        if ("type" in block):
            return fields.text(block["type"], where)

        format_:str = fields.text(
            block.get("format", defaults.get("format", "uint")),
            where,
        )
        ret:str = integers.type_of(
            format_,
            fields.number(fields.needed(block, "length", where), where),
            where,
        )
        order:str = fields.text(
            block.get(
                "byte_order",
                defaults.get("byte_order", self.byte_order),
            ),
            where,
        )

        self._check_order(ret, order, where)

        return ret

    def _check_order(self, type_:str, order:str, where:str) -> None:
        """
        Refuse a value that would have to be turned round.

        Args:
            type_: its type
            order: its byte order
            where: where it was written

        Raises:
            NotImplementedError: when it would
        """
        # One byte is the same either way round.
        if (
            (integers.byte_count(type_) > 1) and
            (order != self.byte_order)
        ):
            raise NotImplementedError(
                f"{where}: it is {order} endian and the processor is " +
                f"{self.byte_order}, and turning it round is not built"
            )

def _agreed(
    written:str|None,
    known:str|None,
    what:str,
    where:str,
) -> str:
    """
    Take a type from the text, the entry or both.

    Args:
        written: what the text says, or None
        known: what the entry says, or None
        what: what it is the type of
        where: where the entry is

    Returns:
        the type

    Raises:
        ValueError: when neither says, or they disagree
    """
    ret:str|None = written

    if (written is None):
        ret = known
    elif ((known is not None) and (known != written)):
        raise ValueError(
            f"{what} is {written} in the body and {known} in {where}"
        )
    else:
        # The text says it and nothing says otherwise.
        ret = written

    if (ret is None):
        raise ValueError(
            f"{what} has no type: write {what}:UInt32 (or another type), or " +
            f"give it in {where}"
        )

    return ret

def _of_text(body:ASTFunctionDef) -> list[str]|None:
    """
    Read the parameters' types that a body writes itself.

    Args:
        body: the body

    Returns:
        the types, or None when the text does not say them all
    """
    ret:list[str]|None = []

    # Assembly with empty brackets says nothing of what it takes.
    if ((len(body.parameters) == 0) and (not body.needs_lowering)):
        ret = None

    for parameter in body.parameters:
        if (parameter.type is None):
            ret = None
        elif (ret is not None):
            ret.append(parameter.type)
        else:
            # One that does not say is enough to know none.
            ret = None

    return ret
