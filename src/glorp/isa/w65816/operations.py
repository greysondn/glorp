"""
The 65816's way with each portable operation, on values already worked out.

A value is words, and one narrower than a word is extended to it by its
sign. Nothing here is kept in a register from one operation to the next.
"""

from glorp.isa.w65816 import emitter
from glorp.isa.w65816.frame import (
    Value,
    WORD_BITS,
    Word,
    words_in,
)
from glorp.lexparse.ast import ASTNumber, Operator
from glorp.portable import integers
from glorp.portable.labels import LabelMaker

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
The most shifts of a value of more than a word that are written out one
after another, with no loop.
"""

WORD_INLINE_SHIFTS:int = 7
"""
The most shifts of a one word value that are written out one after another:
each is a byte once the value is held in A, where the loop that does not
costs about nine.
"""

BYTE_BITS:int = 8
"""
How far a shift is a swap of the two bytes of a word.
"""

HIGH_BYTE:int = 0xFF00
"""
A word's high byte, which is what is left of it after a shift left by a byte.
"""

LOW_BYTE:int = 0x00FF
"""
A word's low byte, which is what is left of it after a shift right by a byte.
"""

LOOP_BYTES:int = 40
"""
About how many bytes the loop that multiplies takes, before what it takes for
each word of the value.
"""

LOOP_BYTES_A_WORD:int = 25
"""
About how many bytes more the loop that multiplies takes for each word.
"""

SHIFT_BYTES:int = 5
"""
About how many bytes a shift of one bit takes for each word of the value.
"""

ADD_BYTES:int = 7
"""
About how many bytes an add takes for each word of the value.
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


