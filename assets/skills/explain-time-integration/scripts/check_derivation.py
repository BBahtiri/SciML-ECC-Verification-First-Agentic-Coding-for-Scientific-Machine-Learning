"""Symbolic checks for every step of the explain-time-integration derivation.

Model problem: the undamped oscillator u'' + omega^2 u = 0, the test equation
for structural dynamics. With Omega = omega dt, each scheme becomes a fixed
amplification matrix that maps (u_n, v_n) to (u_{n+1}, v_{n+1}).

Each check reproduces one step of the explainer with SymPy. Each mutation
reproduces a common mistake and must be detected.

Usage:
    python check_derivation.py

Prints a JSON report and exits 0 only if every check passes and every
mutation is detected.
"""

from __future__ import annotations

import json
import sys

import sympy as sp

t, h = sp.symbols("t h", real=True)
omega, dt, Omega = sp.symbols("omega dt Omega", positive=True)
SAMPLE_OMEGAS = (sp.Rational(1, 10), 1, sp.Rational(5, 2), 10, 100)


def newmark_amplification(
    beta: sp.Expr, gamma: sp.Expr, displacement_factor: sp.Expr = sp.Rational(1, 2)
) -> sp.Matrix:
    """Amplification matrix of Newmark's method for u'' = -omega^2 u.

    u1 = u0 + dt v0 + dt^2 [(1/2 - beta) a0 + beta a1]
    v1 = v0 + dt [(1 - gamma) a0 + gamma a1],  a = -omega^2 u.
    """
    u0, v0, u1, v1 = sp.symbols("u0 v0 u1 v1", real=True)
    a0, a1 = -(omega**2) * u0, -(omega**2) * u1
    equations = [
        sp.Eq(u1, u0 + dt * v0 + dt**2 * ((displacement_factor - beta) * a0 + beta * a1)),
        sp.Eq(v1, v0 + dt * ((1 - gamma) * a0 + gamma * a1)),
    ]
    solution = sp.solve(equations, [u1, v1], dict=True)[0]
    return sp.Matrix(
        [
            [sp.diff(solution[u1], u0), sp.diff(solution[u1], v0)],
            [sp.diff(solution[v1], u0), sp.diff(solution[v1], v0)],
        ]
    )


def average_acceleration() -> sp.Matrix:
    return newmark_amplification(sp.Rational(1, 4), sp.Rational(1, 2))


def spectral_radius(matrix: sp.Matrix, omega_dt: sp.Expr) -> float:
    numeric = matrix.subs({omega: 1, dt: omega_dt})
    return max(abs(complex(value)) for value in numeric.eigenvals(multiple=True))


def unconditionally_stable(beta: sp.Expr, gamma: sp.Expr) -> bool:
    matrix = newmark_amplification(beta, gamma)
    return all(spectral_radius(matrix, value) <= 1 + 1e-12 for value in SAMPLE_OMEGAS)


def average_acceleration_unit_determinant() -> bool:
    return sp.simplify(average_acceleration().det() - 1) == 0


def average_acceleration_eigenvalues_on_unit_circle() -> bool:
    """det = 1 and trace^2 <= 4 give a complex pair with |lambda| = 1."""
    trace = sp.simplify(average_acceleration().trace().subs(dt, Omega / omega))
    margin = sp.factor(sp.simplify(4 - trace**2))
    return bool(margin.is_nonnegative)


def energy_preserved(matrix: sp.Matrix) -> bool:
    """A^T diag(omega^2, 1) A = diag(omega^2, 1): the energy is exactly conserved."""
    energy = sp.diag(omega**2, 1)
    return sp.simplify(matrix.T * energy * matrix - energy) == sp.zeros(2, 2)


def average_acceleration_conserves_energy() -> bool:
    return energy_preserved(average_acceleration())


def average_acceleration_unconditionally_stable() -> bool:
    return unconditionally_stable(sp.Rational(1, 4), sp.Rational(1, 2))


