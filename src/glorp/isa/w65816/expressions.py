"""
Lowering of portable expressions to the 65816.

Things are worked out left to right. Each read or write that is written is
one access, as a variable may be hardware, but for 32 bits, which are two
of 16 with the low first: the processor has no wider.
"""

from collections.abc import Mapping
from typing import (
    Any,
    NamedTuple,
)

from glorp.isa.w65816 import (
    emitter,
    forms,
    operations,
    state as states,
)
from glorp.isa.w65816.definitions import IMMEDIATE
from glorp.isa.w65816.frame import (
    FAR,
    Frame,
    LOADING,
    REACH,
    registers_of,
    Value,
    WORD_BITS,
    WORD_BYTES,
    Word,
    words_in,
)
from glorp.lexparse.ast import (
    ASTAssignment,
    ASTBinaryOperation,
    ASTFunctionCall,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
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

FURTHEST:int = 0xFFFC
"""
The most that an instruction's offset from X takes of a constant, so that the
last bytes of 32 bits are still within it.
"""


IN_PLACE:dict[Operator, tuple[str, str|None]] = {
    Operator.ADD: ("adc", "clc"),
    Operator.SUBTRACT: ("sbc", "sec"),
    Operator.BIT_AND: ("and", None),
    Operator.BIT_OR: ("ora", None),
    Operator.BIT_XOR: ("eor", None),
}
"""
The operators that a variable can be worked with where it is, `x = x + y`:
the instruction, and what is done to the carry before it.
"""

IN_PLACE_BITS:tuple[int, ...] = (8, 16)
"""
The widths that are worked in place: a byte or a word, which one load, one
operation and one store do.
"""

STEP_MOST:int = 4
"""
The most that is added or taken as that many `inc` or `dec`, which are
costed against the load, add and store, and win for a few.
"""


IN_BANK:str = "in bank"
"""
A variable that is in the data bank.
"""

MIRRORED:str = "mirrored"
"""
A variable that the data bank shows, as the low RAM is shown.
"""

BANK_BITS:int = 16
"""
How far up the bank is in an address.
"""

BANK_MASK:int = 0xFFFF
"""
The bits of an address inside its bank.
"""

WORK_RAM_BANK:int = 0x7E
"""
The bank the work RAM is in.
"""

LOW_RAM_SIZE:int = 0x2000
"""
How much of the work RAM's start is seen from the low banks too.
"""

MIRRORING_BANKS:int = 0x40
"""
How many banks, from 00 and from 80, see the registers and the low RAM at
their start.
"""


class Pointed(NamedTuple):
    """
    Memory reached by an address that is worked out as the body runs.

    Attributes:
        words: the address, without the offset
        offset: the constant bytes on from it, which instructions carry
    """

    words:Value
    offset:int


class Stacked(NamedTuple):
    """
    Memory of the frame at a place known as the body is built.

    Attributes:
        slot: the distance from the stack pointer, with nothing pushed
    """

    slot:int


class Fixed(NamedTuple):
    """
    Memory at an address that is a number when the body is built, as an
    element of an array at a known index is.

    Attributes:
        address: where it is, with its bank
    """

    address:int


Place = ASTReference|Pointed|Stacked|Fixed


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
        data_bank:int|None=None,
        direct_page:int|None=None,
    ) -> None:
        """
        Get ready to lower.

        Args:
            checked: the body
            frame: hands out its slots
            out: where instructions are written
            entered: the state that each call has to make
            conventions: how each call is made
            data_bank: the data bank the body is entered in, or None where
                       it is not said, so that a long address is used
            direct_page: where the direct page is, or None where it is not
                         said, so that it is not used
        """
        self._checked:Checked = checked
        self._frame:Frame = frame
        self._out:emitter.Emitter = out
        self._entered:Mapping[ASTNode, states.State] = entered
        self._conventions:Mapping[ASTNode, str] = conventions
        self._data_bank:int|None = data_bank
        self._direct_page:int|None = direct_page
        self.operations:operations.Operations = operations.Operations(out)
        # The arrays whose address is taken as a number.
        self.taken:set[str] = set()
        self._stacked:dict[str, int] = self._stack_pointers()
        self._unread:set[str] = self._only_reached()

    def assign(self, target:ASTReference, value:ASTNode) -> None:
        """
        Lower an assignment.

        Args:
            target: what is assigned
            value: the expression
        """
        if (target.name in self._unread):
            # Each use reaches the frame itself, so the address is not kept.
            pass
        elif (target.name in self._frame.homes):
            self.put(value, self._frame.homes[target.name])
        elif (self._in_place_operand(target, value) is not None):
            self._work_in_place(target, value)
        else:
            held:Value = self.evaluate(value)

            self._write(held, self._checked.types[value], target)
            self._frame.release(held)

    def _is_variable(self, node:ASTNode) -> bool:
        """
        Say whether a node is a whole variable of the program, in memory.

        Args:
            node: the node

        Returns:
            True when it is, and not a local, an array or a part of one
        """
        ret:bool = (
            (isinstance(node, ASTReference)) and
            (node.part == Part.ALL) and
            (node.name not in self._frame.homes) and
            (node.name not in self._unread) and
            (self._checked.variables.get(node) is not None)
        )

        return ret

    def _in_place_operand(
        self,
        target:ASTReference,
        value:ASTNode,
    ) -> ASTNode|None:
        """
        Find the other operand of `x = x + y`, where x is a byte or a word
        of memory, and y is a number or another variable as wide.

        Args:
            target: what is assigned
            value: the expression

        Returns:
            the operand, or None where it is not that shape
        """
        ret:ASTNode|None = None

        if (
            (isinstance(value, ASTBinaryOperation)) and
            (value.operator in IN_PLACE) and
            (self._is_variable(target)) and
            (isinstance(value.left, ASTReference)) and
            (value.left.name == target.name) and
            (value.left.addend == target.addend) and
            (integers.bits(self._checked.types[value]) in IN_PLACE_BITS)
        ):
            bits:int = integers.bits(self._checked.types[value])
            right:ASTNode = value.right

            if (isinstance(right, ASTNumber)):
                ret = right
            elif (
                (self._is_variable(right)) and
                (integers.bits(self._checked.types[right]) == bits)
            ):
                ret = right

        return ret

    def _work_in_place(self, target:ASTReference, value:ASTNode) -> None:
        """
        Lower `x = x + y` as the smallest form there is, and then the
        fastest: the load, the carry, the operation and the store, or a few
        `inc` or `dec` where the memory is reached by a 16 bit address.

        Args:
            target: what is assigned, a byte or a word of memory
            value: the sum, with the target as its left
        """
        type_:str = self._checked.types[value]
        bits:int = integers.bits(type_)
        is_wide:bool = (bits == WORD_BITS)
        right:ASTNode = self._in_place_operand(target, value)
        mnemonic, carry = IN_PLACE[value.operator]
        place:ASTOperand = self._accessed(target, 0)
        other:ASTOperand|None = None

        if (isinstance(right, ASTNumber)):
            other = ASTOperand(
                IMMEDIATE,
                [ASTNumber(right.value & ((1 << bits) - 1))],
                bits,
            )
        else:
            other = self._accessed(right, 0)

        plain:list[forms.Step] = []

        if (carry is not None):
            plain.append((carry, None))

        plain.extend([("lda", place), (mnemonic, other), ("sta", place)])

        candidates:list[list[forms.Step]] = [plain]

        if (
            (isinstance(right, ASTNumber)) and
            (place.kind in ("absolute", "direct")) and
            (value.operator in (Operator.ADD, Operator.SUBTRACT)) and
            (1 <= right.value <= STEP_MOST)
        ):
            step:str = "inc" if (value.operator == Operator.ADD) else "dec"
            candidates.append([(step, place)] * right.value)

        if (
            (isinstance(right, ASTNumber)) and
            (value.operator in (Operator.ADD, Operator.SUBTRACT)) and
            (1 <= right.value <= STEP_MOST)
        ):
            step = "inc" if (value.operator == Operator.ADD) else "dec"
            candidates.append(
                [("lda", place)] +
                [(step, ASTRegister(emitter.ACCUMULATOR))] * right.value +
                [("sta", place)]
            )

        chosen:list[forms.Step] = list(forms.cheapest(candidates, is_wide))

        if (not is_wide):
            self._out.set_flags(states.M_BIT)

        for name, written in chosen:
            if (written is None):
                self._out.op(name)
            else:
                self._out.op(name, written)

        if (not is_wide):
            self._out.clear_flags(states.M_BIT)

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
            case Kind.PUSH:
                self._push(node)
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
        node = self._simplified(node, type_)
        number:ASTNumber|None = self._multiplier(node, type_)


        if (number is not None):
            ret = self._times_number(node, number, type_)
        else:
            ret = self._worked(node, type_)

        return ret

    def _worked(self, node:ASTBinaryOperation, type_:str) -> Value:
        """
        Lower an operator between two values, as the two are.

        Args:
            node: the operation
            type_: its type

        Returns:
            its words
        """
        ret:Value = ()
        left:Value = self.evaluate(node.left)

        if (node.operator in SHIFTS):
            ret = self._shift(node, left, type_)
        elif (node.operator in (Operator.MODULO, Operator.DIVIDE)):
            right = self.evaluate(node.right)
            ret = self._divided(
                left, right, type_, (node.operator == Operator.MODULO)
            )
            self._frame.release(right)
        elif (node.operator == Operator.MULTIPLY):
            right = self.evaluate(node.right)
            ret = self._multiplied(left, right, type_)
            self._frame.release(right)
        else:
            right:Value = self.evaluate(node.right)
            ret = self._frame.acquire(words_in(type_))

            self.operations.binary(node.operator, ret, left, right, type_)
            self._frame.release(right)

        self._frame.release(left)

        return ret

    def _simplified(
        self,
        node:ASTBinaryOperation,
        type_:str,
    ) -> ASTBinaryOperation:
        """
        Write a multiplication by a power of two as a shift left, and a
        division or the remainder of an unsigned value by one as a shift
        right or a mask, which are what they are, in a few instructions.

        Args:
            node: the operation
            type_: its type

        Returns:
            the node, or the one that is the same
        """
        ret:ASTBinaryOperation = node
        operator:Operator = node.operator
        number:ASTNode = node.right
        other:ASTNode = node.left

        if ((operator == Operator.MULTIPLY) and (isinstance(other, ASTNumber))):
            number, other = other, number

        if (
            (isinstance(number, ASTNumber)) and
            (number.value > 0) and
            (number.value & (number.value - 1) == 0) and
            (self._checked.types.get(number) == type_)
        ):
            power:int = number.value.bit_length() - 1
            made:tuple[Operator, int]|None = None

            if (operator == Operator.MULTIPLY):
                made = (Operator.SHIFT_LEFT, power)
            elif (integers.is_signed(type_)):
                made = None
            elif (operator == Operator.DIVIDE):
                made = (Operator.SHIFT_RIGHT, power)
            elif (operator == Operator.MODULO):
                made = (Operator.BIT_AND, number.value - 1)

            if (made is not None):
                counted:ASTNumber = ASTNumber(made[1])

                ret = ASTBinaryOperation(made[0], other, counted)
                self._checked.types[ret] = type_
                self._checked.types[counted] = (
                    type_ if (made[0] != Operator.SHIFT_LEFT) else
                    self._checked.types[number]
                )

        return ret

    def _multiplier(
        self,
        node:ASTBinaryOperation,
        type_:str,
    ) -> ASTNumber|None:
        """
        Find the number a multiplication is by, when shifts and adds do it
        in no more bytes than the loop that multiplies.

        Args:
            node: the operation
            type_: its type

        Returns:
            the number, or None where the loop is to be used
        """
        ret:ASTNumber|None = None

        if (node.operator == Operator.MULTIPLY):
            for number in (node.right, node.left):
                if (
                    (ret is None) and
                    (isinstance(number, ASTNumber)) and
                    (number.value > 1)
                ):
                    held:int = number.value & ((1 << integers.bits(type_)) - 1)

                    if (
                        (held > 1) and
                        (operations.shifts_are_smaller(held, words_in(type_)))
                    ):
                        ret = number

        return ret

    def _times_number(
        self,
        node:ASTBinaryOperation,
        number:ASTNumber,
        type_:str,
    ) -> Value:
        """
        Lower a multiplication by a number with shifts and adds.

        Args:
            node: the multiplication
            number: the number it is by
            type_: the type of the value and of the result

        Returns:
            its words
        """
        other:ASTNode = node.left if (number is node.right) else node.right
        left:Value = self.evaluate(other)
        ret:Value = self._frame.acquire(words_in(type_))
        held:int = number.value & ((1 << integers.bits(type_)) - 1)

        self.operations.multiply_by_number(ret, left, held, type_)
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
        ret:Value = ()

        if (is_number and self._moves_words(node, type_)):
            ret = self._shift_by_words(node, held, type_)
        else:
            if (not is_number):
                count = self.evaluate(node.right)

            ret = self._frame.acquire(words_in(type_))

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
                self.operations.shift_by_value(
                    node.operator,
                    ret,
                    count,
                    type_,
                )
                self._frame.release(count)

        return ret

    def _moves_words(self, node:ASTBinaryOperation, type_:str) -> bool:
        """
        Say whether a shift by a number is, in part, a move of whole words.

        A shift right of a signed value is left out, as the words that come
        in at the top are its sign.

        Args:
            node: the shift, whose count is a number
            type_: its type

        Returns:
            whether it is at least a word, to the left or of an unsigned one
        """
        ret:bool = (
            (node.right.value >= WORD_BITS) and
            (
                (node.operator == Operator.SHIFT_LEFT) or
                (not integers.is_signed(type_))
            )
        )

        return ret

    def _shift_by_words(
        self,
        node:ASTBinaryOperation,
        held:Value,
        type_:str,
    ) -> Value:
        """
        Lower a shift of a word or more by moving words, and shifting bits
        only for what is left over.

        A word that is a number or an address's part is not copied to a slot
        at all: the result is that word, where nothing else can change it.

        Args:
            node: the shift, whose count is a number and at least a word
            held: what is shifted
            type_: its type

        Returns:
            its words
        """
        count:int = node.right.value
        words:list[Word] = []
        is_left:bool = (node.operator == Operator.SHIFT_LEFT)

        for place in range(len(held)):
            source:int = place - count // WORD_BITS
            if (not is_left):
                source = place + count // WORD_BITS

            if (0 <= source < len(held)):
                words.append(held[source])
            else:
                words.append(ASTNumber(0))

        ret:Value = tuple(words)
        is_zero:bool = all(
            (isinstance(word, ASTNumber) and (word.value == 0))
            for word in words
        )
        is_fixed:bool = not any(isinstance(word, int) for word in words)

        if (is_fixed and ((count % WORD_BITS == 0) or is_zero)):
            pass
        else:
            ret = self._frame.acquire(len(held))

            for place, word in enumerate(words):
                self._out.copy(ret[place], word)

            if ((count % WORD_BITS != 0) and (not is_zero)):
                self.operations.shift_by_number(
                    node.operator,
                    ret,
                    count % WORD_BITS,
                    type_,
                )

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
                place:Pointed|Stacked = self._place(node.arguments[0])
                ret = self._read(type_, place)
                self._done_with(place)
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
            case Kind.PULL:
                ret = self._pull(type_)
            case Kind.LOCAL_ADDRESS:
                # The stack is in bank 0, and the array is that far on.
                self.taken.add(node.arguments[0].name)
                ret = self._frame.acquire(words_in(type_))
                self._out.op("tsc")
                self._out.op("clc")
                self._out.on_word("adc", ASTNumber(
                    self._frame.arrays[node.arguments[0].name] +
                    self._out.pushed
                ))
                self._out.on_word("sta", ret[0])
                self._out.copy(ret[1], ASTNumber(0))
            case _:
                raise TypeError("A store is not a value")

        return ret

    def _multiplied(self, left:Value, right:Value, type_:str) -> Value:
        """
        Lower a multiplication, which the processor has no instruction for:
        a loop is written where it stands, a turn for each bit.

        Args:
            left: the first value
            right: the second
            type_: the type of both values and of the result

        Returns:
            its words
        """
        count:int = words_in(type_)
        ret:Value = self._frame.acquire(count)
        working:list[Value] = [
            self._frame.acquire(count) for _ in range(2)
        ]
        self.operations.multiply(ret, left, right, type_, *working)

        for value in working:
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

        if (is_same):
            pass
        elif (_is_bank(held[0]) and (words_in(type_) == 1) and
              (not integers.is_signed(type_)) and
              (integers.bits(type_) >= WORD_BITS // 2)):
            # The bank of an address is a byte, so nothing is left to cut.
            ret = (held[0],)
        else:
            ret = self._frame.acquire(words_in(type_))
            self.operations.convert(ret, held, type_, was)
            self._frame.release(held)

        return ret

    def _read(self, type_:str, source:Place) -> Value:
        """
        Read memory.

        Args:
            type_: what is there
            source: a variable's name, or a place in memory

        Returns:
            what is read
        """
        ret:Value = self._frame.acquire(words_in(type_))
        is_byte:bool = (integers.bits(type_) < WORD_BITS)

        self._reach(source)

        for place, word in enumerate(ret):
            if (is_byte):
                self._out.set_flags(states.M_BIT)

            self._out.op("lda", self._accessed(source, place * WORD_BYTES))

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
        target:Place,
    ) -> None:
        """
        Write memory.

        Args:
            held: the value
            type_: its type
            target: a variable's name, or a place in memory
        """
        is_byte:bool = (integers.bits(type_) < WORD_BITS)

        self._reach(target)

        for place, word in enumerate(held):
            if (is_byte and (isinstance(word, ASTNumber) or _is_bank(word))):
                # A number needs no word: the byte is loaded in byte mode,
                # and the switch back and the next one cancel out.
                self._out.set_flags(states.M_BIT)
                self._out.immediate(
                    "lda",
                    _as_byte(word),
                    WORD_BITS // 2,
                )
            else:
                self._out.on_word("lda", word)

                if (is_byte):
                    self._out.set_flags(states.M_BIT)

            self._out.op("sta", self._accessed(target, place * WORD_BYTES))

            if (is_byte):
                self._out.clear_flags(states.M_BIT)

        self._let_go(target)

    def _push(self, node:ASTFunctionCall) -> None:
        """
        Lower a push on the stack: the high word of a long one first, so
        that the low word is on top and is pulled first.

        Args:
            node: the push
        """
        type_:str = self._checked.calls[node]["type"]
        held:Value = self.evaluate(node.arguments[0])
        is_byte:bool = (integers.bits(type_) < WORD_BITS)

        for word in reversed(held):
            self._out.on_word("lda", word)

            if (is_byte):
                # Only the byte is pushed, as the accumulator is one wide.
                self._out.set_flags(states.M_BIT)
                self._out.op("pha")
                self._out.clear_flags(states.M_BIT)
                self._out.pushed += 1
            else:
                self._out.op("pha")
                self._out.pushed += WORD_BYTES

        self._frame.release(held)

    def _pull(self, type_:str) -> Value:
        """
        Lower a pull off the stack, the low word first.

        Args:
            type_: what is pulled

        Returns:
            the value, which the caller releases
        """
        ret:Value = self._frame.acquire(words_in(type_))
        is_byte:bool = (integers.bits(type_) < WORD_BITS)

        for word in ret:
            if (is_byte):
                self._out.set_flags(states.M_BIT)
                self._out.op("pla")
                self._out.clear_flags(states.M_BIT)
                self._out.pushed -= 1
                self.operations.extend(type_)
            else:
                self._out.op("pla")
                self._out.pushed -= WORD_BYTES

            self._out.on_word("sta", word)

        return ret

    def _store(self, node:ASTFunctionCall) -> None:
        """
        Lower a store at a computed address.

        Args:
            node: the store
        """
        type_:str = self._checked.calls[node]["type"]
        place:Pointed|Stacked = self._place(node.arguments[0])
        held:Value = self.evaluate(node.arguments[1])

        self._write(held, type_, place)
        self._done_with(place)
        self._frame.release(held)

    def _place(self, node:ASTNode) -> Place:
        """
        Work out where a load or a store goes.

        Args:
            node: the address as written

        Returns:
            the place
        """
        base, offset = _split(node)
        slot:int|None = self._slot_of(base, offset)
        ret:Place|None = None

        if (slot is not None):
            ret = Stacked(slot)
        elif (isinstance(base, ASTNumber)):
            # No instruction has to work it out: it is the long address.
            ret = Fixed(base.value + offset)
        elif (self._is_address_of(base)):
            # An element at a known index is the variable's name and the
            # bytes past it, as an operand.
            named:ASTReference = base.arguments[0]
            ret = ASTReference(named.name, addend=named.addend + offset)
        else:
            ret = Pointed(self.evaluate(base), offset)

        return ret

    def _done_with(self, place:Place) -> None:
        """
        Give back the slots a place's address was worked out in.

        Args:
            place: the place
        """
        if (isinstance(place, Pointed)):
            self._frame.release(place.words)

    def _slot_of(self, base:ASTNode, offset:int) -> int|None:
        """
        Say where in the frame an address is, where that is known.

        Args:
            base: the address, without its constant offset
            offset: the offset

        Returns:
            the distance from the stack pointer, or None where the address
            is not known or no instruction reaches that far
        """
        start:int|None = None

        if (self._is_local_address(base)):
            start = self._frame.arrays[base.arguments[0].name]
        elif (isinstance(base, ASTReference)):
            start = self._stacked.get(base.name)
        else:
            # It is worked out as the body runs.
            pass

        ret:int|None = None

        # The last bytes of 32 bits have to be reached too.
        if ((start is not None) and (start + offset + WORD_BYTES <= REACH)):
            ret = start + offset

        return ret

    def _is_address_of(self, node:ASTNode) -> bool:
        """
        Say whether an expression is the address of a variable of the map.

        Args:
            node: the expression

        Returns:
            whether it is
        """
        ret:bool = (
            (isinstance(node, ASTFunctionCall)) and
            (self._checked.calls[node]["kind"] == Kind.ADDRESS_OF) and
            (isinstance(node.arguments[0], ASTReference))
        )

        return ret

    def _is_local_address(self, node:ASTNode) -> bool:
        """
        Say whether an expression is the address of frame memory.

        Args:
            node: the expression

        Returns:
            whether it is
        """
        ret:bool = (
            (isinstance(node, ASTFunctionCall)) and
            (self._checked.calls[node]["kind"] == Kind.LOCAL_ADDRESS)
        )

        return ret

    def _stack_pointers(self) -> dict[str, int]:
        """
        Find the locals that only ever hold one place in the frame.

        Returns:
            each one's place, by its name
        """
        values:dict[str, list[ASTNode]] = {}

        for node in _nodes_in(self._checked.function.body):
            if (isinstance(node, ASTAssignment)):
                values.setdefault(node.target.name, []).append(node.value)

        ret:dict[str, int] = {
            name: self._frame.arrays[given[0].arguments[0].name]
            for name, given in values.items()
            if ((len(given) == 1) and (self._is_local_address(given[0])))
        }

        return ret

    def _only_reached(self) -> set[str]:
        """
        Find which of those locals are used for nothing but a load or a
        store that goes to the frame itself, so need not be set.

        Returns:
            their names
        """
        named:dict[str, int] = dict.fromkeys(self._stacked, 0)
        reached:dict[str, int] = dict.fromkeys(self._stacked, 0)

        for node in _nodes_in(self._checked.function.body):
            if ((isinstance(node, ASTReference)) and (node.name in named)):
                named[node.name] += 1
            elif (
                (isinstance(node, ASTFunctionCall)) and
                (self._checked.calls.get(node, {}).get("kind") in
                 (Kind.LOAD, Kind.STORE))
            ):
                base, offset = _split(node.arguments[0])

                if (
                    (isinstance(base, ASTReference)) and
                    (base.name in reached) and
                    (self._slot_of(base, offset) is not None)
                ):
                    reached[base.name] += 1
            else:
                # Nothing else reaches memory.
                pass

        # One of the names is where it is set.
        ret:set[str] = {
            name for name, count in named.items()
            if (count == reached[name] + 1)
        }

        return ret

    def _reach(self, place:Place) -> None:
        """
        Point the data bank and X at an address, where it is worked out.

        Args:
            place: what is to be reached, which only an address worked out
                   as the body runs needs anything for
        """
        if (isinstance(place, Pointed)):
            self._out.op("phb")
            self._out.pushed += 1
            self._out.on_word("lda", place.words[1])
            self._out.op("pha")
            self._out.pushed += WORD_BYTES
            self._out.op("plb")
            self._out.pushed -= 1
            self._out.on_word("lda", place.words[0])
            self._out.op("tax")

    def _let_go(self, place:Place) -> None:
        """
        Put back what reaching an address moved.

        Args:
            place: what was reached
        """
        if (isinstance(place, Pointed)):
            # The first is only the other byte of the word that was pushed.
            self._out.op("plb")
            self._out.op("plb")
            self._out.pushed -= WORD_BYTES
            self._bank_is_back()

    def _accessed(self, place:Place, offset:int) -> ASTOperand:
        """
        Write the operand that gets at memory.

        Args:
            place: a variable's name, or a place that is reached already
            offset: how many bytes into it

        Returns:
            the operand
        """
        ret:ASTOperand|None = None

        match place:
            case Pointed():
                ret = ASTOperand(
                    "absolute_x", [ASTNumber(place.offset + offset)],
                )
            case Stacked():
                ret = ASTOperand(
                    "stack",
                    [ASTNumber(place.slot + self._out.pushed + offset)],
                )
            case Fixed():
                ret = ASTOperand(
                    "long",
                    [ASTNumber(place.address + offset)],
                )
            case _:
                named:ASTReference = ASTReference(
                    place.name,
                    addend=place.addend + offset,
                )
                ret = ASTOperand("long", [named])

                seen:str|None = self._seen_from_bank(place)

                if (self._is_in_direct_page(place, offset)):
                    # Two bytes less than a long one and one less than an
                    # absolute one, and a cycle faster than either.
                    ret = ASTOperand("direct", [named])
                elif (seen is not None):
                    # In the data bank, or in the low RAM that its bank
                    # shows, so the bank is not written.
                    if (seen == MIRRORED):
                        named.mirror = self._data_bank

                    ret = ASTOperand("absolute", [named])

        return ret

    def _is_in_direct_page(self, place:ASTReference, offset:int) -> bool:
        """
        Say whether a variable is in the direct page, which is in bank 0, so
        that the work RAM's first 8 KB, which that bank shows, is reached by
        one byte. The page has to start on a whole page, or each is a cycle
        slower, and has room for the word after the byte.

        Args:
            place: the variable, as an access names it
            offset: how many bytes into it

        Returns:
            whether it is
        """
        variable:Any = self._checked.variables.get(place)
        ret:bool = False

        if (
            (self._direct_page is not None) and
            (variable is not None) and
            ((self._direct_page & 0xFF) == 0)
        ):
            where:int = variable["span"].start.offset + place.addend + offset
            bank:int = where >> BANK_BITS
            low:int = where & BANK_MASK
            shown:bool = (
                (bank == WORK_RAM_BANK) or
                (bank < MIRRORING_BANKS) or
                (0x80 <= bank < 0x80 + MIRRORING_BANKS)
            )

            ret = (
                (shown) and
                (low < LOW_RAM_SIZE) and
                (self._direct_page <= low < self._direct_page + 0xFF)
            )

        return ret

    def _seen_from_bank(self, place:ASTReference) -> str|None:
        """
        Say whether a variable is reached by a 16 bit address from the data
        bank the body is entered in: it is in that bank, or in the low RAM
        that the banks 00 to 3F and 80 to BF show as bank 7E's.

        Args:
            place: the variable, as an access names it

        Returns:
            how a three byte instruction reaches it: IN_BANK, MIRRORED, or
            None where it has to be a long one
        """
        ret:str|None = None
        variable:Any = self._checked.variables.get(place)

        if ((self._data_bank is not None) and (variable is not None)):
            where:int = variable["span"].start.offset + place.addend
            bank:int = where >> BANK_BITS
            is_low_ram:bool = (
                (bank == WORK_RAM_BANK) and
                ((where & BANK_MASK) < LOW_RAM_SIZE) and
                (
                    (self._data_bank < MIRRORING_BANKS) or
                    (0x80 <= self._data_bank < 0x80 + MIRRORING_BANKS)
                )
            )

            if (bank == self._data_bank):
                ret = IN_BANK
            elif (is_low_ram):
                ret = MIRRORED

        return ret

    def _call(self, node:ASTFunctionCall, into:Value) -> None:
        """
        Lower a call.

        Args:
            node: the call
            into: the slots for its result, or none when that is dropped
        """
        held:list[Value] = []
        passed:list[Word] = []

        said:list[str|None] = (
            self._checked.calls[node].get("registers") or []
        )
        references:list[bool] = (
            self._checked.calls[node].get("references") or []
        )
        sizes:list[int] = []

        for number, argument in enumerate(node.arguments):
            value:Value = self.evaluate(argument)
            sent:Value = value

            # An address said to be in one register is the 16 bits of it
            # within its bank, as a game passes one.
            if (
                (number < len(said)) and
                (said[number] is not None) and
                (references[number])
            ):
                sent = value[:1]

            held.append(value)
            passed.extend(sent)
            sizes.append(len(sent))

        entered:states.State = self._entered[node]

        self._enter(entered)

        targets:list[str] = registers_of(
            self._checked.calls[node].get("registers"),
            sizes,
            node.name,
        )

        # A is last, as the other two are loaded through it.
        for place in sorted(
            range(len(passed)),
            key=lambda each: LOADING.index(targets[each]),
        ):
            self._out.on_word("lda", passed[place])

            if (targets[place] == "y"):
                self._out.op("tay")
            elif (targets[place] == "x"):
                self._out.op("tax")
            else:
                # It is passed in A itself.
                pass

        flags:int = (entered.m * states.M_BIT) | (entered.x * states.X_BIT)
        self._out.set_flags(flags)

        mnemonic:str = "jsr"
        kind:str = "absolute"

        if (self._conventions[node] == FAR):
            mnemonic = "jsl"
            kind = "long"

        self._out.op(mnemonic, ASTOperand(kind, [ASTReference(node.name)]))

        # A call keeps what it was entered in, so only what was set for it
        # is cleared again.
        if (flags != 0):
            self._out.clear_flags(flags)

        answer:str = self._checked.calls[node].get("answer") or "a"

        if ((len(into) > 0) and (answer != "a")):
            if ((len(into) > 1) or (answer not in LOADING)):
                raise ValueError(
                    f"{node.name} gives back in {answer}, and a result is " +
                    "read from a, or one word of it from x or y"
                )

        for place, slot in enumerate(into):
            if (place > 0):
                self._out.op("txa")
            elif (answer != "a"):
                self._out.op(f"t{answer}a")
            else:
                # It is in A already.
                pass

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
        if (self._sets_bank(entered)):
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

    def _bank_is_back(self) -> None:
        """
        Say that the data bank is the one the body was entered in, after
        pulling it back, where it is known.
        """
        if (self._data_bank is not None):
            self._out.assume({"db": self._data_bank})

    def _sets_bank(self, entered:states.State) -> bool:
        """
        Say whether a call has to change the data bank: it wants one, and the
        body, which never changes it, is not in that one already.

        Args:
            entered: the state the callee wants

        Returns:
            whether it does
        """
        ret:bool = (
            (entered.db is not None) and
            (entered.db != self._data_bank)
        )

        return ret

    def _leave(self, entered:states.State) -> None:
        """
        Put back the data bank and direct page after a call.

        Args:
            entered: the state it wanted
        """
        if (entered.dp is not None):
            self._out.op("pld")
            self._out.pushed -= WORD_BYTES

            if (self._direct_page is not None):
                self._out.assume({"dp": self._direct_page})

        if (self._sets_bank(entered)):
            self._out.op("plb")
            self._out.pushed -= 1
            self._bank_is_back()

def _is_bank(word:Word) -> bool:
    """
    Say whether a word is the bank of an address.

    Args:
        word: the word

    Returns:
        whether it is, and so is at most a byte
    """
    ret:bool = (
        isinstance(word, ASTReference) and
        (word.part == Part.BANK)
    )

    return ret


def _as_byte(word:Word) -> ASTNode|int:
    """
    Give what a byte immediate holds of a number, or of a bank.

    Args:
        word: a number or the bank of an address

    Returns:
        the low byte of the number, or the bank as it is
    """
    ret:ASTNode|int = word

    if (isinstance(word, ASTNumber)):
        ret = word.value & emitter.BYTE_MASK

    return ret


def _split(node:ASTNode) -> tuple[ASTNode, int]:
    """
    Take the constant offset off an address.

    Args:
        node: the address as written

    Returns:
        the address without it, and the offset
    """
    base:ASTNode = node
    offset:int = 0

    while (
        (isinstance(base, ASTBinaryOperation)) and
        (base.operator == Operator.ADD) and
        (isinstance(base.right, ASTNumber)) and
        (0 <= offset + base.right.value <= FURTHEST)
    ):
        offset += base.right.value
        base = base.left

    ret:tuple[ASTNode, int] = (base, offset)

    return ret

def _nodes_in(node:Any) -> list[ASTNode]:
    """
    List every node there is, all the way down.

    Args:
        node: a node, a list of them, or a plain value

    Returns:
        the nodes, once for each place each is written
    """
    ret:list[ASTNode] = []

    if (isinstance(node, ASTNode)):
        ret.append(node)

        for attribute in type(node).MEANING:
            ret.extend(_nodes_in(getattr(node, attribute)))
    elif (isinstance(node, (list, tuple))):
        for each in node:
            ret.extend(_nodes_in(each))

    return ret
