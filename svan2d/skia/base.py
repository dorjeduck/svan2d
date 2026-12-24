"""Base classes and shared helpers for the Skia rendering backend."""

from __future__ import annotations

import functools
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Generic, TypeVar

import skia

from svan2d.skia.clipping import clip_states_of, draw_clipped, mask_states_of
from svan2d.skia.filters import image_filter
from svan2d.skia.gradients import gradient_shader

if TYPE_CHECKING:
    from svan2d.core.color import Color
    from svan2d.primitive.state.base import State
    from svan2d.transition.scene.base import RenderContext, SceneTransition


StateT = TypeVar("StateT", bound="State")
TransitionT = TypeVar("TransitionT", bound="SceneTransition")


class SkiaUnsupported(Exception):
    """Raised when a state/feature cannot be rendered by the Skia backend.

    Caught by SkiaSvgConverter, which stops with a detailed error (no fallback).
    """


@dataclass
class SkiaContext:
    """Per-render shared state passed to every SkiaRenderer.

    Holds resource caches so repeated renders (animation frames) reuse typefaces
    and decoded images instead of rebuilding them.
    """

    typefaces: dict[tuple[str, int], skia.Typeface] = field(default_factory=dict)
    # What a typeface's clusters are drawn in when not in the typeface itself,
    # by the typeface and cluster; None when the typeface draws it.
    fallbacks: dict[tuple[int, str], skia.Typeface | None] = field(default_factory=dict)
    # Decoded images by what they were made from, kept across frames while
    # frames keep drawing them: end_frame() drops those the frame did not use.
    images: dict[object, skia.Image] = field(default_factory=dict)
    images_used: set = field(default_factory=set)
    # Scene size in world units; raw_svg uses it as the SVGDOM container size so
    # percentage-based coordinates resolve the same way the SVG backend sees them.
    scene_width: float = 0.0
    scene_height: float = 0.0

    def image(self, key: object, load: "Callable[[], skia.Image | None]") -> "skia.Image | None":
        """The cached image for key, loaded on first use; None if it cannot be."""
        img = self.images.get(key)
        if img is None:
            img = load()
            if img is None:
                return None
            self.images[key] = img
        self.images_used.add(key)
        return img

    def end_frame(self) -> None:
        """Forget the images this frame did not draw."""
        for key in [k for k in self.images if k not in self.images_used]:
            del self.images[key]
        self.images_used.clear()

    def typeface(self, family: str, weight: str) -> skia.Typeface:
        """The family at the weight the browser would use for this CSS
        font-weight. The font manager picks the nearest face and sets a
        variable font's weight axis, clamped to the font's range."""
        numeric = css_font_weight(weight)
        key = (family, numeric)
        tf = self.typefaces.get(key)
        if tf is None:
            style = skia.FontStyle(
                numeric, skia.FontStyle.kNormal_Width, skia.FontStyle.kUpright_Slant
            )
            tf = skia.Typeface(family, style)
            self.typefaces[key] = tf
        return tf

    def font_for(self, cluster: str, font: skia.Font) -> skia.Font:
        """The font `cluster` is drawn in: `font`, unless the browser would
        reach for another one.

        A cluster asking for emoji presentation goes to the system's colour
        emoji font, as in the browser whatever `font` holds; any other
        character `font` lacks goes to whichever installed font has it.
        """
        tf = font.getTypeface()
        key = (tf.uniqueID(), cluster)
        if key not in self.fallbacks:
            self.fallbacks[key] = _fallback_typeface(tf, cluster)
        fallback = self.fallbacks[key]
        return font if fallback is None else smooth_font(fallback, font.getSize())


# The colour emoji fonts of macOS, Linux and Windows, first installed one used.
_EMOJI_FAMILIES = ("Apple Color Emoji", "Noto Color Emoji", "Segoe UI Emoji")
_EMOJI_SELECTOR = "️"
_TEXT_SELECTOR = "︎"
# Unicode's emoji properties (UTS #51), as unicode.org publishes them.
_EMOJI_DATA = Path(__file__).parent / "emoji-data.txt"


