"""Reference case for explain-pinn-and-vpinn, in pure Python.

Problem: -u'' = f on (0, 1), u(0) = u(1) = 0, manufactured solution
u = sin(pi x), f = pi^2 sin(pi x).

A network is replaced by a model that is linear in its parameters,
u_theta(x) = x (1 - x) sum_j theta_j P_j(2 x - 1), with Legendre
polynomials P_j. The factor x (1 - x) is the hard boundary ansatz. For such a
model the PINN loss (mean squared strong residual at collocation points) and
the VPINN loss (squared weak residuals against sine test functions) are
quadratic in theta, so each is minimised exactly by least squares. That
isolates what the losses mean from how an optimiser trains a network.

Evidence reported:

* the hard ansatz meets both boundary conditions to round-off;
* PINN and VPINN errors fall as the basis grows;
* zero-input, superposition and symmetry contracts hold;
* the weak form with its boundary term holds for test functions that do not
  vanish on the boundary;
* two seeded mistakes (a sign flip in the Laplacian, a dropped boundary term
  with cosine test functions) are caught.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import json
import math
import sys
from typing import Callable

BASIS_SIZES = (2, 4, 6, 8)
COLLOCATION_POINTS = 64
SUBINTERVALS = 256
GAUSS_3 = (
    (-math.sqrt(3.0 / 5.0), 5.0 / 9.0),
    (0.0, 8.0 / 9.0),
    (math.sqrt(3.0 / 5.0), 5.0 / 9.0),
)
PI = math.pi

Function = Callable[[float], float]


def exact(x: float) -> float:
    return math.sin(PI * x)


def source(x: float) -> float:
    return PI * PI * math.sin(PI * x)


def legendre(n: int, t: float) -> tuple[list[float], list[float], list[float]]:
    """Values and first two derivatives of P_0 .. P_{n-1} at t."""
    p, dp, ddp = [1.0, t], [0.0, 1.0], [0.0, 0.0]
    for k in range(1, n - 1):
        p.append(((2 * k + 1) * t * p[k] - k * p[k - 1]) / (k + 1))
        dp.append(((2 * k + 1) * (p[k] + t * dp[k]) - k * dp[k - 1]) / (k + 1))
        ddp.append(((2 * k + 1) * (2 * dp[k] + t * ddp[k]) - k * ddp[k - 1]) / (k + 1))
    return p[:n], dp[:n], ddp[:n]


def basis(n: int, x: float) -> tuple[list[float], list[float], list[float]]:
    """psi_j = s(x) P_j(2x - 1) with s = x (1 - x), and its derivatives in x."""
    p, dp, ddp = legendre(n, 2.0 * x - 1.0)
    s, ds, dds = x * (1.0 - x), 1.0 - 2.0 * x, -2.0
    value = [s * p[j] for j in range(n)]
    first = [ds * p[j] + s * 2.0 * dp[j] for j in range(n)]
    second = [dds * p[j] + 2.0 * ds * 2.0 * dp[j] + s * 4.0 * ddp[j] for j in range(n)]
    return value, first, second


def quadrature() -> list[tuple[float, float]]:
    h = 1.0 / SUBINTERVALS
    points = []
    for e in range(SUBINTERVALS):
        mid = (e + 0.5) * h
        points.extend((mid + 0.5 * h * xi, 0.5 * h * w) for xi, w in GAUSS_3)
    return points


QUADRATURE = quadrature()


def least_squares(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Householder QR least squares, so the PINN normal equations are never formed."""
    rows, cols = len(matrix), len(matrix[0])
    r = [row[:] for row in matrix]
    y = rhs[:]
    for j in range(cols):
        norm = math.sqrt(sum(r[i][j] ** 2 for i in range(j, rows)))
        if norm == 0.0:
            raise ValueError("rank-deficient least-squares problem")
        alpha = -norm if r[j][j] > 0 else norm
        v = [0.0] * rows
        v[j] = r[j][j] - alpha
        for i in range(j + 1, rows):
            v[i] = r[i][j]
        v_norm2 = sum(v[i] ** 2 for i in range(j, rows))
        for col in range(j, cols):
            factor = 2.0 * sum(v[i] * r[i][col] for i in range(j, rows)) / v_norm2
            for i in range(j, rows):
                r[i][col] -= factor * v[i]
        factor = 2.0 * sum(v[i] * y[i] for i in range(j, rows)) / v_norm2
        for i in range(j, rows):
            y[i] -= factor * v[i]
    theta = [0.0] * cols
    for i in reversed(range(cols)):
        theta[i] = (y[i] - sum(r[i][k] * theta[k] for k in range(i + 1, cols))) / r[i][i]
    return theta


def collocation_points() -> list[float]:
    return [(i + 0.5) / COLLOCATION_POINTS for i in range(COLLOCATION_POINTS)]


def fit_pinn(n: int, f: Function, laplacian_sign: float = 1.0) -> list[float]:
    """Minimise sum_i (-u_theta''(x_i) - f(x_i))^2 over theta."""
    matrix, rhs = [], []
    for point in collocation_points():
        _, _, second = basis(n, point)
        matrix.append([-laplacian_sign * value for value in second])
        rhs.append(f(point))
    return least_squares(matrix, rhs)


def sine_test(k: int) -> tuple[Function, Function]:
    return (lambda x: math.sin(k * PI * x), lambda x: k * PI * math.cos(k * PI * x))


def cosine_test(k: int) -> tuple[Function, Function]:
    return (lambda x: math.cos(k * PI * x), lambda x: -k * PI * math.sin(k * PI * x))


