"""Skia version of Slide: the scenes moved across by the transition's offsets."""

from __future__ import annotations

from typing import TYPE_CHECKING

from svan2d.skia.base import SkiaSceneTransition
from svan2d.transition.scene.skia._common import translated

if TYPE_CHECKING:
    from svan2d.transition.scene.slide import Slide


class SlideSkia(SkiaSceneTransition["Slide"]):
    def draw(self, canvas, transition: "Slide", scene_out, scene_in, draw_out, draw_in, progress, ctx) -> None:
        _, _, width, height = transition._get_background_rect(ctx)
        out_offset, in_offset = transition._calculate_offsets(progress, width, height)
        translated(canvas, *out_offset, draw_out)
        translated(canvas, *in_offset, draw_in)
