"""
The 65816's way with each portable operation, on values already worked out.

A value is words, and one narrower than a word is extended to it by its
sign. Nothing here is kept in a register from one operation to the next.
"""

from glorp.isa.w65816 import emitter
from glorp.isa.w65816.frame import (
    Value,
    WORD_BITS,
    words_in,
)
from glorp.lexparse.ast import Operator
from glorp.portable import integers

BYTE_SIGN:int = 0x80
"""
A byte's top bit.
"""

WORD_SIGN:int = 0x8000
"""
A word's top bit.
"""

INLINE_SHIFTS:int = 3
"""
The most shifts that are written out one after another, with no loop.
"""

WORDWISE:dict[Operator, str] = {
    Operator.ADD:      "adc",
    Operator.SUBTRACT: "sbc",
    Operator.BIT_AND:  "and",
    Operator.BIT_OR:   "ora",
    Operator.BIT_XOR:  "eor",
}
"""
What does each operator on one word.
"""

CARRY_FIRST:dict[Operator, str] = {
    Operator.ADD:      "clc",
    Operator.SUBTRACT: "sec",
}
"""
What an operator with a carry has before its low word.
"""

CAN_OVERFLOW:frozenset[Operator] = frozenset((
    Operator.ADD,
    Operator.SUBTRACT,
    Operator.SHIFT_LEFT,
))
"""
The operators that can leave a narrow type's range.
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


class Operations:
    """
    Writes the operations of one body.
    """

    def __init__(self, out:emitter.Emitter) -> None:
        """
        Get ready to write.

        Args:
            out: where instructions are written
        """
        self._out:emitter.Emitter = out
        self._labels:int = 0
        self._reserved:set[str] = set()

    def reserve(self, names:set[str]) -> None:
        """
        Keep some names for labels the body names itself.

        Args:
            names: the names
        """
        self._reserved.update(names)

    def new_label(self, word:str) -> str:
        """
        Name a label that nothing else is called.

        Args:
            word: what it is for

        Returns:
            the name
        """
        self._labels += 1
        ret:str = f"{word}_{self._labels}"

        while (ret in self._reserved):
            self._labels += 1
            ret = f"{word}_{self._labels}"

        return ret

    def extend(self, type_:str) -> None:
        """
        Make what is in A the word that holds a type's value.

        Args:
            type_: the type
        """
        if (integers.bits(type_) < WORD_BITS):
            self._out.immediate("and", emitter.BYTE_MASK)

            if (integers.is_signed(type_)):
                self._out.immediate("eor", BYTE_SIGN)
                self._out.op("sec")
                self._out.immediate("sbc", BYTE_SIGN)

    def convert(self, into:Value, held:Value, type_:str, was:str) -> None:
        """
        Convert a value.

        Args:
            into: where the result goes
            held: the value
            type_: what to
            was: what it is
        """
        self._out.on_word("lda", held[0])
        self.extend(type_)
        self._out.on_word("sta", into[0])

        if (len(into) > 1):
            if (len(held) > 1):
                self._out.on_word("lda", held[1])
            elif (integers.is_signed(was)):
                # The sign goes through the carry to all 16 bits.
                self._out.on_accumulator("asl")
                self._out.immediate("lda", 0)
                self._out.immediate("adc", emitter.WORD_MASK)
                self._out.immediate("eor", emitter.WORD_MASK)
            else:
                self._out.immediate("lda", 0)

            self._out.on_word("sta", into[1])

    def unary(
        self,
        operator:Operator,
        into:Value,
        held:Value,
        type_:str,
    ) -> None:
        """
        Negate a value, or turn its bits over.

        Args:
            operator: which
            into: where the result goes
            held: the value
            type_: its type
        """
        is_negated:bool = (operator == Operator.SUBTRACT)

        if (is_negated):
            self._out.op("sec")

        for place, word in enumerate(held):
            if (is_negated):
                self._out.immediate("lda", 0)
                self._out.on_word("sbc", word)
            else:
                self._out.on_word("lda", word)
                self._out.immediate("eor", emitter.WORD_MASK)

            self.extend(type_)
            self._out.on_word("sta", into[place])

    def binary(
        self,
        operator:Operator,
        into:Value,
        left:Value,
        right:Value,
        type_:str,
    ) -> None:
        """
        Do what is done word by word, carrying where it carries.

        Args:
            operator: which
            into: where the result goes
            left: one value
            right: the other
            type_: their type
        """
        if (operator in CARRY_FIRST):
            self._out.op(CARRY_FIRST[operator])

        for place, word in enumerate(left):
            self._out.on_word("lda", word)
            self._out.on_word(WORDWISE[operator], right[place])

            if (operator in CAN_OVERFLOW):
                self.extend(type_)

            self._out.on_word("sta", into[place])

    def shift_by_number(
        self,
        operator:Operator,
        into:Value,
        count:int,
        type_:str,
    ) -> None:
        """
        Shift a value where it is by a number.

        Args:
            operator: which way
            into: the value, in slots of its own
            count: how far
            type_: its type
        """
        times:int = min(count, words_in(type_) * WORD_BITS)

        if (times <= INLINE_SHIFTS):
            for _ in range(times):
                self._shift_once(operator, into, type_)
        else:
            self._out.immediate("lda", times)
            self._out.op("tax")
            self._shift_by_x(operator, into, type_)

        self._finish_shift(operator, into, type_)

    def shift_by_value(
        self,
        operator:Operator,
        into:Value,
        count:Value,
        type_:str,
    ) -> None:
        """
        Shift a value where it is, as if one bit at a time, however far.

        Args:
            operator: which way
            into: the value, in slots of its own
            count: how far, which is unsigned
            type_: its type
        """
        most:int = len(into) * WORD_BITS
        too_far:str = self.new_label("too_far")
        known:str = self.new_label("count")
        done:str = self.new_label("shifted")

        for word in count[1:]:
            self._out.on_word("lda", word)
            self._out.branch("bne", too_far)

        self._out.on_word("lda", count[0])
        self._out.immediate("cmp", most)
        self._out.branch("bcc", known)
        self._out.label(too_far)
        self._out.immediate("lda", most)
        self._out.label(known)
        self._out.op("tax")
        self._out.branch("beq", done)
        self._shift_by_x(operator, into, type_)
        self._out.label(done)
        self._finish_shift(operator, into, type_)

    def jump_compared(
        self,
        operator:Operator,
        left:Value,
        right:Value,
        type_:str,
        label:str,
    ) -> None:
        """
        Jump when a comparison holds.

        Args:
            operator: the comparison
            left: one value
            right: the other
            type_: their type
            label: where to, however far
        """
        match operator:
            case Operator.EQUAL | Operator.NOT_EQUAL:
                self._jump_equal(operator, left, right, label)
            case Operator.LESS | Operator.GREATER_EQUAL:
                self._jump_less(
                    (operator == Operator.LESS),
                    left,
                    right,
                    type_,
                    label,
                )
            case _:
                # "a > b" is "b < a", and "a <= b" is "not b < a".
                self._jump_less(
                    (operator == Operator.GREATER),
                    right,
                    left,
                    type_,
                    label,
                )

    def _jump_equal(
        self,
        operator:Operator,
        left:Value,
        right:Value,
        label:str,
    ) -> None:
        """
        Jump on whether two values are the same.

        Args:
            operator: equal or not equal
            left: one value
            right: the other
            label: where to
        """
        skipped:str = self.new_label("skip")
        going:str = self.new_label("go")
        is_equal:bool = (operator == Operator.EQUAL)

        for place, word in enumerate(left):
            self._out.on_word("lda", word)
            self._out.on_word("cmp", right[place])

            if (is_equal):
                self._out.branch("bne", skipped)
            elif (place < len(left) - 1):
                self._out.branch("bne", going)
            else:
                self._out.branch("beq", skipped)

        self._out.label(going)
        self._out.jump(label)
        self._out.label(skipped)

    def _jump_less(
        self,
        holds:bool,
        left:Value,
        right:Value,
        type_:str,
        label:str,
    ) -> None:
        """
        Jump on whether one value is less, by subtracting all of it.

        Args:
            holds: whether to jump when it is less, or when it is not
            left: the one
            right: what it is measured against
            type_: their type
            label: where to
        """
        skipped:str = self.new_label("skip")

        self._out.op("sec")

        for place, word in enumerate(left):
            self._out.on_word("lda", word)
            self._out.on_word("sbc", right[place])

        past_less:str = "bcs"
        past_not_less:str = "bcc"

        if (integers.is_signed(type_)):
            signed:str = self.new_label("signed")

            # Where that overflowed, the sign is the wrong way round.
            self._out.branch("bvc", signed)
            self._out.immediate("eor", WORD_SIGN)
            self._out.label(signed)

            past_less = "bpl"
            past_not_less = "bmi"

        if (holds):
            self._out.branch(past_less, skipped)
        else:
            self._out.branch(past_not_less, skipped)

        self._out.jump(label)
        self._out.label(skipped)

    def _shift_by_x(self, operator:Operator, into:Value, type_:str) -> None:
        """
        Shift as many times as X says, which is at least one.

        Args:
            operator: which way
            into: the value
            type_: its type
        """
        again:str = self.new_label("shift")

        self._out.label(again)
        self._shift_once(operator, into, type_)
        self._out.op("dex")
        self._out.branch("bne", again)

    def _shift_once(self, operator:Operator, into:Value, type_:str) -> None:
        """
        Shift a value one bit.

        Args:
            operator: which way
            into: the value
            type_: its type
        """
        is_left:bool = (operator == Operator.SHIFT_LEFT)
        order:list[int] = list(range(len(into)))
        carried:str = "rol"

        if (not is_left):
            order.reverse()
            carried = "ror"

        for number, place in enumerate(order):
            self._out.on_word("lda", into[place])

            if (number > 0):
                self._out.on_accumulator(carried)
            elif (is_left):
                self._out.on_accumulator("asl")
            elif (integers.is_signed(type_)):
                self._out.immediate("cmp", WORD_SIGN)
                self._out.on_accumulator("ror")
            else:
                self._out.on_accumulator("lsr")

            self._out.on_word("sta", into[place])

    def _finish_shift(self, operator:Operator, into:Value, type_:str) -> None:
        """
        Bring a narrow value shifted left back into its range.

        Args:
            operator: which way it went
            into: the value
            type_: its type
        """
        if (
            (operator in CAN_OVERFLOW) and
            (integers.bits(type_) < WORD_BITS)
        ):
            self._out.on_word("lda", into[0])
            self.extend(type_)
            self._out.on_word("sta", into[0])
