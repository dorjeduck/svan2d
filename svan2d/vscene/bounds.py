"""Scene bounding box computation.

Computes the union bounding box of all elements in a scene at a given time.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from svan2d.primitive.state.bounds import state_bounds

if TYPE_CHECKING:
    from svan2d.primitive.state.base import State
    from svan2d.velement.velement_group import VElementGroupState
    from svan2d.vscene.vscene import VScene


def scene_bounds_at(
    scene: "VScene",
    t: float,
    exclude: list | None = None,
) -> tuple[float, float, float, float] | None:
    """Compute the union AABB of all scene elements at time t.

    Args:
        scene: The VScene to compute bounds for.
        t: Normalized time (0.0 to 1.0).
        exclude: Elements to skip when computing bounds.

    Returns:
        (min_x, min_y, max_x, max_y) or None if no elements have bounds.
    """
    exclude_set = set(id(e) for e in exclude) if exclude else None
    all_bounds: list[tuple[float, float, float, float]] = []
    _collect_bounds(scene.elements, t, all_bounds, exclude_set)

    if not all_bounds:
        return None

    return (
        min(b[0] for b in all_bounds),
        min(b[1] for b in all_bounds),
        max(b[2] for b in all_bounds),
        max(b[3] for b in all_bounds),
    )


def _is_visible(state: State) -> bool:
    """Check if a state has any visible content."""
    if state.opacity == 0:
        return False

    from svan2d.primitive.state.base_color import ColorState

    if isinstance(state, ColorState):
        if state.fill_opacity == 0 and state.stroke_opacity == 0:
            return False

    return True


def _group_bounds(
    bounds: tuple[float, float, float, float], state: VElementGroupState
) -> tuple[float, float, float, float]:
    """The bounds after the group's transform, which VElementGroup draws with
    (_build_transform_string), in the scene's Y-up coordinates."""
    min_x, min_y, max_x, max_y = bounds
    origin_x, origin_y = state.transform_origin_x, -state.transform_origin_y
    skew_x = math.tan(math.radians(state.skew_x))
    skew_y = math.tan(math.radians(state.skew_y))
    cos_r = math.cos(math.radians(state.rotation))
    sin_r = math.sin(math.radians(state.rotation))

    xs, ys = [], []
    for x, y in ((min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)):
        x, y = x - origin_x, y - origin_y
        y += x * skew_y
        x += y * skew_x
        x, y = x * state.scale * state.scale_x, y * state.scale * state.scale_y
        x, y = x * cos_r - y * sin_r, x * sin_r + y * cos_r
        xs.append(x + state.pos.x + origin_x)
        ys.append(y + state.pos.y + origin_y)
    return (min(xs), min(ys), max(xs), max(ys))


def _collect_bounds(
    elements: list,
    t: float,
    out: list[tuple[float, float, float, float]],
    exclude: set[int] | None = None,
) -> None:
    """Recursively collect bounds from elements and groups."""
    from svan2d.velement.velement_group import VElementGroup

    for element in elements:
        if exclude and id(element) in exclude:
            continue
        if isinstance(element, VElementGroup):
            group_state = element.get_frame(t)
            if group_state is None or group_state.opacity == 0:
                continue
            children: list[tuple[float, float, float, float]] = []
            # The children run on the group's own time, kept by get_frame
            _collect_bounds(element.elements, element._last_frame_time, children, exclude)
            out.extend(_group_bounds(b, group_state) for b in children)
        else:
            frame_state = element.get_frame(t)
            if frame_state is None:
                continue
            if not _is_visible(frame_state):
                continue
            bounds = state_bounds(frame_state)
            if bounds is not None:
                out.append(bounds)
