"""Manufactured verification helpers for a 1D Poisson residual."""

from math import pi, sin


def manufactured_solution(x: float) -> float:
    return sin(pi * x)


def manufactured_second_derivative(x: float) -> float:
    return -(pi**2) * sin(pi * x)


def forcing(x: float) -> float:
    return (pi**2) * sin(pi * x)


def poisson_residual(second_derivative: float, x: float) -> float:
    """Return the pointwise residual -u_xx - f."""
    return -second_derivative - forcing(x)


def dirichlet_error(value: float) -> float:
    return value