@functools.cache
def _emoji_presentation() -> frozenset[int]:
    """The characters shown as emoji unless a text selector says otherwise."""
    points: set[int] = set()
    for line in _EMOJI_DATA.read_text(encoding="utf-8").splitlines():
        fields = line.split("#", 1)[0].split(";")
        if len(fields) != 2 or fields[1].strip() != "Emoji_Presentation":
            continue
        first, _, last = fields[0].strip().partition("..")
        points.update(range(int(first, 16), int(last or first, 16) + 1))
    return frozenset(points)


def _is_emoji(cluster: str) -> bool:
    """Whether `cluster` is shown as emoji: asked for by the emoji selector, or
    its character's default unless the text selector asks otherwise."""
    if _EMOJI_SELECTOR in cluster:
        return True
    return _TEXT_SELECTOR not in cluster and ord(cluster[0]) in _emoji_presentation()


def _fallback_typeface(tf: skia.Typeface, cluster: str) -> skia.Typeface | None:
    """What draws `cluster` in place of `tf`, or None when `tf` does."""
    fonts = skia.FontMgr.RefDefault()
    base = ord(cluster[0])
    if _is_emoji(cluster):
        for family in _EMOJI_FAMILIES:
            if fonts.matchFamily(family).count():
                emoji = skia.Typeface(family)
                if emoji.unicharToGlyph(base):
                    return emoji
    if tf.unicharToGlyph(base):
        return None
    # An empty language list crashes skia-python; "und" names none.
    return fonts.matchFamilyStyleCharacter(
        tf.getFamilyName(), tf.fontStyle(), ["und"], base
    )


# Keywords of CSS font-weight. lighter and bolder are relative to the inherited
# weight, which for svan2d text is always the default 400.
_CSS_FONT_WEIGHTS = {"normal": 400, "bold": 700, "lighter": 100, "bolder": 700}


def smooth_font(typeface: skia.Typeface, size: float) -> skia.Font:
    """A font that moves smoothly from frame to frame.

    Skia's defaults fit glyphs to the pixel grid, which keeps still text crisp
    but makes turning or drifting text jump between fitted positions, so it
    shivers. No hinting, subpixel placement, unsnapped baselines and linear
    metrics let each frame draw the glyphs exactly where they are.
    """
    font = skia.Font(typeface, float(size))
    font.setHinting(skia.FontHinting.kNone)
    font.setSubpixel(True)
    font.setBaselineSnap(False)
    font.setLinearMetrics(True)
    return font


def css_font_weight(weight) -> int:
    """A CSS font-weight (keyword or number) as the number it stands for."""
    text = str(weight).strip().lower()
    if text in _CSS_FONT_WEIGHTS:
        return _CSS_FONT_WEIGHTS[text]
    try:
        return max(1, min(1000, int(float(text))))
    except ValueError:
        return 400  # an invalid value is ignored, leaving the default


def skia_color(color: "Color", opacity: float = 1.0) -> int:
    """Convert a svan2d Color (+ extra opacity) to a skia ARGB int."""
    a = max(0, min(255, int(round(255 * opacity))))
    return skia.ColorSetARGB(a, color.r, color.g, color.b)


