"""
The 65816 as the middle of the program sees it (see glorp.contract).
"""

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
    Effects,
    Lookup,
    Operated,
    Problem,
    Read,
    Refer,
)
from glorp import branches
from glorp.raising import Raiser
from glorp.isa.base import (
    goto_instruction,
    label_targets,
)
from glorp.isa.w65816 import (
    compiler,
    cycles,
    definitions,
    effects,
    loops,
    operand,
    raising,
    state as states,
)
from glorp.isa.w65816.definitions import (
    Definition,
    Flow,
    Takes,
)
from glorp.lexparse.ast import (
    ASTFunctionDef,
    ASTInstruction,
    ASTNumber,
    ASTNode,
    ASTOperand,
    Part,
)
from glorp.portable.checker import Checked

NAME:str = "w65816"
"""
The isa of the 65816's instructions.
"""

POINTER_TYPE:str = "UInt32"
"""
The portable type that holds an address, as none is three bytes.
"""

LONGEST:int = 4
"""
The longest instruction, in bytes.
"""

STOP:int = 0xDB
"""
What fills: stp, which halts the processor. A brk would only go to a
handler, and most of those return.
"""

SCANNED:tuple[Takes, ...] = (Takes.LONG, Takes.PROGRAM, Takes.RELATIVE)
"""
What a jump's operand is where the jump says its target.
"""


