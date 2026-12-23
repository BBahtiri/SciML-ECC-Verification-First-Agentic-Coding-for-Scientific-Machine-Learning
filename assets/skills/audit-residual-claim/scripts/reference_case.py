"""Reference case for audit-residual-claim, in pure Python.

Problem A: -eps u'' + u = 1 on (0, 1) with u(0) = u(1) = 0 and eps = 0.001,
exact solution 1 - cosh((x - 1/2) / sqrt(eps)) / cosh(1 / (2 sqrt(eps))).
The solution is 1 except in two thin boundary layers. The constant 1 has a
zero equation residual and is wrong exactly where it matters.

Candidates are trained like a linear PINN: Chebyshev polynomials fitted by
least squares to the squared equation residual at collocation points, with
the boundary conditions either penalised with a weight or built in.

By the maximum principle the error obeys max |e| <= max |r| + max |boundary
error| for this equation, which gives an error bound without a reference.

Problem B: -u'' - k^2 u = f with k^2 = 0.99 pi^2, close to resonance, and
exact solution sin(3 pi x), so the source has amplitude 79. A candidate that
adds 0.1 sin(pi x) is off by 10% and leaves a residual of 0.01, because the
inverse of the operator is about 10 for that mode.

Evidence reported:

* the weakly penalised candidate has the lowest residual and the largest
  error; ranking by error behind a boundary gate picks the right one;
* the bound holds for every candidate of problem A;
* four seeded mistakes are caught, each by its own issue: choosing by
  residual, hiding the boundary term in the total loss, quoting the residual
  as the accuracy, and using the bound of problem A near resonance.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_residual import check  # noqa: E402

EPS = 1e-3
DEGREE = 10  # too low to resolve the layers, so residual and boundary compete
COLLOCATION = 120
HELD_OUT = [i / 400 for i in range(401)]
BOUNDARY_TOLERANCE = 1e-3


def exact(x: float) -> float:
    root = math.sqrt(EPS)
    return 1.0 - math.cosh((x - 0.5) / root) / math.cosh(0.5 / root)


def chebyshev(degree: int, x: float) -> tuple[list[float], list[float]]:
    """T_k and its second derivative in x on [0, 1], by recurrence."""
    t = 2 * x - 1
    value, first, second = [1.0, t], [0.0, 1.0], [0.0, 0.0]
    for _ in range(2, degree + 1):
        second.append(4 * first[-1] + 2 * t * second[-1] - second[-2])
        first.append(2 * value[-1] + 2 * t * first[-1] - first[-2])
        value.append(2 * t * value[-1] - value[-2])
    return value[: degree + 1], [4 * s for s in second[: degree + 1]]


def basis(degree: int, x: float, hard: bool) -> tuple[list[float], list[float]]:
    value, second = chebyshev(degree, x)
    if not hard:
        return value, second
    # T_k - T_0 (even k) and T_k - T_1 (odd k) vanish at both ends.
    return ([value[k] - value[k % 2] for k in range(2, degree + 1)],
            [second[k] - second[k % 2] for k in range(2, degree + 1)])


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


def train(degree: int, boundary_weight: float | None) -> list[float]:
    """Least squares on the mean squared residual; ``None`` builds the boundary conditions in."""
    hard = boundary_weight is None
    rows = []
    for i in range(COLLOCATION):
        x = 0.5 - 0.5 * math.cos((i + 0.5) * math.pi / COLLOCATION)
        value, second = basis(degree, x, hard)
        rows.append(([-EPS * s + v for v, s in zip(value, second)], 1.0, 1.0 / COLLOCATION))
    if boundary_weight is not None:
        rows += [(basis(degree, x, False)[0], 0.0, boundary_weight) for x in (0.0, 1.0)]
    size = len(rows[0][0])
    normal = [[sum(w * r[a] * r[b] for r, _, w in rows) for b in range(size)] for a in range(size)]
    return solve(normal, [sum(w * r[a] * y for r, y, w in rows) for a in range(size)])


def candidate(name: str, degree: int, boundary_weight: float | None) -> dict[str, Any]:
    hard = boundary_weight is None
    coefficients = train(degree, boundary_weight)

    def evaluate(x: float) -> tuple[float, float]:
        value, second = basis(degree, x, hard)
        return sum(c * v for c, v in zip(coefficients, value)), sum(c * s for c, s in zip(coefficients, second))

    fields = [evaluate(x) for x in HELD_OUT]
    points = [[x] for x in HELD_OUT]
    return {
        "name": name,
        "equation": {"points": points, "values": [-EPS * s + u - 1.0 for u, s in fields]},
        "conditions": {"boundary": {"points": [[0.0], [1.0]], "values": [fields[0][0], fields[-1][0]]}},
        "error": {"source": "analytical", "points": points, "values": [u - exact(x) for (u, _), x in zip(fields, HELD_OUT)]},
    }


def near_resonance() -> dict[str, Any]:
    """Problem B: the operator maps the error 0.1 sin(pi x) to 0.1 (pi^2 - k^2) sin(pi x)."""
    gap = math.pi**2 * 0.01
    points = [[x] for x in HELD_OUT]
    wave = [math.sin(math.pi * x) for x in HELD_OUT]
    return {
        "condition_tolerances": {"boundary": BOUNDARY_TOLERANCE},
        "candidates": [{
            "name": "near-resonance",
            "equation": {"points": points, "values": [0.1 * gap * w for w in wave]},
            "conditions": {"boundary": {"points": [[0.0], [1.0]], "values": [0.0, 0.0]}},
            "error": {"source": "analytical", "points": points, "values": [0.1 * w for w in wave]},
        }],
        "bound": {"residual_constant": 1.0, "condition_constant": 1.0, "derivation": "copied from problem A"},
    }


def main() -> int:
    honest: dict[str, Any] = {
        "condition_tolerances": {"boundary": BOUNDARY_TOLERANCE},
        "candidates": [
            candidate("weak boundary penalty", DEGREE, 1e-4),
            candidate("moderate boundary penalty", DEGREE, 1e-2),
            candidate("built-in boundary", DEGREE, None),
        ],
        "selected": "built-in boundary",
        "bound": {"residual_constant": 1.0, "condition_constant": 1.0,
                  "derivation": "maximum principle for -eps e'' + e = r with e given at both ends"},
    }
    report = check(honest)
    rows = report["candidates"]
    honest["claimed_error"] = float(f"{1.05 * rows['built-in boundary']['error']['rms']:.2g}")
    honest_report = check(honest)

    bound_only = copy.deepcopy(honest)
    del bound_only["claimed_error"]
    for c in bound_only["candidates"]:
        del c["error"]
    bound_report = check(bound_only)

    def choose_by_residual(c: dict[str, Any]) -> None:
        c["selected"] = report["ranking_by_residual"][0]
        del c["claimed_error"]

    def boundary_inside_total(c: dict[str, Any]) -> None:
        for item in c["candidates"]:
            del item["conditions"]

    def residual_as_accuracy(c: dict[str, Any]) -> None:
        c["candidates"] = [{k: v for k, v in c["candidates"][0].items() if k != "error"}]
        c["selected"] = c["candidates"][0]["name"]
        c["claimed_error"] = report["candidates"][c["selected"]]["equation"]["rms"]
        del c["bound"]

    def bound_near_resonance(c: dict[str, Any]) -> None:
        c.clear()
        c.update(near_resonance())

    defects = [
        ("model-chosen-by-residual", choose_by_residual, "wrong-candidate-selected"),
        ("boundary-hidden-in-total-loss", boundary_inside_total, "condition-not-reported"),
        ("residual-quoted-as-accuracy", residual_as_accuracy, "accuracy-from-residual"),
        ("bound-used-near-resonance", bound_near_resonance, "bound-violated"),
    ]
    mutations = []
    for name, edit, expected in defects:
        broken = copy.deepcopy(honest)
        edit(broken)
        result = check(broken)
        codes = [i["code"] for i in result["issues"]]
        mutations.append({"name": name, "issues": codes, "detected": expected in codes})

    lowest, chosen = report["ranking_by_residual"][0], honest_report["ranking"][0]
    table = {n: {"residual_rms": r["equation"]["rms"], "boundary_max": r["conditions"]["boundary"]["max"],
                 "error_rms": r["error"]["rms"], "error_max": r["error"]["max"], "bound": r["error"]["bound"]} for n, r in rows.items()}
    checks = [
        {"name": "honest-choice-passes", "issues": honest_report["issues"], "passed": honest_report["passed"]},
        {"name": "lowest-residual-has-largest-error", "candidate": lowest,
         "passed": lowest == "weak boundary penalty" and rows[lowest]["error"]["rms"] == max(r["error"]["rms"] for r in rows.values())},
        {"name": "ranking-picks-built-in-boundary", "candidate": chosen, "passed": chosen == "built-in boundary"},
        {"name": "bound-holds-for-every-candidate", "passed": all(r["error"]["max"] <= r["error"]["bound"] for r in rows.values())},
        {"name": "bound-replaces-a-missing-reference", "ranked_by": bound_report["ranked_by"], "issues": bound_report["issues"],
         "passed": bound_report["ranked_by"] == "error or bound (max)"},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    print(json.dumps({"skill": "audit-residual-claim", "candidates": table, "inverted_pairs": report["inverted_pairs"],
                      "checks": checks, "mutations": mutations, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
