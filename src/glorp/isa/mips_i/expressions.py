"""
Lowering of portable expressions to MIPS I.

Every value in a register is a whole word: narrower ones are extended by
their sign. Things are worked out left to right, and each read or write
that is written is one load or store, as a variable may be hardware.
"""

from glorp import values
from glorp.isa.mips_i import emitter
from glorp.isa.mips_i.frame import (
    ARGUMENTS,
    FEWEST_TEMPS,
    Frame,
    Home,
    RESULT,
    SCRATCH,
    SLOT_BYTES,
    STACK,
    ZERO,
)
from glorp.lexparse.ast import (
    ASTBinaryOperation,
    ASTFunctionCall,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTUnaryOperation,
    Operator,
)
from glorp.portable import (
    integers,
    lowering,
)
from glorp.portable.labels import LabelMaker
from glorp.portable.checker import (
    Callee,
    Checked,
    Kind,
    SHIFTS,
)

WORD_BITS:int = 32
"""
How wide a register is.
"""

LOADS:dict[str, str] = {
    "UInt8":  "lbu",
    "Int8":  "lb",
    "UInt16": "lhu",
    "Int16": "lh",
    "UInt32": "lw",
    "Int32": "lw",
}
"""
What loads each type.
"""

STORES:dict[int, str] = {
    1: "sb",
    2: "sh",
    4: "sw",
}
"""
What stores each number of bytes.
"""

ON_REGISTERS:dict[Operator, str] = {
    Operator.ADD:      "addu",
    Operator.SUBTRACT: "subu",
    Operator.BIT_AND:  "and",
    Operator.BIT_OR:   "or",
    Operator.BIT_XOR:  "xor",
}
"""
What does each operator on two registers.
"""

ON_CONSTANT:dict[Operator, str] = {
    Operator.ADD:      "addiu",
    Operator.SUBTRACT: "addiu",
    Operator.BIT_AND:  "andi",
    Operator.BIT_OR:   "ori",
    Operator.BIT_XOR:  "xori",
}
"""
What does each with a constant. A subtraction adds the negative.
"""

NO_CONSTANT:frozenset[Operator] = frozenset((
    Operator.MULTIPLY,
    Operator.DIVIDE,
    Operator.MODULO,
))
"""
The operators with no instruction that holds a number: it is put in a
register first.
"""

COMMUTATIVE:frozenset[Operator] = frozenset((
    Operator.ADD,
    Operator.BIT_AND,
    Operator.BIT_OR,
    Operator.BIT_XOR,
))
"""
The operators that can have a constant turned round to the right.
"""

OPPOSITE:dict[Operator, Operator] = {
    Operator.EQUAL:         Operator.NOT_EQUAL,
    Operator.NOT_EQUAL:     Operator.EQUAL,
    Operator.LESS:          Operator.GREATER_EQUAL,
    Operator.GREATER_EQUAL: Operator.LESS,
    Operator.GREATER:       Operator.LESS_EQUAL,
    Operator.LESS_EQUAL:    Operator.GREATER,
}
"""
What holds exactly when each comparison does not.
"""


