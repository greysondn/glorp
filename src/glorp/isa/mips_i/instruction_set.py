"""
MIPS I as the middle of the program sees it (see glorp.contract).
"""

import re
from collections.abc import (
    Collection,
    Mapping,
    Sequence,
)
from typing import (
    Any,
    Optional,
)

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    Lookup,
    Operated,
    Problem,
    Read,
    Refer,
)
from glorp.isa.mips_i import (
    compiler,
    definitions,
    hazards,
    raising,
    registry,
)
from glorp.isa.mips_i.asm.definition import (
    Flow,
    LINK,
)
from glorp.isa.mips_i.asm.instruction import Instruction
from glorp.isa.mips_i.asm.operand import (
    HALF_BITS,
    HALF_MASK,
    SpecialCode,
    WORD_BYTES,
)
from glorp.isa.mips_i.context.context import Context
from glorp.lexparse.ast import (
    ASTFunctionDef,
    ASTInstruction,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTRegister,
    Part,
)
from glorp.portable.checker import Checked

NAME:str = "mips_i"
"""
The isa of MIPS I's instructions.
"""

BYTE_ORDERS:tuple[str, ...] = ("little", "big")
"""
The ends a word can start from. The PlayStation's is little.
"""

POINTER_TYPE:str = "UInt32"
"""
The portable type that holds an address.
"""

HALF_BYTES:int = 2
"""
How many bytes hold half an address.
"""

CALLS:frozenset[str] = frozenset(("jal", "jalr"))
"""
The mnemonics that keep where to come back to.
"""

STOP:int = SpecialCode.BREAK
"""
The word that fills what was replaced: break(0). A zero would be a no-op,
and would slide into whatever follows.
"""


BY_REGISTER:dict[str, str] = {
    "+": "addu",
    "-": "subu",
    "&": "and",
    "|": "or",
    "^": "xor",
}
"""
The instruction that does each operation of two registers.
"""

BY_NUMBER:dict[str, str] = {
    "+": "addiu",
    "-": "addiu",
    "&": "andi",
    "|": "ori",
    "^": "xori",
    "<<": "sll",
    ">>": "srl",
}
"""
The instruction that does each operation of a register and a number. A
subtract is the add of the number taken from nothing.
"""

IMMEDIATE_RANGE:dict[str, tuple[int, int]] = {
    "addiu": (-0x8000, 0x7FFF),
    "andi": (0, 0xFFFF),
    "ori": (0, 0xFFFF),
    "xori": (0, 0xFFFF),
    "sll": (0, 31),
    "srl": (0, 31),
}
"""
The fewest and the most that each immediate holds.
"""

OPERATOR_OF_REGISTER:dict[str, str] = {
    mnemonic: operator for operator, mnemonic in BY_REGISTER.items()
}
"""
What each instruction of three registers does.
"""

OPERATOR_OF_NUMBER:dict[str, str] = {
    "addiu": "+",
    "andi": "&",
    "ori": "|",
    "xori": "^",
    "sll": "<<",
    "srl": ">>",
}
"""
What each instruction of two registers and a number does.
"""


