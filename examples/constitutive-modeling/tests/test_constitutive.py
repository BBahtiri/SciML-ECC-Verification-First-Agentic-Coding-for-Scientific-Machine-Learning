from math import cos, pi, sin

from constitutive import dissipation, stress


def test_dissipation_is_nonnegative_on_cyclic_rates() -> None:
    rates = [-0.2, -0.05, 0.0, 0.05, 0.2]

    values = [dissipation(rate, viscosity=3.0) for rate in rates]

    assert min(values) >= 0.0


def test_resting_material_is_elastic() -> None:
    assert abs(stress(0.02, 0.0, modulus=100.0, viscosity=3.0) - 2.0) < 1.0e-12


def test_work_of_a_cycle_is_what_the_dashpot_dissipates() -> None:
    # Strain a sin(t) over one period: the elastic part gives back its work, the rest is pi * viscosity * a^2.
    amplitude, viscosity, steps = 0.2, 3.0, 64
    times = [2.0 * pi * index / steps for index in range(steps)]
    strains = [amplitude * sin(t) for t in times]
    rates = [amplitude * cos(t) for t in times]

    work = sum(stress(e, r, 100.0, viscosity) * r for e, r in zip(strains, rates)) * 2.0 * pi / steps
    lost = sum(dissipation(r, viscosity) for r in rates) * 2.0 * pi / steps

    assert abs(work - pi * viscosity * amplitude**2) < 1.0e-12
    assert abs(lost - pi * viscosity * amplitude**2) < 1.0e-12