class InstructionSet:
    """
    One 65816 back end, with a registry of its own.
    """

    def __init__(
        self,
        registered:Optional[definitions.Registry]=None,
        place:Optional[operand.Place]=None,
    ) -> None:
        """
        Make a back end.

        Args:
            registered: the opcodes it knows, or None for all that glorp
                        defines
            place: gives a number's one spelling on the machine it is in,
                   or None where every number is a place of its own
        """
        self.name:str = NAME
        self.alignment:int = 1
        self.longest:int = LONGEST
        self.byte_order:str = "little"
        # A function placed wherever there is room is called from any bank.
        self.placed_convention:str = "jsl"
        # What a vector enters returns by rti.
        self.interrupt_convention:str = "rti"
        self.pointer_type:str = POINTER_TYPE
        self.places:dict[str, tuple[int, ...]] = definitions.make_places()
        self.registry:definitions.Registry = definitions.make_registry()
        self._place:operand.Place = _as_it_is

        if (registered is not None):
            self.registry = registered

        if (place is not None):
            self._place = place

        self._jumps:dict[int, Definition] = {}

        for opcode in range(0x100):
            definition:Definition|None = self.registry.find(opcode)

            if (definition is not None):
                if (
                    (definition.flow in (
                        Flow.BRANCH,
                        Flow.JUMP,
                        Flow.CALL,
                    )) and
                    (definition.takes in SCANNED) and
                    (definition.kind not in definitions.INDIRECT_KINDS)
                ):
                    self._jumps[opcode] = definition

    def initial_state(
        self,
        facts:Optional[Mapping[str, Any]]=None,
    ) -> Any:
        """
        Give the state a function is entered in.

        Args:
            facts: what the data says of it, or None

        Returns:
            the state

        Raises:
            ValueError: when a fact is no fact
        """
        ret:states.State = states.UNKNOWN

        if (facts is not None):
            ret = states.from_facts(facts)

        return ret

    def joined_state(self, first:Any, second:Any) -> Any:
        """
        Keep what two ways in agree on.

        Args:
            first: one way's state
            second: the other's

        Returns:
            what is so of both
        """
        ret:states.State = states.joined(first, second)

        return ret

    def assumed(self, facts:Mapping[str, Any]) -> ASTInstruction:
        """
        Write down a person's word for the state at a place, as text.

        Args:
            facts: what an entry_state says

        Returns:
            an assume, which takes no bytes

        Raises:
            ValueError: when a fact is no fact
        """
        states.from_facts(facts)
        said:list[ASTOperand] = []

        for name, value in facts.items():
            said.append(ASTOperand(name, [ASTNumber(value)]))

        ret:ASTInstruction = ASTInstruction(self.name, states.ASSUME, said)

        return ret

    def lower(
        self,
        checked:Checked,
        entries:Optional[Mapping[Address, Mapping[str, Any]]]=None,
        entered:Optional[Mapping[str, Any]]=None,
    ) -> ASTFunctionDef:
        """
        Lower a checked portable body to the 65816.

        Args:
            checked: the body, which is left as it was
            entries: what is known on entry to what it may call
            entered: what is said of how it is itself entered

        Returns:
            a new function, all at the machine level

        Raises:
            NotImplementedError: when it needs what is not built
            ValueError: when it cannot be the 65816
        """
        known:dict[Address, states.State|None] = {}

        if (entries is not None):
            for address, facts in entries.items():
                known[address] = None

                if (facts is not None):
                    known[address] = states.from_facts(facts)

        ret:ASTFunctionDef = compiler.Compiler(
            checked,
            self.name,
            known,
            self.initial_state(entered),
        ).lower()

        return ret

    def length(self, node:ASTInstruction, state:Any) -> int:
        """
        Say how long an instruction is, which its written width settles.

        Args:
            node: the instruction
            state: the state, which is checked as it is encoded

        Returns:
            its length in bytes
        """
        ret:int = 0

        if (node.mnemonic != states.ASSUME):
            definition:Definition = self._defined(node)
            ret = 1 + operand.written_bytes(node, definition, state)

        return ret

    def next_state(self, node:ASTInstruction, state:Any) -> Any:
        """
        Say what state an instruction leaves.

        Args:
            node: the instruction
            state: the state it is in

        Returns:
            the state after it
        """
        ret:states.State = state

        if (node.mnemonic == states.ASSUME):
            ret = states.assuming(state, _facts_of(node))
        else:
            ret = states.after(state, node.mnemonic, self._mask_of(node))

        return ret

    def effects(self, node:ASTInstruction, state:Any) -> Effects:
        """
        Say what an instruction reads and writes.

        Args:
            node: the instruction
            state: what reaches it

        Returns:
            its effects; an assume has none
        """
        ret:Effects = Effects(frozenset(), frozenset(), False, False, 0)

        if (node.mnemonic != states.ASSUME):
            ret = effects.effects_of(
                node.mnemonic,
                self._defined(node).kind,
                self._mask_of(node),
                state,
            )

        return ret

    def cycles(
        self,
        node:ASTInstruction,
        state:Any,
    ) -> tuple[int, int|None]:
        """
        Say how many cycles an instruction takes.

        Args:
            node: the instruction
            state: what reaches it

        Returns:
            the fewest and the most, the most None where there is no bound;
            an assume takes none
        """
        ret:tuple[int, int|None] = (0, 0)

        if (node.mnemonic != states.ASSUME):
            ret = cycles.cycles_of(
                node.mnemonic,
                self._defined(node).kind,
                state,
            )

        return ret

    def _mask_of(self, node:ASTInstruction) -> int|None:
        """
        Read the number an instruction's value operand holds, as rep, sep
        and a block move's bank are.

        Args:
            node: the instruction

        Returns:
            the number, or None where it is not one written
        """
        ret:int|None = None
        definition:Definition = self._defined(node)

        if (definition.takes in (Takes.VALUE, Takes.BANKS)):
            values:list[Any] = node.operands[0].values

            # The bank that a block move writes to is the second.
            if ((len(values) > 0) and (isinstance(values[-1], ASTNumber))):
                ret = values[-1].value

        return ret

    COMPARE_BORROWS:bool = False
    """
    Whether the carry after a compare says the register was the smaller (as
    on the Game Boy), and not the larger or equal.
    """

    LONG_BRANCHES:bool = True
    """
    Whether a branch out of reach is made of the opposite branch over a long
    jump. Where it is not, it has no such reach to run out of.
    """

    def goto(self, label:str, distance:int|None) -> ASTInstruction:
        """
        Give the instruction a goto is: the short relative jump where it
        reaches, and else brl, which reaches anywhere in the bank.

        Args:
            label: the label
            distance: bytes from the end of the short jump to the label, or
                      None where that is not known

        Returns:
            the instruction
        """
        ret:ASTInstruction = goto_instruction(
            self.name,
            label,
            distance,
            "bra",
            "brl",
        )

        return ret

    def branch(self, condition:str, label:str) -> ASTInstruction:
        """
        Give the instruction a branch is: the relative branch that reads the
        condition's flag. It has the one form, so a label out of its reach
        is an error when the instruction is encoded.

        Args:
            condition: what it tests, as `flags.zero` or `not flags.carry`
            label: where it goes

        Returns:
            the instruction

        Raises:
            ValueError: when no branch reads that
        """
        ret:ASTInstruction = branches.relative_branch(
            self.name,
            condition,
            label,
        )

        return ret

    def branch_of(self, node:ASTInstruction) -> tuple[str, str]|None:
        """
        Read an instruction as a branch.

        Args:
            node: the instruction

        Returns:
            its condition and label, or None when it is no branch to a label
        """
        ret:tuple[str, str]|None = branches.relative_condition(node)

        return ret

    def compare(self, register:str, operand:ASTOperand) -> ASTInstruction:
        """
        Give the instruction that compares a register with an operand.

        Args:
            register: a, x or y
            operand: what it is compared with

        Returns:
            the instruction

        Raises:
            ValueError: when it is no register of this processor
        """
        ret:ASTInstruction = branches.index_compare(
            self.name,
            register,
            operand,
        )

        return ret

    def compared(
        self,
        node:ASTInstruction,
    ) -> tuple[str, ASTOperand]|None:
        """
        Read an instruction as a compare.

        Args:
            node: the instruction

        Returns:
            the register and what it is compared with, or None
        """
        ret:tuple[str, ASTOperand]|None = branches.index_compared(node)

        return ret

    def operate(
        self,
        register:str,
        operator:str,
        operand:ASTNode,
        source:str|None=None,
    ) -> list[ASTInstruction]:
        """
        Give the instructions that work the accumulator with an operand.

        Args:
            register: a
            operator: +, -, &, |, ^, << or >> (by one)
            operand: what it is worked with
            source: a, or None

        Returns:
            the instructions

        Raises:
            ValueError: when it is not a or no operation of it
        """
        ret:list[ASTInstruction] = branches.index_operate(
            self.name,
            register,
            operator,
            operand,
            source,
        )

        return ret

    def operated(self, nodes:Sequence[ASTNode]) -> Operated|None:
        """
        Read the start of some statements as an operation of the
        accumulator.

        Args:
            nodes: the statements, from where to read

        Returns:
            the operation, or None
        """
        ret:Operated|None = branches.index_operated(nodes)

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
        Raise a whole decoded function to portable statements.

        Args:
            body: its statements
            widths: the bits of each variable, by its name in source
            places: not read: these processors' operands name a variable
            arrays: for each array, the bits of an element and how many
                    there are, by its name

            unsigned: the variables that are known to have no sign, which a
                      division of them needs
        Returns:
            the statements, or None where some of it is not a fragment that
            is defined, in which case none of it is raised
        """
        ret:list[ASTNode]|None = Raiser(
            raising.Vocabulary(widths, arrays), unsigned, loops.Loops,
        ).raised(
            body,
        )

        return ret

    def following(self, node:ASTInstruction) -> tuple[bool, list[str]]:
        """
        Say where in its function the state goes on to from an instruction.

        Args:
            node: the instruction

        Returns:
            whether to the one after it, and which labels besides
        """
        flowing:Flow = Flow.NEXT
        labels:list[str] = []

        if (node.mnemonic != states.ASSUME):
            flowing = self._defined(node).flow

        if (flowing in (Flow.BRANCH, Flow.JUMP, Flow.CALL)):
            labels = label_targets(node)

        goes_on:bool = (flowing in (Flow.NEXT, Flow.BRANCH, Flow.CALL))
        ret:tuple[bool, list[str]] = (goes_on, labels)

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
            state: what is known there
            lookup: answers where a reference is

        Returns:
            its bytes

        Raises:
            LookupError: when it is not registered, or a name is not bound
            ValueError: when it is misshapen, does not fit, crosses a bank
                        or has a width the state does not agree with
        """
        if (node.isa != self.name):
            raise ValueError(f"{node.mnemonic} is {node.isa}, not {self.name}")

        ret:bytes = b""

        if (node.mnemonic == states.ASSUME):
            # It is checked as it is read, and is no bytes.
            states.assuming(state, _facts_of(node))
        else:
            definition:Definition = self._defined(node)
            width:int = operand.written_bytes(node, definition, state)

            operand.check_width(definition, width, state)
            _check_in_bank(address, 1 + width)

            reader:operand.Reader = operand.Reader(
                definition,
                address,
                state,
                self._place,
            )
            ret = (
                bytes((definition.opcode,)) +
                reader.encoded(node, width, lookup)
            )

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
            state: what is known there
            refer: answers what to write for an address it names

        Returns:
            the instruction and its length in bytes

        Raises:
            LookupError: when no entry is registered for it, or its width
                         is not known
            ValueError: when it runs past what there is, or past its bank
        """
        if (len(code) == 0):
            raise ValueError(f"There is nothing at {address}")

        definition:Definition|None = self.registry.find(code[0])

        if (definition is None):
            raise LookupError(
                f"w65816 has nothing registered for {code[0]:#04x}, at " +
                f"{address}"
            )

        width:int = definition.width

        if (definition.flag is not None):
            flag:int|None = getattr(state, definition.flag)

            # A guess would move all that follows.
            if (flag is None):
                raise LookupError(
                    f"{definition.mnemonic} at {address} is as wide as " +
                    f"{definition.flag} says, which is not known there. " +
                    f"Say it: {{address: {address.offset:#x}, kind: " +
                    f"entry_state, state: {{{definition.flag}: 0}}}}, or 1"
                )

            width = 2 - flag

        if (len(code) < 1 + width):
            raise ValueError(f"{definition.mnemonic} at {address} is cut off")

        _check_in_bank(address, 1 + width)

        reader:operand.Reader = operand.Reader(
            definition,
            address,
            state,
            self._place,
        )
        node:ASTInstruction = ASTInstruction(
            self.name,
            definition.mnemonic,
            reader.decoded(code[1:1 + width], refer),
        )
        ret:tuple[ASTInstruction, int] = (node, 1 + width)

        return ret

    def is_indirect_jump(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction jumps to what memory holds.

        Args:
            node: the instruction

        Returns:
            True when it does, other than to call or return
        """
        ret:bool = False

        if (node.mnemonic != states.ASSUME):
            ret = (self._defined(node).flow == Flow.INDIRECT)

        return ret

    def is_call(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction hands over and is expected back.

        Args:
            node: the instruction

        Returns:
            True for a call, brk or cop
        """
        ret:bool = (node.mnemonic in definitions.HANDED_OVER)

        return ret

    def fill(self, length:int) -> bytes:
        """
        Give stps to fill a replaced extent with.

        Args:
            length: how many bytes

        Returns:
            that many
        """
        ret:bytes = bytes((STOP,)) * length

        return ret

    def mirrored(self, address:Address, bank:int) -> Address:
        """
        Give the same place through another bank, as a long operand
        writes it: low work RAM and the registers through bank 0, say.

        Args:
            address: the place
            bank: the bank to see it through

        Returns:
            the address through that bank

        Raises:
            ValueError: when that bank does not show the place
        """
        if ((bank < 0) or (bank > 0xFF)):
            raise ValueError(f"{bank:#x} is no bank: a bank is one byte")

        number:int = (bank << 16) | (address.offset & operand.IN_BANK)

        if (
            self._place(number, address.bank) !=
            self._place(address.offset, address.bank)
        ):
            raise ValueError(
                f"{address} is not seen through bank {bank:#04x}: " +
                f"{number:06X} is another place"
            )

        ret:Address = Address(address.space, address.bank, number)

        return ret

    def part_of(self, value:int, part:Part, width:int) -> int:
        """
        Take part of an address, as the 65816's operands mean it, for data of
        that width.

        Args:
            value: the address
            part: which part
            width: how many bytes it fills

        Returns:
            the part

        Raises:
            ValueError: for a part the 65816 has not
        """
        ret:int = operand.part_of(value, part, width)

        return ret

    def direct_targets(
        self,
        code:list[AddressRange],
        read:Read,
    ) -> list[tuple[Address, Address]]:
        """
        Find what could be a jump, call or branch that says its target.

        Every byte is tried, as where instructions start is not known. So
        it finds some that are not there, and misses none that are.

        Args:
            code: the runs to look through
            read: gives their bytes

        Returns:
            each one's address, and where it goes
        """
        ret:list[tuple[Address, Address]] = []

        for run in code:
            held:bytes|None = read(run)

            if (held is not None):
                for place, opcode in enumerate(held):
                    definition:Definition|None = self._jumps.get(opcode)

                    if (definition is not None):
                        end:int = place + 1 + definition.width
                        address:Address = run.start.plus(place)

                        if (end <= len(held)):
                            ret.append((address, self._target(
                                definition,
                                address,
                                held[place + 1:end],
                            )))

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
        Find broken rules that only bytes show, of which the 65816 has none.

        It waits for every result. Widths and banks are refused as each
        instruction is encoded, where the state that reaches it is known.

        Args:
            code: the runs of instructions
            entered: places in them known to be jumped to
            read: gives their bytes

        Returns:
            nothing
        """
        ret:list[Problem] = []

        return ret

    def _target(
        self,
        definition:Definition,
        address:Address,
        held:bytes,
    ) -> Address:
        """
        Find where a jump's bytes go.

        Args:
            definition: the jump
            address: where it is
            held: its operand's bytes

        Returns:
            the target, as one spelling
        """
        number:int = int.from_bytes(held, "little")

        match definition.takes:
            case Takes.RELATIVE:
                number = operand.Reader(
                    definition,
                    address,
                    states.UNKNOWN,
                    self._place,
                ).relative_target(held)
            case Takes.PROGRAM:
                number |= (address.offset & ~operand.IN_BANK)
            case _:
                # A long one is whole already.
                pass

        ret:Address = Address(
            address.space,
            address.bank,
            self._place(number, address.bank),
        )

        return ret

    def _defined(self, node:ASTInstruction) -> Definition:
        """
        Find what an instruction as written is.

        Args:
            node: the instruction

        Returns:
            its definition
        """
        ret:Definition = self.registry.named(
            node.mnemonic,
            operand.kind_of(node),
        )

        return ret

def _as_it_is(number:int, bank:str|None) -> int:
    """
    Take every number as a place of its own.

    Args:
        number: the number
        bank: the bank it is in, which does not matter here

    Returns:
        it
    """
    ret:int = number

    return ret

def _facts_of(node:ASTInstruction) -> dict[str, int]:
    """
    Read what an assume says.

    Args:
        node: the assume

    Returns:
        each fact by its name

    Raises:
        ValueError: when it is not shaped as facts are
    """
    ret:dict[str, int] = {}

    for written in node.operands:
        shaped:bool = (
            (isinstance(written, ASTOperand)) and
            (len(written.values) == 1) and
            (isinstance(written.values[0], ASTNumber))
        )

        if (not shaped):
            raise ValueError("assume takes facts, as in assume(m(1), x(0))")

        ret[written.kind] = written.values[0].value

    return ret

def _check_in_bank(address:Address, length:int) -> None:
    """
    Refuse code that runs past its bank, as the program counter wraps.

    Args:
        address: where it starts
        length: how long it is

    Raises:
        ValueError: when it does
    """
    if (
        (address.offset + length > operand.BUS_END) or
        ((address.offset & operand.IN_BANK) + length > operand.IN_BANK + 1)
    ):
        raise ValueError(f"Code at {address} runs past the end of its bank")
