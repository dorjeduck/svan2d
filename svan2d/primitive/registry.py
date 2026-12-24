"""
Renderer registry for automatic state→renderer mapping.

This module provides a registry system that associates state classes with
their renderer classes via a decorator placed on the *state class*.

Usage:
    In renderer file:
        class CircleRenderer(Renderer):
            ...

    In state file:
        @renderer(CircleRenderer)
        class CircleState(VertexState):
            ...

    A subclass without a renderer of its own is drawn by that of its nearest
    parent class. It can also override the lookup:
        class FancyCircleState(CircleState):
            def get_renderer_class(self):
                return FancyCircleRenderer
"""

import importlib
from typing import Any, Callable, Type, TypeVar

_C = TypeVar("_C", bound=type)

# Maps state classes → renderer classes
_renderer_registry: dict[Type, Type] = {}

# Singleton cache for stateless renderer instances
_renderer_cache: dict[Type, Any] = {}


def renderer(renderer_class) -> Callable[[_C], _C]:
    """
    Decorator used ON A STATE CLASS to assign its renderer.

    Args:
        renderer_class: Either a renderer class or a callable that returns one (for lazy loading)

    Example:
        @renderer(CircleRenderer)
        class CircleState(VertexState):
            ...

        Or with lazy loading (to avoid circular imports):
        @renderer(lambda: CircleRenderer)
        class CircleState(VertexState):
            ...
    """
    def decorator(state_class: _C) -> _C:
        # Prevent accidentally assigning multiple renderers to one state
        if state_class in _renderer_registry:
            raise RuntimeError(
                f"State '{state_class.__name__}' is already registered with a renderer. "
                f"Cannot register multiple renderers for the same state."
            )

        # Store the original (possibly callable) renderer_class
        # Do NOT resolve it here - that would trigger imports during decoration
        _renderer_registry[state_class] = renderer_class
        return state_class

    return decorator


def _registered_renderer_class(state_class: Type) -> Type | None:
    """The renderer registered for a state class or its nearest parent class."""
    for cls in state_class.__mro__:
        entry = _renderer_registry.get(cls)
        if entry is None:
            continue
        if not isinstance(entry, type):
            # A lazy loader: resolve it now, and keep the class for next time
            entry = _renderer_registry[cls] = entry()
        return entry
    return None


def _renderer_class_as(state: Any, state_class: Type) -> Type | None:
    """The renderer the state has as an instance of ``state_class``, one of its classes."""
    custom = state_class.get_renderer_class(state)
    return custom if custom is not None else _registered_renderer_class(state_class)


def get_renderer_class_for_state(state: Any) -> Type | None:
    """Resolve the renderer class for the given state instance.

    That is the one registered for its class or its nearest parent class. State
    subclasses may override ``get_renderer_class()`` to bypass the registry.
    """
    return _renderer_class_as(state, type(state))


def get_renderer_instance_for_state(state: Any) -> Any:
    """
    Retrieve the cached renderer instance for a state.
    Instantiates and caches the renderer automatically.
    """
    renderer_class = get_renderer_class_for_state(state)
    if renderer_class is None:
        raise RuntimeError(
            f"No renderer registered for state type: {state.__class__.__name__}. "
            f"Add @renderer(RendererClass) decorator to the state class definition."
        )

    # Cache renderer instances by their class
    if renderer_class not in _renderer_cache:
        _renderer_cache[renderer_class] = renderer_class()

    return _renderer_cache[renderer_class]


def is_renderer_registered_for_state(state_class: Type) -> bool:
    """Check whether a state class, or a parent class of it, has a renderer registered."""
    return _registered_renderer_class(state_class) is not None


def get_all_registered_state_renderer_pairs():
    """Return list of (state_class, renderer_class) tuples."""
    return list(_renderer_registry.items())


def clear_renderer_cache():
    """Clear all cached renderer instances (useful for testing)."""
    _renderer_cache.clear()


