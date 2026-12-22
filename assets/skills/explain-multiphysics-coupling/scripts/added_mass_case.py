"""Fluid-structure reference case for explain-multiphysics-coupling: the added-mass effect.

Problem: a piston of mass m_s on a spring k closes a rigid tube of area A
filled over a length L_f with an incompressible, inviscid fluid of density
rho_f. A pressure step P0 at the far end of the column drives it. The fluid
moves as one slug with the piston, so it needs the pressure drop
rho_f L_f x_tt to accelerate, and the piston feels the load
A (P0 - rho_f L_f x_tt). The fluid acts as an added mass
m_a = rho_f A L_f:

    (m_s + m_a) x_tt + k x = A P0,   x = (A P0 / k)(1 - cos(w t)),
    w = sqrt(k / (m_s + m_a)).

Each time step uses Newmark's average acceleration and is solved four ways:

* monolithic, with the added mass in the matrix;
* Dirichlet-Neumann sweeps: the fluid takes the piston's acceleration and
  returns the load, the piston takes the load and returns a new
  acceleration. The sweep's error factor is -m_a / (m_s + beta dt^2 k): the
  sweeps diverge once the added mass exceeds the structure's mass, and a
  smaller time step makes it worse, not better;
* the same sweeps with a fixed relaxation factor, or with Aitken's dynamic
  factor;
* explicitly staggered, one sweep per step with the last step's acceleration.

Evidence reported: the monolithic solver matches the exact solution at second
order and conserves energy; the measured sweep factors match the formula;
sweeps converge for m_a / m_s = 1/2 and diverge for 2; Aitken and the optimal
fixed factor converge at m_a / m_s = 2; the explicit staggered scheme blows up
at 2; two seeded mistakes (the added mass dropped, a relaxation factor above
its bound) are caught.

Usage:
    python added_mass_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass, replace

BETA, GAMMA = 0.25, 0.5
SWEEP_TOLERANCE = 1e-13
MAX_SWEEPS = 60


@dataclass(frozen=True)
class Piston:
    m_s: float = 10.0  # kg
    k: float = 1.0e5  # N/m
    A: float = 0.01  # m^2
    rho_f: float = 1000.0  # kg/m^3
    L_f: float = 2.0  # m: added mass 20 kg, twice the piston's
    P0: float = 1.0e4  # Pa

    @property
    def m_a(self) -> float:
        return self.rho_f * self.A * self.L_f

    @property
    def omega(self) -> float:
        return math.sqrt(self.k / (self.m_s + self.m_a))

    @property
    def period(self) -> float:
        return 2 * math.pi / self.omega

    @property
    def static(self) -> float:
        return self.A * self.P0 / self.k


HEAVY = Piston()  # m_a / m_s = 2
LIGHT = replace(HEAVY, L_f=0.5)  # m_a / m_s = 1/2


def exact(piston: Piston, t: float) -> float:
    return piston.static * (1 - math.cos(piston.omega * t))


def fluid_load(piston: Piston, acceleration: float) -> float:
    """The fluid's answer to a piston acceleration: A (P0 - rho_f L_f a)."""
    return piston.A * (piston.P0 - piston.rho_f * piston.L_f * acceleration)


def predictor(x: float, v: float, a: float, dt: float) -> float:
    return x + dt * v + (0.5 - BETA) * dt * dt * a


def structure_solve(piston: Piston, load: float, x: float, v: float, a: float, dt: float, mass: float | None = None) -> float:
    """The piston's new acceleration under a given load, Newmark: (m + beta dt^2 k) a = F - k x*."""
    m = piston.m_s if mass is None else mass
    return (load - piston.k * predictor(x, v, a, dt)) / (m + BETA * dt * dt * piston.k)


def advance(x: float, v: float, a: float, a_new: float, dt: float) -> tuple[float, float]:
    return predictor(x, v, a, dt) + BETA * dt * dt * a_new, v + dt * ((1 - GAMMA) * a + GAMMA * a_new)


def sweep_factor(piston: Piston, dt: float) -> float:
    """Predicted error factor of one Dirichlet-Neumann sweep."""
    return -piston.m_a / (piston.m_s + BETA * dt * dt * piston.k)


def monolithic_step(piston: Piston, x: float, v: float, a: float, dt: float, added_mass: bool = True) -> float:
    mass = piston.m_s + (piston.m_a if added_mass else 0.0)
    load = piston.A * piston.P0 if added_mass else fluid_load(piston, 0.0)
    return (load - piston.k * predictor(x, v, a, dt)) / (mass + BETA * dt * dt * piston.k)


