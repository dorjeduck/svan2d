"""One-time capability scan for the Skia backend.

The Skia backend renders a scene only if every element and feature in it is
supported; otherwise it stops. check_scene walks the scene once (before any
frame is drawn) and returns a detailed list of what cannot be rendered. The
render loop itself performs no capability checks.

This module knows nothing about SVG/resvg: it only reports. Callers decide
whether to use Skia based on an empty report.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from svan2d.primitive.registry import (
    get_renderer_class_for_state,
    get_skia_renderer_class_for_state,
)
from svan2d.skia.clipping import clip_states_of, mask_states_of
from svan2d.skia.filters import supports_filter
from svan2d.skia.gradients import supports_gradient
from svan2d.velement.builder import KeystateBuilder
from svan2d.velement.timeline import KeystateTimeline
from svan2d.velement.velement import VElement
from svan2d.velement.velement_group import VElementGroup
from svan2d.vscene.base_vscene import BaseVScene

if TYPE_CHECKING:
    from svan2d.primitive.renderer.base import Renderer
    from svan2d.primitive.state.base import State
    from svan2d.velement.base_velement import BaseVElement
    from svan2d.vscene.vscene import VScene


def check_scene(scene: BaseVScene) -> list[str]:
    """Return reasons the scene cannot be rendered by Skia (empty == fully supported).

    Takes a VScene, VSceneComposite or VSceneSequence; composites and sequences
    are checked scene by scene, and every transition needs a Skia version.
    """
    reasons: list[str] = []
    seen: set[str] = set()

    def add(reason: str) -> None:
        if reason not in seen:
            seen.add(reason)
            reasons.append(reason)

    _check_any_scene(scene, add)
    return reasons


def _check_any_scene(scene: BaseVScene, add) -> None:
    from svan2d.transition.scene.registry import get_skia_transition_class
    from svan2d.vscene.vscene import VScene
    from svan2d.vscene.vscene_composite import VSceneComposite
    from svan2d.vscene.vscene_sequence import VSceneSequence, _TransitionEntry

    if isinstance(scene, VSceneComposite):
        for child in scene.scenes:
            _check_any_scene(child, add)
    elif isinstance(scene, VSceneSequence):
        for entry in scene._entries:
            if isinstance(entry, _TransitionEntry):
                if get_skia_transition_class(entry.transition) is None:
                    add(f"no Skia version of transition {type(entry.transition).__name__}")
            else:
                _check_any_scene(entry.scene, add)
    elif isinstance(scene, VScene):
        _check_vscene(scene, add)
    else:
        add(f"no Skia version of scene {type(scene).__name__}")


def _check_vscene(scene: "VScene", add) -> None:
    # Scene-level features.
    _check_clips_and_masks(
        [scene.clip_state] if scene.clip_state is not None else [],
        [scene.mask_state] if scene.mask_state is not None else [],
        add,
    )
    # A pause is only a time mapping; what it can bring is an overlay, whose
    # content must be supported like the rest.
    for descriptor in scene._pauses:
        overlay = descriptor.overlay
        if overlay is None:
            continue
        if isinstance(overlay, BaseVScene):
            _check_any_scene(overlay, add)
        else:
            _check_element(overlay, add)

    for element in scene.elements:
        _check_element(element, add)


def _check_element(element: "BaseVElement", add) -> None:
    # VElementGroup: recurse into children; its own state is transform-only.
    if isinstance(element, VElementGroup):
        for group_state in _element_states(element):
            # A group's drawing applies no filter, not even one Skia has.
            if group_state.filter is not None:
                add(f"{type(group_state).__name__}: filter")
            _check_state_features(group_state, add)
        _check_attachments(element, add)
        for child in element.elements:
            _check_element(child, add)
        return

    # An explicit per-element Skia renderer (e.g. a PathVariantsSkiaRenderer
    # carrying its variant) satisfies the renderer requirement on its own, the
    # way scene.py prefers element._skia_renderer over the registry.
    has_renderer = False
    svg_renderer = None
    if isinstance(element, VElement):
        _check_attachments(element, add)
        has_renderer = element._skia_renderer is not None
        svg_renderer = element._renderer
    for state in _element_states(element):
        _check_state(state, add, has_renderer, svg_renderer)


def _check_state(
    state: "State",
    add,
    has_renderer: bool = False,
    svg_renderer: "Renderer | None" = None,
) -> None:
    if not has_renderer:
        _check_renderer(state, add, svg_renderer)
    _check_state_features(state, add)
    # StateCollectionState delegates to its children's own renderers, so their
    # features (gradient/clip/missing renderer) must be validated too.
    child_states = getattr(state, "states", None)
    if child_states:
        for child in child_states:
            _check_state(child, add)


def _check_renderer(
    state: "State", add, svg_renderer: "Renderer | None" = None, role: str = ""
) -> None:
    """Report a state without a Skia counterpart of the SVG renderer that draws it."""
    if get_skia_renderer_class_for_state(state, svg_renderer) is not None:
        return
    svg_class = (
        type(svg_renderer)
        if svg_renderer is not None
        else get_renderer_class_for_state(state)
    )
    drawn_by = f", which {svg_class.__name__} draws in SVG" if svg_class else ""
    add(f"no Skia renderer for {type(state).__name__}{role}{drawn_by}")


def _check_state_features(state: "State", add) -> None:
    filter_ = getattr(state, "filter", None)
    if filter_ is not None and not supports_filter(filter_):
        add(f"{type(state).__name__}: filter {type(filter_).__name__}")
    _check_clips_and_masks(clip_states_of(state), mask_states_of(state), add)
    gradients = [
        getattr(state, "fill_gradient", None),
        getattr(state, "stroke_gradient", None),
        # PathBandState also carries per-segment gradients.
        *(getattr(state, "stroke_gradients", None) or ()),
    ]
    for gradient in gradients:
        if gradient is not None and not supports_gradient(gradient):
            add(f"{type(state).__name__}: gradient {type(gradient).__name__}")
    if getattr(state, "fill_pattern", None) is not None or getattr(state, "stroke_pattern", None) is not None:
        add(f"{type(state).__name__}: pattern")


def _check_attachments(element: VElement | VElementGroup, add) -> None:
    """Clips and a mask attached to a VElement or VElementGroup (.clip()/.mask())."""
    for clip_element in element.clip_elements:
        for state in _element_states(clip_element):
            _check_clips_and_masks([state], [], add)
    if element.mask_element is not None:
        for state in _element_states(element.mask_element):
            _check_clips_and_masks([], [state], add)


def _check_clips_and_masks(clips, masks, add) -> None:
    """A clip shape counts only as geometry, so it needs no more than a renderer;
    a mask shape is drawn as it is, so it must be fully supported."""
    for clip in clips:
        _check_renderer(clip, add, role=" (clip shape)")
    for mask in masks:
        _check_state(mask, add)


def _element_states(element):
    """Yield the declared states of a VElement (frame-independent where possible)."""
    ask, times = element.get_frame, {i / 10 for i in range(11)}
    timeline = element._timeline if isinstance(element, KeystateBuilder) else None
    keystates = timeline.keystates if timeline is not None else ()
    if isinstance(timeline, KeystateTimeline):
        for ks in keystates:
            yield ks.state
            if ks.outgoing_state is not None:
                yield ks.outgoing_state
        return
    # What a frame_fn makes of a state is declared nowhere — sample across the
    # timeline, or across the part of it that the keystates beneath it cover.
    if timeline is not None and keystates:
        ask = timeline.state_at
        first, last = keystates[0].time, keystates[-1].time
        assert first is not None and last is not None
        times = {first + (last - first) * t for t in times}
        times |= {ks.time for ks in keystates if ks.time is not None}
    for t in sorted(times):
        sampled = _safe_state(ask, t)
        if sampled is not None:
            yield sampled


def _safe_state(ask, t: float):
    try:
        return ask(t)
    except Exception:
        return None
