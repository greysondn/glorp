"""
Lowering of portable expressions to the 65816.

Things are worked out left to right. Each read or write that is written is
one access, as a variable may be hardware, but for 32 bits, which are two
of 16 with the low first: the processor has no wider.
"""

from collections.abc import Mapping

from glorp.isa.w65816 import (
    emitter,
    operations,
    state as states,
)
from glorp.isa.w65816.frame import (
    FAR,
    Frame,
    Value,
    WORD_BITS,
    WORD_BYTES,
    Word,
    words_in,
)
from glorp.lexparse.ast import (
    ASTBinaryOperation,
    ASTFunctionCall,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTUnaryOperation,
    Operator,
    Part,
)
from glorp.portable import (
    integers,
    lowering,
)
from glorp.portable.checker import (
    Checked,
    Kind,
    SHIFTS,
)

BOTH_BYTES:int = 0x101
"""
What times a bank gives a word with that bank in each byte.
"""


class Expressions:
    """
    Lowers the expressions of one checked body.
    """

    def __init__(
        self,
        checked:Checked,
        frame:Frame,
        out:emitter.Emitter,
        entered:Mapping[ASTNode, states.State],
        conventions:Mapping[ASTNode, str],
    ) -> None:
        """
        Get ready to lower.

        Args:
            checked: the body
            frame: hands out its slots
            out: where instructions are written
            entered: the state that each call has to make
            conventions: how each call is made
        """
        self._checked:Checked = checked
        self._frame:Frame = frame
        self._out:emitter.Emitter = out
        self._entered:Mapping[ASTNode, states.State] = entered
        self._conventions:Mapping[ASTNode, str] = conventions
        self.operations:operations.Operations = operations.Operations(out)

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
            held:Value = self.evaluate(value)

            self._write(held, self._checked.types[value], target)
            self._frame.release(held)

    def put(self, node:ASTNode, into:Value) -> None:
        """
        Work a value out into slots, writing them last.

        Args:
            node: the expression
            into: the slots
        """
        held:Value = self.evaluate(node)

        for place, word in enumerate(held):
            self._out.copy(into[place], word)

        self._frame.release(held)

    def call_statement(self, node:ASTFunctionCall) -> None:
        """
        Lower a call that stands by itself.

        Args:
            node: the call
        """
        match self._checked.calls[node]["kind"]:
            case Kind.CALL:
                self._call(node, ())
            case Kind.STORE:
                self._store(node)
            case _:
                # A load alone still reads, as that may be the point.
                self._frame.release(self.evaluate(node))

    def evaluate(self, node:ASTNode) -> Value:
        """
        Work a value out.

        Args:
            node: the expression

        Returns:
            its words, which the caller releases

        Raises:
            TypeError: on what is no value, which checking does not allow
        """
        ret:Value = ()

        match node:
            case ASTNumber():
                ret = self._number(node)
            case ASTReference():
                if (node.name in self._frame.homes):
                    # No expression changes a local, so it need not be copied.
                    ret = self._frame.homes[node.name]
                else:
                    ret = self._read(self._checked.types[node], node)
            case ASTUnaryOperation():
                ret = self._unary(node)
            case ASTBinaryOperation():
                ret = self._binary(node)
            case ASTFunctionCall():
                ret = self._named(node)
            case _:
                raise TypeError(f"{type(node).__name__} is not a value")

        return ret

    def new_label(self, word:str) -> str:
        """
        Name a label that nothing else is called.

        Args:
            word: what it is for

        Returns:
            the name
        """
        ret:str = self.operations.new_label(word)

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
                operator:Operator = node.operator

                if (not holds):
                    operator = operations.OPPOSITE[operator]

                left:Value = self.evaluate(node.left)
                right:Value = self.evaluate(node.right)

                self.operations.jump_compared(
                    operator,
                    left,
                    right,
                    self._checked.types[node.left],
                    label,
                )
                self._frame.release(left)
                self._frame.release(right)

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

    def _number(self, node:ASTNumber) -> Value:
        """
        Split a number into immediate words.

        Args:
            node: the number

        Returns:
            them
        """
        words:list[Word] = []

        for place in range(words_in(self._checked.types[node])):
            part:int = node.value >> (place * WORD_BITS)
            words.append(ASTNumber(part & emitter.WORD_MASK))

        ret:Value = tuple(words)

        return ret

    def _unary(self, node:ASTUnaryOperation) -> Value:
        """
        Lower an operator before one value.

        Args:
            node: the operation

        Returns:
            its words
        """
        type_:str = self._checked.types[node]
        held:Value = self.evaluate(node.operand)
        ret:Value = self._frame.acquire(words_in(type_))

        self.operations.unary(node.operator, ret, held, type_)
        self._frame.release(held)

        return ret

    def _binary(self, node:ASTBinaryOperation) -> Value:
        """
        Lower an operator between two values.

        Args:
            node: the operation

        Returns:
            its words
        """
        ret:Value = ()
        type_:str = self._checked.types[node]
        left:Value = self.evaluate(node.left)

        if (node.operator in SHIFTS):
            ret = self._shift(node, left, type_)
        elif (node.operator == Operator.MODULO):
            right = self.evaluate(node.right)
            ret = self._divided(left, right, type_, True)
            self._frame.release(right)
        else:
            right:Value = self.evaluate(node.right)
            ret = self._frame.acquire(words_in(type_))

            self.operations.binary(node.operator, ret, left, right, type_)
            self._frame.release(right)

        self._frame.release(left)

        return ret

    def _shift(
        self,
        node:ASTBinaryOperation,
        held:Value,
        type_:str,
    ) -> Value:
        """
        Lower a shift.

        Args:
            node: the shift
            held: what is shifted
            type_: its type

        Returns:
            its words
        """
        count:Value = ()
        is_number:bool = isinstance(node.right, ASTNumber)

        if (not is_number):
            count = self.evaluate(node.right)

        ret:Value = self._frame.acquire(words_in(type_))

        for place, word in enumerate(held):
            self._out.copy(ret[place], word)

        if (is_number):
            self.operations.shift_by_number(
                node.operator,
                ret,
                node.right.value,
                type_,
            )
        else:
            self.operations.shift_by_value(node.operator, ret, count, type_)
            self._frame.release(count)

        return ret

    def _named(self, node:ASTFunctionCall) -> Value:
        """
        Lower what is written as a call and is a value.

        Args:
            node: the call

        Returns:
            its words

        Raises:
            TypeError: for a store, which checking does not allow
        """
        ret:Value = ()
        type_:str|None = self._checked.calls[node]["type"]

        match self._checked.calls[node]["kind"]:
            case Kind.CALL:
                ret = self._frame.acquire(words_in(type_))
                self._call(node, ret)
            case Kind.CONVERT:
                ret = self._conversion(node.arguments[0], type_)
            case Kind.LOAD:
                address:Value = self.evaluate(node.arguments[0])
                ret = self._read(type_, address)
                self._frame.release(address)
            case Kind.ADDRESS_OF:
                named:ASTReference = node.arguments[0]
                ret = (
                    ASTReference(
                        named.name,
                        addend=named.addend,
                        part=Part.LOW,
                    ),
                    ASTReference(
                        named.name,
                        addend=named.addend,
                        part=Part.BANK,
                    ),
                )
            case Kind.LOCAL_ADDRESS:
                # The stack is in bank 0, and the array is that far on.
                ret = self._frame.acquire(words_in(type_))
                self._out.op("tsc")
                self._out.op("clc")
                self._out.on_word("adc", ASTNumber(
                    self._frame.arrays[node.arguments[0].name] +
                    self._out.pushed
                ))
                self._out.on_word("sta", ret[0])
                self._out.copy(ret[1], ASTNumber(0))
            case Kind.MULTIPLY | Kind.DIVIDE:
                ret = self._multiplied(node, type_)
            case _:
                raise TypeError("A store is not a value")

        return ret

    def _multiplied(self, node:ASTFunctionCall, type_:str) -> Value:
        """
        Lower a multiplication or a division, which the processor has no
        instruction for: a loop is written where it stands, a turn for each
        bit.

        Args:
            node: the call
            type_: the type of both values and of the result

        Returns:
            its words
        """
        left:Value = self.evaluate(node.arguments[0])
        right:Value = self.evaluate(node.arguments[1])
        count:int = words_in(type_)
        ret:Value = ()

        if (self._checked.calls[node]["kind"] == Kind.MULTIPLY):
            ret = self._frame.acquire(count)
            working:list[Value] = [
                self._frame.acquire(count) for _ in range(2)
            ]
            self.operations.multiply(ret, left, right, type_, *working)

            for value in working:
                self._frame.release(value)
        else:
            ret = self._divided(left, right, type_, False)

        for value in (left, right):
            self._frame.release(value)

        return ret

    def _divided(
        self,
        left:Value,
        right:Value,
        type_:str,
        wants_remainder:bool,
    ) -> Value:
        """
        Write the loop that divides, which finds the quotient and what is
        left over at once.

        Args:
            left: the dividend
            right: the divisor
            type_: their type
            wants_remainder: whether what is left over is asked for, and not
                             the quotient

        Returns:
            the words asked for
        """
        count:int = words_in(type_)
        quotient:Value = self._frame.acquire(count)
        divisor:Value = self._frame.acquire(count)
        remainder:Value = self._frame.acquire(count)
        trial:Value = self._frame.acquire(count)
        sign:Value = self._frame.acquire(1)

        self.operations.divide(
            quotient, left, right, type_, divisor, remainder, trial, sign,
            wants_remainder,
        )
        ret:Value = quotient
        unwanted:Value = remainder

        if (wants_remainder):
            ret = remainder
            unwanted = quotient

        for value in (unwanted, divisor, trial, sign):
            self._frame.release(value)

        return ret

    def _conversion(self, node:ASTNode, type_:str) -> Value:
        """
        Lower a conversion.

        Args:
            node: what is converted
            type_: what to

        Returns:
            its words
        """
        was:str = self._checked.types[node]
        held:Value = self.evaluate(node)
        ret:Value = held

        # Extended already, it is the same words in any type that holds it,
        # and in any that fills them.
        is_same:bool = (
            (words_in(type_) == words_in(was)) and
            (
                (integers.bits(type_) >= WORD_BITS) or
                (integers.holds_all(type_, was))
            )
        )

        if (not is_same):
            ret = self._frame.acquire(words_in(type_))
            self.operations.convert(ret, held, type_, was)
            self._frame.release(held)

        return ret

    def _read(self, type_:str, source:ASTReference|Value) -> Value:
        """
        Read memory.

        Args:
            type_: what is there
            source: a variable's name, or the words of an address

        Returns:
            what is read
        """
        ret:Value = self._frame.acquire(words_in(type_))
        is_byte:bool = (integers.bits(type_) < WORD_BITS)

        self._reach(source)

        for place, word in enumerate(ret):
            if (is_byte):
                self._out.set_flags(states.M_BIT)

            self._out.op("lda", _accessed(source, place * WORD_BYTES))

            if (is_byte):
                self._out.clear_flags(states.M_BIT)
                self.operations.extend(type_)

            self._out.on_word("sta", word)

        self._let_go(source)

        return ret

    def _write(
        self,
        held:Value,
        type_:str,
        target:ASTReference|Value,
    ) -> None:
        """
        Write memory.

        Args:
            held: the value
            type_: its type
            target: a variable's name, or the words of an address
        """
        is_byte:bool = (integers.bits(type_) < WORD_BITS)

        self._reach(target)

        for place, word in enumerate(held):
            self._out.on_word("lda", word)

            if (is_byte):
                self._out.set_flags(states.M_BIT)

            self._out.op("sta", _accessed(target, place * WORD_BYTES))

            if (is_byte):
                self._out.clear_flags(states.M_BIT)

        self._let_go(target)

    def _store(self, node:ASTFunctionCall) -> None:
        """
        Lower a store at a computed address.

        Args:
            node: the store
        """
        type_:str = self._checked.calls[node]["type"]
        address:Value = self.evaluate(node.arguments[0])
        held:Value = self.evaluate(node.arguments[1])

        self._write(held, type_, address)
        self._frame.release(address)
        self._frame.release(held)

    def _reach(self, place:ASTReference|Value) -> None:
        """
        Point the data bank and X at an address, where it is worked out.

        Args:
            place: a variable's name, which needs neither, or an address
        """
        if (isinstance(place, tuple)):
            self._out.op("phb")
            self._out.pushed += 1
            self._out.on_word("lda", place[1])
            self._out.op("pha")
            self._out.pushed += WORD_BYTES
            self._out.op("plb")
            self._out.pushed -= 1
            self._out.on_word("lda", place[0])
            self._out.op("tax")

    def _let_go(self, place:ASTReference|Value) -> None:
        """
        Put back what reaching an address moved.

        Args:
            place: what was reached
        """
        if (isinstance(place, tuple)):
            # The first is only the other byte of the word that was pushed.
            self._out.op("plb")
            self._out.op("plb")
            self._out.pushed -= WORD_BYTES

    def _call(self, node:ASTFunctionCall, into:Value) -> None:
        """
        Lower a call.

        Args:
            node: the call
            into: the slots for its result, or none when that is dropped
        """
        held:list[Value] = []
        passed:list[Word] = []

        for argument in node.arguments:
            value:Value = self.evaluate(argument)

            held.append(value)
            passed.extend(value)

        entered:states.State = self._entered[node]

        self._enter(entered)

        # A is last, as the other two are loaded through it.
        for place in reversed(range(len(passed))):
            self._out.on_word("lda", passed[place])

            if (place == 2):
                self._out.op("tay")
            elif (place == 1):
                self._out.op("tax")
            else:
                # The first word is passed in A itself.
                pass

        flags:int = (entered.m * states.M_BIT) | (entered.x * states.X_BIT)
        self._out.set_flags(flags)

        mnemonic:str = "jsr"
        kind:str = "absolute"

        if (self._conventions[node] == FAR):
            mnemonic = "jsl"
            kind = "long"

        self._out.op(mnemonic, ASTOperand(kind, [ASTReference(node.name)]))
        self._out.clear_flags(emitter.AT_HOME)

        for place, slot in enumerate(into):
            if (place > 0):
                self._out.op("txa")

            # A callee is not trusted to have extended it.
            self.operations.extend(self._checked.calls[node]["type"])
            self._out.on_word("sta", slot)

        self._leave(entered)

        for value in held:
            self._frame.release(value)

    def _enter(self, entered:states.State) -> None:
        """
        Set the data bank and direct page that a callee is said to want.

        Args:
            entered: the state it wants
        """
        if (entered.db is not None):
            self._out.op("phb")
            self._out.immediate("pea", entered.db * BOTH_BYTES)
            self._out.op("plb")
            self._out.op("plb")
            self._out.pushed += 1

        if (entered.dp is not None):
            self._out.op("phd")
            self._out.immediate("pea", entered.dp)
            self._out.op("pld")
            self._out.pushed += WORD_BYTES

    def _leave(self, entered:states.State) -> None:
        """
        Put back the data bank and direct page after a call.

        Args:
            entered: the state it wanted
        """
        if (entered.dp is not None):
            self._out.op("pld")
            self._out.pushed -= WORD_BYTES

        if (entered.db is not None):
            self._out.op("plb")
            self._out.pushed -= 1

def _accessed(place:ASTReference|Value, offset:int) -> ASTOperand:
    """
    Write the operand that gets at memory.

    Args:
        place: a variable's name, or an address that is reached already
        offset: how many bytes into it

    Returns:
        the operand
    """
    ret:ASTOperand|None = None

    if (isinstance(place, tuple)):
        ret = ASTOperand("absolute_x", [ASTNumber(offset)])
    else:
        named:ASTReference = ASTReference(
            place.name,
            addend=place.addend + offset,
        )
        ret = ASTOperand("long", [named])

    return ret
