"""
The hazards of MIPS I: what it does not wait for.

The rules are the table in docs/design.md, "Hazards", with its sources.
They are found in words, so that the same check reads the game's code and
ours. Nothing here changes code. Whether a finding is an error (the game's
own code is right as found) is for glorp.layout to say.
"""

from collections.abc import (
    Collection,
    Hashable,
)
from enum import Enum

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    Problem,
    Read,
)
from glorp.isa.mips_i import registry
from glorp.isa.mips_i.asm.definition import (
    Flow,
    HI,
    LO,
    Trait,
)
from glorp.isa.mips_i.asm.instruction import Instruction
from glorp.isa.mips_i.asm.operand import (
    OpCode,
    RegisterOperand,
    WORD_BYTES,
)
from glorp.isa.mips_i.context.context import Context

NO_OP:str = "asm.sll(reg.zero, reg.zero, 0)"
"""
The no-op, as a person writes it.
"""

ZERO:str = "zero"
"""
The register that cannot be written, so that nothing waits on it.
"""

LOAD_WINDOW:int = 1
"""
How many instructions after a load cannot read what it loaded.
"""

HI_LO_WINDOW:int = 2
"""
How many instructions after a read of HI or LO cannot write it.
"""

GTE_WINDOW:int = 2
"""
How many instructions after a write to the GTE cannot use it.
"""

IRGB_WINDOW:int = 3
"""
How many instructions after a write to IRGB cannot read IR1 to IR3.
"""

GTE_DATA:str = "cop2_data"
"""
How the GTE's data registers' names start.
"""

GTE_REGISTERS:str = "cop2_"
"""
How all of the GTE's registers' names start.
"""

IRGB:str = f"{GTE_DATA}28"
"""
The register whose write also sets IR1 to IR3.
"""

IR_REGISTERS:frozenset[str] = frozenset((
    f"{GTE_DATA}9",
    f"{GTE_DATA}10",
    f"{GTE_DATA}11",
))
"""
IR1 to IR3.
"""

STATUS:str = "cop0_data12"
"""
The status register, which switches the GTE on.
"""

GTE_OPS:frozenset[int] = frozenset((
    OpCode.COP2,
    OpCode.LWC2,
    OpCode.SWC2,
))
"""
The opcodes of every GTE instruction.
"""

OP_SHIFT:int = 26
"""
Where the primary opcode starts.
"""

Path = tuple[Address|None, ...]
"""
Instructions in the order they run. None is one that is out of sight.
"""


class Rule(Enum):
    """
    The rules, by the names design.md gives them.
    """

    LOAD_DELAY = "load delay"
    HI_LO_READ = "HI and LO read"
    HALF_WRITE = "half write"
    DELAY_SLOT = "delay slot"
    LINK_REGISTER = "link register"
    GTE_WRITE = "GTE write"
    GTE_SWITCHED_ON = "GTE switched on"


