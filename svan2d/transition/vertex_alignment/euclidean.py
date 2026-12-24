"""Euclidean distance alignment strategy for open/closed shape combinations

This module provides distance-based alignment for morphing between open and
closed shapes. Uses total Euclidean distance minimization rather than angular
alignment to preserve intuitive start-end correspondence.
"""

from __future__ import annotations

import logging

from svan2d.core.point2d import Point2D, Points2D
from svan2d.primitive.vertex.vertex_utils import rotate_list

from .base import AlignmentContext
from .offset_aligner import OffsetAligner

logger = logging.getLogger(__name__)


class EuclideanAligner(OffsetAligner):
    """Euclidean distance alignment for open ↔ closed shapes

    For open shapes (like lines), we minimize total Euclidean distance
    rather than angular distance. This preserves intuitive left-right
    or start-end correspondence.

    Algorithm:
    1. Identify which shape is open and which is closed
    2. Try all possible rotations of the closed shape
    3. For each rotation, calculate total Euclidean distance between all vertex pairs (using specified norm)
    4. Select rotation that minimizes total distance
    5. Return original vertices with selected offset applied
    6. Ensure last vertex equals first vertex for closed shape (closure)

    A custom norm gets the vertices: (verts1, verts2, offset) -> float
    """

    @staticmethod
    def _distance(item1: Point2D, item2: Point2D, /) -> float:
        return item1.distance_to(item2)

    @classmethod
    def _squared_distance(cls, item1: Point2D, item2: Point2D, /) -> float:
        return (item1.x - item2.x) ** 2 + (item1.y - item2.y) ** 2

    def align(
        self,
        verts1: Points2D,
        verts2: Points2D,
        context: AlignmentContext,
    ) -> tuple[Points2D, Points2D]:
        if len(verts1) != len(verts2):
            raise ValueError(
                f"Vertex lists must have same length: {len(verts1)} != {len(verts2)}"
            )

        # Determine which is open and which is closed
        if not context.closed1 and context.closed2:
            verts_open, verts_closed = verts1, verts2
            swap = False
        elif context.closed1 and not context.closed2:
            verts_open, verts_closed = verts2, verts1
            swap = True
        else:
            # Both open or both closed - shouldn't use this aligner
            closure_state = "both closed" if context.closed1 else "both open"
            logger.error(
                f"EuclideanAligner called with {closure_state} shapes. "
                f"This aligner is only for open ↔ closed combinations. "
                f"Use AngularAligner for closed ↔ closed or SequentialAligner for open ↔ open. "
                f"Returning unaligned vertices."
            )
            return verts1, verts2

        best_offset = self._best_offset(verts_open, verts_closed)
        verts_closed_aligned = rotate_list(list(verts_closed), best_offset)

        # Make last vertex same as first for closed shape
        verts_closed_aligned[-1] = verts_closed_aligned[0]

        # Return vertices in original order
        if swap:
            return verts_closed_aligned, verts_open
        else:
            return verts_open, verts_closed_aligned
