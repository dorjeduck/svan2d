"""Render a scene to a Skia surface (PNG), bypassing SVG.

draw_scene draws a VScene, VSceneComposite or VSceneSequence onto the canvas
from the same frame as its to_drawing (its _frame_at): the canvas stands at the
drawing's origin, in output pixels, and render_scale, width and height mean
what they mean there.
Composites and sequences draw their scenes through draw_scene again, so they
nest in each other as they do in SVG; a transition is drawn by the Skia version
its class registers (svan2d.transition.scene.registry). Anything this backend
does not implement is rejected up front by support.check_scene, so the render
loop performs no capability checks.
"""

from __future__ import annotations

import dataclasses
import math
from typing import TYPE_CHECKING, Any, cast

import skia

from svan2d.core.enums import Origin
from svan2d.core.transform import Rotate, Scale, SkewX, SkewY, Transform, Translate
from svan2d.primitive.registry import get_skia_renderer_for_state
from svan2d.skia.base import SkiaContext, skia_color
from svan2d.skia.clipping import clip_states_of, draw_clipped, mask_states_of
from svan2d.transition.scene.registry import get_skia_transition
from svan2d.velement.base_velement import drawn_at
from svan2d.velement.velement import VElement
from svan2d.velement.velement_group import VElementGroup
from svan2d.vscene.base_vscene import BaseVScene

if TYPE_CHECKING:
    from svan2d.velement.base_velement import Drawn
    from svan2d.velement.velement_group import VElementGroupState
    from svan2d.vscene.frame import Background
    from svan2d.vscene.vscene import VScene
    from svan2d.vscene.vscene_composite import VSceneComposite
    from svan2d.vscene.vscene_sequence import VSceneSequence


def render_scene_to_image(
    scene: BaseVScene,
    frame_time: float,
    width_px: int,
    height_px: int,
    ctx: SkiaContext | None = None,
) -> skia.Image:
    """Render one frame of a VScene, VSceneComposite or VSceneSequence to a
    skia.Image.

    The scene is fitted into the image at one scale, the smaller of the two,
    as SVGConverter does. Passing the same ctx for every frame keeps fonts and
    images loaded from one frame to the next.
    """
    if not 0.0 <= frame_time <= 1.0:
        raise ValueError(f"frame_time must be in [0,1], got {frame_time}")

    surface = skia.Surface(int(width_px), int(height_px))
    canvas = surface.getCanvas()
    canvas.clear(skia.Color4f.kTransparent)

    render_scale = min(width_px / scene.width, height_px / scene.height)
    if scene.origin == Origin.CENTER:
        canvas.translate(width_px / 2, height_px / 2)
    ctx = ctx if ctx is not None else SkiaContext()
    draw_scene(canvas, scene, frame_time, ctx, render_scale, width_px, height_px)
    ctx.end_frame()

    return surface.makeImageSnapshot()


def draw_scene(
    canvas: skia.Canvas,
    scene: BaseVScene,
    frame_time: float,
    ctx: SkiaContext,
    render_scale: float = 1.0,
    width: float | None = None,
    height: float | None = None,
) -> None:
    """Draw a VScene, VSceneComposite or VSceneSequence as its to_drawing
    would build it."""
    from svan2d.vscene.vscene_composite import VSceneComposite
    from svan2d.vscene.vscene_sequence import VSceneSequence

    if isinstance(scene, VSceneComposite):
        _draw_composite(canvas, scene, frame_time, ctx, render_scale, width, height)
    elif isinstance(scene, VSceneSequence):
        _draw_sequence(canvas, scene, frame_time, ctx, render_scale, width, height)
    else:
        # What is none of the three, check_scene has rejected
        _draw_vscene(
            canvas, cast("VScene", scene), frame_time, ctx, render_scale, width, height
        )


def _apply_transform(canvas, transform: Transform) -> None:
    for step in transform:
        match step:
            case Translate(x, y):
                canvas.translate(x, y)
            case Rotate(degrees):
                canvas.rotate(degrees)
            case Scale(x, y):
                canvas.scale(x, y)
            case SkewX(degrees):
                canvas.skew(math.tan(math.radians(degrees)), 0.0)
            case SkewY(degrees):
                canvas.skew(0.0, math.tan(math.radians(degrees)))


def _draw_background(canvas, background: "Background | None") -> None:
    if background is None:
        return
    canvas.drawRect(
        skia.Rect.MakeXYWH(background.x, background.y, background.width, background.height),
        skia.Paint(Color=skia_color(background.color, background.opacity)),
    )