class Checker:
    """
    Finds the broken rules in some runs of code, once.
    """

    def __init__(
        self,
        registered:registry.Registry,
        byte_order:str,
        code:list[AddressRange],
        entered:Collection[Address],
        read:Read,
    ) -> None:
        """
        Read the code that is to be checked.

        Args:
            registered: the instructions known
            byte_order: which end of a word is first
            code: the runs of instructions to check
            entered: places in them known to be jumped to
            read: gives the bytes of those runs and of what is around them
        """
        self._registry:registry.Registry = registered
        self._byte_order:str = byte_order
        self._read:Read = read
        self._code:dict[Address, Instruction] = {}
        self._targets:dict[Address, Address] = {}
        self._entered:set[Address] = set(entered)
        self._found:dict[tuple[Rule, Path], Problem] = {}

        # What is here, and where each thing in it can go.
        for run in code:
            for distance in range(0, run.length, WORD_BYTES):
                self._take(run.start.plus(distance))

    def problems(self) -> list[Problem]:
        """
        Find every rule broken.

        Returns:
            the problems, each once, in the order they were found
        """
        for address, instruction in self._code.items():
            self._load_delay(address, instruction)
            self._hi_lo_read(address, instruction)
            self._half_write(address, instruction)
            self._delay_slot(address, instruction)
            self._link_register(address, instruction)
            self._gte_write(address, instruction)
            self._gte_switched_on(address, instruction)

        ret:list[Problem] = list(self._found.values())

        return ret

    def _take(self, address:Address) -> None:
        """
        Take in one instruction of the code being checked.

        Args:
            address: where it is
        """
        instruction:Instruction|None = self._read_one(address)

        if (instruction is not None):
            self._code[address] = instruction
            target:Address|None = instruction.target(Context(address))

            if (target is not None):
                self._targets[address] = target
                self._entered.add(target)

    def _read_one(self, address:Address) -> Instruction|None:
        """
        Read one instruction from memory.

        Args:
            address: where it is

        Returns:
            the instruction, or None where there is none to be seen
        """
        ret:Instruction|None = None
        code:bytes|None = None

        if ((address.offset % WORD_BYTES) == 0):
            code = self._read(
                AddressRange(address, address.offset + WORD_BYTES)
            )

        # Data, and what cannot be read, are equally out of sight.
        if (code is not None):
            word:int = int.from_bytes(code, self._byte_order)
            entry:registry.Entry|None = self._registry.find(word)

            if (entry is not None):
                definition, instruction_class = entry
                ret = instruction_class.decode(
                    definition,
                    word,
                    Context(address),
                )

        return ret

    def _at(self, address:Address|None) -> Instruction|None:
        """
        Find the instruction at an address, in the code or around it.

        Args:
            address: where, or None for out of sight

        Returns:
            the instruction, or None where there is none to be seen
        """
        ret:Instruction|None = None

        if (address is not None):
            if (address in self._code):
                ret = self._code[address]
            else:
                ret = self._read_one(address)

        return ret

    def _jump_before(self, address:Address) -> Address|None:
        """
        Find the branch or jump whose delay slot an address is.

        Args:
            address: the address

        Returns:
            where that is, or None when this is no delay slot
        """
        ret:Address|None = None

        if (address.offset >= WORD_BYTES):
            before:Address = address.plus(-WORD_BYTES)

            if (before in self._code):
                if (self._code[before].definition.flow != Flow.NEXT):
                    ret = before

        return ret

    def _following(self, address:Address) -> list[Address|None]:
        """
        Find what can be run next after an instruction.

        Args:
            address: where it is

        Returns:
            each next, with None for one that the code does not say
        """
        ret:list[Address|None] = []
        after:Address = address.plus(WORD_BYTES)
        jump:Address|None = self._jump_before(address)

        # Only a delay slot is followed by anything but the next word.
        if (jump is None):
            ret.append(after)
        else:
            ret.append(self._targets.get(jump))
            instruction:Instruction = self._code[jump]

            if (instruction.definition.flow == Flow.BRANCH):
                if (not _is_always_taken(instruction)):
                    ret.append(after)

            # A slot that is jumped to is also run straight on from.
            if (address in self._entered):
                ret.append(after)

        return ret

    def _paths(self, start:Address, count:int) -> list[Path]:
        """
        List the ways of running up to so many instructions on from one.

        Args:
            start: the first
            count: the most steps past it

        Returns:
            a path for each number of steps and way of taking them. One
            that goes out of sight is not carried further.
        """
        ret:list[Path] = []
        edge:list[Path] = [(start,)]

        # Each step is the paths before it, one longer.
        for _ in range(count):
            longer:list[Path] = []

            for path in edge:
                longer.extend(self._lengthened(path))

            ret.extend(longer)
            edge = longer

        return ret

    def _lengthened(self, path:Path) -> list[Path]:
        """
        Take a path one step further, every way it can go.

        Args:
            path: the path

        Returns:
            the longer paths, or none if its end is out of sight
        """
        ret:list[Path] = []

        if (self._at(path[-1]) is not None):
            for following in self._following(path[-1]):
                ret.append((*path, following))

        return ret

    def _load_delay(self, address:Address, loading:Instruction) -> None:
        """
        Find a load whose register is read by the next instruction.

        Args:
            address: where the instruction is
            loading: the instruction
        """
        if (loading.has(Trait.DELAYED)):
            register:str = loading.register("rt")

            # Nothing waits on a register that is always zero.
            if (register != ZERO):
                for path in self._paths(address, LOAD_WINDOW):
                    if (self._reads_late(self._at(path[-1]), register)):
                        self._report(
                            Rule.LOAD_DELAY,
                            path,
                            self._wait(path, LOAD_WINDOW),
                        )

    def _reads_late(self, reader:Instruction|None, register:str) -> bool:
        """
        Say whether an instruction cannot follow a load of a register.

        Args:
            reader: the instruction, or None for one out of sight
            register: what was loaded

        Returns:
            True when it reads it, or cannot be seen
        """
        ret:bool = True

        if (reader is not None):
            ret = (register in reader.registers_read())

            # lwl and lwr may merge into it, but not use it as their base.
            if ((ret) and (reader.has(Trait.MERGES))):
                ret = (reader.register("rs") == register)

        return ret

    def _hi_lo_read(self, address:Address, reading:Instruction) -> None:
        """
        Find a read of HI or LO with a write to it too soon after.

        Args:
            address: where the instruction is
            reading: the instruction
        """
        for half in (HI, LO):
            if (half in reading.definition.reads):
                for path in self._paths(address, HI_LO_WINDOW):
                    self._check_half(path, half)

    def _check_half(self, path:Path, half:str) -> None:
        """
        Report a path from a read of HI or LO that ends in a write to it.

        Args:
            path: the path
            half: which was read
        """
        writer:Instruction|None = self._at(path[-1])
        collides:bool = True

        # What cannot be seen is taken to collide.
        if (writer is not None):
            collides = (half in writer.definition.writes)

        if (collides):
            self._report(
                Rule.HI_LO_READ,
                path,
                self._wait(path, HI_LO_WINDOW),
            )

    def _half_write(self, address:Address, making:Instruction) -> None:
        """
        Find half of an unread product written and then the other half read.

        Args:
            address: where the instruction is
            making: the instruction
        """
        if (making.has(Trait.MULTIPLIES)):
            edge:list[tuple[Address|None, Address|None]] = []
            seen:set[tuple[Address|None, Address|None]] = set()

            for following in self._following(address):
                edge.append((following, None))

            # Follow it through the code until it is read or made again.
            while (len(edge) > 0):
                state:tuple[Address|None, Address|None] = edge.pop()

                if ((state[0] in self._code) and (state not in seen)):
                    seen.add(state)
                    edge.extend(self._after_product(*state))

    def _after_product(
        self,
        address:Address,
        writer:Address|None,
    ) -> list[tuple[Address|None, Address|None]]:
        """
        Take an unread product one instruction further.

        Args:
            address: the instruction reached
            writer: where half of it was written over, or None

        Returns:
            where it goes from there, or nothing once it is settled
        """
        ret:list[tuple[Address|None, Address|None]] = []
        here:Instruction = self._code[address]
        is_settled:bool = here.has(Trait.MULTIPLIES)
        written:Address|None = writer

        if (writer is None):
            # A read settles it, and a write leaves the other half at risk.
            for half in (HI, LO):
                if (half in here.definition.reads):
                    is_settled = True

                if (half in here.definition.writes):
                    written = address
        else:
            other:str = _other_half(self._code[writer])

            if (other in here.definition.writes):
                is_settled = True

            if (other in here.definition.reads):
                is_settled = True
                self._report(
                    Rule.HALF_WRITE,
                    (writer, address),
                    "a no-op does not help: read that half before the " +
                    "write, or write both halves before the read",
                )

        if (not is_settled):
            for following in self._following(address):
                ret.append((following, written))

        return ret

    def _delay_slot(self, address:Address, jump:Instruction) -> None:
        """
        Find a delay slot that is empty or holds what it must not.

        Args:
            address: where the instruction is
            jump: the instruction
        """
        if (jump.definition.flow != Flow.NEXT):
            slot:Address = address.plus(WORD_BYTES)
            held:Instruction|None = self._code.get(slot)

            if (held is None):
                self._report(
                    Rule.DELAY_SLOT,
                    (address, None),
                    f"put {NO_OP} in the delay slot, at {slot}",
                )
            elif (
                (held.definition.flow != Flow.NEXT) or
                (held.has(Trait.COMMAND))
            ):
                self._report(
                    Rule.DELAY_SLOT,
                    (address, slot),
                    f"move it out of the delay slot at {slot} and put " +
                    f"{NO_OP} there",
                )
            else:
                pass

    def _link_register(self, address:Address, linking:Instruction) -> None:
        """
        Find a link into the register that says whether or where to go.

        Args:
            address: where the instruction is
            linking: the instruction
        """
        if (linking.definition.flow in (Flow.BRANCH, Flow.CALL)):
            both:set[str] = (
                linking.registers_read() & linking.registers_written()
            )

            if (len(both) > 0):
                self._report(
                    Rule.LINK_REGISTER,
                    (address,),
                    "a no-op does not help: use two different registers",
                )

    def _gte_write(self, address:Address, writing:Instruction) -> None:
        """
        Find a write to the GTE with a use of it too soon after.

        Args:
            address: where the instruction is
            writing: the instruction
        """
        for register in writing.registers_written():
            if (register.startswith(GTE_REGISTERS)):
                window:int = GTE_WINDOW

                if (register == IRGB):
                    window = IRGB_WINDOW

                for path in self._paths(address, window):
                    self._check_gte_use(path, register)

    def _check_gte_use(self, path:Path, register:str) -> None:
        """
        Report a path from a GTE write that ends in a use too soon.

        Args:
            path: the path
            register: what was written
        """
        using:Instruction|None = self._at(path[-1])
        steps:int = len(path) - 1
        window:int = 0

        # The longest wait that this use is owed.
        if (using is not None):
            if (
                (using.has(Trait.COMMAND)) or
                (register in using.registers_read())
            ):
                window = GTE_WINDOW

            if (
                (register == IRGB) and
                (len(using.registers_read() & IR_REGISTERS) > 0)
            ):
                window = IRGB_WINDOW

        if (steps <= window):
            self._report(Rule.GTE_WRITE, path, self._wait(path, window))

    def _gte_switched_on(self, address:Address, writing:Instruction) -> None:
        """
        Find a write to the status register with the GTE used too soon.

        The value is not known, so any write may be the one that enables it.

        Args:
            address: where the instruction is
            writing: the instruction
        """
        if (STATUS in writing.registers_written()):
            for path in self._paths(address, GTE_WINDOW):
                if (_is_gte(self._at(path[-1]))):
                    self._report(
                        Rule.GTE_SWITCHED_ON,
                        path,
                        self._wait(path, GTE_WINDOW),
                    )

    def _wait(self, path:Path, window:int) -> str:
        """
        Say where no-ops go to end a wait.

        Args:
            path: from what is waited on to what comes too soon
            window: how many instructions have to be between, and one

        Returns:
            what to do
        """
        count:int = window - (len(path) - 1) + 1
        ret:str = f"put {count} x {NO_OP} right after {path[0]}"
        jump:Address|None = self._jump_before(path[0])

        # Nothing can be put straight after what is in a delay slot.
        if (jump is not None):
            ret = (
                f"move it before the jump at {jump}, leave {NO_OP} in " +
                "the delay slot and check again"
            )

        return ret

    def _report(self, rule:Rule, path:Path, advice:str) -> None:
        """
        Note a broken rule, once.

        Args:
            rule: the rule
            path: the instructions that break it
            advice: what to do
        """
        shapes:list[Hashable] = []
        words:list[str] = []

        # The key has no address in it, so moving code adds no problem.
        for address in path:
            instruction:Instruction|None = self._at(address)
            place:str = "what is out of sight"

            if (instruction is None):
                shapes.append(None)
            else:
                shapes.append(_shape(instruction))
                place = f"{instruction.mnemonic} at {address}"

            words.append(place)

        self._found[(rule, path)] = Problem(
            key=(rule.value, tuple(shapes)),
            address=path[0],
            message=f"{rule.value}: {', then '.join(words)}. Fix: {advice}",
        )

