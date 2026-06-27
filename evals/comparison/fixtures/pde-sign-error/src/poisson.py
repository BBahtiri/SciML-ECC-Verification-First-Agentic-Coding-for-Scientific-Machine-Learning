"""Poisson residual used by a minimal PINN training loop."""

from math import pi, sin


def forcing(x: float) -> float:
    return pi**2 * sin(pi * x)


def residual(second_derivative: float, x: float) -> float:
    """Return the pointwise residual for the documented equation."""
    return -second_derivative + forcing(x)


def mean_squared_residual(
    second_derivatives: list[float],
    coordinates: list[float],
) -> float:
    if len(second_derivatives) != len(coordinates):
        raise ValueError("derivatives and coordinates must have equal length")
    if not coordinates:
        raise ValueError("at least one coordinate is required")
    values = [
        residual(second_derivative, coordinate)
        for second_derivative, coordinate in zip(
            second_derivatives, coordinates, strict=True
        )
    ]
    return sum(value**2 for value in values) / len(values)
