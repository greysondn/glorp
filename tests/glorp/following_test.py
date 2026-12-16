"""
Tests for following that is settled again where bytes change.
"""

import random
from typing import Any

from .. import context

import glorp.jumps

glorp = context.glorp

Address = glorp.address.Address
Following = glorp.jumps.Following

PLACES:int = 40


def _at(number:int) -> Address:
    """
    Make an address of a made-up space.

    Args:
        number: the offset

    Returns:
        it
    """
    ret:Address = Address("made", None, number)

    return ret


def _join(first:frozenset[int], second:frozenset[int]) -> frozenset[int]:
    """
    Keep what two states agree on.

    Args:
        first: one
        second: the other

    Returns:
        what both hold
    """
    ret:frozenset[int] = first & second

    return ret


def _stepper(goes:dict[int, list[int]]) -> Any:
    """
    Make a step that follows a made-up graph.

    Args:
        goes: where each place goes

    Returns:
        the step
    """

    def step(here:Address, state:frozenset[int]) -> Any:
        """
        Say where a place goes and what it leaves.

        Args:
            here: the place
            state: its state

        Returns:
            as Following.settle asks
        """
        number:int = here.offset
        left:frozenset[int] = state | {number % 5}
        ways:list[tuple[Address, frozenset[int]]] = [
            (_at(target), left)
            for target in goes.get(number, [])
        ]
        effects:list[tuple[Any, ...]] = [("start", here)]

        for target in goes.get(number, []):
            effects.append(("ref", here, _at(target)))

        ret:Any = (ways, effects, state)

        return ret

    return step


def _found(following:Following) -> tuple[Any, ...]:
    """
    Gather what a Following found, to compare.

    Args:
        following: it

    Returns:
        the facts
    """
    ret:tuple[Any, ...] = (
        dict(following.starts),
        dict(following.decoded),
        sorted(following.references(), key=lambda pair: (
            pair[0].offset,
            pair[1].offset,
        )),
    )

    return ret

def test_settling_again_finds_what_settling_afresh_finds() -> None:
    """
    Checks that after random changes to where places go, the places that
    are redone give what a first settling of the changed graph gives.
    """
    chance:random.Random = random.Random(5)
    goes:dict[int, list[int]] = {
        number: [chance.randrange(PLACES) for _ in range(chance.randrange(3))]
        for number in range(PLACES)
    }
    starts:dict[Address, frozenset[int]] = {
        _at(0): frozenset({1, 2, 3, 4, 5}),
        _at(7): frozenset({1, 2, 3}),
    }
    kept:Following = Following()
    kept.settle(starts, _stepper(goes), _join, set())

    for _ in range(60):
        changed:list[Address] = []

        for _ in range(chance.randrange(1, 4)):
            number:int = chance.randrange(PLACES)
            goes[number] = [
                chance.randrange(PLACES)
                for _ in range(chance.randrange(3))
            ]
            changed.append(_at(number))

        kept.settle(starts, _stepper(goes), _join, set(changed))
        fresh:Following = Following()
        fresh.settle(starts, _stepper(goes), _join, set())

        assert (_found(kept) == _found(fresh))