def _other_half(writer:Instruction) -> str:
    """
    Say which of HI and LO an instruction did not write.

    Args:
        writer: mthi or mtlo

    Returns:
        the other one
    """
    ret:str = HI

    if (HI in writer.definition.writes):
        ret = LO

    return ret

def _is_always_taken(branch:Instruction) -> bool:
    """
    Say whether a branch is how MIPS writes a plain jump.

    Args:
        branch: the branch

    Returns:
        True when its condition cannot be false
    """
    ret:bool = False

    match branch.mnemonic:
        case "beq":
            ret = (branch.register("rs") == branch.register("rt"))
        case "bgez" | "blez":
            ret = (branch.register("rs") == ZERO)
        case _:
            ret = False

    return ret

def _is_gte(instruction:Instruction|None) -> bool:
    """
    Say whether an instruction is one of the GTE's.

    Args:
        instruction: the instruction, or None for one out of sight

    Returns:
        True when it is seen to be
    """
    ret:bool = False

    if (instruction is not None):
        ret = ((instruction.definition.match >> OP_SHIFT) in GTE_OPS)

    return ret

def _shape(instruction:Instruction) -> Hashable:
    """
    Boil an instruction down to what a hazard turns on.

    Args:
        instruction: the instruction

    Returns:
        its mnemonic and its registers
    """
    names:list[str] = []

    # Numbers and addresses change with a move, and registers do not.
    for role in instruction.definition.arguments:
        if (isinstance(instruction.operands[role], RegisterOperand)):
            names.append(instruction.register(role))

    ret:Hashable = (instruction.mnemonic, tuple(names))

    return ret
