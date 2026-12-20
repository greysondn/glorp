"""
Where a lowered body keeps things on the 65816: its frame on the stack.

There is no register to spare, so every value has a slot of one or two
16-bit words, reached from the stack pointer. A local has one home for all
of the body. Glorp's convention is said by how a function is returned
from: jsr for rts, jsl for rtl. Arguments are words in A, X and Y, low
first, a result is in A and then X, and all else is left as it was found.
"""

from collections.abc import Mapping

from glorp.lexparse.ast import ASTNode
from glorp.portable import integers

NEAR:str = "jsr"
"""
The convention of what is called in its own bank and ends in rts.
"""

FAR:str = "jsl"
"""
The convention of what is called from any bank and ends in rtl.
"""

INTERRUPT:str = "rti"
"""
The convention of what a vector enters, which ends in rti. Nothing calls it.
"""

RETURNS:dict[str, str] = {
    NEAR: "rts",
    FAR:  "rtl",
    INTERRUPT: "rti",
}
"""
Each convention, and what ends a function of it.
"""

WORD_BITS:int = 16
"""
How wide a word is.
"""

WORD_BYTES:int = 2
"""
How many bytes a word takes.
"""

ARGUMENT_WORDS:int = 3
"""
How many words of arguments fit in A, X and Y.
"""

REACH:int = 0xFF
"""
How far from the stack pointer an instruction reaches.
"""

Word = int|ASTNode
"""
One word of a value: the offset of its slot, or what an immediate holds.
"""

Value = tuple[Word, ...]
"""
A value's words, the low one first.
"""


class Frame:
    """
    One body's slots, as lowering hands them out.
    """

    def __init__(
        self,
        named_locals:Mapping[str, str],
        arrays:Mapping[str, int]|None=None,
    ) -> None:
        """
        Give every local a home.

        Args:
            named_locals: each local's type by its name, parameters' too
            arrays: how many bytes each local array is, which has slots in
                    a row, so that one address reaches all of it
        """
        self.homes:dict[str, Value] = {}
        self.arrays:dict[str, int] = {}
        self._size:int = 0
        self._temps:list[Value] = []
        self._free:dict[int, list[Value]] = {}

        for name, type_ in named_locals.items():
            self.homes[name] = self.reserve(words_in(type_))

        for name, size in (arrays or {}).items():
            self.arrays[name] = self.reserve(-(-size // WORD_BYTES))[0]

    @property
    def size(self) -> int:
        """
        How big the frame is so far.

        Returns:
            its bytes
        """
        ret:int = self._size

        return ret

    def reserve(self, count:int) -> Value:
        """
        Make slots that are never given back.

        Args:
            count: how many words

        Returns:
            them
        """
        made:list[Word] = []

        for _ in range(count):
            # The stack pointer is one below the first byte of the frame.
            made.append(self._size + 1)
            self._size += WORD_BYTES

        ret:Value = tuple(made)

        return ret

    def acquire(self, count:int) -> Value:
        """
        Take slots to work something out in.

        Args:
            count: how many words

        Returns:
            them
        """
        waiting:list[Value] = self._free.setdefault(count, [])
        ret:Value = ()

        if (len(waiting) > 0):
            ret = waiting.pop()
        else:
            ret = self.reserve(count)

        self._temps.append(ret)

        return ret

    def release(self, value:Value) -> None:
        """
        Give slots back, which does nothing for what was not acquired.

        Args:
            value: the value that is done with
        """
        if (value in self._temps):
            self._temps.remove(value)
            self._free[len(value)].append(value)


def words_in(type_:str) -> int:
    """
    Say how many words a type's value is held in.

    Args:
        type_: the type

    Returns:
        one or two
    """
    ret:int = 1

    if (integers.bits(type_) > WORD_BITS):
        ret = 2

    return ret

LOADING:tuple[str, ...] = ("y", "x", "a")
"""
The registers a call passes in, in the order they are loaded: A is last, as
the others are loaded through it.
"""

USUAL_ORDER:tuple[str, ...] = ("a", "x", "y")
"""
Where a call's words go when nothing says.
"""


def registers_of(
    said:list[str|None]|None,
    words:list[int],
    name:str,
) -> list[str]:
    """
    Say which register each word of a call's arguments goes in.

    Args:
        said: the register each argument is said to be in, or None
        words: how many words each argument is
        name: the function, for an error

    Returns:
        a register for each word

    Raises:
        ValueError: when what is said cannot be done
    """
    count:int = sum(words)
    ret:list[str] = list(USUAL_ORDER[:count])

    if (said is not None):
        ret = []

        for register, size in zip(said, words):
            if (register is None):
                raise ValueError(
                    f"{name}: say the register of every argument, or of none"
                )

            if ((size != 1) or (register not in USUAL_ORDER)):
                raise ValueError(
                    f"{name}: an argument in {register} is one word, in a, " +
                    "x or y"
                )

            ret.append(register)

        if (len(set(ret)) != len(ret)):
            raise ValueError(f"{name}: two arguments are in one register")

    return ret