class SkiaRenderer(ABC, Generic[StateT]):
    """Abstract base for Skia renderers — the canvas analogue of Renderer.

    Subclasses implement draw_core(canvas, state, ctx) drawing the geometry in
    the state's *local* coordinates (origin at 0,0), exactly mirroring the
    drawsvg renderer's _render_core. The base draw() applies transform + opacity.
    """

    def draw(self, canvas: skia.Canvas, state: StateT, ctx: SkiaContext) -> None:
        """Apply transform + opacity, then draw the geometry, clipped, masked
        and filtered.

        The clip and mask sit inside the transform and opacity, as in
        Renderer.render; a filter works on the clipped geometry. No capability checks here: the scene was validated once
        up front (svan2d.skia.support.check_scene), so the render loop is
        check-free.
        """
        canvas.save()
        try:
            self._apply_transform(canvas, state)
            opacity = state.opacity if state.opacity is not None else 1.0
            if opacity < 1.0:
                canvas.saveLayerAlpha(None, int(round(opacity * 255)))
            if state.filter is not None:
                canvas.saveLayer(None, skia.Paint(ImageFilter=image_filter(state.filter)))
            try:
                draw_clipped(
                    canvas,
                    lambda: self.draw_core(canvas, state, ctx),
                    clip_states_of(state),
                    mask_states_of(state),
                    ctx,
                )
            finally:
                if state.filter is not None:
                    canvas.restore()
                if opacity < 1.0:
                    canvas.restore()
        finally:
            canvas.restore()

    @staticmethod
    def _apply_transform(canvas: skia.Canvas, state: "State") -> None:
        """Mirror Renderer._build_transform_string as skia canvas ops.

        SVG list order is "translate rotate scale skewX skewY [scale(1,-1)]";
        skia composes sequential ops the same way, so we issue them in order.
        Y is negated (pos.y, rotation, skew) to match the SVG renderer's Y-up
        convention.
        """
        if state.pos is not None and (state.pos.x != 0 or state.pos.y != 0):
            canvas.translate(state.pos.x, -state.pos.y)
        if state.rotation:
            canvas.rotate(-state.rotation)
        if state.scale not in (1, 1.0, None):
            canvas.scale(state.scale, state.scale)
        if state.skew_x:
            canvas.skew(math.tan(math.radians(-state.skew_x)), 0.0)
        if state.skew_y:
            canvas.skew(0.0, math.tan(math.radians(-state.skew_y)))
        if getattr(state, "y_up", False):
            canvas.scale(1.0, -1.0)

    @abstractmethod
    def draw_core(self, canvas: skia.Canvas, state: StateT, ctx: SkiaContext) -> None:
        """Draw the geometry in local coordinates (no transform/opacity)."""

    # ---- fill/stroke helpers (mirror Renderer._set_fill_and_stroke_kwargs) ----

    @staticmethod
    def fill_paint(state: "State") -> skia.Paint | None:
        """Build the fill Paint, a gradient before a color, or None when there is
        no fill. fill_opacity belongs to the color, as in SVG.

        (Pattern fills are a separate capability, validated up front.)
        """
        gradient = getattr(state, "fill_gradient", None)
        if gradient is not None:
            return skia.Paint(
                AntiAlias=True,
                Style=skia.Paint.kFill_Style,
                Shader=gradient_shader(gradient),
            )
        color = getattr(state, "fill_color", None)
        if color is None or color.is_none():
            return None
        opacity = getattr(state, "fill_opacity", 1.0)
        paint = skia.Paint(AntiAlias=True, Style=skia.Paint.kFill_Style)
        paint.setColor(skia_color(color, opacity))
        return paint

    @staticmethod
    def stroke_paint(state: "State") -> skia.Paint | None:
        """Build the stroke Paint, a gradient before a color, or None when there
        is no stroke. stroke_opacity belongs to the color, as in SVG."""
        width = getattr(state, "stroke_width", 0)
        gradient = getattr(state, "stroke_gradient", None)
        if gradient is not None and width > 0:
            return skia.Paint(
                AntiAlias=True,
                Style=skia.Paint.kStroke_Style,
                StrokeWidth=float(width),
                Shader=gradient_shader(gradient),
            )
        color = getattr(state, "stroke_color", None)
        if color is None or color.is_none() or width <= 0:
            return None
        opacity = getattr(state, "stroke_opacity", 1.0)
        paint = skia.Paint(
            AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=float(width)
        )
        paint.setColor(skia_color(color, opacity))
        return paint


class SkiaSceneTransition(ABC, Generic[TransitionT]):
    """Abstract base for a scene transition's Skia version — the canvas
    analogue of SceneTransition.composite.

    draw() finds the canvas at the transition drawing's origin, in output
    pixels, as composite() builds its drawing; ctx is the same RenderContext.
    draw_out and draw_in draw the outgoing and the incoming scene at their
    times and at ctx.render_scale, as composite() appends their drawings.
    """

    @abstractmethod
    def draw(
        self,
        canvas: skia.Canvas,
        transition: TransitionT,
        scene_out,
        scene_in,
        draw_out: "Callable[[], None]",
        draw_in: "Callable[[], None]",
        progress: float,
        ctx: "RenderContext",
    ) -> None:
        """Draw the transition at progress (already eased)."""
