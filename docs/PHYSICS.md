# Physics

Elements that fall, bounce and push each other, between two keystates.

Requires: `pip install "svan2d[physics]"` (installs [pymunk](https://www.pymunk.org))

## Quick Start

A ball is moved by keystates, falls onto the ground, and is moved by keystates again:

```python
from dataclasses import replace

from svan2d.core import Color, Point2D
from svan2d.physics import World
from svan2d.primitive.state import CircleState, RectangleState
from svan2d.transition import easing
from svan2d.velement import VElement
from svan2d.vscene import VScene

ground = VElement(state=RectangleState(pos=Point2D(0, -150), width=400, height=20))

ball = CircleState(radius=20, pos=Point2D(-100, 100), fill_color=Color("#FDBE02"))
over = replace(ball, pos=Point2D(0, 100))

element = (
    VElement()
    .keystate(ball, at=0.0)
    .transition(easing_dict={"pos": easing.in_out})
    .keystate(over, at=0.2)
)

world = World(seconds=5)
world.add(ground)                    # moved by its keystates
world.simulate(element, until=0.8)   # moved by physics, from 0.2 to 0.8
(track,) = world.bake()

element = track.element.keystate(ball, at=1.0)

scene = VScene(width=400, height=400).add_elements([ground, element])
```

See also `examples/55_physics.py`.

## How It Works

`bake()` runs the whole simulation once, before anything is rendered, and records where every simulated element was. It returns a `Track` for each of them, in the order they were given. In `track.element` the recording is a transition between two keystates, so a frame still depends on its time alone.

- The simulation starts at the last keystate of an element, as fast as the keystates left it.
- `track.landed` is the state where it ended. `track.element` has it as its last keystate and can be given more.
- Without a keystate after `until`, the element disappears there, as elements do after their last keystate.
- After its `until`, an element is no longer in the way of the others. Give the same `until` to elements that lie on each other.

`seconds` is how long the scene lasts from time 0 to 1. It has to fit the export: `total_frames / framerate`.

## Settings

| | Default | |
|---|---|---|
| `World(gravity=)` | `Point2D(0, -500)` | Pixels per second per second, y points up |
| `friction` | `0.6` | How well an element grips, from 0 up |
| `bounce` | `0.2` | From 0 to 1 |
| `density` | `1.0` | How much a pixel weighs, for `simulate` only |
| `into` | as at the start | How the element looks at the end, for `simulate` only |
| `force` | none | See below, for `simulate` only |
| `stand_in` | none | See below |

When two elements touch, the friction of both is multiplied, and so is their bounce.

## Elements Moved by Keystates

They push what is in their way, and nothing can stop or push them. Leave some room: what they press against a wall has nowhere to go.

An element that is elsewhere from one moment to the next, by a dual-state keystate or a step easing, pushes nothing on its way.

## Forces

A force is a function that says what accelerates an element, on top of gravity. It gets the time in seconds, the element, and all the others that are there just then:

```python
def wind(seconds, me, others):
    return (Point2D(80, 0) - me.velocity) * 2


def attracted(seconds, me, others):
    return sum(((other.pos - me.pos) * 2 for other in others), Point2D(0, 0))


left = VElement().keystate(replace(ball, pos=Point2D(-100, 0)), at=0.0)
right = VElement().keystate(replace(ball, pos=Point2D(100, 0)), at=0.0)

space = World(seconds=5, gravity=Point2D(0, 0))
space.simulate(left, until=1.0, force=attracted)
space.simulate(right, until=1.0, force=attracted)
tracks = space.bake()
```

`me` and `others` are `Motion`s, with `element`, `pos`, `rotation`, `velocity`, `spin` and `mass`. `element` is the one the world was given.

## Shapes

Elements collide as they are drawn, with their stroke, dents, holes and scale, also while these change. Lines and other open shapes collide along their line only.

- **Groups** move as one piece.
- **Texts and numbers** in a single line collide as the box around their letters. This needs fontconfig and the font installed.
- **Everything else**, such as paths, images, texts along a path or in several lines, and `InfinityState`, whose outline crosses itself, needs a `stand_in`: a state with the shape to collide with. The element is still drawn as it is.

```python
from svan2d.primitive.state import PathState

leaf = PathState(data="M 0 -20 Q 25 0 0 20 Q -25 0 0 -20 Z", fill_color=Color("#FDBE02"))
world.simulate(
    VElement().keystate(leaf, at=0.0),
    until=0.8,
    stand_in=CircleState(radius=14),
)
```

## Saving

A simulation may come out slightly different on another machine. Saved tracks are the same everywhere, and need no simulation:

```python
from pathlib import Path

path = Path("tracks.json")
if path.exists():
    tracks = world.load(path)
else:
    tracks = world.bake()
    world.save(tracks, path)
```

`load` raises an error if the elements no longer start or end as they did. It can't tell whether anything else has changed, such as a force or the ground: delete the file then.

## Limits

- An element can't be simulated if something else says where it is, such as a `frame_fn`, or if it has an easing of its own (`element_easing`, `group_easing`).
- Children of a group can't fall inside it.
- Groups with a transform origin can't be in a world.
- There are no joints or springs.
