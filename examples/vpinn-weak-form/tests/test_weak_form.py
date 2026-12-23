from math import sqrt

from weak_form import integrate, poisson_weak_residual


def test_manufactured_field_has_zero_weak_residual() -> None:
    offset = 1.0 / (2.0 * sqrt(3.0))
    points = [0.5 - offset, 0.5 + offset]

    residual = integrate(poisson_weak_residual, points, [0.5, 0.5])

    assert abs(residual) < 1.0e-12


def test_quadrature_uses_its_weights() -> None:
    # Simpson's rule is exact for a cubic: the integral of x^3 + x^2 over [0, 1] is 7/12.
    value = integrate(lambda x: x**3 + x**2, [0.0, 0.5, 1.0], [1 / 6, 4 / 6, 1 / 6])

    assert abs(value - 7.0 / 12.0) < 1.0e-12


def test_integrand_at_a_point_off_the_axis_of_symmetry() -> None:
    # At x = 1/4 both gradients are 1/2, the test function is 3/16 and the forcing is 2.
    assert abs(poisson_weak_residual(0.25) - (0.25 - 0.375)) < 1.0e-12
