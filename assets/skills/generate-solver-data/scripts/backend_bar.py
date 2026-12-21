"""Pure-Python reference backend: the elastic bar with linear finite elements.

-(EA u')' = q on (0, L), u(0) = 0, EA u'(L) = P, solved on ``elements``
uniform linear elements with the Thomas algorithm. Runs anywhere, so sweeps,
splits and provenance can be tested without a solver installed.

Outputs: nodal displacements, tip displacement, reaction at the clamp and
strain energy (which converges at second order, unlike the nodally exact
displacements).
"""

from __future__ import annotations

from typing import Any

NAME = "bar-1d"
VERSION = "1.0.0"
REQUIRED = ("L", "EA", "q", "P")


def solve(parameters: dict[str, float], elements: int, mms: bool = False) -> dict[str, Any]:
    if mms:
        raise ValueError("bar-1d has no manufactured mode; compare with exact() instead")
    missing = [name for name in REQUIRED if name not in parameters]
    if missing:
        raise KeyError(f"bar-1d needs parameters {missing}")
    L, EA, q, P = (float(parameters[name]) for name in REQUIRED)
    h = L / elements
    n = elements  # unknowns at nodes 1..elements; node 0 is clamped
    k = EA / h
    diag = [2.0 * k] * (n - 1) + [k]
    off = [-k] * (n - 1)
    load = [q * h] * (n - 1) + [q * h / 2.0 + P]
    # Thomas algorithm for the symmetric tridiagonal system.
    c_prime, d_prime = [0.0] * n, [0.0] * n
    c_prime[0] = off[0] / diag[0] if n > 1 else 0.0
    d_prime[0] = load[0] / diag[0]
    for i in range(1, n):
        denominator = diag[i] - off[i - 1] * c_prime[i - 1]
        c_prime[i] = off[i] / denominator if i < n - 1 else 0.0
        d_prime[i] = (load[i] - off[i - 1] * d_prime[i - 1]) / denominator
    u = [0.0] * n
    u[-1] = d_prime[-1]
    for i in range(n - 2, -1, -1):
        u[i] = d_prime[i] - c_prime[i] * u[i + 1]
    nodal = [0.0] + u
    reaction = k * (nodal[1] - nodal[0]) + q * h / 2.0  # support force from the first row
    energy = sum(0.5 * EA * ((nodal[i + 1] - nodal[i]) / h) ** 2 * h for i in range(elements))
    return {
        "x": [i * h for i in range(elements + 1)],
        "u": nodal,
        "tip_displacement": nodal[-1],
        "reaction": reaction,
        "strain_energy": energy,
    }


def exact(parameters: dict[str, float]) -> dict[str, float]:
    L, EA, q, P = (float(parameters[name]) for name in REQUIRED)
    energy = (q * q * L**3 / 3.0 + q * P * L**2 + P * P * L) / (2.0 * EA)
    return {"tip_displacement": (q * L * L / 2.0 + P * L) / EA, "reaction": q * L + P, "strain_energy": energy}
