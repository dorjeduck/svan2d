"""Easing function resolution with 3-level priority system"""

from __future__ import annotations

from typing import Callable

from svan2d.transition import easing

# An eased t: one value, or one per axis for Point2D fields
EasedT = float | tuple[float, float]
EasingFunction = Callable[[float], EasedT]


def scalar_t(eased_t: EasedT) -> float:
    """One value for an eased t: the average, if it has one per axis."""
    if isinstance(eased_t, tuple):
        return (eased_t[0] + eased_t[1]) / 2
    return eased_t


class EasingResolver:
    """
    Resolves easing functions for field animations using a 3-level priority system.

    Priority (highest to lowest):
    1. Segment-level per-field easing overrides (easing_dict)
    2. Segment-level blanket easing (easing)
    3. Instance-level field easing (attribute_easing dict)
    4. Global default (linear)
    """

    def __init__(
        self,
        attribute_easing_dict: dict[str, EasingFunction] | None = None,
    ):
        self.attribute_easing = attribute_easing_dict or {}

    def get_easing_for_field(
        self,
        field_name: str,
        segment_easing_overrides: dict[str, EasingFunction] | None = None,
        segment_easing: EasingFunction | None = None,
    ) -> EasingFunction:
        if segment_easing_overrides and field_name in segment_easing_overrides:
            return segment_easing_overrides[field_name]

        if segment_easing is not None:
            return segment_easing

        if field_name in self.attribute_easing:
            return self.attribute_easing[field_name]

        return easing.linear

    def get_easing_for_field_timeline(
        self,
        field_name: str,
    ) -> EasingFunction:
        if field_name in self.attribute_easing:
            return self.attribute_easing[field_name]

        return easing.linear
