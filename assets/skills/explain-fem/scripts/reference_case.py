"""Reference case for explain-fem: an elastic bar solved with linear elements.

Problem: -(EA u')' = q on (0, L), u(0) = 0, EA u'(L) = P.
Exact solution: u(x) = (q L x - q x^2 / 2 + P x) / EA.

The script solves the bar on 4, 8, 16 and 32 elements in pure Python, then
reports the evidence an explainer needs:

* nodal values match the exact solution (linear elements are nodally exact
  for this one-dimensional problem);
* the energy-norm error falls at rate 1 and the L2 error at rate 2;
* the physics contracts of the example spec hold on the computed field;
* two seeded mistakes (a dropped end force, element lengths taken with the
  wrong node order) are caught.

Usage:
    python reference_case.py [--spec SPEC.json]

With --spec, L, EA, q and P are read from the spec parameters. Prints a JSON
report and exits 0 only when every check passes.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULTS = {"L": 2.0, "EA": 2.1e7, "q": 1000.0, "P": 5000.0}
MESHES = (4, 8, 16, 32)
GAUSS_3 = (
    (-math.sqrt(3.0 / 5.0), 5.0 / 9.0),
    (0.0, 8.0 / 9.0),
    (math.sqrt(3.0 / 5.0), 5.0 / 9.0),
)


@dataclass(frozen=True)
class Bar:
    L: float
    EA: float
    q: float
    P: float

    def exact(self, x: float) -> float:
        return (self.q * self.L * x - self.q * x * x / 2.0 + self.P * x) / self.EA

    def exact_strain(self, x: float) -> float:
        return (self.q * self.L - self.q * x + self.P) / self.EA


@dataclass(frozen=True)
class Solution:
    nodes: list[float]
    u: list[float]
    reaction: float


def solve_tridiagonal(lower: list[float], diag: list[float], upper: list[float], rhs: list[float]) -> list[float]:
    """Thomas algorithm for a symmetric positive definite tridiagonal system."""
    n = len(diag)
    c, d = [0.0] * n, [0.0] * n
    c[0], d[0] = upper[0] / diag[0] if n > 1 else 0.0, rhs[0] / diag[0]
    for i in range(1, n):
        denom = diag[i] - lower[i] * c[i - 1]
        c[i] = upper[i] / denom if i < n - 1 else 0.0
        d[i] = (rhs[i] - lower[i] * d[i - 1]) / denom
    x = [0.0] * n
    x[-1] = d[-1]
    for i in range(n - 2, -1, -1):
        x[i] = d[i] - c[i] * x[i + 1]
    return x


def solve(bar: Bar, elements: int, *, drop_end_force: bool = False, reversed_lengths: bool = False) -> Solution:
    nodes = [bar.L * i / elements for i in range(elements + 1)]
    size = elements + 1
    diag, off = [0.0] * size, [0.0] * size  # off[i] couples node i and i + 1
    load = [0.0] * size
    for e in range(elements):
        length = nodes[e] - nodes[e + 1] if reversed_lengths else nodes[e + 1] - nodes[e]
        k = bar.EA / length
        diag[e] += k
        diag[e + 1] += k
        off[e] -= k
        load[e] += bar.q * length / 2.0
        load[e + 1] += bar.q * length / 2.0
    if not drop_end_force:
        load[-1] += bar.P
    # Dirichlet u(0) = 0: eliminate node 0.
    lower = [0.0] + off[1 : size - 1]
    upper = off[1 : size - 1] + [0.0]
    free = solve_tridiagonal(lower, diag[1:], upper, load[1:])
    u = [0.0, *free]
    reaction = -(diag[0] * u[0] + off[0] * u[1] - load[0])
    return Solution(nodes, u, reaction)


def errors(bar: Bar, solution: Solution) -> tuple[float, float, float]:
    """Max nodal error, energy-norm error and L2 error, by 3-point Gauss quadrature."""
    nodal = max(abs(ui - bar.exact(xi)) for xi, ui in zip(solution.nodes, solution.u))
    energy, l2 = 0.0, 0.0
    for e in range(len(solution.nodes) - 1):
        xa, xb = solution.nodes[e], solution.nodes[e + 1]
        ua, ub = solution.u[e], solution.u[e + 1]
        length = xb - xa
        strain_h = (ub - ua) / length
        for point, weight in GAUSS_3:
            s = (point + 1.0) / 2.0
            xg = xa + s * length
            u_h = ua + s * (ub - ua)
            energy += weight * length / 2.0 * bar.EA * (strain_h - bar.exact_strain(xg)) ** 2
            l2 += weight * length / 2.0 * (u_h - bar.exact(xg)) ** 2
    return nodal, math.sqrt(energy), math.sqrt(l2)


def rates(values: list[float]) -> list[float]:
    return [math.log2(a / b) for a, b in zip(values, values[1:])]


def contracts(bar: Bar, elements: int) -> list[dict[str, object]]:
    """The contracts of references/example-axial-bar.json, checked on computed fields."""
    base = solve(bar, elements)
    scale = max(abs(value) for value in base.u)
    only_q = solve(Bar(bar.L, bar.EA, bar.q, 0.0), elements)
    only_p = solve(Bar(bar.L, bar.EA, 0.0, bar.P), elements)
    unloaded = solve(Bar(bar.L, bar.EA, 0.0, 0.0), elements)
    doubled = solve(Bar(bar.L, bar.EA, 2.0 * bar.q, 2.0 * bar.P), elements)
    total_load = bar.q * bar.L + bar.P
    results = {
        "fixed-end-holds": (abs(base.u[0]), 1e-10),
        "global-equilibrium": (abs(base.reaction - total_load) / total_load, 1e-8),
        "load-superposition": (
            max(abs(a - b - c) for a, b, c in zip(base.u, only_q.u, only_p.u)) / scale,
            1e-10,
        ),
        "no-load-no-displacement": (max(abs(value) for value in unloaded.u), 1e-12),
        "load-scaling": (max(abs(a - 2.0 * b) for a, b in zip(doubled.u, base.u)) / (2.0 * scale), 1e-10),
    }
    return [
        {"id": name, "metric": value, "tolerance": tolerance, "passed": value <= tolerance}
        for name, (value, tolerance) in results.items()
    ]


def load_bar(spec_path: Path | None) -> Bar:
    values = dict(DEFAULTS)
    if spec_path is not None:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        for parameter in spec.get("parameters", []):
            if parameter["name"] in values:
                values[parameter["name"]] = float(parameter["value"])
    return Bar(**values)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="explain-fem reference case")
    parser.add_argument("--spec", type=Path)
    args = parser.parse_args(argv)
    bar = load_bar(args.spec)
    tip = bar.exact(bar.L)

    table = []
    for elements in MESHES:
        nodal, energy, l2 = errors(bar, solve(bar, elements))
        table.append({"elements": elements, "nodal_error": nodal, "energy_error": energy, "l2_error": l2})
    energy_rates = rates([row["energy_error"] for row in table])
    l2_rates = rates([row["l2_error"] for row in table])

    checks = [
        {
            "name": "nodal-exactness",
            "passed": max(row["nodal_error"] for row in table) <= 1e-10 * abs(tip),
        },
        {"name": "energy-error-rate-1", "passed": all(abs(rate - 1.0) <= 0.1 for rate in energy_rates)},
        {"name": "l2-error-rate-2", "passed": all(abs(rate - 2.0) <= 0.1 for rate in l2_rates)},
    ]
    contract_results = contracts(bar, MESHES[-1])

    dropped = solve(bar, MESHES[-1], drop_end_force=True)
    reversed_mesh = solve(bar, MESHES[-1], reversed_lengths=True)
    total_load = bar.q * bar.L + bar.P
    mutations = [
        {
            "name": "dropped-end-force",
            "detected": abs(dropped.reaction - total_load) / total_load > 1e-8,
        },
        {
            "name": "reversed-element-lengths",
            "detected": abs(reversed_mesh.u[-1] - tip) > 1e-6 * abs(tip),
        },
    ]

    passed = (
        all(c["passed"] for c in checks)
        and all(c["passed"] for c in contract_results)
        and all(m["detected"] for m in mutations)
    )
    report = {
        "skill": "explain-fem",
        "problem": {"L": bar.L, "EA": bar.EA, "q": bar.q, "P": bar.P, "exact_tip_displacement": tip},
        "convergence": table,
        "energy_rates": energy_rates,
        "l2_rates": l2_rates,
        "checks": checks,
        "contracts": contract_results,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