class Operations(LabelMaker):
    """
    Writes the operations of one body.
    """

    def __init__(self, out:emitter.Emitter) -> None:
        """
        Get ready to write.

        Args:
            out: where instructions are written
        """
        super().__init__()
        self._out:emitter.Emitter = out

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

            if (not _changes_nothing(operator, right[place])):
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

        inline:int = INLINE_SHIFTS

        if (self._is_one_word_shift(operator, into, type_)):
            inline = WORD_INLINE_SHIFTS

        if (self._swaps_bytes(operator, into, times, type_)):
            self._shift_by_a_byte(operator, into)

            for _ in range(times - BYTE_BITS):
                self._shift_once(operator, into, type_)
        elif (times <= inline):
            for _ in range(times):
                self._shift_once(operator, into, type_)
        else:
            self._out.immediate("lda", times)
            self._out.op("tax")
            self._shift_by_x(operator, into, type_)

        self._finish_shift(operator, into, type_)

    def _is_one_word_shift(
        self,
        operator:Operator,
        into:Value,
        type_:str,
    ) -> bool:
        """
        Say whether a shift is of one word, to the left or unsigned to the
        right, which A shifts a bit with one byte.

        Args:
            operator: which way
            into: the value
            type_: its type

        Returns:
            whether it is
        """
        ret:bool = (
            (len(into) == 1) and
            (
                (operator == Operator.SHIFT_LEFT) or
                (not integers.is_signed(type_))
            )
        )

        return ret

    def _swaps_bytes(
        self,
        operator:Operator,
        into:Value,
        count:int,
        type_:str,
    ) -> bool:
        """
        Say whether a shift begins with a swap of the two bytes of a word,
        which is two instructions and a mask, where a loop is nine bytes and
        more.

        Args:
            operator: which way
            into: the value
            count: how far, at most the word
            type_: its type

        Returns:
            whether it is a 16 bit word shifted a byte or more, left or
            unsigned right
        """
        ret:bool = (
            (BYTE_BITS <= count < WORD_BITS) and
            (len(into) == 1) and
            (integers.bits(type_) == WORD_BITS) and
            (
                (operator == Operator.SHIFT_LEFT) or
                (not integers.is_signed(type_))
            )
        )

        return ret

    def _shift_by_a_byte(self, operator:Operator, into:Value) -> None:
        """
        Shift a word by a byte: swap its bytes, and clear the one that came
        in.

        Args:
            operator: which way
            into: the value
        """
        held:int = LOW_BYTE

        if (operator == Operator.SHIFT_LEFT):
            held = HIGH_BYTE

        self._out.on_word("lda", into[0])
        self._out.op("xba")
        self._out.immediate("and", held)
        self._out.on_word("sta", into[0])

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

    def multiply(
        self,
        into:Value,
        left:Value,
        right:Value,
        type_:str,
        added:Value,
        bits_left:Value,
    ) -> None:
        """
        Multiply by adding and shifting, keeping what fits the type.

        Args:
            into: where the product goes
            left: one value
            right: the other
            type_: their type
            added: slots for what is added, the left shifted up
            bits_left: slots for what is left of the right
        """
        whole:str = f"UInt{len(into) * WORD_BITS}"
        again:str = self.new_label("multiply")
        skipped:str = self.new_label("no_add")

        for place, word in enumerate(into):
            self._out.copy(added[place], left[place])
            self._out.copy(bits_left[place], right[place])
            self._out.immediate("lda", 0)
            self._out.on_word("sta", word)

        self._out.immediate("lda", len(into) * WORD_BITS)
        self._out.op("tax")
        self._out.label(again)
        # The bit that falls out says whether to add.
        self._shift_once(Operator.SHIFT_RIGHT, bits_left, whole)
        self._out.branch("bcc", skipped)
        self._out.op("clc")

        for place, word in enumerate(into):
            self._out.on_word("lda", word)
            self._out.on_word("adc", added[place])
            self._out.on_word("sta", word)

        self._out.label(skipped)
        self._shift_once(Operator.SHIFT_LEFT, added, whole)
        self._out.op("dex")
        self._out.branch("bne", again)
        self._extend_slot(into, type_)

    def multiply_by_number(
        self,
        into:Value,
        left:Value,
        count:int,
        type_:str,
    ) -> None:
        """
        Multiply by a number with shifts and adds, a bit of it at a time from
        the top: the product so far is shifted up to the next bit that is
        set, and the value added.

        Args:
            into: where the product goes, in slots of its own
            left: the value
            count: the number, which is more than 1 and fits the type
            type_: their type
        """
        gap:int = 0

        for place, word in enumerate(into):
            self._out.copy(word, left[place])

        for bit in bin(count)[3:]:
            gap += 1

            if (bit == "1"):
                self.shift_by_number(Operator.SHIFT_LEFT, into, gap, type_)
                self.binary(Operator.ADD, into, into, left, type_)
                gap = 0

        if (gap > 0):
            self.shift_by_number(Operator.SHIFT_LEFT, into, gap, type_)

        self._extend_slot(into, type_)

    def divide(
        self,
        into:Value,
        left:Value,
        right:Value,
        type_:str,
        divisor:Value,
        remainder:Value,
        trial:Value,
        sign:Value,
        wants_remainder:bool,
    ) -> None:
        """
        Divide by shifting and taking away, rounding toward zero.

        Args:
            into: where the quotient goes, which starts as the dividend
            left: the dividend
            right: the divisor
            type_: their type
            divisor: slots for the divisor's size
            remainder: slots for what is left over
            trial: slots for a subtraction that may not be kept
            sign: a slot whose top bit says the answer is below zero
            wants_remainder: whether the answer is what is left over, which
                             goes where `remainder` says, and not the
                             quotient
        """
        whole:str = f"UInt{len(into) * WORD_BITS}"
        is_signed:bool = integers.is_signed(type_)
        again:str = self.new_label("divide")
        over:str = self.new_label("over")
        kept:str = self.new_label("take")
        following:str = self.new_label("next_bit")

        for place, word in enumerate(into):
            self._out.copy(word, left[place])
            self._out.copy(divisor[place], right[place])
            self._out.immediate("lda", 0)
            self._out.on_word("sta", remainder[place])

        if (is_signed):
            self._out.on_word("lda", into[-1])

            # What is left over has the dividend's sign alone.
            if (not wants_remainder):
                self._out.on_word("eor", divisor[-1])

            self._out.on_word("sta", sign[0])
            self._negate_below_zero(into, into[-1])
            self._negate_below_zero(divisor, divisor[-1])

        self._out.immediate("lda", len(into) * WORD_BITS)
        self._out.op("tax")
        self._out.label(again)
        # The dividend's top bit comes into the remainder's bottom.
        self._shift_once(Operator.SHIFT_LEFT, into, whole)

        for word in remainder:
            self._out.on_word("lda", word)
            self._out.on_accumulator("rol")
            self._out.on_word("sta", word)

        # A bit out of the top is more than any divisor.
        self._out.branch("bcs", over)
        self._take_away(trial, remainder, divisor)
        self._out.branch("bcc", following)
        self._out.jump(kept)
        self._out.label(over)
        self._take_away(trial, remainder, divisor)
        self._out.label(kept)

        for place, word in enumerate(remainder):
            self._out.copy(word, trial[place])

        self._out.on_word("lda", into[0])
        self._out.immediate("ora", 1)
        self._out.on_word("sta", into[0])
        self._out.label(following)
        self._out.op("dex")
        self._out.branch("bne", again)

        answer:Value = into

        if (wants_remainder):
            answer = remainder

        if (is_signed):
            self._negate_below_zero(answer, sign[0])

        self._extend_slot(answer, type_)

    def _take_away(self, into:Value, left:Value, right:Value) -> None:
        """
        Subtract word by word, leaving the carry set where nothing was
        borrowed.

        Args:
            into: where the difference goes
            left: what is taken from
            right: what is taken
        """
        self._out.op("sec")

        for place, word in enumerate(left):
            self._out.on_word("lda", word)
            self._out.on_word("sbc", right[place])
            self._out.on_word("sta", into[place])

    def _negate_below_zero(self, value:Value, sign:Word) -> None:
        """
        Negate a value where it is, over its whole words, when a word's top
        bit is set.

        Args:
            value: the value, in slots of its own
            sign: the word whose top bit says so
        """
        positive:str = self.new_label("positive")

        self._out.on_word("lda", sign)
        self._out.branch("bpl", positive)
        self._out.op("sec")

        for word in value:
            self._out.immediate("lda", 0)
            self._out.on_word("sbc", word)
            self._out.on_word("sta", word)

        self._out.label(positive)

    def _extend_slot(self, value:Value, type_:str) -> None:
        """
        Make a narrow value's word hold what its type does.

        Args:
            value: the value, in slots of its own
            type_: its type
        """
        if (integers.bits(type_) < WORD_BITS):
            self._out.on_word("lda", value[0])
            self.extend(type_)
            self._out.on_word("sta", value[0])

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

        if ((len(left) == 1) and (not integers.is_signed(type_))):
            # A compare sets the carry as a subtraction does, in one byte
            # less and with no carry to set first.
            self._out.on_word("lda", left[0])
            self._out.on_word("cmp", right[0])
        else:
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


def shifts_are_smaller(count:int, words:int) -> bool:
    """
    Say whether multiplying by a number with shifts and adds is no bigger
    than the loop that multiplies, as it is for a number with few bits set.

    Args:
        count: the number
        words: how many words the value is

    Returns:
        whether it is
    """
    shifts:int = count.bit_length() - 1
    adds:int = count.bit_count() - 1
    written:int = words * (
        SHIFT_BYTES * shifts + ADD_BYTES * adds + SHIFT_BYTES
    )
    loop:int = LOOP_BYTES + (LOOP_BYTES_A_WORD * words)
    ret:bool = (written <= loop)

    return ret


def _changes_nothing(operator:Operator, word:Word) -> bool:
    """
    Say whether a word, as the right side of a bitwise operator, leaves the
    accumulator as it is: a mask of every bit, or nothing to set or flip.

    Args:
        operator: the operator
        word: the right word

    Returns:
        whether the instruction can be left out
    """
    ret:bool = False

    if (isinstance(word, ASTNumber)):
        if (operator == Operator.BIT_AND):
            ret = (word.value == emitter.WORD_MASK)
        elif (operator in (Operator.BIT_OR, Operator.BIT_XOR)):
            ret = (word.value == 0)

    return ret
