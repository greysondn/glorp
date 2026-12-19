"""
Random portable programs, and what they mean worked out in Python.

None of glorp is used, so that nothing agrees with it by construction. A
program is tuples, which are written out as source and also run as they
are. All of it is made up.
"""

import random
from typing import (
    Any,
    NamedTuple,
)

Node = tuple[Any, ...]
"""
One part of a program: its kind, its type where it has one, then its parts.
"""

TYPES:tuple[str, ...] = ("UInt8", "Int8", "UInt16", "Int16", "UInt32", "Int32")
"""
The types.
"""

VARIABLES:dict[str, tuple[str, int]] = {
    "seen_u8":  ("UInt8", 0x80177FFC),
    "seen_s8":  ("Int8", 0x80177FFF),
    "seen_u16": ("UInt16", 0x80178002),
    "seen_s16": ("Int16", 0x8017FFFE),
    "seen_u32": ("UInt32", 0x80188000),
    "seen_s32": ("Int32", 0x80190004),
}
"""
The variables, each side of where a low half turns negative.
"""

BUFFER:int = 0x8017A010
"""
The middle of a stretch that is loaded from and stored to.
"""

BEFORE_BUFFER:int = 0x10
"""
How much of the stretch is before its middle.
"""

AFTER_BUFFER:int = 0x20
"""
How much of it is after.
"""

CALLEES:dict[str, tuple[int, tuple[str, ...], str|None]] = {
    "none_given":  (0x80120000, (), "UInt32"),
    "one_given":   (0x80120010, ("Int8",), "UInt8"),
    "three_given": (0x80120020, ("UInt16", "Int32", "UInt8"), "Int16"),
    "five_given":  (
        0x80120030, ("UInt32", "Int16", "UInt8", "Int8", "UInt16"), "Int8",
    ),
    "eight_given": (
        0x80120040,
        (
            "Int32", "UInt8", "UInt32", "Int16",
            "Int8", "UInt16", "UInt32", "Int8",
        ),
        "UInt16",
    ),
    "gives_none":  (0x80120050, ("Int32", "UInt16"), None),
}
"""
The functions that are called: where, what they take and what they give.
"""

COUNTED:str = "seen_u32"
"""
The variable every callee changes, so that when it ran can be seen.
"""

ASM_LINES:tuple[str, ...] = (
    "asm.addiu(reg.s3, reg.zero, 5)",
    "asm.addiu(reg.s0, reg.zero, -1)",
    "asm.lui(reg.t0, 0x1234)",
    "asm.addu(reg.v1, reg.zero, reg.zero)",
    "asm.addiu(reg.a1, reg.zero, 3)",
)
"""
Assembly that changes nothing the program means.
"""

VALUE_OPERATORS:tuple[str, ...] = (
    "+", "-", "&", "|", "^", "<<", ">>", "%", "multiply", "divide",
)
"""
The operators that make values.
"""

CALLED_OPERATORS:tuple[str, ...] = ("multiply", "divide")
"""
The value operators that are written as calls.
"""

COMPARED_BY:tuple[str, ...] = ("==", "!=", "<", "<=", ">", ">=")
"""
The comparisons.
"""

INDENT:str = "    "
"""
One level in source.
"""


class World(NamedTuple):
    """
    What a program can see on one machine.

    Attributes:
        variables: each variable's type and address
        buffer: the middle of the stretch that is loaded and stored
        callees: each function's address, what it takes and what it gives
        asm_lines: assembly that changes nothing a program means
        most_words: the most 16-bit words it is given, or None for no limit
    """

    variables:dict[str, tuple[str, int]]
    buffer:int
    callees:dict[str, tuple[int, tuple[str, ...], str|None]]
    asm_lines:tuple[str, ...]
    most_words:int|None


WORLD:World = World(VARIABLES, BUFFER, CALLEES, ASM_LINES, None)
"""
What programs see on the PS1.
"""


def bits(type_:str) -> int:
    """
    Say how wide a type is.

    Args:
        type_: the type

    Returns:
        its bits
    """
    ret:int = int(type_.removeprefix("UInt").removeprefix("Int"))

    return ret

def wrapped(value:int, type_:str) -> int:
    """
    Wrap a value to a type.

    Args:
        value: any value
        type_: the type

    Returns:
        what the type holds of it
    """
    width:int = bits(type_)
    ret:int = value % (1 << width)

    if ((type_.startswith("Int")) and (ret >= (1 << (width - 1)))):
        ret -= (1 << width)

    return ret

