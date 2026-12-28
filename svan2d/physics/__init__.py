"""Physics: a simulation moves elements from one keystate to the next.

A World knows which elements there are and which of them physics moves. Its bake runs
the whole simulation and returns a Track for each of those: the element as it was
given, with a transition along the recorded way and a last keystate where it ended.
From there it goes on like any other element:

    world = World(seconds=10)
    world.add(ground)
    world.simulate(circle, until=0.7)  # from its last keystate on
    (track,) = world.bake()
    circle = track.element.keystate(logo, at=1.0)

Rendering simulates nothing, so a frame still depends on its time alone.
"""

from .track import Place, Track
from .world import Force, Motion, World

__all__ = [
    "Force",
    "Motion",
    "Place",
    "Track",
    "World",
]
