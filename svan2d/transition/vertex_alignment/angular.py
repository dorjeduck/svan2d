"""Angular alignment strategy for closed shapes

This module provides angular-based alignment for closed ↔ closed shape morphing.
Uses centroid-based angular positions to find optimal vertex correspondence.
"""

from __future__ import annotations

from svan2d.core.point2d import Points2D
from svan2d.primitive.vertex import (
    angle_distance,
    angle_from_centroid,
    centroid,
)
from svan2d.primitive.vertex.vertex_utils import rotate_list

from .base import AlignmentContext
from .offset_aligner import OffsetAligner


class AngularAligner(OffsetAligner):
    """Angular alignment based on centroid positions

    Uses angular alignment based on vertex positions relative to centroids.
    Rotates the second vertex list to minimize total angular distance.
    Best for closed ↔ closed shape morphing.

    Algorithm:
    1. Calculate centroids for each shape
    2. Compute angular positions of each vertex relative to its centroid
    3. Try all possible vertex offset rotations
    4. Select offset that minimizes total angular distance (using specified norm)
    5. Return original vertices with selected offset applied to verts2

    A custom norm gets the angles: (angles1, angles2, offset) -> float
    """

    _distance = staticmethod(angle_distance)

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

        if not verts1 or not verts2:
            return verts1, verts2

        # Calculate centroids
        c1 = centroid(verts1)
        c2 = centroid(verts2)

        # Get angular positions from centroids
        angles1 = [angle_from_centroid(v, c1) for v in verts1]
        angles2 = [angle_from_centroid(v, c2) for v in verts2]

        best_offset = self._best_offset(angles1, angles2)

        # Apply best offset to original vertices using in-place rotation
        if best_offset == 0:
            verts2_aligned = verts2
        else:
            verts2_aligned = rotate_list(verts2, best_offset)

        return verts1, verts2_aligned