def callee_result(
    name:str,
    given:tuple[int, ...],
    count:int,
    world:World=WORLD,
) -> int:
    """
    Work out what a made-up callee gives back, before it is wrapped.

    Args:
        name: the callee
        given: its arguments
        count: the counted variable as it found it
        world: what it is in

    Returns:
        a number that all of those change
    """
    ret:int = world.callees[name][0] + (count * 31)

    for place, value in enumerate(given):
        ret += value * ((place * 2) + 3)

    return ret


class Generator:
    """
    Makes one random program.
    """

    def __init__(self, seed:int, world:World=WORLD) -> None:
        """
        Make a program.

        Args:
            seed: which
            world: what it can see
        """
        self.world:World = world
        self._random:random.Random = random.Random(seed)
        self._has_calls:bool = (self._random.random() < 0.65)
        self._has_asm:bool = (self._random.random() < 0.2)
        self._counters:int = 0
        self.parameters:list[tuple[str, str]] = []
        self.locals:list[tuple[str, str]] = []
        self.result:str|None = None

        words:int = 0

        for place in range(self._random.randint(0, 8)):
            picked:str = self._type()
            words += max(1, bits(picked) // 16)

            if ((world.most_words is None) or (words <= world.most_words)):
                self.parameters.append((f"given{place}", picked))

        self.locals.extend(self.parameters)

        if (self._random.random() < 0.85):
            self.result = self._type()

        self.body:list[Node] = []

        for place in range(self._random.choice((0, 1, 2, 3, 6, 12, 16))):
            name:str = f"held{place}"
            type_:str = self._type()

            self.body.append(("set", name, self._value(type_, 2), type_))
            self.locals.append((name, type_))

        self.body.extend(self._block(2, self._random.randint(1, 7)))

        if (self.result is not None):
            deepest:int = self._random.choice((1, 2, 3, 4, 6))

            self.body.append(("return", self._value(self.result, deepest)))
        elif (len(self.body) == 0):
            self.body.append(("pass",))
        else:
            # It can just end.
            pass

    def _type(self) -> str:
        """
        Pick a type.

        Returns:
            it
        """
        ret:str = self._random.choice(TYPES)

        return ret

    def _number(self, type_:str) -> Node:
        """
        Pick a number that is at an edge, often.

        Args:
            type_: its type

        Returns:
            it
        """
        edge:int = self._random.choice((
            0, 1, 2, 31, 32, 0x7F, 0x80, 0xFF, 0x7FFF, 0x8000, 0xFFFF,
            0x10000, 0x7FFFFFFF, 0x80000000, 0xFFFF8000, 0xFFFFFFFF,
            self._random.getrandbits(32),
        ))
        ret:Node = ("number", type_, wrapped(edge, type_))

        return ret

    def _leaf(self, type_:str) -> Node:
        """
        Pick a value with nothing in it.

        Args:
            type_: its type

        Returns:
            it
        """
        choices:list[Node] = [self._number(type_)]

        for name, held in self.locals:
            if (held == type_):
                choices.extend((("local", type_, name),) * 2)

        for name, (held, _) in self.world.variables.items():
            if (held == type_):
                choices.append(("variable", type_, name))

        ret:Node = self._random.choice(choices)

        return ret

    def _typed(self, node:Node) -> Node:
        """
        Give a type to what may be only numbers, as a comparison needs.

        Args:
            node: the value

        Returns:
            one whose type can be seen in the source
        """
        ret:Node = node

        if (_is_only_numbers(node)):
            ret = ("convert", node[1], node)

        return ret

    def _value(self, type_:str, depth:int) -> Node:
        """
        Make a value.

        Args:
            type_: its type
            depth: how much deeper it may go

        Returns:
            it
        """
        ret:Node = self._leaf(type_)
        chance:float = self._random.random()

        if ((depth <= 0) or (chance < 0.2)):
            # It stays a leaf.
            pass
        elif (chance < 0.58):
            ret = self._binary(type_, depth - 1)
        elif (chance < 0.65):
            operand:Node = self._typed(self._value(type_, depth - 1))
            ret = ("unary", type_, self._random.choice(("-", "~")), operand)
        elif (chance < 0.75):
            was:str = self._type()
            inner:Node = self._typed(self._value(was, depth - 1))
            ret = ("convert", type_, inner)
        elif (chance < 0.82):
            ret = ("load", type_, self._address(type_, depth - 1))
        elif (chance < 0.96):
            ret = self._call(type_, depth - 1)
        else:
            where:Node = ("address", "UInt32", "buffer")
            ret = ("convert", type_, where)

        return ret

    def _binary(self, type_:str, depth:int) -> Node:
        """
        Make an operation on two values.

        Args:
            type_: its type
            depth: how much deeper it may go

        Returns:
            it
        """
        operator:str = self._random.choice(VALUE_OPERATORS)
        left:Node = self._value(type_, depth)
        right:Node = self._value(type_, depth)

        if (operator in ("<<", ">>")):
            if (self._random.random() < 0.4):
                count:int = self._random.randrange(bits(type_))
                right = ("number", type_, count)
            else:
                unsigned:str = self._random.choice(
                    ("UInt8", "UInt16", "UInt32"),
                )
                right = self._typed(self._value(unsigned, depth))

        if (operator in ("divide", "%")):
            # No program here divides by zero.
            right = ("binary", type_, "|", right, ("number", type_, 1))

        if (operator in CALLED_OPERATORS):
            left = self._typed(left)

        ret:Node = ("binary", type_, operator, left, right)

        return ret

    def _address(self, type_:str, depth:int) -> Node:
        """
        Make an address that is in the stretch and aligned.

        Args:
            type_: what is to be there
            depth: how much deeper it may go

        Returns:
            it
        """
        size:int = bits(type_) // 8
        middle:Node = ("address", "UInt32", "buffer")
        offset:int = self._random.randrange(0, AFTER_BUFFER, size)
        ret:Node = (
            "binary", "UInt32", "+", middle, ("number", "UInt32", offset),
        )
        chance:float = self._random.random()

        if (chance < 0.25):
            back:int = self._random.randrange(size, BEFORE_BUFFER + 1, size)
            behind:Node = ("number", "UInt32", wrapped(-back, "UInt32"))
            ret = ("binary", "UInt32", "+", middle, behind)
        elif (chance < 0.5):
            mask:Node = ("number", "UInt32", (AFTER_BUFFER - 1) & ~(size - 1))
            within:Node = (
                "binary", "UInt32", "&", self._value("UInt32", depth), mask,
            )
            ret = ("binary", "UInt32", "+", middle, within)
        elif (chance < 0.6):
            ret = ("number", "UInt32", self.world.buffer + offset)
        else:
            # A constant on the end is what can go in the instruction.
            pass

        return ret

    def _call(self, type_:str, depth:int) -> Node:
        """
        Make a call that gives a type, through a conversion if need be.

        Args:
            type_: the type wanted
            depth: how much deeper it may go

        Returns:
            it, or a leaf in a program that calls nothing
        """
        ret:Node = self._leaf(type_)

        if (self._has_calls):
            giving:list[str] = []

            for name, (_, _, result) in self.world.callees.items():
                if (result is not None):
                    giving.append(name)

            called:Node = self._call_of(self._random.choice(giving), depth)
            ret = called

            if (called[1] != type_):
                ret = ("convert", type_, called)

        return ret

    def _call_of(self, name:str, depth:int) -> Node:
        """
        Make a call.

        Args:
            name: the callee
            depth: how much deeper it may go

        Returns:
            it
        """
        _, takes, result = self.world.callees[name]
        given:list[Node] = []

        for type_ in takes:
            given.append(self._value(type_, min(depth, 2)))

        ret:Node = ("call", result, name, given)

        return ret

    def _condition(self, depth:int) -> Node:
        """
        Make a condition.

        Args:
            depth: how much deeper it may go

        Returns:
            it
        """
        ret:Node = ()
        chance:float = self._random.random()

        if ((depth > 0) and (chance < 0.15)):
            ret = ("not", self._condition(depth - 1))
        elif ((depth > 0) and (chance < 0.5)):
            joined:str = self._random.choice(("and", "or"))
            ret = (
                joined,
                self._condition(depth - 1),
                self._condition(depth - 1),
            )
        else:
            type_:str = self._type()
            left:Node = self._value(type_, 2)
            right:Node = self._value(type_, 2)

            if (_is_only_numbers(right)):
                left = self._typed(left)

            ret = ("compare", self._random.choice(COMPARED_BY), left, right)

        return ret

    def _block(self, depth:int, count:int) -> list[Node]:
        """
        Make a block.

        Args:
            depth: how many more blocks may be inside
            count: how many statements

        Returns:
            them
        """
        ret:list[Node] = []

        for _ in range(count):
            ret.extend(self._statement(depth))

        return ret

    def _statement(self, depth:int) -> list[Node]:
        """
        Make a statement.

        Args:
            depth: how many blocks may be inside

        Returns:
            it, and what has to go before it
        """
        ret:list[Node] = []
        chance:float = self._random.random()

        if ((chance < 0.3) and (len(self.locals) > 0)):
            name, held = self._random.choice(self.locals)
            ret.append(("set", name, self._value(held, 3), None))
        elif (chance < 0.45):
            variables:list[Any] = list(self.world.variables.items())
            name, (type_, _) = self._random.choice(variables)
            ret.append(("write", name, self._value(type_, 3), type_))
        elif (chance < 0.55):
            stored:str = self._type()
            at:Node = self._address(stored, 2)
            ret.append(("store", stored, at, self._value(stored, 2)))
        elif ((chance < 0.65) and (self._has_calls)):
            callee:str = self._random.choice(list(self.world.callees))
            ret.append(("discard", self._call_of(callee, 2)))
        elif (
            (chance < 0.7) and
            (self._has_asm) and
            (len(self.world.asm_lines) > 0)
        ):
            ret.append(("asm", self._random.choice(self.world.asm_lines)))
        elif (depth > 0):
            ret.extend(self._branching(depth - 1))
        else:
            # Less is fine.
            pass

        return ret

    def _branching(self, depth:int) -> list[Node]:
        """
        Make an if, a while that ends, or a return.

        Args:
            depth: how many blocks may be inside

        Returns:
            it, and what has to go before it
        """
        ret:list[Node] = []
        chance:float = self._random.random()

        if (chance < 0.55):
            then:list[Node] = self._block(depth, self._random.randint(1, 3))
            other:list[Node] = self._block(depth, self._random.randint(0, 2))
            ret.append(("if", self._condition(2), then, other))
        elif (chance < 0.85):
            self._counters += 1
            counter:str = f"left{self._counters}"
            rounds:Node = ("number", "UInt32", self._random.randint(0, 3))

            ret.append(("set", counter, rounds, "UInt32"))
            ret.append((
                "while",
                counter,
                self._condition(1),
                self._block(depth, self._random.randint(1, 3)),
            ))
        elif (self.result is not None):
            ret.append(("return", self._value(self.result, 2)))
        else:
            ret.append(("return", None))

        return ret

def _is_only_numbers(node:Node) -> bool:
    """
    Say whether nothing in a value says its type.

    Args:
        node: the value

    Returns:
        True when it is all numbers
    """
    ret:bool = False

    match node[0]:
        case "number":
            ret = True
        case "unary":
            ret = _is_only_numbers(node[3])
        case "binary":
            ret = _is_only_numbers(node[3])

            if (node[2] not in ("<<", ">>")):
                ret = ((ret) and (_is_only_numbers(node[4])))
        case _:
            ret = False

    return ret

def source_of(made:Generator) -> str:
    """
    Write a program out.

    Args:
        made: the program

    Returns:
        its source
    """
    taken:list[str] = []

    for name, type_ in made.parameters:
        taken.append(f"{name}:{type_}")

    gives:str = ""

    if (made.result is not None):
        gives = f" -> {made.result}"

    lines:list[str] = [f"def tried({', '.join(taken)}){gives}:"]

    _write_block(made.body, INDENT, lines)
    ret:str = "\n".join(lines) + "\n"

    return ret

def _write_block(body:list[Node], indent:str, lines:list[str]) -> None:
    """
    Write a block out.

    Args:
        body: its statements
        indent: what is before each
        lines: where to write
    """
    if (len(body) == 0):
        lines.append(f"{indent}pass")

    for node in body:
        _write_statement(node, indent, lines)

def _write_statement(node:Node, indent:str, lines:list[str]) -> None:
    """
    Write a statement out.

    Args:
        node: the statement
        indent: what is before it
        lines: where to write
    """
    inside:str = indent + INDENT

    match node[0]:
        case "set":
            type_:str = ""

            if (node[3] is not None):
                type_ = f":{node[3]}"

            lines.append(f"{indent}{node[1]}{type_} = {_written(node[2])}")
        case "write":
            lines.append(f"{indent}{node[1]} = {_written(node[2])}")
        case "store":
            given:str = f"{_written(node[2])}, {_written(node[3])}"
            lines.append(f"{indent}store({node[1]}, {given})")
        case "discard":
            lines.append(f"{indent}{_written(node[1])}")
        case "asm":
            lines.append(f"{indent}{node[1]}")
        case "return":
            value:str = ""

            if (node[1] is not None):
                value = f" {_written(node[1])}"

            lines.append(f"{indent}return{value}")
        case "if":
            lines.append(f"{indent}if {_written(node[1])}:")
            _write_block(node[2], inside, lines)

            if (len(node[3]) > 0):
                lines.append(f"{indent}else:")
                _write_block(node[3], inside, lines)
        case "while":
            counter:str = node[1]
            going:str = f"(({counter} != 0) and ({_written(node[2])}))"

            lines.append(f"{indent}while {going}:")
            lines.append(f"{inside}{counter} = {counter} - 1")
            _write_block(node[3], inside, lines)
        case _:
            lines.append(f"{indent}pass")

def _written(node:Node) -> str:
    """
    Write an expression out, with every bracket.

    Args:
        node: the expression

    Returns:
        its source
    """
    ret:str = ""

    match node[0]:
        case "number":
            ret = str(node[2])
        case "local" | "variable":
            ret = node[2]
        case "address":
            ret = f"address_of({node[2]})"
        case "unary":
            ret = f"({node[2]}({_written(node[3])}))"
        case "binary" if (node[2] in CALLED_OPERATORS):
            ret = f"{node[2]}({_written(node[3])}, {_written(node[4])})"
        case "binary":
            ret = f"({_written(node[3])} {node[2]} {_written(node[4])})"
        case "convert":
            ret = f"{node[1]}({_written(node[2])})"
        case "load":
            ret = f"load({node[1]}, {_written(node[2])})"
        case "call":
            given:list[str] = []

            for argument in node[3]:
                given.append(_written(argument))

            ret = f"{node[2]}({', '.join(given)})"
        case "compare":
            ret = f"({_written(node[2])} {node[1]} {_written(node[3])})"
        case "not":
            ret = f"(not {_written(node[1])})"
        case _:
            ret = f"({_written(node[1])} {node[0]} {_written(node[2])})"

    return ret


class Meaning:
    """
    Runs a program as the portable level says it means.
    """

    def __init__(self, made:Generator, memory:dict[int, int]) -> None:
        """
        Get ready to run.

        Args:
            made: the program
            memory: each byte it can reach, which is changed as it runs
        """
        self._made:Generator = made
        self.world:World = made.world
        self._held:dict[str, int] = {}
        self.memory:dict[int, int] = memory
        self.seen:list[tuple[Any, ...]] = []
        self.returned:bool = False
        self.result:int|None = None

    def run(self, given:list[int]) -> None:
        """
        Run it.

        Args:
            given: the arguments, as whole words that may hold junk
        """
        for word, (name, type_) in zip(given, self._made.parameters):
            self._held[name] = wrapped(word, type_)

        self._block(self._made.body)

    def _block(self, body:list[Node]) -> None:
        """
        Run a block until it ends or returns.

        Args:
            body: its statements
        """
        for node in body:
            self._statement(node)

            if (self.returned):
                break

    def _statement(self, node:Node) -> None:
        """
        Run a statement.

        Args:
            node: the statement
        """
        match node[0]:
            case "set":
                self._held[node[1]] = self._value(node[2])
            case "write":
                value:int = self._value(node[2])
                self._write(self.world.variables[node[1]][1], node[3], value)
            case "store":
                address:int = self._value(node[2])
                stored:int = self._value(node[3])
                self._write(address, node[1], stored)
            case "discard":
                self._called(node[1])
            case "return":
                if (node[1] is not None):
                    self.result = self._value(node[1])

                self.returned = True
            case "if":
                if (self._holds(node[1])):
                    self._block(node[2])
                else:
                    self._block(node[3])
            case "while":
                self._loop(node)
            case _:
                # A pass, or assembly that means nothing here.
                pass

    def _loop(self, node:Node) -> None:
        """
        Run a while.

        Args:
            node: the while
        """
        counter:str = node[1]

        while (
            (not self.returned) and
            (self._held[counter] != 0) and
            (self._holds(node[2]))
        ):
            self._held[counter] -= 1
            self._block(node[3])

    def _holds(self, node:Node) -> bool:
        """
        Work out a condition, no further than decides it.

        Args:
            node: the condition

        Returns:
            whether it holds
        """
        ret:bool = False

        match node[0]:
            case "not":
                ret = (not self._holds(node[1]))
            case "and":
                ret = ((self._holds(node[1])) and (self._holds(node[2])))
            case "or":
                ret = ((self._holds(node[1])) or (self._holds(node[2])))
            case _:
                left:int = self._value(node[2])
                right:int = self._value(node[3])
                ret = _compared(node[1], left, right)

        return ret

    def _value(self, node:Node) -> int:
        """
        Work out a value.

        Args:
            node: the expression

        Returns:
            it, wrapped
        """
        ret:int = 0

        match node[0]:
            case "number":
                ret = node[2]
            case "local":
                ret = self._held[node[2]]
            case "variable":
                ret = self._read(self.world.variables[node[2]][1], node[1])
            case "address":
                ret = self.world.buffer
            case "unary":
                operand:int = self._value(node[3])
                ret = ~operand

                if (node[2] == "-"):
                    ret = -operand
            case "binary":
                left:int = self._value(node[3])
                right:int = self._value(node[4])
                ret = _operated(node[2], left, right)
            case "convert":
                ret = self._value(node[2])
            case "load":
                ret = self._read(self._value(node[2]), node[1])
            case _:
                ret = self._called(node)

        ret = wrapped(ret, node[1])

        return ret

    def _called(self, node:Node) -> int:
        """
        Run a call.

        Args:
            node: the call

        Returns:
            what it gives back, unwrapped
        """
        given:list[int] = []

        for argument in node[3]:
            given.append(self._value(argument))

        address:int = self.world.variables[COUNTED][1]
        count:int = 0

        for place in range(4):
            count |= self.memory[address + place] << (place * 8)

        self.seen.append(("call", node[2], tuple(given)))

        changed:int = (count + 1) & 0xFFFFFFFF

        for place in range(4):
            self.memory[address + place] = (changed >> (place * 8)) & 0xFF

        ret:int = callee_result(node[2], tuple(given), count, self.world)

        return ret

    def _read(self, address:int, type_:str) -> int:
        """
        Read memory.

        Args:
            address: where
            type_: what is there

        Returns:
            it
        """
        size:int = bits(type_) // 8
        ret:int = 0

        for place in range(size):
            ret |= self.memory[address + place] << (place * 8)

        ret = wrapped(ret, type_)
        self.seen.append(("read", address, size, ret & 0xFFFFFFFF))

        return ret

    def _write(self, address:int, type_:str, value:int) -> None:
        """
        Write memory.

        Args:
            address: where
            type_: what is put there
            value: the value
        """
        size:int = bits(type_) // 8
        held:int = value & ((1 << (size * 8)) - 1)

        for place in range(size):
            self.memory[address + place] = (held >> (place * 8)) & 0xFF

        self.seen.append(("write", address, size, held))

def _compared(operator:str, left:int, right:int) -> bool:
    """
    Compare two values.

    Args:
        operator: the comparison
        left: one
        right: the other

    Returns:
        whether it holds
    """
    ret:bool = False

    match operator:
        case "==":
            ret = (left == right)
        case "!=":
            ret = (left != right)
        case "<":
            ret = (left < right)
        case "<=":
            ret = (left <= right)
        case ">":
            ret = (left > right)
        case _:
            ret = (left >= right)

    return ret

def _operated(operator:str, left:int, right:int) -> int:
    """
    Do an operator, as if with no limit on size.

    Args:
        operator: the operator
        left: one value
        right: the other

    Returns:
        the result, unwrapped
    """
    ret:int = 0

    match operator:
        case "+":
            ret = left + right
        case "-":
            ret = left - right
        case "%":
            # What is left has the dividend's sign, unlike Python's.
            ret = abs(left) % abs(right)

            if (left < 0):
                ret = -ret
        case "multiply":
            ret = left * right
        case "divide":
            # Toward zero, as the processors round.
            ret = abs(left) // abs(right)

            if ((left < 0) != (right < 0)):
                ret = -ret
        case "&":
            ret = left & right
        case "|":
            ret = left | right
        case "^":
            ret = left ^ right
        case "<<":
            # Past a word it is all out, and Python need not work it out.
            if (right < 32):
                ret = left << right
        case _:
            ret = left >> min(right, 32)

    return ret
