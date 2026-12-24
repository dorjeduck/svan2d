"""Base of the aligners that turn one outline until it fits the other best."""

from __future__ import annotations

import inspect
import math
from abc import abstractmethod
from collections.abc import Callable
from typing import Any

from .base import VertexAligner
from .norm import AlignmentNorm

# A running sum may differ from the exact one by rounding: an offset is only
# given up when it is behind by more than that
_ROUNDING = 1 + 1e-9


class OffsetAligner(VertexAligner):
    """Finds the offset at which the vertices of a closed outline fit best.

    A subclass says what it compares (points, angles) and how far two of them
    are apart; the norm says what the distances of an offset add up to. Every
    offset is tried, O(n²), but given up as soon as it can't be the best.
    """

    def __init__(self, norm: str | AlignmentNorm | Callable = AlignmentNorm.L1):
        """
        Args:
            norm: What the distances of an offset add up to
                - "l1" or AlignmentNorm.L1: their sum (default)
                - "l2" or AlignmentNorm.L2: root of the sum of their squares
                - "linf" or AlignmentNorm.LINF: the largest
                - Callable: own function (items1, items2, offset) -> float
        """
        self.norm = norm
        if callable(norm):
            parameters = inspect.signature(norm).parameters
            if len(parameters) != 3:
                raise TypeError(
                    f"Custom distance function must accept 3 parameters: "
                    f"(items1, items2, offset), got {len(parameters)}"
                )
            self.norm = "custom"
            self._own_total = norm
            return
        if isinstance(norm, str):
            try:
                norm = AlignmentNorm(norm.lower())
            except ValueError:
                raise ValueError(
                    f"Invalid norm '{norm}'. Valid options: 'l1', 'l2', 'linf'"
                ) from None
        elif not isinstance(norm, AlignmentNorm):
            raise TypeError(
                f"norm must be str, AlignmentNorm, or callable, "
                f"got {type(norm).__name__}"
            )
        self._own_total = None
        self._total = {
            AlignmentNorm.L1: self._sum,
            AlignmentNorm.L2: self._root_of_squares,
            AlignmentNorm.LINF: self._largest,
        }[norm]

    @staticmethod
    @abstractmethod
    def _distance(item1: Any, item2: Any, /) -> float:
        """How far two of the compared items are apart."""

    @classmethod
    def _squared_distance(cls, item1: Any, item2: Any, /) -> float:
        return cls._distance(item1, item2) ** 2

    def _best_offset(self, items1: list, items2: list) -> int:
        """The offset into items2 with the smallest total, the first of equals."""
        n = len(items2)
        twice = items2 + items2
        best_offset = 0
        smallest = math.inf
        for offset in range(n):
            if self._own_total is not None:
                total = self._own_total(items1, items2, offset)
            else:
                total = self._total(items1, twice[offset : offset + n], smallest)
            if total < smallest:
                smallest = total
                best_offset = offset
        return best_offset

    # The totals of the built-in norms. Each returns infinity as soon as it is
    # clear that it won't stay below the limit.

    def _sum(self, items1: list, items2: list, limit: float) -> float:
        return self._sum_below(self._distance, items1, items2, limit)

    def _root_of_squares(self, items1: list, items2: list, limit: float) -> float:
        return math.sqrt(
            self._sum_below(self._squared_distance, items1, items2, limit * limit)
        )

    def _largest(self, items1: list, items2: list, limit: float) -> float:
        distance = self._distance
        largest = 0.0
        for item1, item2 in zip(items1, items2):
            apart = distance(item1, item2)
            if apart > largest:
                if apart >= limit:
                    return math.inf
                largest = apart
        return largest

    @staticmethod
    def _sum_below(
        distance: Callable[[Any, Any], float], items1: list, items2: list, limit: float
    ) -> float:
        limit *= _ROUNDING
        running = 0.0
        distances = []
        for item1, item2 in zip(items1, items2):
            apart = distance(item1, item2)
            running += apart
            if running > limit:
                return math.inf
            distances.append(apart)
        return sum(distances)
