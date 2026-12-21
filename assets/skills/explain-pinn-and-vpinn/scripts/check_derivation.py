"""Symbolic checks for every step of the explain-pinn-and-vpinn derivation.

Model problem: -u'' = f on (0, 1), u(0) = u(1) = 0, with the manufactured
solution u = sin(pi x) and source f = pi^2 sin(pi x).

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

x = sp.symbols("x", real=True)
a, b, eps = sp.symbols("a b epsilon", real=True)


def exact() -> sp.Expr:
    return sp.sin(sp.pi * x)


def source() -> sp.Expr:
    return sp.pi**2 * sp.sin(sp.pi * x)


def poly(name: str, degree: int) -> sp.Expr:
    coefficients = sp.symbols(f"{name}0:{degree + 1}", real=True)
    return sum(c * x**k for k, c in enumerate(coefficients))


def strong_residual(u: sp.Expr, laplacian_sign: int = 1) -> sp.Expr:
    """PINN residual r = -u'' - f. A sign flip is the most common bug."""
    return -laplacian_sign * sp.diff(u, x, 2) - source()


def manufactured_source() -> bool:
    u = exact()
    return (
        sp.simplify(-sp.diff(u, x, 2) - source()) == 0
        and sp.simplify(u.subs(x, 0)) == 0
        and sp.simplify(u.subs(x, 1)) == 0
    )


def strong_residual_vanishes_at_exact(laplacian_sign: int = 1) -> bool:
    return sp.simplify(strong_residual(exact(), laplacian_sign)) == 0


def boundary_loss_is_needed() -> bool:
    """u = sin(pi x) + a + b x has zero PDE residual for every a, b.

    Only the boundary terms of the loss (or a hard ansatz) pin a = b = 0.
    """
    u = exact() + a + b * x
    residual_free = sp.simplify(strong_residual(u)) == 0
    solution = sp.solve([u.subs(x, 0), u.subs(x, 1)], [a, b], dict=True)
    return residual_free and solution == [{a: 0, b: 0}]


def hard_boundary_ansatz() -> bool:
    """u_theta = x (1 - x) g(x) meets both Dirichlet conditions for any g."""
    g = sp.Function("g")
    u = x * (1 - x) * g(x)
    return sp.simplify(u.subs(x, 0)) == 0 and sp.simplify(u.subs(x, 1)) == 0


def integration_by_parts(include_boundary_term: bool = True) -> bool:
    """int_0^1 -u'' v dx = int_0^1 u' v' dx - [u' v]_0^1."""
    u, v = poly("c", 4), poly("d", 3)
    left = sp.integrate(-sp.diff(u, x, 2) * v, (x, 0, 1))
    right = sp.integrate(sp.diff(u, x) * sp.diff(v, x), (x, 0, 1))
    if include_boundary_term:
        boundary = (sp.diff(u, x) * v).subs(x, 1) - (sp.diff(u, x) * v).subs(x, 0)
        right -= boundary
    return sp.simplify(sp.expand(left - right)) == 0


def weak_residual(u: sp.Expr, test: sp.Expr, include_boundary_term: bool = False) -> sp.Expr:
    """VPINN residual R(v) = int u' v' dx - [u' v]_0^1 - int f v dx."""
    residual = sp.integrate(sp.diff(u, x) * sp.diff(test, x), (x, 0, 1)) - sp.integrate(
        source() * test, (x, 0, 1)
    )
    if include_boundary_term:
        residual -= (sp.diff(u, x) * test).subs(x, 1) - (sp.diff(u, x) * test).subs(x, 0)
    return residual


def sine_tests_vanish_on_boundary() -> bool:
    return all(
        sp.simplify(sp.sin(k * sp.pi * x).subs(x, point)) == 0
        for k in range(1, 6)
        for point in (0, 1)
    )


def weak_residuals_vanish_at_exact() -> bool:
    return all(
        sp.simplify(weak_residual(exact(), sp.sin(k * sp.pi * x))) == 0 for k in range(1, 6)
    )


def weak_residual_projects_the_error() -> bool:
    """R_k(u + eps sin(m pi x)) = eps (m pi)^2 / 2 if k = m, else 0."""
    for m in range(1, 4):
        perturbed = exact() + eps * sp.sin(m * sp.pi * x)
        for k in range(1, 4):
            expected = eps * (m * sp.pi) ** 2 / 2 if k == m else 0
            residual = weak_residual(perturbed, sp.sin(k * sp.pi * x))
            if sp.simplify(residual - expected) != 0:
                return False
    return True


def boundary_term_restores_general_tests(include_boundary_term: bool = True) -> bool:
    """Test functions that do not vanish on the boundary need the boundary term."""
    tests = [sp.Integer(1), 1 + x, sp.cos(2 * sp.pi * x)]
    return all(
        sp.simplify(weak_residual(exact(), test, include_boundary_term)) == 0 for test in tests
    )


CHECKS = {
    "manufactured-source": manufactured_source,
    "strong-residual-vanishes-at-exact": strong_residual_vanishes_at_exact,
    "boundary-loss-is-needed": boundary_loss_is_needed,
    "hard-boundary-ansatz": hard_boundary_ansatz,
    "integration-by-parts": integration_by_parts,
    "sine-tests-vanish-on-boundary": sine_tests_vanish_on_boundary,
    "weak-residuals-vanish-at-exact": weak_residuals_vanish_at_exact,
    "weak-residual-projects-error": weak_residual_projects_the_error,
    "boundary-term-for-general-tests": boundary_term_restores_general_tests,
}

MUTATIONS = {
    "laplacian-sign-flip": lambda: strong_residual_vanishes_at_exact(laplacian_sign=-1),
    "dropped-boundary-term": lambda: integration_by_parts(include_boundary_term=False),
    "non-vanishing-tests-without-boundary-term": lambda: boundary_term_restores_general_tests(
        include_boundary_term=False
    ),
}


def main() -> int:
    checks = [{"name": name, "passed": bool(check())} for name, check in CHECKS.items()]
    mutations = [
        {"name": name, "detected": not bool(mutation())} for name, mutation in MUTATIONS.items()
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    report = {
        "skill": "explain-pinn-and-vpinn",
        "checks": checks,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