def sweeps(piston: Piston, x: float, v: float, a: float, dt: float, relaxation: str | float = 1.0) -> dict[str, object]:
    """Dirichlet-Neumann sweeps within one step, from the last step's acceleration.

    ``relaxation`` is a fixed factor or "aitken". Returns the iterates and
    whether they converged.
    """
    guess = a
    iterates = [guess]
    omega = 0.5 if relaxation == "aitken" else float(relaxation)
    previous_residual = None
    for _ in range(MAX_SWEEPS):
        proposal = structure_solve(piston, fluid_load(piston, guess), x, v, a, dt)
        residual = proposal - guess
        if relaxation == "aitken" and previous_residual is not None and residual != previous_residual:
            omega = -omega * previous_residual / (residual - previous_residual)
        guess = guess + omega * residual
        iterates.append(guess)
        previous_residual = residual
        if abs(residual) < SWEEP_TOLERANCE * (abs(guess) + 1e-30):
            return {"iterates": iterates, "converged": True, "sweeps": len(iterates) - 1}
        if not math.isfinite(guess) or abs(guess) > 1e12:
            break
    return {"iterates": iterates, "converged": False, "sweeps": len(iterates) - 1}


def measured_factor(iterates: list[float]) -> float:
    """Ratio of successive iterate changes, from the first three sweeps."""
    d1, d2 = iterates[2] - iterates[1], iterates[1] - iterates[0]
    return d1 / d2


def run(piston: Piston, dt: float, steps: int, scheme: str = "monolithic", added_mass: bool = True) -> list[tuple[float, float, float]]:
    """States (x, v, a) after each step; a staggered run stops when it blows up."""
    x = v = 0.0
    a = piston.A * piston.P0 / (piston.m_s + piston.m_a) if added_mass else piston.A * piston.P0 / piston.m_s
    states = [(x, v, a)]
    for _ in range(steps):
        if scheme == "monolithic":
            a_new = monolithic_step(piston, x, v, a, dt, added_mass)
        elif scheme == "staggered":  # one sweep with the last step's acceleration
            a_new = structure_solve(piston, fluid_load(piston, a), x, v, a, dt)
        else:
            raise ValueError(scheme)
        x, v = advance(x, v, a, a_new, dt)
        a = a_new
        states.append((x, v, a))
        if abs(x) > 1e6 * piston.static:
            break
    return states


def max_error(piston: Piston, states: list[tuple[float, float, float]], dt: float) -> float:
    return max(abs(x - exact(piston, n * dt)) for n, (x, _, _) in enumerate(states)) / piston.static


def energy_gap(piston: Piston, states: list[tuple[float, float, float]]) -> float:
    """Work of the constant drive A P0 x against the kinetic energy of piston and slug plus the spring energy."""
    worst = 0.0
    for x, v, _ in states:
        work = piston.A * piston.P0 * x
        stored = 0.5 * (piston.m_s + piston.m_a) * v * v + 0.5 * piston.k * x * x
        worst = max(worst, abs(work - stored))
    return worst / (piston.A * piston.P0 * 2 * piston.static)


