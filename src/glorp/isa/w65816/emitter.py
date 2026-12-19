"""
What lowering writes the 65816 with: machine level nodes.

All of it runs with A and the index registers a word wide, but for the one
access that is a byte.
"""

from glorp.isa.w65816.definitions import (
    ACCUMULATOR,
    IMMEDIATE,
)
from glorp.isa.w65816.frame import (
    REACH,
    Word,
    WORD_BITS,
)
from glorp.isa.w65816.state import (
    ASSUME,
    M_BIT,
    X_BIT,
)
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTLabel,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTRegister,
    ORIGIN,
)

LOWERED_FROM:str = "lowered_from"
"""
The annotation that holds the portable node an instruction came from.
"""

WORD_MASK:int = 0xFFFF
"""
All of a word.
"""

BYTE_MASK:int = 0xFF
"""
All of a byte.
"""

DECIMAL_BIT:int = 0x08
"""
The status bit that makes adc and sbc decimal.
"""

AT_HOME:int = M_BIT | X_BIT | DECIMAL_BIT
"""
The bits that are all clear wherever lowered code is.
"""


class Emitter:
    """
    One run of lowered statements, as it is written.
    """

    def __init__(self, isa:str) -> None:
        """
        Make an empty run.

        Args:
            isa: the isa its instructions state
        """
        self.isa:str = isa
        self.nodes:list[ASTNode] = []

        # What is pushed for the moment moves every slot that much further.
        self.pushed:int = 0

        self._source:ASTNode|None = None
        self._comment:str|None = None

    def begin(self, source:ASTNode, comment:str) -> None:
        """
        Start on a statement.

        Args:
            source: what is being lowered
            comment: what to print over its first instruction
        """
        self._source = source
        self._comment = comment

    def op(self, mnemonic:str, *operands:ASTNode) -> None:
        """
        Write one instruction.

        Args:
            mnemonic: the manual's name
            operands: its operand, or nothing
        """
        node:ASTInstruction = ASTInstruction(
            self.isa,
            mnemonic,
            list(operands),
        )
        node.annotations[LOWERED_FROM] = self._source

        if (self._comment is not None):
            node.annotations[ORIGIN] = self._comment
            self._comment = None

        self.nodes.append(node)

    def assume(self, facts:dict[str, int]) -> None:
        """
        Say what is so from here, as an instruction of no length.

        Args:
            facts: each fact by its name, such as the data bank
        """
        said:list[ASTOperand] = [
            ASTOperand(name, [ASTNumber(value)])
            for name, value in facts.items()
        ]

        self.op(ASSUME, *said)

    def on_accumulator(self, mnemonic:str) -> None:
        """
        Write an instruction that works on A itself.

        Args:
            mnemonic: the manual's name
        """
        self.op(mnemonic, ASTRegister(ACCUMULATOR))

    def immediate(
        self,
        mnemonic:str,
        value:ASTNode|int,
        width:int=WORD_BITS,
    ) -> None:
        """
        Write an instruction with an immediate.

        Args:
            mnemonic: the manual's name
            value: the number, or what is one once laid out
            width: its bits
        """
        node:ASTNode|None = None

        match value:
            case int():
                node = ASTNumber(value)
            case _:
                node = value

        self.op(mnemonic, ASTOperand(IMMEDIATE, [node], width))

    def on_word(self, mnemonic:str, word:Word) -> None:
        """
        Write an instruction on one word of a value.

        Args:
            mnemonic: the manual's name
            word: its slot, or what is immediate

        Raises:
            ValueError: when the slot is out of reach
        """
        match word:
            case int():
                offset:int = word + self.pushed

                if (offset > REACH):
                    raise ValueError(
                        f"It keeps more on the stack than the {REACH} " +
                        "bytes an instruction reaches: split it up"
                    )

                self.op(mnemonic, ASTOperand("stack", [ASTNumber(offset)]))
            case _:
                self.immediate(mnemonic, word)

    def copy(self, into:Word, held:Word) -> None:
        """
        Copy a word to a slot, unless it is there already.

        Args:
            into: the slot
            held: the word
        """
        if (into != held):
            self.on_word("lda", held)
            self.on_word("sta", into)

    def set_flags(self, mask:int) -> None:
        """
        Set status bits, if any are asked.

        Args:
            mask: the bits
        """
        if (mask != 0):
            self.immediate("sep", mask, WORD_BITS // 2)

    def clear_flags(self, mask:int) -> None:
        """
        Clear status bits.

        Args:
            mask: the bits
        """
        self.immediate("rep", mask, WORD_BITS // 2)

    def label(self, name:str) -> None:
        """
        Put a label here.

        Args:
            name: the label
        """
        self.nodes.append(ASTLabel(name))

    def branch(self, mnemonic:str, label:str) -> None:
        """
        Branch to a label.

        Args:
            mnemonic: the branch, which is short unless it is brl
            label: where to
        """
        self.op(
            mnemonic,
            ASTOperand("relative", [ASTLabelReference(label)]),
        )

    def jump(self, label:str) -> None:
        """
        Go to a label, however far, the same wherever the body is.

        Args:
            label: the label
        """
        self.branch("brl", label)
