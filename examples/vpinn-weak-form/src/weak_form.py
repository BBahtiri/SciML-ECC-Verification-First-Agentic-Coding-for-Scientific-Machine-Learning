"""Small weak-form verification kernel."""

from collections.abc import Callable


def integrate(
    integrand: Callable[[float], float],
    points: list[float],
    weights: list[float],
) -> float:
    return sum(weight * integrand(point) for point, weight in zip(points, weights))


def poisson_weak_residual(x: float) -> float:
    trial_gradient = 1.0 - 2.0 * x
    test_value = x * (1.0 - x)
    test_gradient = 1.0 - 2.0 * x
    forcing = 2.0
    return trial_gradient * test_gradient - forcing * test_value
