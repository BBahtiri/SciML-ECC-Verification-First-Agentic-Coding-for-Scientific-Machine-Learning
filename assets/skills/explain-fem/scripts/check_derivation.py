"""Symbolic checks for every step of the explain-fem derivation.

Each check reproduces one step of the explainer with SymPy, so no step rests
on memory. Each mutation reproduces a common mistake and must be detected.

Usage:
    python check_derivation.py

Prints a JSON report and exits 0 only if every check passes and every
mutation is detected.
"""

from __future__ import annotations

import json
import sys

import sympy as sp

x, xi, L, h, EA, q, P, x1 = sp.symbols("x xi L h EA q P x1", real=True)


def poly(name: str, degree: int) -> sp.Expr:
    coefficients = sp.symbols(f"{name}0:{degree + 1}", real=True)
    return sum(c * x**k for k, c in enumerate(coefficients))


def integration_by_parts(include_boundary_term: bool = True) -> bool:
    """int_0^L -(EA u')' v dx = int_0^L EA u' v' dx - [EA u' v]_0^L."""
    u, v = poly("a", 4), poly("b", 3)
    left = sp.integrate(-sp.diff(EA * sp.diff(u, x), x) * v, (x, 0, L))
    boundary = (EA * sp.diff(u, x) * v).subs(x, L) - (EA * sp.diff(u, x) * v).subs(x, 0)
    right = sp.integrate(EA * sp.diff(u, x) * sp.diff(v, x), (x, 0, L))
    if include_boundary_term:
        right -= boundary
    return sp.simplify(sp.expand(left - right)) == 0


def exact_solution() -> sp.Expr:
    return (q * L * x - q * x**2 / 2 + P * x) / EA


def exact_solution_satisfies_strong_form() -> bool:
    u = exact_solution()
    residual = -sp.diff(EA * sp.diff(u, x), x) - q
    fixed_end = u.subs(x, 0)
    loaded_end = (EA * sp.diff(u, x)).subs(x, L) - P
    return all(sp.simplify(expr) == 0 for expr in (residual, fixed_end, loaded_end))


def exact_solution_satisfies_weak_form() -> bool:
    """int EA u' v' dx = int q v dx + P v(L) for every v with v(0) = 0."""
    u = exact_solution()
    b1, b2, b3 = sp.symbols("b1 b2 b3", real=True)
    v = b1 * x + b2 * x**2 + b3 * x**3
    left = sp.integrate(EA * sp.diff(u, x) * sp.diff(v, x), (x, 0, L))
    right = sp.integrate(q * v, (x, 0, L)) + P * v.subs(x, L)
    return sp.simplify(sp.expand(left - right)) == 0


def linear_shape_functions() -> list[sp.Expr]:
    return [1 - xi, xi]


def quadratic_shape_functions() -> list[sp.Expr]:
    return [(1 - xi) * (1 - 2 * xi), 4 * xi * (1 - xi), xi * (2 * xi - 1)]


def element_stiffness(shapes: list[sp.Expr], jacobian_inverse: sp.Expr) -> sp.Matrix:
    """K_ij = int_0^1 EA (dN_i/dx)(dN_j/dx) h dxi with dN/dx = dN/dxi * dxi/dx."""
    gradients = [sp.diff(shape, xi) * jacobian_inverse for shape in shapes]
    size = len(shapes)
    return sp.Matrix(
        size,
        size,
        lambda i, j: sp.integrate(EA * gradients[i] * gradients[j] * h, (xi, 0, 1)),
    )


def linear_element_stiffness(correct_jacobian: bool = True) -> bool:
    jacobian_inverse = 1 / h if correct_jacobian else sp.Integer(1)
    expected = EA / h * sp.Matrix([[1, -1], [-1, 1]])
    return sp.simplify(element_stiffness(linear_shape_functions(), jacobian_inverse) - expected) == sp.zeros(2, 2)


def quadratic_element_stiffness() -> bool:
    expected = EA / (3 * h) * sp.Matrix([[7, -8, 1], [-8, 16, -8], [1, -8, 7]])
    return sp.simplify(element_stiffness(quadratic_shape_functions(), 1 / h) - expected) == sp.zeros(3, 3)


def consistent_load_vector() -> bool:
    load = [sp.integrate(q * shape * h, (xi, 0, 1)) for shape in linear_shape_functions()]
    return all(sp.simplify(value - q * h / 2) == 0 for value in load)


def partition_of_unity_and_linear_completeness() -> bool:
    n1, n2 = linear_shape_functions()
    x2 = x1 + h
    mapped = x1 + xi * h
    return sp.simplify(n1 + n2 - 1) == 0 and sp.simplify(n1 * x1 + n2 * x2 - mapped) == 0


def rigid_body_null_space() -> bool:
    stiffness = element_stiffness(linear_shape_functions(), 1 / h)
    return sp.simplify(stiffness * sp.Matrix([1, 1])) == sp.zeros(2, 1)


def galerkin_orthogonality_and_nodal_exactness() -> bool:
    """One linear element on [0, L]: u_h = c x. Galerkin gives the exact tip value."""
    u = exact_solution()
    c = sp.symbols("c", real=True)
    u_h = c * x
    test = x
    equation = sp.Eq(
        sp.integrate(EA * sp.diff(u_h, x) * sp.diff(test, x), (x, 0, L)),
        sp.integrate(q * test, (x, 0, L)) + P * test.subs(x, L),
    )
    c_value = sp.solve(equation, c)[0]
    u_h = u_h.subs(c, c_value)
    orthogonal = sp.integrate(EA * sp.diff(u - u_h, x) * sp.diff(test, x), (x, 0, L))
    tip_error = (u - u_h).subs(x, L)
    return sp.simplify(orthogonal) == 0 and sp.simplify(tip_error) == 0


CHECKS = {
    "integration-by-parts": integration_by_parts,
    "exact-solution-strong-form": exact_solution_satisfies_strong_form,
    "exact-solution-weak-form": exact_solution_satisfies_weak_form,
    "linear-element-stiffness": linear_element_stiffness,
    "quadratic-element-stiffness": quadratic_element_stiffness,
    "consistent-load-vector": consistent_load_vector,
    "partition-of-unity": partition_of_unity_and_linear_completeness,
    "rigid-body-null-space": rigid_body_null_space,
    "galerkin-orthogonality": galerkin_orthogonality_and_nodal_exactness,
}

MUTATIONS = {
    "dropped-boundary-term": lambda: integration_by_parts(include_boundary_term=False),
    "missing-jacobian": lambda: linear_element_stiffness(correct_jacobian=False),
}


def main() -> int:
    checks = [{"name": name, "passed": bool(check())} for name, check in CHECKS.items()]
    mutations = [
        {"name": name, "detected": not bool(mutation())} for name, mutation in MUTATIONS.items()
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    print(json.dumps({"skill": "explain-fem", "checks": checks, "mutations": mutations, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
