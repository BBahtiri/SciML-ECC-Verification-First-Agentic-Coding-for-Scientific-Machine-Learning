"""Reference case for explain-multiphysics-coupling, in pure Python.

Problem: one-dimensional Biot consolidation. A layer 0 <= x <= H drains at
the top (p = 0) and sits on a sealed, fixed base; a load q is applied at
t = 0 and held. With H = 1 m, Kv = 1e7 Pa, M = 5e7 Pa, alpha = 1,
kappa = 1e-9 m^2/(Pa s), q = 1e5 Pa the coupling strength is
tau = alpha^2 M / Kv = 5 and the consolidation time H^2 / cv is 120 s.

Finite differences in space (a ghost node for the sealed base), backward
Euler in time, solved three ways per step: monolithic, drained split and
fixed-stress split, each split iterated until the sweeps stop changing.

Evidence reported:

* the monolithic solver matches the exact series and converges at first
  order in time;
* the fixed-stress split reproduces the monolithic result after one sweep at
  tau = 5;
* the drained split converges at tau = 1/2 and diverges at tau = 5, and the
  spectral radius of its sweep, found by power iteration, is the predicted
  tau / (1 + kappa dt mu_1 M) with mu_1 the smoothest discrete mode; the
  fixed-stress sweep has radius zero;
* the work done by the load equals the stored energy plus the Darcy
  dissipation, up to the numerical dissipation of backward Euler;
* undrained, drained and zero-input contracts hold;
* two seeded mistakes (fixed-stress without its stabilisation term, a flow
  equation that ignores the skeleton) are caught.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass, replace

CELLS = 100
SWEEP_TOLERANCE = 1e-12
MAX_SWEEPS = 60


@dataclass(frozen=True)
class Layer:
    H: float = 1.0  # m
    Kv: float = 1.0e7  # Pa, constrained (oedometric) modulus
    M: float = 5.0e7  # Pa, Biot modulus
    alpha: float = 1.0  # Biot coefficient
    kappa: float = 1.0e-9  # m^2 / (Pa s), permeability over viscosity
    q: float = 1.0e5  # Pa, load on the top

    @property
    def storage(self) -> float:
        return 1 / self.M + self.alpha**2 / self.Kv

    @property
    def cv(self) -> float:
        return self.kappa / self.storage

    @property
    def consolidation_time(self) -> float:
        return self.H**2 / self.cv

    @property
    def p0(self) -> float:
        return self.alpha * self.M * self.q / (self.Kv + self.alpha**2 * self.M)

    @property
    def tau(self) -> float:
        return self.alpha**2 * self.M / self.Kv


NOMINAL = Layer()
WEAK = replace(NOMINAL, M=5.0e6)  # tau = 1/2


def exact_pressure(layer: Layer, x: float, t: float) -> float:
    total = 0.0
    for m in range(100000):
        lam = (2 * m + 1) * math.pi / (2 * layer.H)
        decay = math.exp(-lam * lam * layer.cv * t)
        if decay < 1e-18:
            break
        total += 4 * layer.p0 / ((2 * m + 1) * math.pi) * math.sin(lam * x) * decay
    return total


def solve_tridiagonal(diag_value: float, off: float, rhs: list[float]) -> list[float]:
    """(diag) p_i + off (p_{i-1} + p_{i+1}) = rhs_i for i = 1..n, p_0 = 0, ghost p_{n+1} = p_{n-1}."""
    n = len(rhs)
    lower = [off] * n
    lower[-1] = 2 * off
    c, d = [0.0] * n, [0.0] * n
    c[0], d[0] = off / diag_value, rhs[0] / diag_value
    for i in range(1, n):
        denominator = diag_value - lower[i] * c[i - 1]
        c[i] = off / denominator if i < n - 1 else 0.0
        d[i] = (rhs[i] - lower[i] * d[i - 1]) / denominator
    out = [0.0] * n
    out[-1] = d[-1]
    for i in range(n - 2, -1, -1):
        out[i] = d[i] - c[i] * out[i + 1]
    return out


def flow_solve(layer: Layer, storage: float, dt: float, dx: float, rhs: list[float]) -> list[float]:
    """storage p - dt kappa p_xx = rhs on the interior nodes; returns p with p(0) = 0."""
    r = dt * layer.kappa / dx**2
    return [0.0, *solve_tridiagonal(storage + 2 * r, -r, rhs[1:])]


@dataclass
class Run:
    times: list[float]
    pressures: list[list[float]]
    strains: list[list[float]]
    sweeps: list[int]
    diverged: bool


def run(layer: Layer, times: list[float], scheme: str = "monolithic", cells: int = CELLS,
        stabilisation: float | None = None, one_way: bool = False, load: float | None = None) -> Run:
    """Apply the load at t = 0 (a step with dt = 0, so no flow: the undrained
    response), then march with the load held, from p = 0, eps = 0."""
    q = layer.q if load is None else load
    dx = layer.H / cells
    p = [0.0] * (cells + 1)
    eps = [0.0] * (cells + 1)
    a, Kv, M = layer.alpha, layer.Kv, layer.M
    L = a * a / Kv if stabilisation is None else stabilisation
    out = Run([0.0], [list(p)], [list(eps)], [], False)
    previous, applied = 0.0, 0.0
    for t in [0.0, *times]:
        dt = t - previous
        load_change, applied = q - applied, q
        if scheme == "monolithic":
            if one_way:  # the flow ignores the skeleton: storage 1/M, no load term
                new_p = flow_solve(layer, 1 / M, dt, dx, [pi / M for pi in p])
            else:
                new_p = flow_solve(layer, layer.storage, dt, dx, [layer.storage * pi + a * load_change / Kv for pi in p])
            new_eps = [(a * pi - q) / Kv for pi in new_p]
            sweeps = 1
        else:
            # Both splits start the sweeps from the new load and the old pressure.
            pk, ek = list(p), [(a * pi - q) / Kv for pi in p]
            sweeps = 0
            for sweeps in range(1, MAX_SWEEPS + 1):
                if scheme == "drained":
                    ek = [(a * pi - q) / Kv for pi in pk]
                    rhs = [pn / M - a * (e1 - e0) for pn, e1, e0 in zip(p, ek, eps)]
                    new = flow_solve(layer, 1 / M, dt, dx, rhs)
                else:  # fixed stress: flow first, with the stabilisation L
                    rhs = [pn / M - a * (e1 - e0) + L * pkk for pn, e1, e0, pkk in zip(p, ek, eps, pk)]
                    new = flow_solve(layer, 1 / M + L, dt, dx, rhs)
                    ek = [(a * pi - q) / Kv for pi in new]
                change = max(abs(u - v) for u, v in zip(new, pk))
                pk = new
                if not math.isfinite(change) or change > 1e6 * layer.p0:
                    out.diverged = True
                    break
                if change <= SWEEP_TOLERANCE * layer.p0:
                    break
            else:
                out.diverged = True
            new_p, new_eps = pk, [(a * pi - q) / Kv for pi in pk]
        p, eps, previous = new_p, new_eps, t
        out.times.append(t)
        out.pressures.append(list(p))
        out.strains.append(list(eps))
        out.sweeps.append(sweeps)
        if out.diverged:
            break
    return out


def settlement(layer: Layer, eps: list[float]) -> float:
    dx = layer.H / (len(eps) - 1)
    return -dx * (sum(eps) - 0.5 * (eps[0] + eps[-1]))


def energy_terms(layer: Layer, result: Run) -> tuple[float, float, float]:
    """Work of the load, stored energy at the end and Darcy dissipation, discretely."""
    dx = layer.H / (len(result.pressures[0]) - 1)

    def stored(p: list[float], e: list[float]) -> float:
        density = [0.5 * layer.Kv * ei**2 + 0.5 * pi**2 / layer.M for pi, ei in zip(p, e)]
        return dx * (sum(density) - 0.5 * (density[0] + density[-1]))

    work, dissipated = 0.0, 0.0
    for n in range(1, len(result.times)):
        dt = result.times[n] - result.times[n - 1]
        # The load rises from 0 to q at t = 0 without flow (elastic, half the
        # product), then stays at q.
        factor = 0.5 if n == 1 else 1.0
        work += factor * layer.q * (settlement(layer, result.strains[n]) - settlement(layer, result.strains[n - 1]))
        p = result.pressures[n]
        dissipated += dt * layer.kappa * sum(((p[i + 1] - p[i]) / dx) ** 2 * dx for i in range(len(p) - 1))
    return work, stored(result.pressures[-1], result.strains[-1]) - stored(result.pressures[0], result.strains[0]), dissipated


def uniform_times(end: float, steps: int) -> list[float]:
    return [end * k / steps for k in range(1, steps + 1)]


def pressure_error(layer: Layer, result: Run) -> float:
    dx = layer.H / (len(result.pressures[-1]) - 1)
    t = result.times[-1]
    return max(abs(pi - exact_pressure(layer, i * dx, t)) for i, pi in enumerate(result.pressures[-1])) / layer.p0


def discrete_mode_factor(layer: Layer, dt: float, cells: int = CELLS) -> float:
    """Predicted drained-split contraction for the smoothest discrete mode."""
    dx = layer.H / cells
    mu1 = 4 / dx**2 * math.sin(math.pi * dx / (4 * layer.H)) ** 2
    return layer.tau / (1 + layer.kappa * dt * mu1 * layer.M)


def sweep_radius(layer: Layer, dt: float, scheme: str, stabilisation: float | None = None,
                 cells: int = CELLS, iterations: int = 400) -> float:
    """Spectral radius of one sweep's error operator, by power iteration.

    Drained: (1/M - dt kappa D2) e' = -(alpha^2 / Kv) e.
    Fixed stress: (1/M + L - dt kappa D2) e' = (L - alpha^2 / Kv) e.
    """
    dx = layer.H / cells
    coupling = layer.alpha**2 / layer.Kv
    L = coupling if stabilisation is None else stabilisation
    error = [0.0] + [1.0] * cells
    radius = 0.0
    for _ in range(iterations):
        if scheme == "drained":
            new = flow_solve(layer, 1 / layer.M, dt, dx, [-coupling * e for e in error])
        else:
            new = flow_solve(layer, 1 / layer.M + L, dt, dx, [(L - coupling) * e for e in error])
        size = math.sqrt(sum(v * v for v in new))
        if size == 0.0:
            return 0.0
        radius = size / math.sqrt(sum(v * v for v in error))
        error = [v / size for v in new]
    return radius


def main() -> int:
    tc = NOMINAL.consolidation_time
    end = 0.2 * tc

    # Monolithic, first order in time; the first step applies the load.
    step_counts = (25, 50, 100, 200)
    errors = [pressure_error(NOMINAL, run(NOMINAL, uniform_times(end, n))) for n in step_counts]
    rates = [math.log2(a / b) for a, b in zip(errors, errors[1:])]

    # Fixed stress at tau = 5: one sweep per step, same answer as monolithic.
    times = uniform_times(end, 100)
    mono = run(NOMINAL, times)
    fixed = run(NOMINAL, times, "fixed-stress")
    fixed_gap = max(abs(a - b) for a, b in zip(mono.pressures[-1], fixed.pressures[-1])) / NOMINAL.p0
    fixed_sweeps = max(fixed.sweeps)

    # Drained split: contraction at tau = 1/2, divergence at tau = 5.
    weak_times = uniform_times(0.2 * WEAK.consolidation_time, 100)
    weak = run(WEAK, weak_times, "drained")
    weak_mono = run(WEAK, weak_times)
    weak_gap = max(abs(a - b) for a, b in zip(weak_mono.pressures[-1], weak.pressures[-1])) / WEAK.p0
    # The sweep error operator contracts at the rate of the smoothest mode:
    # tau at the loading step (dt = 0, no flow), tau / (1 + kappa dt mu_1 M) after it.
    contraction = {
        "drained-loading-step-tau-half": {"measured": sweep_radius(WEAK, 0.0, "drained"), "predicted": WEAK.tau},
        "drained-flow-step-tau-half": {"measured": sweep_radius(WEAK, weak_times[0], "drained"),
                                       "predicted": discrete_mode_factor(WEAK, weak_times[0])},
        "drained-flow-step-tau-5": {"measured": sweep_radius(NOMINAL, times[0], "drained"),
                                    "predicted": discrete_mode_factor(NOMINAL, times[0])},
    }
    fixed_radius = sweep_radius(NOMINAL, times[0], "fixed-stress")
    strong = run(NOMINAL, times, "drained")

    # Energy: work = stored + dissipated + numerical dissipation (>= 0, first order).
    energy = []
    for n in (50, 100, 200):
        work, stored, dissipated = energy_terms(NOMINAL, run(NOMINAL, uniform_times(tc, n)))
        energy.append({"steps": n, "work": work, "stored": stored, "dissipated": dissipated,
                       "numerical_dissipation": (work - stored - dissipated) / work})

    # Contracts.
    undrained = run(NOMINAL, [1e-6 * tc])
    undrained_gap = abs(undrained.pressures[-1][CELLS // 2] - NOMINAL.p0) / NOMINAL.p0
    drained = run(NOMINAL, uniform_times(3 * tc, 300))
    drained_gap = abs(settlement(NOMINAL, drained.strains[-1]) - NOMINAL.q * NOMINAL.H / NOMINAL.Kv) / (NOMINAL.q * NOMINAL.H / NOMINAL.Kv)
    zero = run(NOMINAL, uniform_times(end, 20), load=0.0)
    zero_max = max(abs(v) for row in zero.pressures for v in row)

    checks = [
        {"name": "monolithic-matches-series", "error": errors[-1], "passed": errors[-1] < 5e-3},
        {"name": "monolithic-first-order-in-time", "rates": rates, "passed": all(abs(r - 1) < 0.2 for r in rates[1:])},
        {"name": "fixed-stress-one-sweep-at-tau-5", "max_sweeps": fixed_sweeps, "gap_to_monolithic": fixed_gap,
         "passed": fixed_sweeps <= 2 and fixed_gap < 1e-9 and not fixed.diverged},
        {"name": "drained-split-converges-at-tau-half", "max_sweeps": max(weak.sweeps), "gap_to_monolithic": weak_gap,
         "passed": not weak.diverged and weak_gap < 1e-9},
        {"name": "drained-split-contraction-matches-theory", "contraction": contraction,
         "passed": all(abs(v["measured"] - v["predicted"]) < 1e-6 * v["predicted"] for v in contraction.values())},
        {"name": "fixed-stress-sweep-operator-is-zero-in-1d", "radius": fixed_radius, "passed": fixed_radius < 1e-12},
        {"name": "drained-split-diverges-at-tau-5", "diverged": strong.diverged, "passed": strong.diverged},
        {"name": "energy-balance-up-to-backward-euler-dissipation", "energy": energy,
         "passed": all(0 <= e["numerical_dissipation"] < 0.05 for e in energy)
         and energy[-1]["numerical_dissipation"] < 0.6 * energy[0]["numerical_dissipation"]},
    ]
    contracts = [
        {"name": "undrained-response", "relative_gap": undrained_gap, "passed": undrained_gap < 1e-3},
        {"name": "drained-limit", "relative_gap": drained_gap, "passed": drained_gap < 1e-3},
        {"name": "zero-input", "max_pressure": zero_max, "passed": zero_max == 0.0},
    ]

    no_stabilisation = run(NOMINAL, times, "fixed-stress", stabilisation=0.0)
    one_way = run(NOMINAL, uniform_times(end, 100), one_way=True)
    one_way_gap = abs(settlement(NOMINAL, one_way.strains[-1]) - settlement(NOMINAL, mono.strains[-1])) / settlement(NOMINAL, mono.strains[-1])
    mutations = [
        {"name": "fixed-stress-without-stabilisation", "diverged": no_stabilisation.diverged, "detected": no_stabilisation.diverged},
        {"name": "flow-ignores-skeleton", "settlement_gap": one_way_gap, "detected": one_way_gap > 0.1},
    ]

    passed = all(c["passed"] for c in checks) and all(c["passed"] for c in contracts) and all(m["detected"] for m in mutations)
    report = {
        "skill": "explain-multiphysics-coupling",
        "problem": {"H": NOMINAL.H, "Kv": NOMINAL.Kv, "M": NOMINAL.M, "alpha": NOMINAL.alpha, "kappa": NOMINAL.kappa,
                    "q": NOMINAL.q, "tau": NOMINAL.tau, "consolidation_time": tc, "p0": NOMINAL.p0},
        "convergence": [{"steps": n, "pressure_error": e} for n, e in zip(step_counts, errors)],
        "checks": checks,
        "contracts": contracts,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