def period_elongation_second_order() -> bool:
    """Phase per step is 2 atan(Omega / 2), so T_h / T = 1 + Omega^2 / 12 + O(Omega^4)."""
    phase = 2 * sp.atan(Omega / 2)
    trace = sp.simplify(average_acceleration().trace().subs(dt, Omega / omega))
    phase_matches = sp.simplify(sp.cos(phase) - trace / 2) == 0
    ratio = sp.series(Omega / phase, Omega, 0, 4).removeO()
    return phase_matches and sp.simplify(ratio - (1 + Omega**2 / 12)) == 0


def central_difference_stability_limit() -> bool:
    """u_{n+1} - 2 u_n + u_{n-1} = -Omega^2 u_n: lambda^2 - (2 - Omega^2) lambda + 1 = 0.

    The roots stay on the unit circle exactly when Omega^2 (Omega^2 - 4) <= 0.
    """
    lam = sp.symbols("lambda")
    characteristic = lam**2 - (2 - Omega**2) * lam + 1
    discriminant = sp.factor(sp.discriminant(characteristic, lam))
    limit_ok = sp.simplify(discriminant - Omega**2 * (Omega**2 - 4)) == 0
    roots_at = lambda value: [  # noqa: E731
        abs(complex(root)) for root in sp.solve(characteristic.subs(Omega, value), lam)
    ]
    stable_below = max(roots_at(sp.Rational(19, 10))) <= 1 + 1e-12
    unstable_above = max(roots_at(sp.Rational(21, 10))) > 1
    return limit_ok and stable_below and unstable_above


def central_difference_truncation_error() -> bool:
    """(u(t+h) - 2 u(t) + u(t-h)) / h^2 - u''(t) = h^2 / 12 u''''(t) + O(h^4)."""
    u = sp.Function("u")
    stencil = (u(t + h) - 2 * u(t) + u(t - h)) / h**2
    error = sp.series(stencil, h, 0, 4).removeO().doit() - sp.diff(u(t), t, 2)
    expected = h**2 / 12 * sp.diff(u(t), t, 4)
    return sp.simplify(error - expected) == 0


def gamma_above_half_damps() -> bool:
    """gamma > 1/2 with beta = (gamma + 1/2)^2 / 4 damps high frequencies."""
    gamma = sp.Rational(6, 10)
    beta = (gamma + sp.Rational(1, 2)) ** 2 / 4
    matrix = newmark_amplification(beta, gamma)
    return spectral_radius(matrix, 100) < 1 and unconditionally_stable(beta, gamma)


CHECKS = {
    "average-acceleration-unit-determinant": average_acceleration_unit_determinant,
    "eigenvalues-on-unit-circle": average_acceleration_eigenvalues_on_unit_circle,
    "average-acceleration-conserves-energy": average_acceleration_conserves_energy,
    "average-acceleration-unconditionally-stable": average_acceleration_unconditionally_stable,
    "period-elongation-second-order": period_elongation_second_order,
    "central-difference-stability-limit": central_difference_stability_limit,
    "central-difference-truncation-error": central_difference_truncation_error,
    "gamma-above-half-damps": gamma_above_half_damps,
}

MUTATIONS = {
    "explicit-claimed-unconditionally-stable": lambda: unconditionally_stable(0, sp.Rational(1, 2)),
    "gamma-below-half": lambda: unconditionally_stable(sp.Rational(1, 4), sp.Rational(2, 5)),
    "missing-half-in-displacement-update": lambda: energy_preserved(
        newmark_amplification(sp.Rational(1, 4), sp.Rational(1, 2), displacement_factor=1)
    ),
}


def main() -> int:
    checks = [{"name": name, "passed": bool(check())} for name, check in CHECKS.items()]
    mutations = [
        {"name": name, "detected": not bool(mutation())} for name, mutation in MUTATIONS.items()
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    report = {
        "skill": "explain-time-integration",
        "checks": checks,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
