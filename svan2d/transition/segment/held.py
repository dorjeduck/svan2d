"""The keystates of a held state."""

from svan2d.primitive.state.base import State
from svan2d.velement.keystate import KeyState
from svan2d.velement.transition import TransitionConfig


def held(
    state: State, start: float, end: float, transition: TransitionConfig | None = None
) -> list[KeyState]:
    """A state held from start to end: one keystate if they are the same time.

    Args:
        state: State to hold.
        start: Start time of the hold.
        end: End time of the hold.
        transition: Transition out of the hold.
    """
    last = KeyState(state=state, time=end, transition_config=transition)
    if start == end:
        return [last]
    return [KeyState(state=state, time=start), last]
