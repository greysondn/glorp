"""
15 bit colour, as the SNES and the Game Boy Color both store it.

The two machines agree on the format: a little-endian 16 bit word holding
0bbbbbgggggrrrrr, five bits to a channel and the top bit unused. The SNES
keeps 256 of them in colour RAM; the Game Boy Color keeps 8 palettes of 4 for
backgrounds and again for sprites, written a byte at a time through its
palette registers.

The NES does not store colour at all. A NES palette entry is an index into
a fixed set of 64 colours, and what those look like is the television's
business, so no conversion is given here.
"""

CHANNEL_MAX:int = 31
"""
The largest value of a 5 bit channel.
"""


def encode_bgr555(red:int, green:int, blue:int) -> int:
    """
    Pack three 8 bit channels into a 15 bit colour, dropping the low three
    bits of each.

    Args:
        red: the red channel, 0 to 255
        green: the green channel, 0 to 255
        blue: the blue channel, 0 to 255

    Returns:
        the colour, 0 to 0x7FFF

    Raises:
        ValueError: when a channel is not 0 to 255
    """
    for channel in (red, green, blue):
        if ((channel < 0) or (channel > 255)):
            raise ValueError(f"Channel {channel} is not 0 to 255")

    ret:int = ((blue >> 3) << 10) | ((green >> 3) << 5) | (red >> 3)

    return ret


def decode_bgr555(colour:int) -> tuple[int, int, int]:
    """
    Unpack a 15 bit colour into three 8 bit channels.

    Each 5 bit channel is widened by repeating its top bits into the low
    ones, so 0 stays 0 and 31 becomes 255. Consoles and emulators differ on
    how they widen it; this is the plainest.

    Args:
        colour: the colour. Bit 15 is ignored.

    Returns:
        the red, green and blue channels, 0 to 255 each
    """
    red:int = colour & CHANNEL_MAX
    green:int = (colour >> 5) & CHANNEL_MAX
    blue:int = (colour >> 10) & CHANNEL_MAX

    ret:tuple[int, int, int] = (
        _widen(red),
        _widen(green),
        _widen(blue),
    )

    return ret


def to_bytes(colour:int) -> bytes:
    """
    Lay a colour out as the two bytes the hardware takes: low byte first.

    Args:
        colour: the colour, 0 to 0x7FFF

    Returns:
        the two bytes
    """
    ret:bytes = colour.to_bytes(2, "little")

    return ret


def from_bytes(data:bytes) -> int:
    """
    Read a colour from the two bytes the hardware stores: low byte first.

    Args:
        data: exactly two bytes

    Returns:
        the colour

    Raises:
        ValueError: when data is not two bytes
    """
    if (len(data) != 2):
        raise ValueError("A colour is two bytes")

    ret:int = int.from_bytes(data, "little")

    return ret


def _widen(channel:int) -> int:
    """
    Widen a 5 bit channel to 8 bits.

    Args:
        channel: the channel, 0 to 31

    Returns:
        the channel, 0 to 255
    """
    ret:int = (channel << 3) | (channel >> 2)

    return ret
