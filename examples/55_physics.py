"""Physics between keystates.

Three circles are moved by keystates and then let go: they drift down like
snowflakes, land in a hollow, and are picked up by keystates again from where they
came to lie.

Requires pymunk:  pip install "svan2d[physics]"
and the Playwright render server:  svan2d playwright-server start
"""

import math
from dataclasses import replace

from svan2d.converter import ConverterType
from svan2d.core import Color, Point2D, configure_logging
from svan2d.physics import World
from svan2d.primitive.state import CircleState, LineState
from svan2d.transition import easing
from svan2d.velement import VElement
from svan2d.vscene import VScene, VSceneExporter

configure_logging(level="INFO")

SECONDS = 10
FRAMERATE = 30

# When the circles are let go, and when keystates take over again
LET_GO, PICKED_UP = 0.2, 0.8

SNOW = CircleState(radius=16, fill_color=Color("#DCEBFF"))
STARTS = [Point2D(-170, 60), Point2D(-170, 10), Point2D(-170, -40)]
CLOUD = [Point2D(-45, 130), Point2D(5, 160), Point2D(55, 135)]
TRIANGLE = [Point2D(-35, -25), Point2D(0, 35), Point2D(35, -25)]

SLOPE = LineState.from_endpoints(
    -190, -70, 0, -130, stroke_color=Color("#5B6C8F"), stroke_width=4
)


def drifting(phase):
    """Air that sways from side to side, and slows down what falls through it."""

    def force(seconds, me, others):
        wind = Point2D(50 * math.sin(2.5 * seconds + phase), 0)
        return (wind - me.velocity) * 3.5

    return force


def main():
    slopes = [
        VElement(state=SLOPE),
        VElement(state=replace(SLOPE, pos=Point2D(95, -100), rotation=-SLOPE.rotation)),
    ]

    world = World(seconds=SECONDS, gravity=Point2D(0, -260))
    for slope in slopes:
        world.add(slope)
    for i, (start, cloud) in enumerate(zip(STARTS, CLOUD)):
        circle = (
            VElement()
            .keystate(replace(SNOW, pos=start), at=0.0)
            .transition(easing_dict={"pos": easing.in_out})
            .keystate(replace(SNOW, pos=cloud), at=LET_GO)
        )
        world.simulate(circle, until=PICKED_UP, force=drifting(phase=2 * i))

    # The whole simulation runs here, before anything is rendered
    tracks = world.bake()

    # Where they landed is known by now, so each can take the nearest way on
    tracks.sort(key=lambda track: track.landed.pos.x)
    circles = []
    for track, corner in zip(tracks, TRIANGLE):
        end = replace(SNOW, pos=corner, fill_color=Color("#FDBE02"))
        circles.append(
            track.element.transition(easing=easing.in_out)
            .keystate(end, at=0.95)
            .keystate(end, at=1.0)
        )

    scene = VScene(width=400, height=400, background=Color("#0B1430"))
    scene = scene.add_elements(slopes + circles)

    exporter = VSceneExporter(
        scene=scene,
        converter=ConverterType.PLAYWRIGHT_HTTP,
        output_dir="output/",
    )
    exporter.to_mp4(
        filename="55_physics",
        total_frames=SECONDS * FRAMERATE,
        framerate=FRAMERATE,
        png_width_px=800,
    )


if __name__ == "__main__":
    main()
