"""Skia version of Iris: one scene revealed or hidden by a circle."""

from __future__ import annotations

from typing import TYPE_CHECKING

import skia

from svan2d.skia.base import SkiaSceneTransition
from svan2d.transition.scene.skia._common import clipped_to

if TYPE_CHECKING:
    from svan2d.transition.scene.iris import Iris


class IrisSkia(SkiaSceneTransition["Iris"]):
    def draw(self, canvas, transition: "Iris", scene_out, scene_in, draw_out, draw_in, progress, ctx) -> None:
        center_x, center_y, radius = transition._circle(progress, ctx)
        if transition.direction == "open":
            below, clipped = draw_out, draw_in
        else:  # close
            below, clipped = draw_in, draw_out

        below()
        clipped_to(canvas, skia.Path.Circle(center_x, center_y, radius), clipped)
