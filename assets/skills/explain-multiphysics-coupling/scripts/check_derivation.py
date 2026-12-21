"""Symbolic checks for every step of the explain-multiphysics-coupling derivation.

Model problem: one-dimensional Biot consolidation (Terzaghi's problem with
compressible constituents). Displacement u(x, t), pore pressure p(x, t),
strain eps = u_x, total stress sigma = Kv eps - alpha p:

    sigma_x = 0                                  (equilibrium)
    p_t / M + alpha eps_t - kappa p_xx = 0       (fluid mass)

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

x, t = sp.symbols("x t", real=True)
Kv, M, alpha, kappa, q, H, dt, lam = sp.symbols("K_v M alpha kappa q H Delta_t lambda", positive=True)
p_sym = sp.symbols("p", real=True)
m = sp.symbols("m", integer=True, nonnegative=True)

STORAGE = 1 / M + alpha**2 / Kv  # constrained specific storage


def undrained_pressure(storage_law: str = "biot") -> sp.Expr:
    """No time for flow: the fluid content zeta = p / M + alpha eps stays zero."""
    eps = (alpha * p_sym - q) / Kv  # total stress sigma = -q
    zeta = p_sym / M + alpha * eps if storage_law == "biot" else alpha * eps
    return sp.solve(sp.Eq(zeta, 0), p_sym)[0]


def undrained_pressure_formula() -> bool:
    return sp.simplify(undrained_pressure() - alpha * M * q / (Kv + alpha**2 * M)) == 0


def consolidation_coefficient(storage: sp.Expr = STORAGE) -> sp.Expr:
    return kappa / storage


def pressure_equation_from_elimination() -> bool:
    """Eliminating eps with the equilibrium leaves S p_t - kappa p_xx = alpha q_t / Kv."""
    p = sp.Function("p")(x, t)
    load = sp.Function("q")(t)
    eps = (alpha * p - load) / Kv
    mass = sp.diff(p, t) / M + alpha * sp.diff(eps, t) - kappa * sp.diff(p, x, 2)
    target = STORAGE * sp.diff(p, t) - kappa * sp.diff(p, x, 2) - alpha * sp.diff(load, t) / Kv
    coefficient_ok = sp.simplify(consolidation_coefficient() - kappa * M * Kv / (Kv + alpha**2 * M)) == 0
    return sp.simplify(mass - target) == 0 and coefficient_ok


def terzaghi_modes_solve_the_problem() -> bool:
    """sin(lam x) exp(-lam^2 cv t) with lam = (2m + 1) pi / (2H): drained top, sealed base."""
    cv = consolidation_coefficient()
    lam_m = (2 * m + 1) * sp.pi / (2 * H)
    mode = sp.sin(lam_m * x) * sp.exp(-(lam_m**2) * cv * t)
    pde = sp.simplify(STORAGE * sp.diff(mode, t) - kappa * sp.diff(mode, x, 2))
    top = mode.subs(x, 0)
    base = sp.simplify(sp.diff(mode, x).subs(x, H))
    return pde == 0 and top == 0 and base == 0


def fourier_coefficients_of_initial_pressure() -> bool:
    """A uniform p0 on the modes: coefficient 4 p0 / ((2m + 1) pi)."""
    p0 = sp.symbols("p_0", positive=True)
    for index in range(4):
        lam_m = (2 * index + 1) * sp.pi / (2 * H)
        coefficient = sp.integrate(p0 * sp.sin(lam_m * x), (x, 0, H)) / sp.integrate(sp.sin(lam_m * x) ** 2, (x, 0, H))
        if sp.simplify(coefficient - 4 * p0 / ((2 * index + 1) * sp.pi)) != 0:
            return False
    return True


def energy_identity() -> bool:
    """d/dt (Kv eps^2 / 2 + p^2 / (2M)) + kappa p_x^2 = d/dx (sigma u_t + kappa p p_x) - u_t sigma_x + p R

    with R the fluid mass residual. Integrated over [0, H] with p(0) = 0,
    u(H) = 0, p_x(H) = 0 and sigma(0) = -q: the work q u_t(0) equals the rate
    of stored energy plus the Darcy dissipation kappa p_x^2.
    """
    u = sp.Function("u")(x, t)
    p = sp.Function("p")(x, t)
    eps = sp.diff(u, x)
    sigma = Kv * eps - alpha * p
    stored = Kv * eps**2 / 2 + p**2 / (2 * M)
    residual = sp.diff(p, t) / M + alpha * sp.diff(eps, t) - kappa * sp.diff(p, x, 2)
    lhs = sp.diff(stored, t) + kappa * sp.diff(p, x) ** 2
    rhs = sp.diff(sigma * sp.diff(u, t) + kappa * p * sp.diff(p, x), x) - sp.diff(u, t) * sp.diff(sigma, x) + p * residual
    return sp.simplify(sp.expand(lhs - rhs)) == 0


def drained_split_factor() -> sp.Expr:
    """Error amplification of one sweep, for one mode with c = kappa dt lam^2.

    Drained split: mechanics with the old pressure, eps^(k+1) = alpha p^k / Kv
    (error form), then flow (1/M + c) dp^(k+1) = -alpha deps^(k+1).
    """
    c = kappa * dt * lam**2
    return -(alpha**2 / Kv) / (1 / M + c)


def fixed_stress_factor(stabilisation: sp.Expr) -> sp.Expr:
    """Fixed-stress split: flow first with the strain of the last sweep and the
    stabilisation L (p^(k+1) - p^k), then mechanics with the new pressure.

    Error form: (1/M + L + c) dp^(k+1) = -alpha deps^k + L dp^k, deps^k = alpha dp^k / Kv.
    """
    c = kappa * dt * lam**2
    return (stabilisation - alpha**2 / Kv) / (1 / M + stabilisation + c)


def drained_split_factor_formula() -> bool:
    expected = -(alpha**2) * M / (Kv * (1 + kappa * dt * lam**2 * M))
    return sp.simplify(drained_split_factor() - expected) == 0


def contracts_for_all_modes(factor: sp.Expr, strength: sp.Expr) -> bool:
    """|factor| < 1 for the smoothest mode (c -> 0, the worst case) at coupling strength tau = alpha^2 M / Kv."""
    numeric = factor.subs(M, strength * Kv / alpha**2)
    worst = abs(sp.limit(numeric, lam, 0))
    return bool(sp.simplify(worst - 1) < 0)


def drained_split_stable_iff_weak_coupling() -> bool:
    """Worst mode c -> 0: |factor| = alpha^2 M / Kv = tau, so stable only for tau < 1."""
    worst = sp.simplify(abs(sp.limit(drained_split_factor(), lam, 0)))
    weak = contracts_for_all_modes(drained_split_factor(), sp.Rational(1, 2))
    strong = contracts_for_all_modes(drained_split_factor(), 5)
    return sp.simplify(worst - alpha**2 * M / Kv) == 0 and weak and not strong


def fixed_stress_exact_in_one_dimension() -> bool:
    """With L = alpha^2 / Kv the one-dimensional sweep error vanishes: exact after one sweep."""
    return sp.simplify(fixed_stress_factor(alpha**2 / Kv)) == 0


def fixed_stress_contracts_for_larger_stabilisation() -> bool:
    """For L >= alpha^2 / Kv the factor lies in [0, L / (1/M + L)) < 1 for every mode."""
    stabilisation = 2 * alpha**2 / Kv
    factor = fixed_stress_factor(stabilisation)
    bound = stabilisation / (1 / M + stabilisation)
    # The numerator is a positive constant, so the factor is largest for the smoothest mode (c = 0).
    nonnegative = sp.simplify(factor.subs(lam, 0)).is_nonnegative
    below_bound = sp.simplify(bound - factor.subs(lam, 0)).is_positive
    strong = contracts_for_all_modes(factor, 5) and contracts_for_all_modes(factor, 50)
    return bool(nonnegative and below_bound and strong)


CHECKS = {
    "undrained-pressure": undrained_pressure_formula,
    "pressure-equation-and-consolidation-coefficient": pressure_equation_from_elimination,
    "terzaghi-modes-solve-the-problem": terzaghi_modes_solve_the_problem,
    "fourier-coefficients-of-initial-pressure": fourier_coefficients_of_initial_pressure,
    "energy-identity": energy_identity,
    "drained-split-factor": drained_split_factor_formula,
    "drained-split-stable-iff-tau-below-one": drained_split_stable_iff_weak_coupling,
    "fixed-stress-exact-in-1d": fixed_stress_exact_in_one_dimension,
    "fixed-stress-contracts-for-larger-stabilisation": fixed_stress_contracts_for_larger_stabilisation,
}

MUTATIONS = {
    # Claim: the drained split is stable at tau = 5.
    "drained-split-claimed-stable-for-strong-coupling": lambda: contracts_for_all_modes(drained_split_factor(), 5),
    # Fixed-stress without its stabilisation term is the fixed-strain split: unstable for tau > 1.
    "fixed-stress-without-stabilisation": lambda: contracts_for_all_modes(fixed_stress_factor(0), 5),
    # One-way coupling: the flow ignores the skeleton and uses the storage 1/M only.
    "one-way-coupling-storage": lambda: sp.simplify(
        consolidation_coefficient(1 / M) - kappa * M * Kv / (Kv + alpha**2 * M)
    ) == 0,
    # Incompressible-constituent formula p0 = q / alpha used with a finite Biot modulus.
    "incompressible-undrained-pressure": lambda: sp.simplify(undrained_pressure("incompressible") - undrained_pressure()) == 0,
}


def main() -> int:
    checks = [{"name": name, "passed": bool(check())} for name, check in CHECKS.items()]
    mutations = [{"name": name, "detected": not bool(mutation())} for name, mutation in MUTATIONS.items()]
    passed = all(c["passed"] for c in checks) and all(m_["detected"] for m_ in mutations)
    report = {"skill": "explain-multiphysics-coupling", "checks": checks, "mutations": mutations, "passed": passed}
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
