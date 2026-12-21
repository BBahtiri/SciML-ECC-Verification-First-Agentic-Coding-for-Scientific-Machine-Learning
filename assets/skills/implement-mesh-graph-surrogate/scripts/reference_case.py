"""Reference case for implement-mesh-graph-surrogate, in pure Python.

Problem: heat conduction u_t = kappa u_xx on 0 <= x <= 1 with insulated ends,
so the total heat is conserved and the energy (the integral of u^2) decays.
Exact solutions are cosine series. The data are exact solutions sampled at
the nodes of an irregular mesh, as a learned simulator would see them.

The surrogate is one message-passing step on the mesh graph, linear in its
parameters so it trains by least squares:

    u_i <- u_i + dt / V_i * sum over neighbours j of m(|x_j - x_i|) (u_j - u_i)
    m(h) = theta_1 / h + theta_2 + theta_3 h

with V_i the dual cell length of node i. The message depends on relative
positions only (translation invariance) and is antisymmetric (conservation).

Evidence reported:

* the learned message recovers kappa / h, and the one-step and rollout errors
  on the training mesh and on an unseen mesh;
* the stability gate: the amplification of the stiffest mode of the learned
  step on each mesh, and the largest stable time step, before any rollout;
* conservation of the total heat and decay of the energy over the rollout;
* translation invariance: shifting the mesh changes nothing;
* three seeded mistakes are caught: an absolute-position feature, the
  training time step kept on a refined mesh (beyond the stability limit),
  and a non-conservative update that divides by the mean cell length.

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

KAPPA = 1.0  # m^2/s, so times are in units of the diffusion time of the bar
NODES = 41
MODES = 6
DT = 2.0e-5  # s
TRAIN_STEPS, TRAJECTORIES = 40, 6
ROLLOUT_STEPS = 1500  # t = 0.03
SHIFT = 0.37  # m


@dataclass(frozen=True)
class Mesh:
    x: list[float]

    @property
    def volumes(self) -> list[float]:
        h = [b - a for a, b in zip(self.x, self.x[1:])]
        return [h[0] / 2] + [(a + b) / 2 for a, b in zip(h, h[1:])] + [h[-1] / 2]

    @property
    def edges(self) -> list[tuple[int, int]]:
        """Directed edges of the mesh graph: each element gives two."""
        out = []
        for i in range(len(self.x) - 1):
            out += [(i, i + 1), (i + 1, i)]
        return out


def irregular_mesh(nodes: int, seed: int, jitter: float = 0.5) -> Mesh:
    rng = random.Random(seed)
    n = nodes - 1
    x = [0.0] + [(i + jitter * (rng.random() - 0.5)) / n for i in range(1, n)] + [1.0]
    return Mesh(x)


def refine(mesh: Mesh, factor: int) -> Mesh:
    x = []
    for a, b in zip(mesh.x, mesh.x[1:]):
        x += [a + (b - a) * k / factor for k in range(factor)]
    return Mesh(x + [mesh.x[-1]])


def shifted(mesh: Mesh, offset: float) -> Mesh:
    return Mesh([v + offset for v in mesh.x])


def exact(coefficients: list[float], x: float, t: float, origin: float = 0.0) -> float:
    return sum(a * math.cos(k * math.pi * (x - origin)) * math.exp(-KAPPA * (k * math.pi) ** 2 * t)
               for k, a in enumerate(coefficients))


# --------------------------------------------------------------------------
# Message passing
# --------------------------------------------------------------------------


def features(mesh: Mesh, i: int, j: int, absolute: bool) -> list[float]:
    h = abs(mesh.x[j] - mesh.x[i])
    row = [1.0 / h, 1.0, h]
    if absolute:  # the receiver's absolute position: breaks translation invariance
        row.append(mesh.x[i])
    return row


def step(mesh: Mesh, theta: list[float], u: list[float], dt: float, absolute: bool = False,
         conservative: bool = True) -> list[float]:
    volumes = mesh.volumes
    mean_volume = sum(volumes) / len(volumes)
    out = list(u)
    for i, j in mesh.edges:
        message = sum(t * f for t, f in zip(theta, features(mesh, i, j, absolute)))
        out[i] += dt / (volumes[i] if conservative else mean_volume) * message * (u[j] - u[i])
    return out


def train(mesh: Mesh, absolute: bool = False, seed: int = 1) -> list[float]:
    """Least squares: V_i (u_i^(n+1) - u_i^n) / dt = sum_j m(h_ij) (u_j^n - u_i^n)."""
    rng = random.Random(seed)
    size = 4 if absolute else 3
    normal = [[0.0] * size for _ in range(size)]
    rhs = [0.0] * size
    volumes = mesh.volumes
    for _ in range(TRAJECTORIES):
        coefficients = [rng.uniform(-1, 1) / (1 + k) for k in range(MODES)]
        for n in range(TRAIN_STEPS):
            now = [exact(coefficients, x, n * DT) for x in mesh.x]
            later = [exact(coefficients, x, (n + 1) * DT) for x in mesh.x]
            rows = [[0.0] * size for _ in mesh.x]
            for i, j in mesh.edges:
                for k, f in enumerate(features(mesh, i, j, absolute)):
                    rows[i][k] += f * (now[j] - now[i])
            for i, row in enumerate(rows):
                target = volumes[i] * (later[i] - now[i]) / DT
                for a in range(size):
                    rhs[a] += row[a] * target
                    for b in range(size):
                        normal[a][b] += row[a] * row[b]
    return solve(normal, rhs)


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
# Gates and rollouts
# --------------------------------------------------------------------------


def operator_rate(mesh: Mesh, theta: list[float], iterations: int = 3000) -> float:
    """Largest eigenvalue of the learned generator V^-1 K (by power iteration on the step with dt = 1)."""
    rng = random.Random(3)
    v = [rng.uniform(-1, 1) for _ in mesh.x]
    mean = sum(v) / len(v)
    v = [a - mean for a in v]
    rate = 0.0
    for _ in range(iterations):
        w = [b - a for a, b in zip(step(mesh, theta, v, 1.0), v)]  # (V^-1 K) v, sign so that rate >= 0
        size = math.sqrt(sum(a * a for a in w))
        rate = size / math.sqrt(sum(a * a for a in v))
        v = [a / size for a in w]
    return rate


def rollout(mesh: Mesh, theta: list[float], coefficients: list[float], steps: int, dt: float,
            absolute: bool = False, conservative: bool = True, origin: float = 0.0) -> dict[str, float]:
    volumes = mesh.volumes
    u = [exact(coefficients, x, 0.0, origin) for x in mesh.x]
    heat0 = sum(v * a for v, a in zip(volumes, u))
    energy = [sum(v * a * a for v, a in zip(volumes, u))]
    scale = max(abs(a) for a in u)
    drift = 0.0
    for _ in range(steps):
        u = step(mesh, theta, u, dt, absolute, conservative)
        drift = max(drift, abs(sum(v * a for v, a in zip(volumes, u)) - heat0) / scale)
        energy.append(sum(v * a * a for v, a in zip(volumes, u)))
        if not math.isfinite(energy[-1]) or energy[-1] > 1e12 * energy[0]:
            break
    t = (len(energy) - 1) * dt
    error = max(abs(a - exact(coefficients, x, t, origin)) for a, x in zip(u, mesh.x)) / scale if math.isfinite(energy[-1]) else math.inf
    growth = max(b / a for a, b in zip(energy, energy[1:]) if a > 0)
    return {"time": t, "error": error, "heat_drift": drift, "largest_energy_ratio_per_step": growth,
            "final_energy_ratio": energy[-1] / energy[0]}


def one_step_error(mesh: Mesh, theta: list[float], coefficients: list[float]) -> float:
    u = [exact(coefficients, x, 0.0) for x in mesh.x]
    predicted = step(mesh, theta, u, DT)
    return max(abs(a - exact(coefficients, x, DT)) for a, x in zip(predicted, mesh.x)) / max(abs(a) for a in u)


def main() -> int:
    mesh = irregular_mesh(NODES, seed=11)
    unseen = irregular_mesh(NODES, seed=12)
    fine = refine(mesh, 4)
    theta = train(mesh)
    test_case = [0.3, 0.8, -0.5, 0.25, 0.1, -0.05]

    rates = {name: operator_rate(m, theta) for name, m in (("training", mesh), ("unseen", unseen), ("refined", fine))}
    limits = {name: 2.0 / rate for name, rate in rates.items()}
    # The constant mode is conserved (amplification 1); stability needs the
    # stiffest mode's amplification |1 - dt lambda_max| below one.
    radius = {name: abs(1 - DT * rate) for name, rate in rates.items()}

    trained = rollout(mesh, theta, test_case, ROLLOUT_STEPS, DT)
    transfer = rollout(unseen, theta, test_case, ROLLOUT_STEPS, DT)
    refined_ok = rollout(fine, theta, test_case, ROLLOUT_STEPS * 20, 0.5 * limits["refined"])
    moved = shifted(mesh, SHIFT)
    base_step = step(mesh, theta, [exact(test_case, x, 0.0) for x in mesh.x], DT)
    moved_step = step(moved, theta, [exact(test_case, x, 0.0, SHIFT) for x in moved.x], DT)
    translation_gap = max(abs(a - b) for a, b in zip(base_step, moved_step))

    checks = [
        {"name": "message-recovers-diffusion", "theta": theta,
         "passed": abs(theta[0] - KAPPA) < 0.05 * KAPPA},
        {"name": "one-step-error", "error": one_step_error(mesh, theta, test_case),
         "passed": one_step_error(mesh, theta, test_case) < 1e-3},
        {"name": "stability-gate-before-rollout", "largest_stable_dt": limits, "stiffest_mode_amplification_at_training_dt": radius,
         "passed": radius["training"] < 1 and radius["unseen"] < 1},
        {"name": "rollout-on-training-mesh", **trained, "passed": trained["error"] < 0.02},
        {"name": "rollout-on-unseen-mesh", **transfer, "passed": transfer["error"] < 0.02},
        {"name": "rollout-on-refined-mesh-within-limit", **refined_ok, "passed": refined_ok["error"] < 0.02},
        {"name": "heat-conserved", "drift": max(trained["heat_drift"], transfer["heat_drift"], refined_ok["heat_drift"]),
         "passed": max(trained["heat_drift"], transfer["heat_drift"], refined_ok["heat_drift"]) < 1e-12},
        {"name": "energy-decays", "passed": max(trained["largest_energy_ratio_per_step"],
                                                transfer["largest_energy_ratio_per_step"],
                                                refined_ok["largest_energy_ratio_per_step"]) <= 1 + 1e-12},
        {"name": "translation-invariant", "gap": translation_gap, "passed": translation_gap < 1e-10},
    ]

    absolute_theta = train(mesh, absolute=True)
    absolute_base = step(mesh, absolute_theta, [exact(test_case, x, 0.0) for x in mesh.x], DT, absolute=True)
    absolute_moved = step(moved, absolute_theta, [exact(test_case, x, 0.0, SHIFT) for x in moved.x], DT, absolute=True)
    absolute_gap = max(abs(a - b) for a, b in zip(absolute_base, absolute_moved))
    cfl = rollout(fine, theta, test_case, ROLLOUT_STEPS, DT)
    leaky = rollout(mesh, theta, test_case, ROLLOUT_STEPS, DT, conservative=False)
    mutations = [
        {"name": "absolute-position-feature", "theta": absolute_theta, "gap": absolute_gap, "detected": absolute_gap > 1e-10},
        {"name": "training-time-step-on-refined-mesh", "dt": DT, "largest_stable_dt": limits["refined"],
         "stiffest_mode_amplification": radius["refined"], "final_energy_ratio": cfl["final_energy_ratio"],
         "detected": radius["refined"] > 1 and (cfl["final_energy_ratio"] > 1 or not math.isfinite(cfl["final_energy_ratio"]))},
        {"name": "update-divides-by-mean-cell-length", "heat_drift": leaky["heat_drift"], "detected": leaky["heat_drift"] > 1e-6},
    ]

    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    report = {
        "skill": "implement-mesh-graph-surrogate",
        "problem": {"kappa": KAPPA, "nodes": NODES, "refined_nodes": len(fine.x), "dt": DT, "rollout_steps": ROLLOUT_STEPS},
        "checks": checks,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2, default=str))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