class Expressions(LabelMaker):
    """
    Lowers the expressions of one checked body.
    """

    def __init__(
        self,
        checked:Checked,
        frame:Frame,
        out:emitter.Emitter,
    ) -> None:
        """
        Get ready to lower.

        Args:
            checked: the body
            frame: hands out its registers
            out: where instructions are written
        """
        super().__init__()
        self._checked:Checked = checked
        self._frame:Frame = frame
        self._out:emitter.Emitter = out

    def assign(self, target:ASTReference, value:ASTNode) -> None:
        """
        Lower an assignment.

        Args:
            target: what is assigned
            value: the expression
        """
        if (target.name in self._frame.homes):
            self.put(value, self._frame.homes[target.name])
        else:
            variable:values.Variable = self._checked.variables[target]
            type_:str = self._checked.types[value]
            held:str = self.evaluate(value)

            _check_aligned(variable, type_)
            self._out.op("lui", SCRATCH, emitter.carried_high(target))
            self._out.op(
                STORES[integers.byte_count(type_)],
                held,
                emitter.place(emitter.low(target), SCRATCH),
            )
            self._frame.release(held)

    def put(self, node:ASTNode, home:Home) -> None:
        """
        Work a value out into a home.

        Args:
            node: the expression
            home: the home
        """
        if (isinstance(home, str)):
            self.evaluate(node, home)
        else:
            held:str = self.evaluate(node)
            self._out.op("sw", held, emitter.place(home, STACK))
            self._frame.release(held)

    def call_statement(self, node:ASTFunctionCall) -> None:
        """
        Lower a call that stands by itself.

        Args:
            node: the call
        """
        match self._checked.calls[node]["kind"]:
            case Kind.CALL:
                # Its result is dropped, so it is left where it is.
                self._call(node)
            case Kind.STORE:
                self._store(node)
            case _:
                # A load alone still reads, as that may be the point.
                self._frame.release(self.evaluate(node))

    def evaluate(self, node:ASTNode, into:str|None=None) -> str:
        """
        Work a value out.

        Args:
            node: the expression
            into: the register it has to end in, which is written only by
                  the last of it, or None for any

        Returns:
            the register it is in, which the caller releases

        Raises:
            TypeError: on what is no value, which checking does not allow
        """
        ret:str = ZERO

        match node:
            case ASTNumber():
                ret = self._number(node, into)
            case ASTReference():
                if (node.name in self._frame.homes):
                    ret = self._from_home(self._frame.homes[node.name], into)
                else:
                    ret = self._variable(node, into)
            case ASTUnaryOperation():
                ret = self._unary(node, into)
            case ASTBinaryOperation():
                ret = self._binary(node, into)
            case ASTFunctionCall():
                ret = self._named(node, into)
            case _:
                raise TypeError(f"{type(node).__name__} is not a value")

        return ret

    def jump_if(self, node:ASTNode, label:str, holds:bool) -> None:
        """
        Jump when a condition does hold, or when it does not.

        Args:
            node: the condition
            label: where to
            holds: which of the two
        """
        match node.operator:
            case Operator.NOT:
                self.jump_if(node.operand, label, (not holds))
            case Operator.AND | Operator.OR:
                self._jump_if_joined(node, label, holds)
            case _:
                self._jump_if_compared(node, label, holds)

    def _jump_if_joined(
        self,
        node:ASTBinaryOperation,
        label:str,
        holds:bool,
    ) -> None:
        """
        Jump on an "and" or an "or", working out no more than decides it.

        Args:
            node: the condition
            label: where to
            holds: whether to jump when it holds, or when it does not
        """
        lowering.jump_if_joined(self, self._out, node, label, holds)

    def _jump_if_compared(
        self,
        node:ASTBinaryOperation,
        label:str,
        holds:bool,
    ) -> None:
        """
        Jump on a comparison.

        Args:
            node: the comparison
            label: where to
            holds: whether to jump when it holds, or when it does not
        """
        operator:Operator = node.operator

        if (not holds):
            operator = OPPOSITE[operator]

        if (operator in (Operator.EQUAL, Operator.NOT_EQUAL)):
            mnemonic:str = "beq"

            if (operator == Operator.NOT_EQUAL):
                mnemonic = "bne"

            left, right = self._pair(node.left, node.right)
            self._frame.release(left)
            self._frame.release(right)
            self._out.branch(mnemonic, left, right, label)
        else:
            self._jump_if_ordered(node, operator, label)

    def _jump_if_ordered(
        self,
        node:ASTBinaryOperation,
        operator:Operator,
        label:str,
    ) -> None:
        """
        Jump on which of two is less.

        Args:
            node: the comparison as written
            operator: the comparison to jump on
            label: where to
        """
        less:str = "sltu"
        less_than_constant:str = "sltiu"
        mnemonic:str = "bne"

        if (integers.is_signed(self._checked.types[node.left])):
            less = "slt"
            less_than_constant = "slti"

        # "a >= b" is "not a < b", and "a <= b" is "not b < a".
        if (operator in (Operator.GREATER_EQUAL, Operator.LESS_EQUAL)):
            mnemonic = "beq"

        is_turned:bool = (
            operator in (Operator.GREATER, Operator.LESS_EQUAL)
        )
        is_short:bool = False

        if ((not is_turned) and (isinstance(node.right, ASTNumber))):
            is_short = emitter.is_signed_half(node.right.value)

        if (is_short):
            held:str = self.evaluate(node.left)
            self._out.op(
                less_than_constant,
                SCRATCH,
                held,
                emitter.as_signed(node.right.value),
            )
            self._frame.release(held)
        else:
            left, right = self._pair(node.left, node.right)

            if (is_turned):
                self._out.op(less, SCRATCH, right, left)
            else:
                self._out.op(less, SCRATCH, left, right)

            self._frame.release(left)
            self._frame.release(right)

        self._out.branch(mnemonic, SCRATCH, ZERO, label)

    def _destination(self, into:str|None, *used:str) -> str:
        """
        Say where a result goes, giving back what made it.

        Args:
            into: where it has to go, or None
            used: the registers it is made from

        Returns:
            the register
        """
        ret:str|None = into

        for register in used:
            self._frame.release(register)

        if (ret is None):
            ret = self._frame.acquire()

        return ret

    def _number(self, node:ASTNumber, into:str|None) -> str:
        """
        Lower a number.

        Args:
            node: the number
            into: where it has to end, or None

        Returns:
            where it is
        """
        ret:str = ZERO

        if (into is not None):
            self._out.constant(into, node.value)
            ret = into
        elif (node.value != 0):
            ret = self._frame.acquire()
            self._out.constant(ret, node.value)
        else:
            # There is a register that is zero already.
            ret = ZERO

        return ret

    def _from_home(self, home:Home, into:str|None) -> str:
        """
        Read a home.

        Args:
            home: the home
            into: where it has to end, or None

        Returns:
            where it is
        """
        ret:str = ZERO

        if (isinstance(home, int)):
            ret = self._destination(into)
            self._out.op("lw", ret, emitter.place(home, STACK))
        elif (into is not None):
            self._out.move(into, home)
            ret = into
        else:
            ret = home

        return ret

    def _variable(self, node:ASTReference, into:str|None) -> str:
        """
        Read one of the map's variables.

        Args:
            node: its name
            into: where it has to end, or None

        Returns:
            where it is
        """
        variable:values.Variable = self._checked.variables[node]
        type_:str = self._checked.types[node]
        ret:str = self._destination(into)

        _check_aligned(variable, type_)
        self._out.op("lui", SCRATCH, emitter.carried_high(node))
        self._out.op(
            LOADS[type_],
            ret,
            emitter.place(emitter.low(node), SCRATCH),
        )

        return ret

    def _unary(self, node:ASTUnaryOperation, into:str|None) -> str:
        """
        Lower an operator before one value.

        Args:
            node: the operation
            into: where it has to end, or None

        Returns:
            where it is
        """
        type_:str = self._checked.types[node]
        held:str = self.evaluate(node.operand)
        ret:str = self._destination(into, held)

        if (node.operator == Operator.SUBTRACT):
            self._out.op("subu", ret, ZERO, held)
            self._extend(ret, ret, type_)
        else:
            self._out.op("nor", ret, held, ZERO)

            # Turned over, a signed value is extended still.
            if (not integers.is_signed(type_)):
                self._extend(ret, ret, type_)

        return ret

    def _binary(self, node:ASTBinaryOperation, into:str|None) -> str:
        """
        Lower an operator between two values.

        Args:
            node: the operation
            into: where it has to end, or None

        Returns:
            where it is
        """
        ret:str = ZERO
        operator:Operator = node.operator
        left:ASTNode = node.left
        right:ASTNode = node.right
        type_:str = self._checked.types[node]

        if ((operator in COMMUTATIVE) and (isinstance(left, ASTNumber))):
            left, right = right, left

        if (_takes_constant(operator, right)):
            held:str = self.evaluate(left)
            ret = self._destination(into, held)
            self._on_constant(operator, ret, held, right.value, type_)
        else:
            first, second = self._pair(left, right)
            ret = self._destination(into, first, second)

            if (operator in SHIFTS):
                self._shift(operator, ret, first, second, type_)
            elif (operator == Operator.MODULO):
                self._divide(first, second, type_)
                # The remainder of values in their range is in it too.
                self._out.op("mfhi", ret)
            elif (operator == Operator.DIVIDE):
                self._divide(first, second, type_)
                self._out.op("mflo", ret)
            elif (operator == Operator.MULTIPLY):
                # The low word of a product is the same with signs or without.
                self._out.op("multu", first, second)
                self._out.op("mflo", ret)
            else:
                self._out.op(ON_REGISTERS[operator], ret, first, second)

        # Only these can leave a narrow type's range.
        if (operator in (
            Operator.ADD,
            Operator.SUBTRACT,
            Operator.SHIFT_LEFT,
            Operator.MULTIPLY,
            Operator.DIVIDE,
        )):
            self._extend(ret, ret, type_)

        return ret

    def _on_constant(
        self,
        operator:Operator,
        into:str,
        held:str,
        value:int,
        type_:str,
    ) -> None:
        """
        Lower an operator with a constant on its right.

        Args:
            operator: the operator
            into: where the result goes
            held: the left value
            value: the constant
            type_: the type
        """
        match operator:
            case Operator.SHIFT_LEFT:
                self._out.op("sll", into, held, value)
            case Operator.SHIFT_RIGHT:
                mnemonic:str = "srl"

                if (integers.is_signed(type_)):
                    mnemonic = "sra"

                self._out.op(mnemonic, into, held, value)
            case Operator.ADD:
                self._out.op("addiu", into, held, emitter.as_signed(value))
            case Operator.SUBTRACT:
                self._out.op("addiu", into, held, emitter.as_signed(-value))
            case _:
                self._out.op(
                    ON_CONSTANT[operator],
                    into,
                    held,
                    value & emitter.WORD_MASK,
                )

    def _shift(
        self,
        operator:Operator,
        into:str,
        held:str,
        count:str,
        type_:str,
    ) -> None:
        """
        Shift by a register, as if every bit were shifted out one by one.

        MIPS takes the count's low five bits, so 32 and up are seen to
        first: they give 0, or all sign for a signed shift right.

        Args:
            operator: which way
            into: where the result goes, which may be either of the others
            held: what is shifted
            count: how far
            type_: the type
        """
        self._out.op("sltiu", SCRATCH, count, WORD_BITS)

        if ((operator == Operator.SHIFT_RIGHT) and
            (integers.is_signed(type_))):
            # It is 0, or all ones, which makes the count 31.
            self._out.op("addiu", SCRATCH, SCRATCH, -1)
            self._out.op("or", SCRATCH, count, SCRATCH)
            self._out.op("srav", into, held, SCRATCH)
        else:
            mnemonic:str = "srlv"

            if (operator == Operator.SHIFT_LEFT):
                mnemonic = "sllv"

            # It is all ones, or 0, which the result is masked with.
            self._out.op("subu", SCRATCH, ZERO, SCRATCH)
            self._out.op(mnemonic, into, held, count)
            self._out.op("and", into, into, SCRATCH)

    def _extend(self, into:str, held:str, type_:str) -> None:
        """
        Make a word what a type's value is in a register.

        Args:
            into: where the result goes
            held: the word
            type_: the type
        """
        width:int = integers.bits(type_)

        if (width == WORD_BITS):
            self._out.move(into, held)
        elif (integers.is_signed(type_)):
            self._out.op("sll", into, held, WORD_BITS - width)
            self._out.op("sra", into, into, WORD_BITS - width)
        else:
            self._out.op("andi", into, held, (1 << width) - 1)

    def _is_stable(self, node:ASTNode) -> bool:
        """
        Say whether a value is the same whenever it is worked out.

        Args:
            node: the expression

        Returns:
            True for a number or a local
        """
        ret:bool = isinstance(node, ASTNumber)

        if (isinstance(node, ASTReference)):
            ret = (node.name in self._frame.homes)

        return ret

    def _pair(self, left:ASTNode, right:ASTNode) -> tuple[str, str]:
        """
        Work out two values, the left first.

        Args:
            left: one
            right: the other

        Returns:
            where they are, for the next instructions only
        """
        first:str = ZERO
        second:str = ZERO

        if (self._is_stable(left)):
            # Nothing can change it, so it need not wait in a register.
            second = self.evaluate(right)
            first = self.evaluate(left)
        elif (
            (self._checked.has_call(right)) or
            (self._frame.free_count < FEWEST_TEMPS)
        ):
            home:Home = self._frame.park()

            self.put(left, home)
            second = self.evaluate(right)
            first = self._from_home(home, None)
            self._frame.unpark(home)
        else:
            first = self.evaluate(left)
            second = self.evaluate(right)

        ret:tuple[str, str] = (first, second)

        return ret

    def _named(self, node:ASTFunctionCall, into:str|None) -> str:
        """
        Lower what is written as a call and is a value.

        Args:
            node: the call
            into: where it has to end, or None

        Returns:
            where it is

        Raises:
            TypeError: for a store, which checking does not allow
        """
        ret:str = ZERO
        callee:Callee = self._checked.calls[node]

        match callee["kind"]:
            case Kind.CALL:
                self._call(node)
                ret = self._destination(into)

                # A callee is not trusted to have extended it.
                self._extend(ret, RESULT, callee["type"])
            case Kind.CONVERT:
                ret = self._conversion(node.arguments[0], callee["type"], into)
            case Kind.LOAD:
                ret = self._load(node.arguments[0], callee["type"], into)
            case Kind.ADDRESS_OF:
                ret = self._destination(into)
                named:ASTReference = node.arguments[0]
                self._out.op("lui", ret, emitter.carried_high(named))
                self._out.op("addiu", ret, ret, emitter.low(named))
            case Kind.LOCAL_ADDRESS:
                ret = self._destination(into)
                self._out.op(
                    "addiu",
                    ret,
                    STACK,
                    self._frame.arrays[node.arguments[0].name],
                )
            case Kind.PUSH | Kind.PULL:
                raise ValueError(
                    "MIPS I has no stack to push on or pull off: its stack " +
                    "is memory that a register points into, so it is " +
                    "reached as an array or a load and a store"
                )
            case _:
                raise TypeError("A store is not a value")

        return ret

    def _divide(self, left:str, right:str, type_:str) -> None:
        """
        Divide into LO, with the remainder in HI.

        Args:
            left: the register of the dividend
            right: the register of the divisor
            type_: their type
        """
        mnemonic:str = "divu"

        if (integers.is_signed(type_)):
            mnemonic = "div"

        self._out.op(mnemonic, left, right)

    def _conversion(
        self,
        node:ASTNode,
        type_:str,
        into:str|None,
    ) -> str:
        """
        Lower a conversion.

        Args:
            node: what is converted
            type_: what to
            into: where it has to end, or None

        Returns:
            where it is
        """
        ret:str = ZERO
        was:str = self._checked.types[node]

        # Extended already, it is the same word in any type that holds it.
        if (
            (integers.bits(type_) == WORD_BITS) or
            (integers.holds_all(type_, was))
        ):
            ret = self.evaluate(node, into)
        else:
            held:str = self.evaluate(node)
            ret = self._destination(into, held)
            self._extend(ret, held, type_)

        return ret

    def _load(self, node:ASTNode, type_:str, into:str|None) -> str:
        """
        Lower a load at a computed address.

        Args:
            node: the address
            type_: what is there
            into: where it has to end, or None

        Returns:
            where it is
        """
        base, offset = self._split_address(node, type_)
        held:str = self.evaluate(base)
        ret:str = self._destination(into, held)

        self._out.op(LOADS[type_], ret, emitter.place(offset, held))

        return ret

    def _store(self, node:ASTFunctionCall) -> None:
        """
        Lower a store at a computed address.

        Args:
            node: the store
        """
        type_:str = self._checked.calls[node]["type"]
        base, offset = self._split_address(node.arguments[0], type_)
        address, held = self._pair(base, node.arguments[1])

        self._out.op(
            STORES[integers.byte_count(type_)],
            held,
            emitter.place(offset, address),
        )
        self._frame.release(address)
        self._frame.release(held)

    def _split_address(
        self,
        node:ASTNode,
        type_:str,
    ) -> tuple[ASTNode, int]:
        """
        Split a short constant off the end of an address.

        Args:
            node: the address
            type_: what is there

        Returns:
            the base, and what the instruction adds

        Raises:
            ValueError: when it is a number no such value can be at
        """
        base:ASTNode = node
        offset:int = 0

        if (isinstance(node, ASTNumber)):
            if ((node.value % integers.byte_count(type_)) != 0):
                raise ValueError(
                    f"No {type_} can be at {node.value:#x}, which is not " +
                    "aligned for one"
                )
        elif (isinstance(node, ASTBinaryOperation)):
            if ((node.operator == Operator.ADD) and
                (isinstance(node.right, ASTNumber))):
                if (emitter.is_signed_half(node.right.value)):
                    base = node.left
                    offset = emitter.as_signed(node.right.value)
        else:
            # Anything else is all base.
            pass

        ret:tuple[ASTNode, int] = (base, offset)

        return ret

    def _call(self, node:ASTFunctionCall) -> None:
        """
        Lower a call, leaving its result where it was given.

        An argument is put in place as soon as nothing after it can spoil
        that, and waits in a home until then.

        Args:
            node: the call
        """
        arguments:list[ASTNode] = node.arguments
        last_call:int = -1
        said:list[str|None] = (
            self._checked.calls[node].get("registers") or []
        )

        for number, register in enumerate(said):
            if (register not in (None, f"a{number}")):
                raise ValueError(
                    f"{node.name}: its argument {number + 1} is said to be " +
                    f"in {register}, and MIPS I passes it in a{number} only"
                )
        waiting:list[tuple[int, Home|None]] = []

        for number, argument in enumerate(arguments):
            if (self._checked.has_call(argument)):
                last_call = number

        for number, argument in enumerate(arguments):
            if (self._is_stable(argument)):
                waiting.append((number, None))
            elif (number < last_call):
                home:Home = self._frame.park()

                self.put(argument, home)
                waiting.append((number, home))
            else:
                self.put(argument, _argument_home(number))

        for number, home in waiting:
            if (home is None):
                self.put(arguments[number], _argument_home(number))
            else:
                self._place_parked(number, home)
                self._frame.unpark(home)

        self._out.op("jal", ASTReference(node.name))
        self._out.no_op()

    def _place_parked(self, number:int, home:Home) -> None:
        """
        Put a waiting argument where it is passed.

        Args:
            number: which argument
            home: where it waited
        """
        target:Home = _argument_home(number)

        if (isinstance(target, str)):
            self._from_home(home, target)
        else:
            held:str = self._from_home(home, None)
            self._out.op("sw", held, emitter.place(target, STACK))
            self._frame.release(held)

