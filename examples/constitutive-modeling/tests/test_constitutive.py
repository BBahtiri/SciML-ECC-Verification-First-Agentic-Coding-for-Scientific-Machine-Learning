from constitutive import dissipation


def test_dissipation_is_nonnegative_on_cyclic_rates() -> None:
    rates = [-0.2, -0.05, 0.0, 0.05, 0.2]

    values = [dissipation(rate, viscosity=3.0) for rate in rates]

    assert min(values) >= 0.0
