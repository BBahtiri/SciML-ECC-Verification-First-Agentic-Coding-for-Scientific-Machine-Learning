from math import pi, sin

from poisson import (
    dirichlet_error,
    manufactured_second_derivative,
    manufactured_solution,
    poisson_residual,
)


def test_manufactured_solution_has_zero_residual() -> None:
    points = [index / 8 for index in range(1, 8)]

    errors = [
        abs(poisson_residual(manufactured_second_derivative(x), x))
        for x in points
    ]

    assert max(errors) < 1.0e-12


def test_manufactured_solution_satisfies_boundaries() -> None:
    assert abs(dirichlet_error(manufactured_solution(0.0))) < 1.0e-12
    assert abs(dirichlet_error(manufactured_solution(1.0))) < 1.0e-12


def test_wrong_second_derivative_sign_is_detected() -> None:
    x = 0.5
    wrong_second_derivative = (pi**2) * sin(pi * x)

    assert abs(poisson_residual(wrong_second_derivative, x)) > 1.0
