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


def test_second_derivative_belongs_to_the_solution() -> None:
    h = 1.0e-4
    for x in (0.2, 0.5, 0.9):
        stencil = (
            manufactured_solution(x - h)
            - 2.0 * manufactured_solution(x)
            + manufactured_solution(x + h)
        ) / h**2
        assert abs(stencil - manufactured_second_derivative(x)) < 1.0e-5
