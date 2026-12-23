"""Reference case for add-manufactured-solution-test.

Problem: u_t - (k u_x)_x + a u_x + c u = f on (0, 1) with k = 1 + x^2/2,
a given value on the left and a given flux k u_x on the right. The exact field
in references/example-transport.json exercises every term. manufacture.py
derives f and the boundary data and writes them as a module; the solver
below only ever sees that module.

Solver: second-order finite differences with Crank-Nicolson and dt = h, so
one refinement study covers space and time.

Evidence reported:

* the correct solver converges at second order in both norms;
* five seeded bugs, all of which run without error, are caught by the
  order: first-order advection, a first-order boundary flux, the coefficient
  taken outside the derivative, the source taken from the old time step, and
  a source with the wrong sign;
* with a constant coefficient the third bug converges at second order, so
  the test would pass; manufacture.py rejects that choice of problem.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes. Needs SymPy.
"""

from __future__ import annotations

import json
import math
import sys
import types
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_order import check  # noqa: E402
from manufacture import Problem, module_source, report  # noqa: E402

EXAMPLE = Path(__file__).resolve().parents[1] / "references" / "example-transport.json"
CELLS = (10, 20, 40, 80)


def solve(case: types.ModuleType, a: float, c: float, cells: int, bug: str | None = None) -> dict[str, float]:
    """Crank-Nicolson from t = 0 to 1; returns the errors at t = 1."""
    k = lambda position: case.coefficient_k(position, 0.0)  # noqa: E731
    n, h = cells, 1.0 / cells
    dt = h
    x = [i * h for i in range(n + 1)]
    sign = -1.0 if bug == "pde-sign-error" else 1.0

    # A u = b(t) on nodes 1..n, as three diagonals.
    low, mid, up = [0.0] * (n + 1), [0.0] * (n + 1), [0.0] * (n + 1)
    for i in range(1, n + 1):
        west, east = k(x[i] - h / 2) / h**2, k(x[i] + h / 2) / h**2
        if bug == "coefficient-outside-derivative":  # -k u_xx without k_x u_x
            west = east = k(x[i]) / h**2
        if i < n:
            low[i], mid[i], up[i] = -west - a / (2 * h), west + east + c, -east + a / (2 * h)
            if bug == "first-order-advection":  # upwind
                low[i], mid[i], up[i] = -west - a / h, west + east + a / h + c, -east
        else:  # balance over the last half cell; the advection term uses the given flux
            low[i], mid[i] = -2 * west, 2 * west + c

    def right_side(t: float) -> list[float]:
        b = [sign * case.source_transport(xi, t) for xi in x]
        flux = case.boundary_right_flux(1.0, t)
        b[n] += 2 * flux / h - a * flux / k(1.0)
        return b

    u = [case.exact_u(xi, 0.0) for xi in x]
    b_old = right_side(0.0)
    for step in range(n):
        t = (step + 1) * dt
        b_new = right_side(t)
        rhs = [0.0] * (n + 1)
        for i in range(1, n + 1):
            source = b_old[i] if bug == "source-from-old-step" else (b_old[i] + b_new[i]) / 2
            neighbour = up[i] * u[i + 1] if i < n else 0.0
            rhs[i] = u[i] / dt + source - (low[i] * u[i - 1] + mid[i] * u[i] + neighbour) / 2
        left = case.boundary_left_value(0.0, t)
        rhs[1] -= low[1] / 2 * left
        lower, middle, upper = [v / 2 for v in low], [1 / dt + v / 2 for v in mid], [v / 2 for v in up]
        if bug == "first-order-boundary-flux":  # u_n - u_(n-1) = h u_x
            lower[n], middle[n], rhs[n] = -1.0, 1.0, h * case.boundary_right_flux(1.0, t) / k(1.0)
        for i in range(2, n + 1):  # Thomas algorithm on nodes 1..n
            factor = lower[i] / middle[i - 1]
            middle[i] -= factor * upper[i - 1]
            rhs[i] -= factor * rhs[i - 1]
        new = [left] + [0.0] * n
        new[n] = rhs[n] / middle[n]
        for i in range(n - 1, 0, -1):
            new[i] = (rhs[i] - upper[i] * new[i + 1]) / middle[i]
        u, b_old = new, b_new
    truth = [case.exact_u(xi, 1.0) for xi in x]
    size = max(abs(v) for v in truth)
    difference = [abs(p - q) for p, q in zip(u, truth)]
    weights = [h / 2] + [h] * (n - 1) + [h / 2]
    return {"u_l2": math.sqrt(sum(w * d * d for w, d in zip(weights, difference))) / size, "u_max": max(difference) / size}


def load(data: dict[str, Any]) -> tuple[types.ModuleType, dict[str, Any]]:
    problem = Problem(data)
    module = types.ModuleType("mms_case")
    exec(compile(module_source(problem, "math"), "mms_case.py", "exec"), module.__dict__)  # our own generated code
    return module, report(problem)


def study(case: types.ModuleType, data: dict[str, Any], bug: str | None = None) -> dict[str, Any]:
    levels = [{"h": 1 / n, "errors": solve(case, data["parameters"]["a"], data["parameters"]["c"], n, bug)} for n in CELLS]
    return check({"expected_order": {"u_l2": 2, "u_max": 2}, "levels": levels})


def main() -> int:
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    case, derived = load(data)
    correct = study(case, data)

    constant_data = {**data, "coefficients": {"k": "1"}}
    constant_case, constant_derived = load(constant_data)
    hidden = study(constant_case, constant_data, "coefficient-outside-derivative")

    bugs = [
        ("first-order-advection", 1),
        ("first-order-boundary-flux", 1),
        ("coefficient-outside-derivative", 0),
        ("source-from-old-step", 1),
        ("pde-sign-error", 0),
    ]
    mutations = []
    for name, order in bugs:
        result = study(case, data, name)
        row = result["fields"]["u_max"]
        mutations.append({"name": name, "finest_error": row["errors"][-1], "observed_order": row["observed_order"], "order_of_the_bug": order,
                          "issues": [i["code"] for i in result["issues"]], "detected": not result["passed"]})
    # Caught before any solver runs: the order test alone would pass this one.
    for name, result, derivation in [("constant-coefficient-hides-a-bug", hidden, constant_derived)]:
        codes = [i["code"] for i in derivation["issues"]]
        mutations.append({"name": name, "order_test_passes": result["passed"], "observed_order": result["fields"]["u_max"]["observed_order"],
                          "issues": codes, "detected": "term-not-exercised" in codes})

    checks = [
        {"name": "manufactured-problem-exercises-every-term", "issues": derived["issues"], "warnings": derived["warnings"],
         "passed": derived["passed"] and not derived["warnings"]},
        {"name": "correct-solver-is-second-order", "orders": {n: r["orders"] for n, r in correct["fields"].items()}, "passed": correct["passed"]},
        {"name": "bug-orders-as-expected", "passed": all(abs(m["observed_order"] - m["order_of_the_bug"]) < 0.2 for m in mutations[:-1])},
        {"name": "constant-coefficient-hides-the-bug-from-the-order-test", "passed": hidden["passed"]},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    print(json.dumps({"skill": "add-manufactured-solution-test", "source": derived["sources"]["transport"],
                      "finest_error": correct["fields"]["u_max"]["errors"][-1], "checks": checks, "mutations": mutations, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
