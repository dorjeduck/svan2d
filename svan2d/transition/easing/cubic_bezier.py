from collections.abc import Callable

_PRECISION = 1e-7


def cubic_bezier(x1: float, y1: float, x2: float, y2: float) -> Callable[[float], float]:
    """Create an easing function from a cubic Bézier curve, as CSS's cubic-bezier()

    The curve runs from (0, 0) to (1, 1) with control points (x1, y1) and
    (x2, y2); the time factor is the curve's x, the eased value its y. Control
    points (x1, y1) and (1 - x1, 1 - y1) give a symmetric curve, any others a
    lopsided one, such as a short start and a long slow end. y1 or y2 outside
    0..1 overshoot; x1 or x2 outside 0..1 leave some times without one value.

    Args:
        x1, y1: First control point
        x2, y2: Second control point

    Example:
        from svan2d.transition.easing import cubic_bezier
        long_slow_end = cubic_bezier(0.3, 0.0, 0.1, 1.0)
    """
    # The curve's polynomial coefficients, per coordinate: a s^3 + b s^2 + c s
    cx = 3 * x1
    bx = 3 * (x2 - x1) - cx
    ax = 1 - cx - bx
    cy = 3 * y1
    by = 3 * (y2 - y1) - cy
    ay = 1 - cy - by

    def x_at(s: float) -> float:
        return ((ax * s + bx) * s + cx) * s

    def y_at(s: float) -> float:
        return ((ay * s + by) * s + cy) * s

    def x_slope(s: float) -> float:
        return (3 * ax * s + 2 * bx) * s + cx

    def eased(t: float) -> float:
        """Eased value of the time factor t (0 to 1)"""
        if not 0 <= t <= 1:
            raise ValueError("Time factor t must be between 0 and 1")
        # The curve parameter s whose x is t: Newton's method, which nearly
        # always settles in a few steps, else bisection
        s = t
        for _ in range(8):
            error = x_at(s) - t
            if abs(error) < _PRECISION:
                return y_at(s)
            slope = x_slope(s)
            if abs(slope) < 1e-6:
                break
            s -= error / slope
        low, high = 0.0, 1.0
        s = t
        while high - low > _PRECISION:
            if x_at(s) < t:
                low = s
            else:
                high = s
            s = (low + high) / 2
        return y_at(s)

    return eased
