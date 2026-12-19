"""
The one thing the tests of a machine's routines share: making a routine's
bytes, as the project would lay them out.

It is a test tool, not a test.
"""

from typing import Any

from ... import context

glorp = context.glorp
Address = glorp.address.Address


def laid_out(function:Any, start:int) -> bytes:
    """
    Make the bytes of a routine.

    Args:
        function: the routine
        start: where it is laid, on the SNES's bus

    Returns:
        its bytes
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target])
    layout.add(
        function,
        Address("snes", None, start),
        entry={"m": 1, "x": 1},
    )
    ret:bytes = layout.build()[0]["code"]

    return ret