def _draw_vscene(
    canvas, scene: "VScene", frame_time: float, ctx: SkiaContext,
    render_scale: float, width: float | None, height: float | None,
) -> None:
    frame = scene._frame_at(frame_time, render_scale, width, height)
    _draw_background(canvas, frame.background)

    # raw_svg sizes its SVGDOM container by the scene it is drawn in; the
    # caches stay shared.
    ctx = dataclasses.replace(ctx, scene_width=scene.width, scene_height=scene.height)

    def draw_content() -> None:
        canvas.save()
        try:
            _apply_transform(canvas, frame.camera)
            _draw_elements(canvas, frame.drawn, frame.time, ctx)
        finally:
            canvas.restore()

    canvas.save()
    try:
        # Output scale around everything, then the clip/mask outside the
        # camera: to_drawing's nesting.
        canvas.scale(render_scale, render_scale)
        draw_clipped(
            canvas,
            draw_content,
            [scene.clip_state] if scene.clip_state is not None else [],
            [scene.mask_state] if scene.mask_state is not None else [],
            ctx,
        )
    finally:
        canvas.restore()

    # On top of everything
    for shown in frame.overlays:
        canvas.saveLayerAlpha(None, int(round(shown.opacity * 255)))
        try:
            if isinstance(shown.overlay, BaseVScene):
                # A sub-scene at the output scale, as to_drawing(render_scale=)
                # renders it.
                draw_scene(canvas, shown.overlay, shown.time, ctx, render_scale)
            else:
                # An element at the output scale, as the main element pass.
                canvas.scale(render_scale, render_scale)
                drawn = drawn_at([shown.overlay], shown.time)
                _draw_elements(canvas, drawn, shown.time, ctx)
        finally:
            canvas.restore()


def _draw_composite(
    canvas, composite: "VSceneComposite", frame_time: float, ctx: SkiaContext,
    render_scale: float, width: float | None, height: float | None,
) -> None:
    frame = composite._frame_at(frame_time, render_scale, width, height)
    _draw_background(canvas, frame.background)
    for placed in frame.scenes:
        canvas.save()
        try:
            canvas.translate(placed.x, placed.y)
            draw_scene(canvas, placed.scene, frame_time, ctx, placed.scale)
        finally:
            canvas.restore()


def _draw_sequence(
    canvas, sequence: "VSceneSequence", frame_time: float, ctx: SkiaContext,
    render_scale: float, width: float | None, height: float | None,
) -> None:
    """VSceneSequence.to_drawing: a scene at its time, or a transition drawn by
    its Skia version, either filling the whole output picture."""
    frame = sequence._frame_at(frame_time)

    if frame.transition is None:
        assert frame.scene is not None
        draw_scene(canvas, frame.scene, frame.time, ctx, render_scale, width, height)
        return

    scene_out, scene_in = frame.scene_out, frame.scene_in
    assert scene_out is not None and scene_in is not None
    ww = width if width is not None else sequence.width * render_scale
    hh = height if height is not None else sequence.height * render_scale
    render_ctx = sequence._transition_context(render_scale, width, height)
    get_skia_transition(frame.transition).draw(
        canvas,
        frame.transition,
        scene_out,
        scene_in,
        lambda: draw_scene(canvas, scene_out, frame.time_out, ctx, render_scale, ww, hh),
        lambda: draw_scene(canvas, scene_in, frame.time_in, ctx, render_scale, ww, hh),
        frame.progress,
        render_ctx,
    )


def _draw_elements(canvas, drawn: "list[Drawn]", time: float, ctx: SkiaContext) -> None:
    for element, state in drawn:
        if isinstance(element, VElementGroup):
            _draw_group(canvas, element, cast("VElementGroupState", state), time, ctx)
        else:
            own: Any = None
            svg_renderer = None
            if isinstance(element, VElement):
                own, svg_renderer = element._skia_renderer, element._renderer
            renderer = own or get_skia_renderer_for_state(state, svg_renderer)
            renderer.draw(canvas, state, ctx)


def _draw_group(
    canvas, group: VElementGroup, state: "VElementGroupState", time: float, ctx: SkiaContext
) -> None:
    frame = group._frame_in(state, group._local_time(time))

    canvas.save()
    try:
        _apply_transform(canvas, frame.transform)
        opacity = 1.0 if frame.state.opacity is None else frame.state.opacity
        if opacity < 1.0:
            canvas.saveLayerAlpha(None, int(round(opacity * 255)))
        try:
            draw_clipped(
                canvas,
                lambda: _draw_elements(canvas, frame.drawn, frame.time, ctx),
                clip_states_of(frame.state),
                mask_states_of(frame.state),
                ctx,
            )
        finally:
            if opacity < 1.0:
                canvas.restore()
    finally:
        canvas.restore()
