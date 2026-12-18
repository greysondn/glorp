"""
Where a lowered body keeps things on MIPS I: registers and stack frame.

The convention is o32, MIPS's usual one: four arguments in a0 to a3 and
the rest on the stack, where the caller leaves 16 bytes for those four,
the result in v0, and s0 to s7, gp, sp, fp and ra as they were found.
There is no liveness: a local has one home for all of the body.
"""

from collections.abc import (
    Collection,
    Mapping,
)

CONVENTION:str = "o32"
"""
The convention's name, which data may give or leave out.
"""

ZERO:str = "zero"
"""
The register that is always zero.
"""

SCRATCH:str = "at"
"""
The register only lowering uses, and never across statements.
"""

RESULT:str = "v0"
"""
Where a result is.
"""

STACK:str = "sp"
"""
The stack pointer.
"""

RETURN:str = "ra"
"""
Where to return to.
"""

ARGUMENTS:tuple[str, ...] = ("a0", "a1", "a2", "a3")
"""
Where the first arguments are.
"""

PRESERVED:tuple[str, ...] = (
    "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7",
)
"""
The homes that a call leaves as they were.
"""

ALSO_PRESERVED:tuple[str, ...] = ("gp", "fp")
"""
What else has to be as it was found, which lowering never uses.
"""

LEAF_HOMES:tuple[str, ...] = ("t0", "t1", "t2", "t3", "t4", "t5")
"""
A leaf's homes, after the argument registers it was not given.
"""

LEAF_TEMPS:tuple[str, ...] = ("v1", "t6", "t7", "t8", "t9")
"""
What a leaf works things out in.
"""

CALLER_TEMPS:tuple[str, ...] = (
    "v1", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9",
)
"""
What is worked out in where a call or asm may be, as none has a home there.
"""

FEWEST_TEMPS:int = 4
"""
The fewest that any expression can be worked out in, by parking the rest.
"""

SLOT_BYTES:int = 4
"""
How long a slot on the stack is.
"""

STACK_ALIGNMENT:int = 8
"""
What sp is always a multiple of.
"""

LARGEST_FRAME:int = 0x7FF8
"""
The most that one addiu can make room for.
"""

Home = str|int
"""
Where a value is kept: a register's name, or an offset from sp.
"""


class Frame:
    """
    The homes and temporaries of one body, as lowering hands them out.
    """

    def __init__(
        self,
        parameters:list[str],
        named_locals:list[str],
        outgoing:int,
        avoided:Collection[str],
        written:Collection[str],
        has_asm:bool,
        arrays:Mapping[str, int]|None=None,
    ) -> None:
        """
        Give every local a home.

        Args:
            parameters: the parameters' names, in order
            named_locals: every local's name, parameters' too, in order
            outgoing: the bytes left for what is called, or 0 for no calls
            avoided: registers asm names, which never hold a value
            written: registers asm writes
            has_asm: whether any asm is in the body
            arrays: how many bytes each local array is, which are kept in
                    the frame, as they have to be where an address is

        Raises:
            NotImplementedError: when asm leaves too few registers
        """
        self.homes:dict[str, Home] = {}
        self.outgoing:int = outgoing
        self.calls:bool = (outgoing > 0)
        self._slots:int = 0
        self._parked:list[Home] = []
        self._active:list[str] = []
        self._saved:set[str] = set()
        self.arrays:dict[str, int] = {}

        # An array is whole slots in a row, so that it is where one address
        # reaches all of it.
        for name, size in (arrays or {}).items():
            self.arrays[name] = self.outgoing + (self._slots * SLOT_BYTES)
            self._slots += -(-size // SLOT_BYTES)

        pool:tuple[str, ...] = PRESERVED
        temps:tuple[str, ...] = CALLER_TEMPS
        is_leaf:bool = ((not self.calls) and (not has_asm))

        # With nothing to clobber them, the arguments can stay where they are.
        if (is_leaf):
            given:int = min(len(parameters), len(ARGUMENTS))
            pool = ARGUMENTS[given:] + LEAF_HOMES
            temps = LEAF_TEMPS

            for place in range(given):
                self.homes[parameters[place]] = ARGUMENTS[place]

        self._pool:list[str] = [
            register for register in pool if (register not in avoided)
        ]
        self._free:list[str] = [
            register for register in temps if (register not in avoided)
        ]

        if (len(self._free) < FEWEST_TEMPS):
            raise NotImplementedError(
                "The asm names so many registers that fewer than " +
                f"{FEWEST_TEMPS} are left to work in: put it in a function " +
                "of its own"
            )

        for name in named_locals:
            if (name not in self.homes):
                self.homes[name] = self._new_home()

        for register in (*PRESERVED, *ALSO_PRESERVED):
            if (register in written):
                self._saved.add(register)

        if (self.calls):
            self._saved.add(RETURN)

    @property
    def free_count(self) -> int:
        """
        How many temporaries are free.

        Returns:
            the count
        """
        ret:int = len(self._free)

        return ret

    def acquire(self) -> str:
        """
        Take a temporary.

        Returns:
            its register

        Raises:
            RuntimeError: when none is free, which is lowering's bug
        """
        if (len(self._free) == 0):
            raise RuntimeError("Lowering ran out of temporaries")

        ret:str = self._free.pop(0)
        self._active.append(ret)

        return ret

    def release(self, register:str) -> None:
        """
        Give a register back, which does nothing for one that is no
        temporary.

        Args:
            register: the register
        """
        if (register in self._active):
            self._active.remove(register)
            self._free.insert(0, register)

    def park(self) -> Home:
        """
        Take a home for a value that has to wait.

        Returns:
            the home
        """
        ret:Home = 0

        if (len(self._parked) > 0):
            ret = self._parked.pop()
        else:
            ret = self._new_home()

        return ret

    def unpark(self, home:Home) -> None:
        """
        Give back a home for waiting in.

        Args:
            home: the home
        """
        self._parked.append(home)

    def saves(self) -> list[tuple[str, int]]:
        """
        List what is saved, and where.

        Returns:
            each register and its offset from sp
        """
        ret:list[tuple[str, int]] = []
        offset:int = self.outgoing + (self._slots * SLOT_BYTES)

        for register in (*PRESERVED, *ALSO_PRESERVED, RETURN):
            if (register in self._saved):
                ret.append((register, offset))
                offset += SLOT_BYTES

        return ret

    def size(self) -> int:
        """
        Say how big the frame is, once all is handed out.

        Returns:
            its bytes

        Raises:
            ValueError: when it is too big
        """
        used:int = (
            self.outgoing +
            ((self._slots + len(self._saved)) * SLOT_BYTES)
        )
        ret:int = used + ((-used) % STACK_ALIGNMENT)

        if (ret > LARGEST_FRAME):
            raise ValueError(f"A frame of {ret} bytes is too big")

        return ret

    def _new_home(self) -> Home:
        """
        Make a home: a register while there are any, and then a slot.

        Returns:
            the home
        """
        ret:Home = 0

        if (len(self._pool) > 0):
            register:str = self._pool.pop(0)

            if (register in PRESERVED):
                self._saved.add(register)

            ret = register
        else:
            # What is called uses the bottom, so slots start above that.
            ret = self.outgoing + (self._slots * SLOT_BYTES)
            self._slots += 1

        return ret
