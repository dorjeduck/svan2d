"""Interpolatable: a value that knows how to blend into another one."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Self, TypeVar

_Other = TypeVar("_Other", bound="Interpolatable")


class Interpolatable(ABC):
    """Base class for values that blend themselves between two keystates.

    A value type says in ``blend`` how it blends with its own kind. Everyone
    else calls ``interpolate``, which takes any kind.

    A state field that holds something else than such a value, a number, a point,
    a path or a state switches halfway.
    """

    __slots__ = ()

    def interpolate(self, other: _Other, t: float) -> Self | _Other:
        """The value ``t`` of the way from this one to ``other``.

        Values of different kinds have nothing in between: they switch halfway.
        """
        if not isinstance(other, type(self)):
            return self if t < 0.5 else other
        return self.blend(other, t)

    @abstractmethod
    def blend(self, other: Any, t: float) -> Self:
        """The value ``t`` of the way to ``other``, which is of this kind."""