# ---------------------------------------------------------------------------
# Skia backend registry (parallel to the drawsvg registry above)
#
# Lives here, alongside @renderer, because it must be importable WITHOUT pulling
# in the optional `skia` package: a state declares its Skia renderer with a
# dotted "module:Class" path that is imported only when the Skia backend
# resolves it. Importing this module never imports skia.
# ---------------------------------------------------------------------------

# Maps state class → dotted "module:Class" path, or the resolved renderer class
# once first looked up.
_skia_registry: dict[Type, "str | Type"] = {}

# Singleton cache for stateless skia renderer instances
_skia_cache: dict[Type, Any] = {}

# Sentinel a state's get_skia_renderer_class() may return to declare itself
# explicitly unsupported by the Skia backend, short-circuiting the MRO walk that
# would otherwise inherit a base class's renderer. check_scene then reports it
# and the Skia backend stops.
SKIA_UNSUPPORTED: Any = object()


def skia_renderer(path: str) -> Callable[[_C], _C]:
    """Decorator placed ON A STATE CLASS to assign its default Skia renderer.

    ``path`` is a dotted "module:Class" import string, resolved lazily on first
    use so importing the state never imports the optional ``skia`` package.

    The Skia renderer is the counterpart of the SVG renderer this class has.
    Subclasses inherit it as long as that SVG renderer draws them; one with an
    SVG renderer of its own needs a Skia renderer of its own, too.

    Example:
        @skia_renderer("svan2d.primitive.renderer.skia.circle:CircleSkiaRenderer")
        @renderer(CircleRenderer)
        @dataclass(frozen=True)
        class CircleState(VertexState):
            ...
    """

    def decorator(state_class: _C) -> _C:
        if state_class in _skia_registry:
            raise RuntimeError(
                f"State '{state_class.__name__}' already has a Skia renderer "
                f"({_skia_registry[state_class]!r})."
            )
        _skia_registry[state_class] = path
        return state_class

    return decorator


def _resolve_skia(entry: "str | Type") -> Type:
    """Import a dotted "module:Class" path to a class; pass classes through."""
    if isinstance(entry, str):
        module_path, _, attr = entry.partition(":")
        return getattr(importlib.import_module(module_path), attr)
    return entry


def get_skia_renderer_class_for_state(state: Any, renderer: Any = None) -> Type | None:
    """Resolve the Skia renderer class for a state, or None if there is none.

    A Skia renderer is the counterpart of the SVG renderer of the class that
    declares it. The nearest one in the state's MRO is used whose counterpart
    draws the state in SVG, so that both backends draw the same: ``renderer``,
    the element's own SVG renderer, or else the one of the state. State
    subclasses may override ``get_skia_renderer_class()`` to bypass the registry.
    """
    svg_class = (
        type(renderer) if renderer is not None else get_renderer_class_for_state(state)
    )
    mro = type(state).__mro__

    override = state.get_skia_renderer_class()
    if override is SKIA_UNSUPPORTED:
        return None
    if override is not None:
        declared_by = next(k for k in mro if "get_skia_renderer_class" in vars(k))
        if _renderer_class_as(state, declared_by) is svg_class:
            return override

    for klass in mro:
        entry = _skia_registry.get(klass)
        if entry is not None and _renderer_class_as(state, klass) is svg_class:
            renderer_class = _resolve_skia(entry)
            _skia_registry[klass] = renderer_class  # cache resolved class
            return renderer_class
    return None


def get_skia_renderer_for_state(state: Any, renderer: Any = None) -> Any:
    """Return a cached Skia renderer instance for the state, or None.

    ``renderer`` is the element's own SVG renderer, if it has one.

    A state mid-morph carries _aligned_contours; the SVG path renders such
    states via VertexRenderer, so the Skia path uses VertexSkiaRenderer to match.
    """
    if getattr(state, "_aligned_contours", None) is not None:
        from svan2d.primitive.renderer.skia.base_vertex import VertexSkiaRenderer

        renderer_class = VertexSkiaRenderer
    else:
        renderer_class = get_skia_renderer_class_for_state(state, renderer)
    if renderer_class is None:
        return None
    inst = _skia_cache.get(renderer_class)
    if inst is None:
        inst = renderer_class()
        _skia_cache[renderer_class] = inst
    return inst