def main() -> int:
    piston = HEAVY
    dt = piston.period / 200
    steps = 400  # two periods

    # Monolithic: exact up to second-order time error, energy conserved.
    errors = []
    for n in (100, 200, 400):
        h = piston.period / n
        errors.append(max_error(piston, run(piston, h, 2 * n), h))
    rates = [math.log2(errors[i] / errors[i + 1]) for i in range(len(errors) - 1)]
    mono = run(piston, dt, steps)
    gap = energy_gap(piston, mono)

    # One step's sweeps, from rest under the step load.
    factors = {}
    for name, case in (("added-mass-ratio-2", HEAVY), ("added-mass-ratio-half", LIGHT)):
        for label, h in (("dt", dt), ("dt/10", dt / 10)):
            trial = sweeps(case, 0.0, 0.0, 0.0, h)
            factors[f"{name}, {label}"] = {"measured": measured_factor(trial["iterates"]), "predicted": sweep_factor(case, h)}
    target_heavy = monolithic_step(HEAVY, 0.0, 0.0, 0.0, dt)
    target_light = monolithic_step(LIGHT, 0.0, 0.0, 0.0, dt)
    light = sweeps(LIGHT, 0.0, 0.0, 0.0, dt)
    heavy = sweeps(HEAVY, 0.0, 0.0, 0.0, dt)
    aitken = sweeps(HEAVY, 0.0, 0.0, 0.0, dt, "aitken")
    r = sweep_factor(HEAVY, dt)
    optimal = sweeps(HEAVY, 0.0, 0.0, 0.0, dt, 1.0 / (1.0 - r))
    bound = 2.0 / (1.0 - r)

    staggered_heavy = run(HEAVY, dt, steps, "staggered")
    staggered_light = run(LIGHT, LIGHT.period / 200, steps, "staggered")
    heavy_peak = max(abs(s[0]) for s in staggered_heavy) / HEAVY.static
    light_peak = max(abs(s[0]) for s in staggered_light) / LIGHT.static

    checks = [
        {"name": "monolithic-matches-exact", "max_error": errors[1], "passed": errors[1] < 1e-3},
        {"name": "monolithic-second-order-in-time", "rates": rates, "passed": all(abs(q - 2) < 0.1 for q in rates)},
        {"name": "monolithic-conserves-energy", "relative_gap": gap, "passed": gap < 1e-10},
        {"name": "sweep-factor-matches-theory", "factors": factors,
         "passed": all(abs(f["measured"] - f["predicted"]) < 1e-9 * abs(f["predicted"]) for f in factors.values())},
        {"name": "sweeps-converge-for-light-fluid", "sweeps": light["sweeps"],
         "gap_to_monolithic": abs(light["iterates"][-1] - target_light) / abs(target_light),
         "passed": bool(light["converged"]) and abs(light["iterates"][-1] - target_light) < 1e-10 * abs(target_light)},
        {"name": "sweeps-diverge-for-heavy-fluid", "converged": heavy["converged"], "passed": not heavy["converged"]},
        {"name": "smaller-step-makes-it-worse",
         "factor_dt": factors["added-mass-ratio-2, dt"]["measured"], "factor_dt_over_10": factors["added-mass-ratio-2, dt/10"]["measured"],
         "passed": abs(factors["added-mass-ratio-2, dt/10"]["measured"]) > abs(factors["added-mass-ratio-2, dt"]["measured"]) > 1},
        {"name": "aitken-converges-for-heavy-fluid", "sweeps": aitken["sweeps"],
         "passed": bool(aitken["converged"]) and aitken["sweeps"] <= 5
         and abs(aitken["iterates"][-1] - target_heavy) < 1e-10 * abs(target_heavy)},
        {"name": "optimal-relaxation-converges-in-one-sweep", "relaxation": 1.0 / (1.0 - r), "first_sweep_gap": abs(optimal["iterates"][1] - target_heavy) / abs(target_heavy),
         "passed": abs(optimal["iterates"][1] - target_heavy) < 1e-12 * abs(target_heavy)},
        {"name": "explicit-staggering-blows-up-for-heavy-fluid", "peak_over_static": heavy_peak, "passed": heavy_peak > 1e3},
        {"name": "explicit-staggering-bounded-for-light-fluid", "peak_over_static": light_peak, "passed": light_peak < 3.0},
    ]

    dry = run(HEAVY, dt, steps, added_mass=False)
    dry_period_gap = abs(2 * math.pi / math.sqrt(HEAVY.k / HEAVY.m_s) - HEAVY.period) / HEAVY.period
    dry_error = max_error(HEAVY, dry, dt)
    over = sweeps(HEAVY, 0.0, 0.0, 0.0, dt, 1.2 * bound)
    mutations = [
        {"name": "added-mass-dropped", "period_gap": dry_period_gap, "max_error": dry_error, "detected": dry_error > 0.1},
        {"name": "relaxation-above-its-bound", "relaxation": 1.2 * bound, "bound": bound, "converged": over["converged"],
         "detected": not over["converged"]},
    ]

    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    report = {
        "skill": "explain-multiphysics-coupling",
        "case": "added-mass piston",
        "problem": {"m_s": piston.m_s, "m_a": piston.m_a, "k": piston.k, "A": piston.A, "P0": piston.P0,
                    "added_mass_ratio": piston.m_a / piston.m_s, "period": piston.period, "dt": dt},
        "convergence": [{"steps_per_period": n, "max_error": e} for n, e in zip((100, 200, 400), errors)],
        "checks": checks,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
