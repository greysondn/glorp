"""
Facts carried along every way through some code, until none changes.

It knows neither processors nor what a fact is: whoever asks gives both.
See docs/internals/layout.md, on decoding as flow analysis.
"""

from collections.abc import (
    Callable,
    Hashable,
    Iterable,
    Mapping,
)
from typing import (
    Any,
    TypeVar,
)

Key = TypeVar("Key", bound=Hashable)
"""
What a place in the code is to whoever asks.
"""


def settled(
    start:Key,
    state:Any,
    step:Callable[[Key, Any], Iterable[tuple[Key, Any]]],
    join:Callable[[Any, Any], Any],
) -> dict[Key, Any]:
    """
    Find the state that reaches each place.

    Args:
        start: the place that is entered
        state: the state there
        step: answers, for a place and a state, what is next and in which
        join: keeps what two states agree on

    Returns:
        the state at each place that is reached
    """
    ret:dict[Key, Any] = settled_from({start: state}, step, join)

    return ret

def settled_from(
    starts:Mapping[Key, Any],
    step:Callable[[Key, Any], Iterable[tuple[Key, Any]]],
    join:Callable[[Any, Any], Any],
) -> dict[Key, Any]:
    """
    Find the state that reaches each place, from many places at once.

    Args:
        starts: each place that is entered, and the state there
        step: answers, for a place and a state, what is next and in which
        join: keeps what two states agree on

    Returns:
        the state at each place that is reached
    """
    ret:dict[Key, Any] = dict(starts)
    waiting:list[Key] = list(starts)

    # A join only ever forgets, so this ends.
    while (len(waiting) > 0):
        here:Key = waiting.pop()

        for place, arriving in step(here, ret[here]):
            held:Any = arriving

            if (place in ret):
                held = join(ret[place], arriving)

            if ((place not in ret) or (held != ret[place])):
                ret[place] = held
                waiting.append(place)

    return ret
