"""Reference case for explain-time-integration, in pure Python.

Problem: m u'' + k u = F(t) with m = 1 kg, k = (2 pi)^2 N/m, so omega = 2 pi
rad/s and the period is T = 1 s. Free vibration from u(0) = 1 m, v(0) = 0
has the exact solution u = cos(omega t).

Evidence reported:

* Newmark average acceleration (beta = 1/4, gamma = 1/2) converges at rate 2
  over two periods and conserves energy to round-off, also for omega dt = 10;
* central difference converges at rate 2, stays bounded for omega dt = 1.9
  and grows without bound for omega dt = 2.1;
* zero-input and causality contracts hold;
* two seeded mistakes (gamma below 1/2, a missing 1/2 in the displacement
  update) are caught.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from typing import Callable

MASS = 1.0
OMEGA = 2.0 * math.pi
STIFFNESS = MASS * OMEGA**2
PERIOD = 2.0 * math.pi / OMEGA
STEPS_PER_PERIOD = (20, 40, 80, 160)

Force = Callable[[float], float]


def no_force(_: float) -> float:
    return 0.0


@dataclass(frozen=True)
class History:
    t: list[float]
    u: list[float]
    v: list[float]

    def energy(self) -> list[float]:
        return [0.5 * MASS * v * v + 0.5 * STIFFNESS * u * u for u, v in zip(self.u, self.v)]


def newmark(
    dt: float,
    steps: int,
    u0: float = 1.0,
    v0: float = 0.0,
    force: Force = no_force,
    beta: float = 0.25,
    gamma: float = 0.5,
    displacement_factor: float = 0.5,
) -> History:
    """Newmark's method; displacement_factor = 1/2 is the correct predictor."""
    t, u, v = [0.0], [u0], [v0]
    a = (force(0.0) - STIFFNESS * u0) / MASS
    for n in range(steps):
        time = (n + 1) * dt
        predictor = u[-1] + dt * v[-1] + dt * dt * (displacement_factor - beta) * a
        a_next = (force(time) - STIFFNESS * predictor) / (MASS + STIFFNESS * beta * dt * dt)
        u.append(predictor + beta * dt * dt * a_next)
        v.append(v[-1] + dt * ((1.0 - gamma) * a + gamma * a_next))
        t.append(time)
        a = a_next
    return History(t, u, v)


def central_difference(
    dt: float, steps: int, u0: float = 1.0, v0: float = 0.0, force: Force = no_force
) -> History:
    """u_{n+1} = 2 u_n - u_{n-1} + dt^2 (F_n - k u_n) / m, velocity by central difference."""
    a0 = (force(0.0) - STIFFNESS * u0) / MASS
    previous = u0 - dt * v0 + 0.5 * dt * dt * a0
    t, u = [0.0], [u0]
    for n in range(steps):
        acceleration = (force(n * dt) - STIFFNESS * u[-1]) / MASS
        nxt = 2.0 * u[-1] - previous + dt * dt * acceleration
        previous = u[-1]
        u.append(nxt)
        t.append((n + 1) * dt)
        if not math.isfinite(nxt) or abs(nxt) > 1e12:
            break
    v = [v0] + [(u[i + 1] - u[i - 1]) / (2.0 * dt) for i in range(1, len(u) - 1)]
    v.append(v[-1])
    return History(t, u, v)


def max_error(history: History) -> float:
    """Largest displacement error over the history.

    The error at the end of a whole period alone would be misleading: there
    u = cos(omega t) is at a peak, where a phase error shows up only to second
    order and the observed rate doubles.
    """
    return max(abs(u - math.cos(OMEGA * time)) for time, u in zip(history.t, history.u))


def rates(errors: list[float]) -> list[float]:
    return [math.log2(coarse / fine) for coarse, fine in zip(errors, errors[1:])]


def max_energy_drift(history: History) -> float:
    energy = history.energy()
    return max(abs(e - energy[0]) for e in energy) / energy[0]