class InstructionSet:
    """
    One MIPS I back end, with a registry of its own.
    """

    def __init__(
        self,
        registered:Optional[registry.Registry]=None,
        byte_order:str="little",
    ) -> None:
        """
        Make a back end.

        Args:
            registered: the instructions it knows, or None for all that
                        glorp defines
            byte_order: which end of a word is first

        Raises:
            ValueError: when the byte order is not one
        """
        if (byte_order not in BYTE_ORDERS):
            raise ValueError(f"{byte_order!r} is not a byte order")

        self.name:str = NAME
        self.alignment:int = WORD_BYTES
        self.longest:int = WORD_BYTES
        self.byte_order:str = byte_order
        self.pointer_type:str = POINTER_TYPE

        # Its operands are registers and numbers, with no kind that says a
        # number is a place.
        self.places:dict[str, tuple[int, ...]] = {}

        # Each back end's registry is its own to add to.
        self.registry:registry.Registry = definitions.make_registry()

        if (registered is not None):
            self.registry = registered

    def initial_state(self, facts:Optional[Mapping[str, Any]]=None) -> Any:
        """
        Give the state layout starts a function in. MIPS I has none.

        Args:
            facts: what is said of it, which can only be nothing

        Returns:
            None

        Raises:
            ValueError: when something is said
        """
        _check_no_facts(facts)
        ret:None = None

        return ret

    def joined_state(self, first:Any, second:Any) -> Any:
        """
        Join two states, of which MIPS I has none.

        Args:
            first: None
            second: None

        Returns:
            None
        """
        ret:Any = first

        return ret

    COMPARE_BORROWS:bool = False
    """
    Whether the carry after a compare says the register was the smaller (as
    on the Game Boy), and not the larger or equal.
    """

    LONG_BRANCHES:bool = False
    """
    Whether a branch out of reach is made of the opposite branch over a long
    jump. Where it is not, it has no such reach to run out of.
    """

    def goto(self, label:str, distance:int|None) -> ASTInstruction:
        """
        Give the instruction a goto is. MIPS I has the one jump that reaches
        anywhere near, j, so that is it however near the label is. Like any
        jump it has a delay slot, which is the statement after it.

        Args:
            label: the label
            distance: not used, as there is only the one form

        Returns:
            the instruction
        """
        ret:ASTInstruction = ASTInstruction(
            self.name,
            "j",
            [ASTLabelReference(label)],
        )

        return ret

    def branch(self, condition:str, label:str) -> ASTInstruction:
        """
        Give the instruction a branch is: beq or bne on two registers. Like
        any jump it has a delay slot, which is the statement after it.

        Args:
            condition: what it tests, as `reg.t1 == reg.zero`
            label: where it goes

        Returns:
            the instruction

        Raises:
            ValueError: when it is a flag, which MIPS I has none of
        """
        found:re.Match[str]|None = re.fullmatch(
            r"reg\.(\S+) (==|!=) reg\.(\S+)",
            condition,
        )

        if (found is None):
            raise ValueError(
                f"{self.name} has no flags: a branch compares two " +
                f"registers, as reg.a0 == reg.zero, not {condition!r}"
            )

        ret:ASTInstruction = ASTInstruction(
            self.name,
            "beq" if (found.group(2) == "==") else "bne",
            [
                ASTRegister(found.group(1)),
                ASTRegister(found.group(3)),
                ASTLabelReference(label),
            ],
        )

        return ret

    def branch_of(self, node:ASTInstruction) -> tuple[str, str]|None:
        """
        Read an instruction as a branch.

        Args:
            node: the instruction

        Returns:
            its condition and label, or None when it is no beq or bne of two
            registers to a label
        """
        ret:tuple[str, str]|None = None
        operands:list = node.operands

        if (
            (node.mnemonic in ("beq", "bne")) and
            (len(operands) == 3) and
            (isinstance(operands[0], ASTRegister)) and
            (isinstance(operands[1], ASTRegister)) and
            (isinstance(operands[2], ASTLabelReference)) and
            (operands[2].addend == 0)
        ):
            sign:str = "==" if (node.mnemonic == "beq") else "!="
            ret = (
                f"reg.{operands[0].name} {sign} reg.{operands[1].name}",
                operands[2].name,
            )

        return ret

    def compare(self, register:str, operand:ASTNode) -> ASTInstruction:
        """
        Refuse a compare: MIPS I branches on two registers' being equal, so
        what a branch compares is written in the branch.

        Args:
            register: a register
            operand: what it is compared with

        Raises:
            ValueError: always
        """
        raise ValueError(f"{self.name} has no compare apart from its branch")

    def compared(self, node:ASTInstruction) -> None:
        """
        Read an instruction as a compare, which none is.

        Args:
            node: the instruction

        Returns:
            None
        """
        return None

    def operate(
        self,
        register:str,
        operator:str,
        operand:ASTNode,
        source:str|None=None,
    ) -> list[ASTInstruction]:
        """
        Give the instruction that sets a register to another worked with a
        number or a third register. A number has to fit the immediate that
        the instruction has: 16 bits signed for an add or subtract, 16 bits
        for the logic and 5 for a shift.

        Args:
            register: the register that is set
            operator: +, -, &, |, ^, << or >>
            operand: a number or a register
            source: the register worked on, or None for the one set

        Returns:
            the instruction

        Raises:
            ValueError: when the operand is no number or register, the
                        operation is none of its, or a number does not fit
        """
        left:str = register if (source is None) else source

        if (isinstance(operand, ASTRegister)):
            mnemonic:str|None = BY_REGISTER.get(operator)
            written:ASTNode = operand
        elif (isinstance(operand, ASTNumber)):
            mnemonic = BY_NUMBER.get(operator)
            number:int = operand.value

            if (operator == "-"):
                number = -number

            if ((mnemonic is not None) and (
                not IMMEDIATE_RANGE[mnemonic][0] <= number <=
                IMMEDIATE_RANGE[mnemonic][1]
            )):
                raise ValueError(
                    f"{mnemonic} takes {IMMEDIATE_RANGE[mnemonic][0]} to " +
                    f"{IMMEDIATE_RANGE[mnemonic][1]}, not {operand.value}"
                )

            written = ASTNumber(number)
        else:
            raise ValueError(f"{self.name} works registers with a number or a register")

        if (mnemonic is None):
            raise ValueError(f"{self.name} has no {operator!r} of a register")

        ret:list[ASTInstruction] = [ASTInstruction(
            self.name,
            mnemonic,
            [ASTRegister(register), ASTRegister(left), written],
        )]

        return ret

    def operated(self, nodes:Sequence[ASTNode]) -> Operated|None:
        """
        Read an instruction as an operation of registers. A write to `zero`
        is none, as it is no work: `sll zero, zero, 0` is the nop.

        Args:
            nodes: the statements, from where to read

        Returns:
            the operation, or None
        """
        ret:Operated|None = None
        node:ASTNode|None = nodes[0] if (len(nodes) > 0) else None

        if (
            (isinstance(node, ASTInstruction)) and
            (len(node.operands) == 3) and
            (isinstance(node.operands[0], ASTRegister)) and
            (isinstance(node.operands[1], ASTRegister)) and
            (node.operands[0].name != "zero")
        ):
            third:ASTNode = node.operands[2]
            operator:str|None = None
            operand:ASTNode = third

            if (isinstance(third, ASTRegister)):
                operator = OPERATOR_OF_REGISTER.get(node.mnemonic)
            elif (isinstance(third, ASTNumber)):
                operator = OPERATOR_OF_NUMBER.get(node.mnemonic)

                if ((node.mnemonic == "addiu") and (third.value < 0)):
                    operator = "-"
                    operand = ASTNumber(-third.value)

            if (operator is not None):
                ret = Operated(
                    node.operands[0].name,
                    node.operands[1].name,
                    operator,
                    operand,
                    1,
                )

        return ret

    def raise_body(
        self,
        body:Sequence[ASTNode],
        widths:Mapping[str, int],
        places:Mapping[int, str]|None=None,
        arrays:Mapping[str, tuple[int, int]]|None=None,
        unsigned:frozenset[str]|None=None,
    ) -> list[ASTNode]|None:
        """
        Raise a whole decoded function to portable statements, by following
        what its registers hold to the variables it loads and stores.

        Args:
            body: its statements
            widths: the bits of each variable, by its name in source
            places: each variable's name by its address
            arrays: not read yet

            unsigned: the variables that are known to have no sign, which a
                      division of them needs
        Returns:
            the statements, or None where some of it is not read, in which
            case none of it is raised
        """
        where:dict[int, str] = {
            address & raising.ADDRESS_MASK: name
            for address, name in (places or {}).items()
        }
        ret:list[ASTNode]|None = raising.Raising(widths, where).raised(body)

        return ret

    def following(self, node:ASTInstruction) -> tuple[bool, list[str]]:
        """
        Say where state goes on to. With none, down the function is enough.

        Args:
            node: the instruction

        Returns:
            True and no labels
        """
        ret:tuple[bool, list[str]] = (True, [])

        return ret

    def assumed(self, facts:Mapping[str, Any]) -> ASTInstruction:
        """
        Refuse an entry_state, as MIPS I decodes the same in every state.

        Args:
            facts: what was said

        Returns:
            nothing

        Raises:
            ValueError: always
        """
        raise ValueError("mips_i has no state for an entry_state to say")

    def lower(
        self,
        checked:Checked,
        entries:Optional[Mapping[Address, Any]]=None,
        entered:Optional[Mapping[str, Any]]=None,
    ) -> ASTFunctionDef:
        """
        Lower a checked portable body to MIPS I.

        Args:
            checked: the body, which is left as it was
            entries: the states on entry to others, of which there are none
            entered: the state on entry to this, of which there is none

        Returns:
            a new function, all at the machine level

        Raises:
            NotImplementedError: when it needs what is not built
            ValueError: when it cannot be MIPS I
        """
        ret:ASTFunctionDef = compiler.Compiler(
            checked,
            self.registry,
            self.name,
        ).lower()

        return ret

    def length(self, node:ASTInstruction, state:Any) -> int:
        """
        Say how long an instruction is.

        Args:
            node: the instruction
            state: the state, of which there is none

        Returns:
            its length in bytes, which is always a word's
        """
        ret:int = WORD_BYTES

        return ret

    def next_state(self, node:ASTInstruction, state:Any) -> Any:
        """
        Say what state an instruction leaves.

        Args:
            node: the instruction
            state: the state, of which there is none

        Returns:
            the same
        """
        ret:Any = state

        return ret

    def encode(
        self,
        node:ASTInstruction,
        address:Address,
        state:Any,
        lookup:Lookup,
    ) -> bytes:
        """
        Turn an instruction into bytes.

        Args:
            node: the instruction
            address: where it is
            state: the state, of which there is none
            lookup: answers where a reference is

        Returns:
            its four bytes

        Raises:
            LookupError: when it is not registered, or a name is not bound
            ValueError: when it is misshapen, misplaced or does not fit
        """
        if (node.isa != self.name):
            raise ValueError(f"{node.mnemonic} is {node.isa}, not {self.name}")

        _check_aligned(address)
        definition, instruction_class = self.registry.named(node.mnemonic)
        instruction:Instruction = instruction_class.lower(definition, node)

        # Byte order is the encoder's, and never an operand's.
        word:int = instruction.encode(Context(address, lookup=lookup))
        ret:bytes = word.to_bytes(WORD_BYTES, self.byte_order)

        return ret

    def decode(
        self,
        code:bytes,
        address:Address,
        state:Any,
        refer:Refer,
    ) -> tuple[ASTInstruction, int]:
        """
        Turn the bytes at an address into an instruction.

        Args:
            code: bytes that begin with it
            address: where they are
            state: the state, of which there is none
            refer: answers what to write for an address it names

        Returns:
            the instruction and its length in bytes

        Raises:
            LookupError: when no entry is registered for it
            ValueError: when there is not a whole word there
        """
        _check_aligned(address)

        if (len(code) < WORD_BYTES):
            raise ValueError(f"There is not a whole word at {address}")

        word:int = int.from_bytes(code[:WORD_BYTES], self.byte_order)
        entry:registry.Entry|None = self.registry.find(word)

        # There is no unknown instruction: the error is the to-do list.
        if (entry is None):
            raise LookupError(
                "mips_i has nothing registered for " +
                f"{registry.describe(word)}, at {address}"
            )

        definition, instruction_class = entry
        instruction:Instruction = instruction_class.decode(
            definition,
            word,
            Context(address, refer=refer),
        )

        ret:tuple[ASTInstruction, int] = (
            instruction.lift(self.name),
            WORD_BYTES,
        )

        return ret

    def is_indirect_jump(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction jumps to what a register holds, other
        than to return.

        Args:
            node: the instruction

        Returns:
            True when it does

        Raises:
            LookupError: when it is not registered
            ValueError: when it is misshapen
        """
        ret:bool = False
        definition, instruction_class = self.registry.named(node.mnemonic)

        # A jump with no target field goes where its register says.
        if (
            (definition.flow == Flow.JUMP) and
            ("target" not in definition.arguments)
        ):
            jump:Instruction = instruction_class.lower(definition, node)
            ret = (LINK not in jump.registers_read())

        return ret

    def is_call(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction hands over and is expected back.

        Args:
            node: the instruction

        Returns:
            True for a jump or branch that links
        """
        ret:bool = (node.mnemonic in CALLS)

        return ret

    def fill(self, length:int) -> bytes:
        """
        Give breaks to fill a replaced extent with.

        Args:
            length: how many bytes

        Returns:
            that many

        Raises:
            ValueError: when that is not whole words
        """
        if ((length % WORD_BYTES) != 0):
            raise ValueError(f"{length} bytes cannot be filled with words")

        word:bytes = int(STOP).to_bytes(WORD_BYTES, self.byte_order)
        ret:bytes = word * (length // WORD_BYTES)

        return ret

    def effects(self, node:ASTInstruction, state:Any) -> Any:
        """
        Say what an instruction reads and writes. Not built for MIPS I
        yet: the 65816 is the first, as translation targets it.

        Args:
            node: the instruction
            state: what reaches it

        Raises:
            NotImplementedError: always
        """
        raise NotImplementedError(
            "What instructions read and write is not built for MIPS I yet"
        )

    def cycles(self, node:ASTInstruction, state:Any) -> Any:
        """
        Say how many cycles an instruction takes. Not built for MIPS I
        yet.

        Args:
            node: the instruction
            state: what reaches it

        Raises:
            NotImplementedError: always
        """
        raise NotImplementedError(
            "Cycles are not built for MIPS I yet"
        )

    def mirrored(self, address:Address, bank:int) -> Address:
        """
        Refuse a bank to see a place through: the MIPS I has none.

        Args:
            address: the place
            bank: the bank

        Raises:
            ValueError: always
        """
        raise ValueError(
            f"{address} cannot be seen through bank {bank:#04x}: the " +
            "MIPS I has no banks"
        )

    def part_of(self, value:int, part:Part, width:int) -> int:
        """
        Take part of an address, as MIPS I's operands mean it, for data of
        that width.

        Args:
            value: the address
            part: which part
            width: how many bytes it fills

        Returns:
            the part

        Raises:
            ValueError: for a part MIPS I has not, or data that is no
                        half word
        """
        ret:int = 0

        # Only a half word holds half an address.
        if (width != HALF_BYTES):
            raise ValueError(
                f"Part of an address is a half word, not {width} bytes"
            )

        match part:
            case Part.LOW:
                ret = value & HALF_MASK
            case Part.HIGH:
                ret = (value >> HALF_BITS) & HALF_MASK
            case Part.CARRIED_HIGH:
                # One more, when the low half will be read as negative.
                ret = (
                    (value + (1 << (HALF_BITS - 1))) >> HALF_BITS
                ) & HALF_MASK
            case _:
                raise ValueError(f"MIPS I addresses have no {part.value} part")

        return ret

    def direct_targets(
        self,
        code:list[AddressRange],
        read:Read,
    ) -> list[tuple[Address, Address]]:
        """
        Find the jumps, calls and branches that have their target in them.

        Args:
            code: the runs to look through
            read: gives their bytes

        Returns:
            each one's address, and where it goes
        """
        ret:list[tuple[Address, Address]] = []

        for run in code:
            held:bytes|None = read(run)
            skip:int = (-run.start.offset) % WORD_BYTES

            # Unreadable code is code glorp was not given.
            if (held is not None):
                last:int = len(held) - WORD_BYTES

                for place in range(skip, last + 1, WORD_BYTES):
                    address:Address = run.start.plus(place)
                    target:Address|None = self._target_at(
                        int.from_bytes(
                            held[place:place + WORD_BYTES],
                            self.byte_order,
                        ),
                        address,
                    )

                    if (target is not None):
                        ret.append((address, target))

        return ret

    def _target_at(self, word:int, address:Address) -> Address|None:
        """
        Find where one word jumps, if it is a jump that says.

        Args:
            word: the word
            address: where it is

        Returns:
            the target, or None
        """
        ret:Address|None = None
        entry:registry.Entry|None = self.registry.find(word)

        if (entry is not None):
            definition, instruction_class = entry

            # Decoding every word of a game would be slow.
            if (
                (definition.flow == Flow.BRANCH) or
                ("target" in definition.arguments)
            ):
                context:Context = Context(address)
                ret = instruction_class.decode(
                    definition,
                    word,
                    context,
                ).target(context)

        return ret

    def leaves(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction may leave its function other than by
        going on or to a label of it, which what is read after it has to
        count: this processor has no such conditional exit.

        Args:
            node: the instruction

        Returns:
            False
        """
        ret:bool = False

        return ret

    def settled(
        self,
        source:Address,
        target:Address,
        state:Any,
    ) -> Address:
        """
        Say where a target that code names is, once what reaches the
        instruction is known: the target as it is, as nothing in this
        processor's state changes what an address means.

        Args:
            source: the instruction that names it
            target: what direct_targets found
            state: what reaches that instruction

        Returns:
            the target
        """
        ret:Address = target

        return ret

    def check(
        self,
        code:list[AddressRange],
        entered:Collection[Address],
        read:Read,
    ) -> list[Problem]:
        """
        Find the hazards in some code. See docs/internals/mips.md, "Hazards".

        Args:
            code: the runs of instructions to check
            entered: places in them known to be jumped to
            read: gives the bytes of those runs and of what is around them

        Returns:
            each rule broken
        """
        checker:hazards.Checker = hazards.Checker(
            self.registry,
            self.byte_order,
            code,
            entered,
            read,
        )
        ret:list[Problem] = checker.problems()

        return ret

def _check_no_facts(facts:Mapping[str, Any]|None) -> None:
    """
    Refuse facts about a state MIPS I has not got.

    Args:
        facts: what was said

    Raises:
        ValueError: when anything was
    """
    if (facts):
        raise ValueError("mips_i has no state for an entry_state to say")

def _check_aligned(address:Address) -> None:
    """
    Refuse an address no instruction can be at.

    Args:
        address: the address

    Raises:
        ValueError: when it is not a multiple of four
    """
    if ((address.offset % WORD_BYTES) != 0):
        raise ValueError(f"No instruction can be at {address}, off a word")
