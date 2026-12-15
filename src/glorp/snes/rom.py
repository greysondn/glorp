"""
A SNES cartridge image under construction.
"""

from enum import Enum
from math import log2

BYTES_PER_KILOBYTE:int = 1024
"""
Bytes in a kilobyte.
"""

BYTES_PER_MEGABYTE:int = 1024 * 1024
"""
Bytes in a megabyte.
"""

LOROM_HEADER_OFFSET:int = 0x7FC0
"""
Where the cartridge header starts in a LoROM image: the last 64 bytes of the
first 32 KB bank.
"""

LOROM_TITLE_OFFSET:int = 0x7FC0
"""
Where the 21 byte title starts.
"""

LOROM_MAPPING_MODE_OFFSET:int = 0x7FD5
"""
Where the mapping mode byte is.
"""

LOROM_ROM_TYPE_OFFSET:int = 0x7FD6
"""
Where the cartridge type byte is (ROM, RAM, battery and so on).
"""

LOROM_ROM_SIZE_OFFSET:int = 0x7FD7
"""
Where the ROM size byte is, as a power of two in kilobytes.
"""

LOROM_SRAM_SIZE_OFFSET:int = 0x7FD8
"""
Where the SRAM size byte is.
"""

LOROM_REGION_OFFSET:int = 0x7FD9
"""
Where the region byte is.
"""

LOROM_FIXED_OFFSET:int = 0x7FDA
"""
Where the byte is that has to hold 33 (0x21), which marks the extended
header.
"""

LOROM_VERSION_OFFSET:int = 0x7FDB
"""
Where the version byte is.
"""

LOROM_CHECKSUM_COMPLEMENT_OFFSET:int = 0x7FDC
"""
Where the checksum complement is.
"""

LOROM_CHECKSUM_OFFSET:int = 0x7FDE
"""
Where the checksum is.
"""

FIXED_HEADER_BYTE:int = 33
"""
The value the byte at LOROM_FIXED_OFFSET has to hold.
"""

PLACEHOLDER_TITLE:str = "titleTITLE&titleTITLE"
"""
The title written until the title is made settable.
"""

LOROM_FAST_MAPPING_MODE:int = 0x30
"""
Mapping mode byte for FastROM LoROM.
"""

ROM_RAM_BATTERY_TYPE:int = 0x02
"""
Cartridge type byte for ROM, RAM and a battery: a battery-backed save.
"""

MAXIMUM_SRAM_SIZE:int = 0x07
"""
SRAM size byte written for now: literally the max.
"""

REGION_USA:int = 0x01
"""
Region byte for the USA.
"""


class SnesROMType(Enum):
    """
    The cartridge layouts glorp can build.
    """

    LOROM_FAST = "LoROM fast"
    # Nothing else is supported at the moment.


