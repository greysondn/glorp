"""
What the 6502's instructions are, as the fragments of `glorp.raising` say
them. They are the 65816's accumulator instructions with one width, a byte,
so a variable has to be eight bits.
"""

from glorp.isa.w65816.raising import IndexVocabulary


class Vocabulary(IndexVocabulary):
    """
    The 6502's instructions, whose accumulator is always a byte.
    """
