from math import sqrt

from weak_form import integrate, poisson_weak_residual


def test_manufactured_field_has_zero_weak_residual() -> None:
    offset = 1.0 / (2.0 * sqrt(3.0))
    points = [0.5 - offset, 0.5 + offset]

    residual = integrate(poisson_weak_residual, points, [0.5, 0.5])

    assert abs(residual) < 1.0e-12