class SnesROM:
    """
    A SNES cartridge image, with a note of which bytes are already written.
    """

    def __init__(
        self,
        size_in_mb:int=4,
        type_:SnesROMType=SnesROMType.LOROM_FAST,
        has_smc_header:bool=False,
    ) -> None:
        """
        Make a blank cartridge image and write its header.

        Args:
            size_in_mb: the size of the image in megabytes
            type_: the cartridge layout
            has_smc_header: not used yet; whether to leave room for a
                            copier header
        """
        self._bin:bytearray = bytearray(size_in_mb * BYTES_PER_MEGABYTE)
        self._romtype:SnesROMType = type_
        self._header_offset:int = 0x00000000
        self._title_offset:int = 0x00000000
        self._mapping_mode_offset:int = 0x00000000
        self._rom_type_offset:int = 0x00000000
        self._rom_size_offset:int = 0x00000000
        self._sram_size_offset:int = 0x00000000
        self._region_offset:int = 0x00000000
        self._version_offset:int = 0x00000000
        self._checksum_complement_offset:int = 0x00000000
        self._checksum_offset:int = 0x00000000
        self._current_address:int = 0x00000000

        self._occupied_addresses:list[bool] = [False] * len(self._bin)

        # Blank the cartridge.
        for i in range(len(self._bin)):
            self._bin[i] = 0x00

        # Set up the header for the layout asked for.
        if (type_ == SnesROMType.LOROM_FAST):
            self._write_lorom_header()

    def inject_direct(
        self,
        address:int,
        values:list[int],
        only_if_empty:bool=True,
    ) -> None:
        """
        Write bytes at an address.

        Args:
            address: where the first byte goes
            values: the bytes to write
            only_if_empty: refuse to write over a byte already written

        Raises:
            ValueError: when a byte is already written and only_if_empty is
                        set
        """
        for i in range(len(values)):
            # Empty check.
            if ((only_if_empty) and (self._occupied_addresses[address + i])):
                raise ValueError(
                    "Tried to write to occupied address: " +
                    f"{hex(int(address + i))}"
                )

            # Write, and throw the occupied flag.
            self._bin[address + i] = values[i]
            self._occupied_addresses[address + i] = True

    def inject_next(self, values:list[int]) -> None:
        """
        Write bytes at the current address, and move the current address
        past them.

        Args:
            values: the bytes to write
        """
        self.inject_direct(self._current_address, values)
        self._current_address += len(values)

    def write(self, path:str) -> None:
        """
        Write the image to a file.

        Args:
            path: the file to write
        """
        with open(path, "wb") as out:
            out.write(self._bin)

    @property
    def current_address(self) -> int:
        """
        Where the next injected byte will go.

        Returns:
            the current address
        """
        ret:int = self._current_address

        return ret

    @current_address.setter
    def current_address(self, value:int) -> None:
        """
        Move where the next injected byte will go.

        Args:
            value: the new current address
        """
        self._current_address = value

    def _write_lorom_header(self) -> None:
        """
        Remember where the header fields are and fill them in.
        """
        # The header is at the end of the first bank, in the last 64 bytes
        # below 0x8000.
        self._header_offset = LOROM_HEADER_OFFSET
        self._title_offset = LOROM_TITLE_OFFSET
        self._mapping_mode_offset = LOROM_MAPPING_MODE_OFFSET
        self._rom_type_offset = LOROM_ROM_TYPE_OFFSET
        self._rom_size_offset = LOROM_ROM_SIZE_OFFSET
        self._sram_size_offset = LOROM_SRAM_SIZE_OFFSET
        self._region_offset = LOROM_REGION_OFFSET
        self._version_offset = LOROM_VERSION_OFFSET
        self._checksum_complement_offset = LOROM_CHECKSUM_COMPLEMENT_OFFSET
        self._checksum_offset = LOROM_CHECKSUM_OFFSET

        # There's a fixed value I have to set here.
        self.inject_direct(LOROM_FIXED_OFFSET, [FIXED_HEADER_BYTE])

        # TODO: make these properties and set them correctly.

        # Title.
        title:list[int] = []

        for character in PLACEHOLDER_TITLE:
            title.append(ord(character))

        self.inject_direct(self._title_offset, title)

        # Mapping mode.
        self.inject_direct(
            self._mapping_mode_offset,
            [LOROM_FAST_MAPPING_MODE],
        )

        # ROM type: rom, ram, battery. A "battery backed save".
        self.inject_direct(self._rom_type_offset, [ROM_RAM_BATTERY_TYPE])

        # ROM size, as a power of two in kilobytes.
        self.inject_direct(
            self._rom_size_offset,
            [int(log2(len(self._bin) / BYTES_PER_KILOBYTE))],
        )

        # SRAM size. Literally I just set the max here.
        self.inject_direct(self._sram_size_offset, [MAXIMUM_SRAM_SIZE])

        # Region. We'll just set USA for now.
        # TODO: enable setting this to Europe to make my foggylanders happy.
        self.inject_direct(self._region_offset, [REGION_USA])

        # TODO: try to locate the ability to care about Version.

        # TODO: Checksum rom.
