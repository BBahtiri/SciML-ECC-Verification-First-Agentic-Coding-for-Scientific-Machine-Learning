"""Reference case for implement-coupled-surrogate, in pure Python.

Problem: a thermo-elastic bilayer, 0 <= x <= L with an interface at x = a,
heated by a uniform source s with both ends at the reference temperature and
clamped (the bilayer of audit-multiphysics-coupling). Temperature T is in K
above the reference, displacement u in m; T is a few hundred kelvin while u
is a few millimetres. Snapshots vary the source s, the conductivity k2, the
modulus E2 and the expansion alpha2.

The surrogate is a reduced basis (POD) with shared coefficients: one latent
vector decodes into both fields, the linear analogue of one network with two
output heads. Its projection error onto the latent space is a lower bound on
the error of any surrogate that decodes from it, so the case isolates what the
loss sees.

Evidence reported:

* field share of the loss: unscaled, the displacement is about 3e-12 of the
  loss and gets no capacity; scaled by each field's spread, both fields
  share it equally;
* per-field errors on held-out snapshots: unscaled, the displacement error is
  60 times the scaled one; scaled, both stay below 0.5%;
* a coupling term in the loss (the stress must be the same in every cell),
  made dimensionless with the stress spread, trades data fit for
  equilibrium: the coupled residual falls as its weight grows while the
  field errors grow;
* hard coupling (temperature modes, then the discrete mechanics for each
  case's parameters) satisfies the coupled equilibrium to round-off;
* three seeded mistakes are caught: an unscaled multi-field loss, a coupling
  term left in pascals (it outweighs the data and the field errors grow more
  than fivefold), and a sign error in the thermal strain of the hard
  coupling.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import json
import math
import random
import sys
from dataclasses import dataclass
from typing import Any

L, A = 1.0, 0.4  # m
NOMINAL = {"s": 1.0e4, "k1": 50.0, "k2": 5.0, "E1": 2.0e11, "E2": 7.0e10, "alpha1": 1.2e-5, "alpha2": 2.3e-5}
RANGES = {"s": (5.0e3, 2.0e4), "k2": (2.0, 20.0), "E2": (3.0e10, 1.5e11), "alpha2": (1.0e-5, 3.0e-5)}
NODES = 41
GRID = [L * i / (NODES - 1) for i in range(NODES)]
INTERFACE = round(A / L * (NODES - 1))  # a is a grid node, so every cell lies in one layer
TRAIN, TEST = 80, 40
RANKS = (3, 4, 5)
RANK = 5  # the comparisons below; the stacked snapshots span about six directions
PENALTIES = (1.0, 10.0, 100.0)

# Characteristic values from the nominal parameters. For the clamped bar the
# naive displacement scale alpha T L is far too large; the scales used are the
# spreads of the training data, and these are reported beside them.
T_NAIVE = NOMINAL["s"] * L**2 / NOMINAL["k1"]  # K
U_NAIVE = NOMINAL["alpha1"] * T_NAIVE * L  # m


# --------------------------------------------------------------------------
# Exact bilayer solution
# --------------------------------------------------------------------------


def layer(x: float) -> int:
    return 1 if x <= A else 2


def temperature_profile(p: dict[str, float]) -> list[float]:
    s, k1, k2 = p["s"], p["k1"], p["k2"]
    flux = s * (A * A / (2 * k1) + (L * L - A * A) / (2 * k2)) / (A / k1 + (L - A) / k2)
    ta = (flux * A - s * A * A / 2) / k1
    return [(flux * x - s * x * x / 2) / k1 if x <= A else ta + (flux * (x - A) - s * (x * x - A * A) / 2) / k2 for x in GRID]


def mechanics(p: dict[str, float], temperature: list[float], sign: float = 1.0) -> list[float]:
    """Clamped bar, sigma = E (u' - alpha T) uniform; trapezoid in x, exact for the discrete stress below."""
    h = GRID[1] - GRID[0]
    modulus = [p["E1"] if layer(0.5 * (GRID[i] + GRID[i + 1])) == 1 else p["E2"] for i in range(NODES - 1)]
    expansion = [p["alpha1"] if layer(0.5 * (GRID[i] + GRID[i + 1])) == 1 else p["alpha2"] for i in range(NODES - 1)]
    thermal = [sign * expansion[i] * 0.5 * (temperature[i] + temperature[i + 1]) * h for i in range(NODES - 1)]
    sigma = -sum(thermal) / sum(h / e for e in modulus)
    u = [0.0]
    for i in range(NODES - 1):
        u.append(u[-1] + sigma * h / modulus[i] + thermal[i])
    return u


def snapshot(p: dict[str, float]) -> tuple[list[float], list[float]]:
    """Exact temperature at the nodes and the displacement of the discrete mechanics, as a solver would give."""
    temperature = temperature_profile(p)
    return temperature, mechanics(p, temperature)


def cell_stress(p: dict[str, float], temperature: list[float], u: list[float]) -> list[float]:
    h = GRID[1] - GRID[0]
    out = []
    for i in range(NODES - 1):
        one = layer(0.5 * (GRID[i] + GRID[i + 1])) == 1
        e, a = (p["E1"], p["alpha1"]) if one else (p["E2"], p["alpha2"])
        out.append(e * ((u[i + 1] - u[i]) / h - a * 0.5 * (temperature[i] + temperature[i + 1])))
    return out


def coupled_residual(p: dict[str, float], temperature: list[float], u: list[float], stress_scale: float) -> float:
    """Equilibrium: the stress is the same in every cell. Largest deviation over the stress scale."""
    sigma = cell_stress(p, temperature, u)
    mean = sum(sigma) / len(sigma)
    return max(abs(v - mean) for v in sigma) / stress_scale


def stress_differences(p: dict[str, float], vector: list[float]) -> list[float]:
    """sigma_(i+1) - sigma_i, linear in the stacked physical vector [T; u]."""
    sigma = cell_stress(p, vector[:NODES], vector[NODES:])
    return [b - a for a, b in zip(sigma, sigma[1:])]


# --------------------------------------------------------------------------
# Linear algebra
# --------------------------------------------------------------------------


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def jacobi_eigen(matrix: list[list[float]], sweeps: int = 60) -> tuple[list[float], list[list[float]]]:
    """Eigenvalues and eigenvectors (columns) of a symmetric matrix."""
    n = len(matrix)
    a = [row[:] for row in matrix]
    v = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _ in range(sweeps):
        off = sum(a[i][j] ** 2 for i in range(n) for j in range(i + 1, n))
        if off <= 1e-30 * sum(a[i][i] ** 2 for i in range(n)):
            break
        for i in range(n):
            for j in range(i + 1, n):
                if abs(a[i][j]) < 1e-300:
                    continue
                theta = (a[j][j] - a[i][i]) / (2 * a[i][j])
                t = math.copysign(1.0, theta) / (abs(theta) + math.sqrt(theta * theta + 1))
                c = 1 / math.sqrt(t * t + 1)
                s = t * c
                for k in range(n):
                    aki, akj = a[k][i], a[k][j]
                    a[k][i], a[k][j] = c * aki - s * akj, s * aki + c * akj
                for k in range(n):
                    aik, ajk = a[i][k], a[j][k]
                    a[i][k], a[j][k] = c * aik - s * ajk, s * aik + c * ajk
                for k in range(n):
                    vki, vkj = v[k][i], v[k][j]
                    v[k][i], v[k][j] = c * vki - s * vkj, s * vki + c * vkj
    return [a[i][i] for i in range(n)], v


def pod_modes(vectors: list[list[float]], rank: int) -> list[list[float]]:
    """Orthonormal modes of the snapshot set, by the method of snapshots."""
    gram = [[dot(a, b) for b in vectors] for a in vectors]
    values, vecs = jacobi_eigen(gram)
    order = sorted(range(len(values)), key=lambda k: -values[k])
    largest = values[order[0]]
    modes: list[list[float]] = []
    for k in order:
        if len(modes) == rank or values[k] <= 1e-20 * largest:
            break  # the snapshots span fewer directions than asked for
        mode = [sum(vecs[j][k] * vectors[j][i] for j in range(len(vectors))) for i in range(len(vectors[0]))]
        for other in modes:  # re-orthogonalise against round-off
            overlap = dot(mode, other)
            mode = [m - overlap * o for m, o in zip(mode, other)]
        norm = math.sqrt(dot(mode, mode))
        modes.append([m / norm for m in mode])
    return modes


def solve(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    n = len(rhs)
    a = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(col + 1, n):
            f = a[r][col] / a[col][col]
            for c in range(col, n + 1):
                a[r][c] -= f * a[col][c]
    out = [0.0] * n
    for r in range(n - 1, -1, -1):
        out[r] = (a[r][n] - sum(a[r][c] * out[c] for c in range(r + 1, n))) / a[r][r]
    return out


# --------------------------------------------------------------------------
# Surrogates
# --------------------------------------------------------------------------

Data = list[tuple[dict[str, float], list[float], list[float]]]


@dataclass(frozen=True)
class Scales:
    T: float  # K
    u: float  # m
    sigma: float  # Pa, for the coupling term


UNSCALED = Scales(1.0, 1.0, 1.0)


def spread_scales(train: Data) -> Scales:
    """Root mean square of each field (and of the stress) over the training snapshots."""
    def rms(rows: list[list[float]]) -> float:
        return math.sqrt(sum(v * v for row in rows for v in row) / sum(len(row) for row in rows))

    return Scales(rms([t for _, t, _ in train]), rms([u for _, _, u in train]),
                  rms([cell_stress(p, t, u) for p, t, u in train]))


def sample(rng: random.Random) -> dict[str, float]:
    return {**NOMINAL, **{k: rng.uniform(lo, hi) for k, (lo, hi) in RANGES.items()}}


def stack(temperature: list[float], u: list[float], scales: Scales) -> list[float]:
    return [t / scales.T for t in temperature] + [v / scales.u for v in u]


def unstack(vector: list[float], scales: Scales) -> tuple[list[float], list[float]]:
    return [v * scales.T for v in vector[:NODES]], [v * scales.u for v in vector[NODES:]]


def field_error(approx: list[float], exact: list[float]) -> float:
    return max(abs(a - b) for a, b in zip(approx, exact)) / max(abs(b) for b in exact)


def loss_share(vectors: list[list[float]]) -> dict[str, float]:
    t = sum(dot(v[:NODES], v[:NODES]) for v in vectors)
    u = sum(dot(v[NODES:], v[NODES:]) for v in vectors)
    return {"T": t / (t + u), "u": u / (t + u)}


def project(modes: list[list[float]], vector: list[float], scales: Scales, penalty: float = 0.0,
            params: dict[str, float] | None = None, stress_unit: float | None = None) -> list[float]:
    """argmin ||z - Phi c||^2 + penalty ||R(Phi c) / stress_unit||^2, R the stress differences of the decoded fields."""
    rank = len(modes)
    rhs = [dot(m, vector) for m in modes]
    matrix = [[1.0 if i == j else 0.0 for j in range(rank)] for i in range(rank)]
    if penalty:
        unit = scales.sigma if stress_unit is None else stress_unit
        columns = []
        for m in modes:
            temperature, u = unstack(m, scales)
            columns.append([r / unit for r in stress_differences(params, temperature + u)])
        for i in range(rank):
            for j in range(rank):
                matrix[i][j] += penalty * dot(columns[i], columns[j])
    coefficients = solve(matrix, rhs)
    return [sum(c * m[i] for c, m in zip(coefficients, modes)) for i in range(len(vector))]


def evaluate(name: str, train: Data, test: Data, rank: int, scales: Scales, stress_scale: float,
             penalty: float = 0.0, stress_unit: float | None = None) -> dict[str, Any]:
    modes = pod_modes([stack(t, u, scales) for _, t, u in train], rank)
    worst = {"T": 0.0, "u": 0.0, "coupled_residual": 0.0}
    for p, t, u in test:
        t_hat, u_hat = unstack(project(modes, stack(t, u, scales), scales, penalty, p, stress_unit), scales)
        worst["T"] = max(worst["T"], field_error(t_hat, t))
        worst["u"] = max(worst["u"], field_error(u_hat, u))
        worst["coupled_residual"] = max(worst["coupled_residual"], coupled_residual(p, t_hat, u_hat, stress_scale))
    return {"variant": name, "rank": rank, "penalty": penalty, **worst}


def evaluate_hard(train: Data, test: Data, rank: int, scales: Scales, sign: float = 1.0) -> dict[str, Any]:
    """Temperature modes only; the displacement from the discrete mechanics for each case's parameters."""
    modes = pod_modes([[v / scales.T for v in t] for _, t, _ in train], rank)
    temperature_only = Scales(scales.T, 1.0, scales.sigma)
    worst = {"T": 0.0, "u": 0.0, "coupled_residual": 0.0}
    for p, t, u in test:
        t_hat = [v * scales.T for v in project(modes, [v / scales.T for v in t], temperature_only)]
        u_hat = mechanics(p, t_hat, sign)
        worst["T"] = max(worst["T"], field_error(t_hat, t))
        worst["u"] = max(worst["u"], field_error(u_hat, u))
        worst["coupled_residual"] = max(worst["coupled_residual"], coupled_residual(p, t_hat, u_hat, scales.sigma))
    name = "temperature-modes-plus-exact-mechanics" if sign > 0 else "hard-coupling-sign-error"
    return {"variant": name, "rank": rank, "penalty": 0.0, **worst}


def main() -> int:
    rng = random.Random(7)
    data: Data = []
    for _ in range(TRAIN + TEST):
        p = sample(rng)
        t, u = snapshot(p)
        data.append((p, t, u))
    train, test = data[:TRAIN], data[TRAIN:]
    scales = spread_scales(train)
    floor = max(coupled_residual(p, t, u, scales.sigma) for p, t, u in test)

    shares = {"unscaled": loss_share([stack(t, u, UNSCALED) for _, t, u in train]),
              "scaled": loss_share([stack(t, u, scales) for _, t, u in train])}
    results = []
    for rank in RANKS:
        results.append(evaluate("stacked-unscaled", train, test, rank, UNSCALED, scales.sigma))
        results.append(evaluate("stacked-scaled", train, test, rank, scales, scales.sigma))
        for penalty in PENALTIES:
            results.append(evaluate("stacked-scaled-with-coupling-term", train, test, rank, scales, scales.sigma, penalty))
        results.append(evaluate_hard(train, test, rank, scales))
    by = {(r["variant"], r["rank"], r["penalty"]): r for r in results}

    unscaled = by[("stacked-unscaled", RANK, 0.0)]
    scaled = by[("stacked-scaled", RANK, 0.0)]
    coupled = [by[("stacked-scaled-with-coupling-term", RANK, w)] for w in PENALTIES]
    hard = by[("temperature-modes-plus-exact-mechanics", RANK, 0.0)]
    pascals = evaluate("coupling-term-in-pascals", train, test, RANK, scales, scales.sigma, 1.0, stress_unit=1.0)
    sign_error = evaluate_hard(train, test, RANK, scales, sign=-1.0)

    residuals = [scaled["coupled_residual"]] + [c["coupled_residual"] for c in coupled]
    checks = [
        {"name": "unscaled-loss-hides-displacement", "u_share_unscaled": shares["unscaled"]["u"],
         "u_share_scaled": shares["scaled"]["u"],
         "passed": shares["unscaled"]["u"] < 1e-8 and 0.2 < shares["scaled"]["u"] < 0.8},
        {"name": "scaling-balances-field-errors", "rank": RANK, "unscaled": {k: unscaled[k] for k in ("T", "u")},
         "scaled": {k: scaled[k] for k in ("T", "u")},
         "passed": max(scaled["T"], scaled["u"]) < 0.01 and unscaled["u"] > 10 * max(scaled["T"], scaled["u"])},
        {"name": "coupling-term-trades-fit-for-equilibrium", "penalties": [0.0, *PENALTIES], "coupled_residual": residuals,
         "field_errors": [{"T": c["T"], "u": c["u"]} for c in [scaled, *coupled]],
         "passed": all(b < a for a, b in zip(residuals, residuals[1:])) and residuals[-1] < 0.5 * residuals[0]},
        {"name": "hard-coupling-satisfies-equilibrium", "rank": RANK, "coupled_residual": hard["coupled_residual"],
         "T": hard["T"], "u": hard["u"], "exact_snapshot_residual": floor,
         "passed": hard["coupled_residual"] < 1e-12 and hard["u"] < 0.01},
    ]
    mutations = [
        {"name": "unscaled-multi-field-loss", "u_error": unscaled["u"], "detected": unscaled["u"] > 0.1},
        {"name": "coupling-term-in-pascals", "T_error": pascals["T"], "u_error": pascals["u"],
         "detected": max(pascals["T"], pascals["u"]) > 5 * max(scaled["T"], scaled["u"])},
        {"name": "hard-coupling-sign-error", "u_error": sign_error["u"], "coupled_residual": sign_error["coupled_residual"],
         "detected": sign_error["u"] > 0.5 and sign_error["coupled_residual"] > 1e-3},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    report = {
        "skill": "implement-coupled-surrogate",
        "scales": {"T_K": scales.T, "u_m": scales.u, "sigma_Pa": scales.sigma, "naive_T_K": T_NAIVE, "naive_u_m": U_NAIVE},
        "snapshots": {"train": TRAIN, "test": TEST, "nodes_per_field": NODES},
        "loss_share": shares,
        "results": results,
        "checks": checks,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
