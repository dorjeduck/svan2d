"""Vertex alignment for shape morphing."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from svan2d.primitive import State, VertexState
from svan2d.transition.align_vertices import get_aligned_vertices
from svan2d.transition.interpolation_engine import InterpolationEngine

if TYPE_CHECKING:
    from svan2d.velement.morphing import MorphingConfig


class VertexAligner:
    """Handles vertex alignment for shape morphing.

    Only used by VElement, not VElementGroup (groups don't morph). Works on the
    states it is given and returns new ones; keystates are never touched.
    """

    @staticmethod
    def is_morph(state1: State, state2: State) -> bool:
        """True if going from state1 to state2 needs aligned contours."""
        return (
            isinstance(state1, VertexState)
            and isinstance(state2, VertexState)
            and state1.need_morph(state2)
        )

    @staticmethod
    def align(
        state1: VertexState,
        state2: VertexState,
        morphing_config: "MorphingConfig | dict[str, Any] | None",
    ) -> tuple[VertexState, VertexState]:
        """The two states of a morph without rotation, with aligned contours.

        The result holds for every frame of the segment. Fills are adjusted for
        open↔closed transitions: the open end takes the other's color at zero
        opacity, so the fill fades.
        """
        mapper, vertex_aligner = InterpolationEngine._extract_morphing_config(
            morphing_config
        )
        contours1, contours2 = get_aligned_vertices(
            state1, state2, vertex_aligner=vertex_aligner, mapper=mapper
        )
        return (
            replace(
                state1,
                _aligned_contours=contours1,
                fill_color=(
                    state2.fill_color
                    if not state1.closed and state2.closed
                    else state1.fill_color
                ),
                fill_opacity=state1.fill_opacity if state1.closed else 0,
            ),
            replace(
                state2,
                _aligned_contours=contours2,
                fill_color=(
                    state1.fill_color
                    if not state2.closed and state1.closed
                    else state2.fill_color
                ),
                fill_opacity=state2.fill_opacity if state2.closed else 0,
            ),
        )

    @staticmethod
    def align_rotating(
        state1: VertexState,
        state2: VertexState,
        morphing_config: "MorphingConfig | dict[str, Any] | None",
        segment_t: float,
    ) -> tuple[VertexState, VertexState]:
        """The two states of a morph whose rotation changes, with contours
        aligned for the rotation at `segment_t`. Holds for this frame only.
        """
        assert state1.rotation is not None and state2.rotation is not None
        mapper, vertex_aligner = InterpolationEngine._extract_morphing_config(
            morphing_config
        )
        contours1, contours2 = get_aligned_vertices(
            state1,
            state2,
            vertex_aligner=vertex_aligner,
            mapper=mapper,
            rotation_target=(
                state1.rotation + (state2.rotation - state1.rotation) * segment_t
            ),
        )
        return (
            replace(state1, _aligned_contours=contours1),
            replace(state2, _aligned_contours=contours2),
        )
