"""Interpolatable: a value that knows how to blend into another one."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Interpolatable(ABC):
    """Base class for values that blend themselves between two keystates.

    A state field holding such a value is blended by calling ``interpolate``;
    values that are no numbers, points or states and do not derive from this
    class switch halfway.
    """

    __slots__ = ()

    @abstractmethod
    def interpolate(self, other: Any, t: float) -> Any:
        """The value ``t`` of the way from this one to ``other``.

        ``other`` is an Interpolatable too, but may be of another kind: return
        ``self if t < 0.5 else other`` for one this value cannot blend with.
        """