def fit_vpinn(
    n: int, f: Function, tests: list[tuple[Function, Function]]
) -> list[float]:
    """Minimise sum_k (int u_theta' v_k' dx - int f v_k dx)^2 over theta.

    No boundary term appears, which is correct only when every v_k vanishes
    at x = 0 and x = 1.
    """
    matrix = [[0.0] * n for _ in tests]
    rhs = [0.0] * len(tests)
    for point, weight in QUADRATURE:
        _, first, _ = basis(n, point)
        load = f(point)
        for k, (test, test_derivative) in enumerate(tests):
            dv = test_derivative(point)
            for j in range(n):
                matrix[k][j] += weight * first[j] * dv
            rhs[k] += weight * load * test(point)
    return least_squares(matrix, rhs)


def evaluate(theta: list[float], x: float) -> float:
    value, _, _ = basis(len(theta), x)
    return sum(t * v for t, v in zip(theta, value))


def max_error(theta: list[float], reference: Function = exact) -> float:
    return max(abs(evaluate(theta, i / 200) - reference(i / 200)) for i in range(201))


def weak_identity_residual(test: Function, test_derivative: Function) -> float:
    """int u' v' - int f v - [u' v]_0^1 for the exact solution."""
    du = lambda x: PI * math.cos(PI * x)  # noqa: E731
    volume = sum(w * (du(p) * test_derivative(p) - source(p) * test(p)) for p, w in QUADRATURE)
    boundary = du(1.0) * test(1.0) - du(0.0) * test(0.0)
    return volume - boundary


def is_decreasing(values: list[float]) -> bool:
    return all(later < earlier for earlier, later in zip(values, values[1:]))


def main() -> int:
    pinn_errors, vpinn_errors = [], []
    for n in BASIS_SIZES:
        pinn_errors.append(max_error(fit_pinn(n, source)))
        tests = [sine_test(k) for k in range(1, 2 * n + 1)]
        vpinn_errors.append(max_error(fit_vpinn(n, source, tests)))

    n = BASIS_SIZES[-1]
    theta = fit_pinn(n, source)
    boundary_values = [abs(evaluate(theta, 0.0)), abs(evaluate(theta, 1.0))]

    checks = [
        {"name": "hard-ansatz-boundary-values", "passed": max(boundary_values) <= 1e-14},
        {"name": "pinn-error-decreases", "passed": is_decreasing(pinn_errors)},
        {"name": "pinn-error-below-1e-6", "passed": pinn_errors[-1] <= 1e-6},
        {"name": "vpinn-error-decreases", "passed": is_decreasing(vpinn_errors)},
        {"name": "vpinn-error-below-1e-6", "passed": vpinn_errors[-1] <= 1e-6},
        {
            "name": "weak-form-with-boundary-term",
            "passed": max(abs(weak_identity_residual(*cosine_test(k))) for k in range(5)) <= 1e-8,
        },
    ]

    second_mode = lambda x: 4.0 * PI * PI * math.sin(2.0 * PI * x)  # noqa: E731
    combined = lambda x: source(x) + second_mode(x)  # noqa: E731
    theta_1, theta_2 = fit_pinn(n, source), fit_pinn(n, second_mode)
    theta_sum = fit_pinn(n, combined)
    superposition_gap = max(
        abs(evaluate(theta_sum, i / 50) - evaluate(theta_1, i / 50) - evaluate(theta_2, i / 50))
        for i in range(51)
    )
    zero_theta = fit_pinn(n, lambda x: 0.0)
    symmetry_gap = max(abs(evaluate(theta, i / 50) - evaluate(theta, 1 - i / 50)) for i in range(51))
    contracts = [
        {
            "id": "zero-input",
            "kind": "zero-input",
            "metric": "max |u| for f = 0",
            "value": max_error(zero_theta, lambda x: 0.0),
            "passed": max_error(zero_theta, lambda x: 0.0) <= 1e-14,
        },
        {
            "id": "superposition",
            "kind": "superposition",
            "metric": "max |u(f1 + f2) - u(f1) - u(f2)|",
            "value": superposition_gap,
            "passed": superposition_gap <= 1e-10,
        },
        {
            "id": "mirror-symmetry",
            "kind": "symmetry",
            "metric": "max |u(x) - u(1 - x)| for f symmetric about 1/2",
            "value": symmetry_gap,
            "passed": symmetry_gap <= 1e-10,
        },
    ]

    flipped_error = max_error(fit_pinn(n, source, laplacian_sign=-1.0))
    cosine_tests = [cosine_test(k) for k in range(2 * n)]
    dropped_error = max_error(fit_vpinn(n, source, cosine_tests))
    mutations = [
        {"name": "laplacian-sign-flip", "max_error": flipped_error, "detected": flipped_error > 1e-2},
        {
            "name": "dropped-boundary-term-cosine-tests",
            "max_error": dropped_error,
            "detected": dropped_error > 1e-2,
        },
    ]

    passed = (
        all(c["passed"] for c in checks)
        and all(c["passed"] for c in contracts)
        and all(m["detected"] for m in mutations)
    )
    report = {
        "skill": "explain-pinn-and-vpinn",
        "problem": {"equation": "-u'' = pi^2 sin(pi x) on (0, 1)", "exact": "sin(pi x)"},
        "convergence": [
            {"basis_size": size, "pinn_max_error": p, "vpinn_max_error": v}
            for size, p, v in zip(BASIS_SIZES, pinn_errors, vpinn_errors)
        ],
        "checks": checks,
        "contracts": contracts,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