def main() -> int:
    newmark_errors = [max_error(newmark(PERIOD / n, 2 * n)) for n in STEPS_PER_PERIOD]
    central_errors = [max_error(central_difference(PERIOD / n, 2 * n)) for n in STEPS_PER_PERIOD]
    newmark_rates, central_rates = rates(newmark_errors), rates(central_errors)

    long_run = newmark(PERIOD / 10, 1000)
    large_step = newmark(10.0 / OMEGA, 1000)
    stable_cd = central_difference(1.9 / OMEGA, 1000)
    unstable_cd = central_difference(2.1 / OMEGA, 1000)
    stable_amplitude = max(abs(value) for value in stable_cd.u)
    unstable_amplitude = max(abs(value) for value in unstable_cd.u)

    checks = [
        {"name": "newmark-rate-2", "passed": all(abs(rate - 2.0) <= 0.1 for rate in newmark_rates)},
        {"name": "central-difference-rate-2", "passed": all(abs(rate - 2.0) <= 0.1 for rate in central_rates)},
        {"name": "newmark-energy-conserved", "passed": max_energy_drift(long_run) <= 1e-12},
        {
            "name": "newmark-stable-at-omega-dt-10",
            "passed": max_energy_drift(large_step) <= 1e-12,
        },
        {"name": "central-difference-bounded-at-1.9", "passed": stable_amplitude <= 10.0},
        {"name": "central-difference-unstable-at-2.1", "passed": unstable_amplitude > 1e3},
    ]

    zero = newmark(PERIOD / 40, 200, u0=0.0, v0=0.0)
    onset = 0.5
    pulse = lambda time: 100.0 if time >= onset else 0.0  # noqa: E731
    forced = newmark(PERIOD / 40, 80, u0=0.0, v0=0.0, force=pulse)
    before_onset = max(abs(u) for time, u in zip(forced.t, forced.u) if time < onset)
    after_onset = max(abs(u) for time, u in zip(forced.t, forced.u) if time >= onset)
    contracts = [
        {
            "id": "zero-input",
            "kind": "zero-input",
            "metric": "max |u| for u0 = v0 = 0 and F = 0",
            "value": max(abs(u) for u in zero.u),
            "passed": max(abs(u) for u in zero.u) == 0.0,
        },
        {
            "id": "causality",
            "kind": "causality",
            "metric": "max |u| before a force switched on at t = 0.5 s",
            "value": before_onset,
            "passed": before_onset == 0.0 and after_onset > 0.0,
        },
        {
            "id": "energy-conservation",
            "kind": "conservation",
            "metric": "max relative energy drift over 100 periods",
            "value": max_energy_drift(long_run),
            "passed": max_energy_drift(long_run) <= 1e-12,
        },
    ]

    low_gamma = newmark(PERIOD / 10, 1000, gamma=0.4)
    missing_half = [
        max_error(newmark(PERIOD / n, 2 * n, displacement_factor=1.0)) for n in STEPS_PER_PERIOD
    ]
    mutations = [
        {
            "name": "gamma-below-half",
            "max_energy_drift": max_energy_drift(low_gamma),
            "detected": max_energy_drift(low_gamma) > 1e-3,
        },
        {
            "name": "missing-half-in-displacement-update",
            "rates": rates(missing_half),
            "detected": any(abs(rate - 2.0) > 0.1 for rate in rates(missing_half))
            or missing_half[-1] > 10 * newmark_errors[-1],
        },
    ]

    passed = (
        all(c["passed"] for c in checks)
        and all(c["passed"] for c in contracts)
        and all(m["detected"] for m in mutations)
    )
    report = {
        "skill": "explain-time-integration",
        "problem": {"mass": MASS, "stiffness": STIFFNESS, "omega": OMEGA, "period": PERIOD},
        "convergence": [
            {"steps_per_period": n, "newmark_error": e_n, "central_difference_error": e_c}
            for n, e_n, e_c in zip(STEPS_PER_PERIOD, newmark_errors, central_errors)
        ],
        "newmark_rates": newmark_rates,
        "central_difference_rates": central_rates,
        "stability": {
            "central_difference_max_amplitude_at_1.9": stable_amplitude,
            "central_difference_max_amplitude_at_2.1": unstable_amplitude,
        },
        "checks": checks,
        "contracts": contracts,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
