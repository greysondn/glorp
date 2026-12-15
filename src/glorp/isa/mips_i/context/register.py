"""
The registers of the MIPS I instruction set, and the index of their names.
"""

GENERAL_FILE:str = "general"
"""
The file that holds the 32 general registers.
"""

DATA_SET:str = "data"
"""
The word for a coprocessor's first set of registers.
"""

CONTROL_SET:str = "control"
"""
The word for a coprocessor's second set of registers.
"""

REGISTERS_PER_FILE:int = 32
"""
How many registers each file has.
"""

COPROCESSORS:int = 4
"""
How many coprocessors MIPS I has room for.
"""

GENERAL_NAMES:list[str] = [
    "zero", "at", "v0", "v1", "a0", "a1", "a2", "a3",
    "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7",
    "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7",
    "t8", "t9", "k0", "k1", "gp", "sp", "fp", "ra",
]
"""
The general registers' names, each at its number.
"""

OTHER_GENERAL_NAMES:dict[int, list[str]] = {
    30: ["s8"],
}
"""
Names that some tools give a general register besides the one above.
"""


class Register:
    """
    One register. It is one object, whatever name it was reached by.
    """

    def __init__(
        self,
        name:str,
        number:int,
        file:str,
        aliases:frozenset[str],
    ) -> None:
        """
        Make a register.

        Args:
            name: the name it is printed with
            number: its number in its file
            file: which set of registers it is in
            aliases: every other name that reaches it
        """
        self.name:str = name
        self.number:int = number
        self.file:str = file
        self.aliases:frozenset[str] = aliases


class RegisterIndex:
    """
    Reaches every register by any of its names, or by file and number.
    """

    def __init__(self) -> None:
        """
        Make the index of all the registers MIPS I has.
        """
        self._by_name:dict[str, Register] = {}
        self._by_number:dict[tuple[str, int], Register] = {}

        # The general registers also go by number: $29 is written r29.
        for number in range(REGISTERS_PER_FILE):
            aliases:list[str] = [f"r{number}"]
            aliases.extend(OTHER_GENERAL_NAMES.get(number, []))

            self._add(Register(
                GENERAL_NAMES[number],
                number,
                GENERAL_FILE,
                frozenset(aliases),
            ))

        # A coprocessor's are named with which set they are in.
        for coprocessor in range(COPROCESSORS):
            self._add_file(file_of(coprocessor, DATA_SET))
            self._add_file(file_of(coprocessor, CONTROL_SET))

    def named(self, name:str) -> Register:
        """
        Find a register by any of its names.

        Args:
            name: the name, without any "$"

        Returns:
            the register

        Raises:
            ValueError: when none has that name
        """
        # A name nobody has is most likely a typing mistake.
        if (name not in self._by_name):
            raise ValueError(f"MIPS I has no register named {name!r}")

        ret:Register = self._by_name[name]

        return ret

    def numbered(self, file:str, number:int) -> Register:
        """
        Find a register by where it is.

        Args:
            file: the set it is in
            number: its number there

        Returns:
            the register

        Raises:
            ValueError: when there is none there
        """
        # Five bits cannot miss, so this is a definition's mistake.
        if ((file, number) not in self._by_number):
            raise ValueError(f"MIPS I has no {file} register {number}")

        ret:Register = self._by_number[(file, number)]

        return ret

    def _add_file(self, file:str) -> None:
        """
        Add a coprocessor's set of registers.

        Args:
            file: the set's name
        """
        # Each is the set's name and its number: cop2_data9.
        for number in range(REGISTERS_PER_FILE):
            name:str = f"{file}{number}"
            self._add(Register(name, number, file, frozenset()))

    def _add(self, register:Register) -> None:
        """
        Add one register under all of its names.

        Args:
            register: the register
        """
        # Reading uses the names, and decoding the number.
        self._by_number[(register.file, register.number)] = register
        self._by_name[register.name] = register

        for alias in register.aliases:
            self._by_name[alias] = register

def file_of(coprocessor:int, set_:str) -> str:
    """
    Name one of a coprocessor's sets of registers.

    Args:
        coprocessor: the coprocessor's number
        set_: DATA_SET or CONTROL_SET

    Returns:
        the set's name, such as "cop2_data"
    """
    ret:str = f"cop{coprocessor}_{set_}"

    return ret

# This has to come after what it is made by.
REGISTERS:RegisterIndex = RegisterIndex()
"""
The one index of MIPS I's registers.
"""