def _argument_home(number:int) -> Home:
    """
    Say where an argument is passed.

    Args:
        number: which, from 0

    Returns:
        its register, or its offset from sp
    """
    ret:Home = number * SLOT_BYTES

    if (number < len(ARGUMENTS)):
        ret = ARGUMENTS[number]

    return ret

def _takes_constant(operator:Operator, right:ASTNode) -> bool:
    """
    Say whether one instruction can hold an operator's right value.

    Args:
        operator: the operator
        right: the value

    Returns:
        True when it is a number that fits
    """
    ret:bool = False

    if ((isinstance(right, ASTNumber)) and (operator not in NO_CONSTANT)):
        if (operator in SHIFTS):
            ret = True
        elif (operator == Operator.ADD):
            ret = emitter.is_signed_half(right.value)
        elif (operator == Operator.SUBTRACT):
            ret = emitter.is_signed_half(-right.value)
        else:
            ret = ((right.value & emitter.WORD_MASK) <= emitter.HALF_MASK)

    return ret

def _check_aligned(variable:values.Variable, type_:str) -> None:
    """
    Refuse a variable that a plain load or store would trap on.

    Args:
        variable: the variable
        type_: its type

    Raises:
        NotImplementedError: when it is not aligned
    """
    if ((variable["span"].start.offset % integers.byte_count(type_)) != 0):
        raise NotImplementedError(
            f"{variable['name']} is a {type_} at an address that is not " +
            "aligned for one, and reading that in pieces is not built"
        )
