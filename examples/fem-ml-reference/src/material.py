"""Linear material used to demonstrate tangent verification."""


def stress(strain: float, modulus: float) -> float:
    return modulus * strain


def finite_difference_tangent(strain: float, modulus: float, step: float) -> float:
    return (stress(strain + step, modulus) - stress(strain - step, modulus)) / (
        2.0 * step
    )
