from material import finite_difference_tangent


def test_tangent_matches_stress_derivative() -> None:
    modulus = 210_000.0

    tangent = finite_difference_tangent(0.002, modulus, 1.0e-7)

    assert abs(tangent - modulus) / modulus < 1.0e-10
