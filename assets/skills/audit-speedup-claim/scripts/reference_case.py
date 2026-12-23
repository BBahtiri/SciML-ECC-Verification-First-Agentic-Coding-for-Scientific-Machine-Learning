"""Reference case for audit-speedup-claim, in pure Python.

Problem: heat conduction u_t = u_xx on (0, 1) with cold ends and four sine
modes as the initial state, so the exact solution is known at every time.
The quantity of interest is the whole field at t = 0.02.

* Surrogate: a linear map from the four amplitudes to the field, fitted by
  least squares to Crank-Nicolson solutions.
* Baselines: explicit Euler and Crank-Nicolson, each at several resolutions.

Every error is measured against the exact solution. Times are counted
arithmetic operations at one nanosecond each, so the numbers do not depend
on the machine; a real audit uses wall-clock times.

Evidence reported:

* the headline number a careless comparison gives (surrogate against a fine
  explicit Euler run) and the number that survives matched accuracy and the
  better solver;
* an honest claim passes;
* five seeded mistakes are caught, each by its own issue: a baseline run
  only on fine grids, only the slowly converging baseline, training cost
  left out, different hardware, and a per-call speedup quoted for a whole
  simulation in which the replaced part takes 16.9% of the runtime.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import copy
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_speedup import check, exponent, read_runs  # noqa: E402

END_TIME = 0.02
MODES = 4
OUTPUTS = 63  # interior points where the field is wanted
SECONDS_PER_OPERATION = 1e-9
HARDWARE = "1 CPU core (counted operations)"


def initial(amplitudes: list[float], x: float) -> float:
    return sum(a * math.sin((k + 1) * math.pi * x) for k, a in enumerate(amplitudes))


def exact(amplitudes: list[float], x: float) -> float:
    return sum(a * math.exp(-(((k + 1) * math.pi) ** 2) * END_TIME) * math.sin((k + 1) * math.pi * x) for k, a in enumerate(amplitudes))


def explicit_euler(amplitudes: list[float], n: int) -> tuple[list[float], int]:
    """Largest stable step, dt = h^2 / 2. Five operations per node and step."""
    steps = math.ceil(END_TIME * 2 * n * n)
    r = END_TIME / steps * n * n
    u = [initial(amplitudes, i / n) for i in range(n + 1)]
    u[0] = u[n] = 0.0
    for _ in range(steps):
        u = [0.0] + [u[i] + r * (u[i - 1] - 2 * u[i] + u[i + 1]) for i in range(1, n)] + [0.0]
    return u, 5 * (n - 1) * steps


def crank_nicolson(amplitudes: list[float], n: int, steps: int) -> tuple[list[float], int]:
    """Tridiagonal solve, factorised once. Ten operations per node and step, plus three to factorise."""
    half = END_TIME / steps * n * n / 2
    u = [initial(amplitudes, i / n) for i in range(n + 1)]
    u[0] = u[n] = 0.0
    pivots = [1 + 2 * half]
    for _ in range(n - 2):
        pivots.append(1 + 2 * half - half * half / pivots[-1])
    for _ in range(steps):
        rhs = [u[i] + half * (u[i - 1] - 2 * u[i] + u[i + 1]) for i in range(1, n)]
        for i in range(1, n - 1):
            rhs[i] += half / pivots[i - 1] * rhs[i - 1]
        rhs[-1] /= pivots[-1]
        for i in range(n - 3, -1, -1):
            rhs[i] = (rhs[i] + half * rhs[i + 1]) / pivots[i]
        u = [0.0, *rhs, 0.0]
    return u, 10 * (n - 1) * steps + 3 * (n - 1)


def relative_error(u: list[float], amplitudes: list[float]) -> float:
    n = len(u) - 1
    truth = [exact(amplitudes, i / n) for i in range(n + 1)]
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(u, truth)) / sum(b * b for b in truth))


def fit_surrogate(samples: list[list[float]], n: int, steps: int) -> tuple[list[list[float]], int, int]:
    """Least-squares map from amplitudes to the field at the output points."""
    fields, data_operations = [], 0
    stride = n // (OUTPUTS + 1)
    for amplitudes in samples:
        u, operations = crank_nicolson(amplitudes, n, steps)
        fields.append(u[stride:-1:stride])
        data_operations += operations
    m = len(samples)
    normal = [[sum(s[a] * s[b] for s in samples) for b in range(MODES)] for a in range(MODES)]
    rhs = [[sum(s[a] * f[j] for s, f in zip(samples, fields)) for j in range(OUTPUTS)] for a in range(MODES)]
    for col in range(MODES):  # Gauss-Jordan; the normal matrix is positive definite
        pivot = normal[col][col]
        normal[col] = [v / pivot for v in normal[col]]
        rhs[col] = [v / pivot for v in rhs[col]]
        for row in range(MODES):
            if row != col:
                factor = normal[row][col]
                normal[row] = [a - factor * b for a, b in zip(normal[row], normal[col])]
                rhs[row] = [a - factor * b for a, b in zip(rhs[row], rhs[col])]
    training_operations = 2 * m * MODES * (MODES + OUTPUTS) + 2 * MODES * MODES * (MODES + OUTPUTS)
    return rhs, data_operations, training_operations


def measure(solve, cases: list[list[float]]) -> dict[str, Any]:
    results = [(solve(c), c) for c in cases]
    error = sum(relative_error(u, c) for (u, _), c in results) / len(cases)
    return {"error": error, "seconds": [operations * SECONDS_PER_OPERATION for (_, operations), _ in results]}


def main() -> int:
    rng = random.Random(5)
    draw = lambda: [rng.uniform(-1, 1) for _ in range(MODES)]  # noqa: E731
    cases = [draw() for _ in range(5)]
    weights, data_operations, training_operations = fit_surrogate([draw() for _ in range(12)], n=64, steps=6)

    def surrogate(amplitudes: list[float]) -> tuple[list[float], int]:
        field = [sum(a * w[j] for a, w in zip(amplitudes, weights)) for j in range(OUTPUTS)]
        return [0.0, *field, 0.0], 2 * MODES * OUTPUTS

    euler = [{"label": f"n={n}", **measure(lambda c, n=n: explicit_euler(c, n), cases)} for n in (8, 16, 32, 128)]
    crank = [{"label": f"n={n}, {s} steps", **measure(lambda c, n=n, s=s: crank_nicolson(c, n, s), cases)}
             for n, s in ((8, 2), (16, 4), (32, 8), (64, 16), (128, 32))]
    learned = {"label": "12 training solves", **measure(surrogate, cases)}

    honest: dict[str, Any] = {
        "problem": {"space_dimension": 1, "transient": True, "smooth": True},
        "error_metric": "relative L2 error of the field at t = 0.02 against the exact solution, mean of five cases",
        "queries": 1000,
        "surrogate": {
            "name": "Linear surrogate", "hardware": HARDWARE, "runs": [learned],
            "data_seconds": data_operations * SECONDS_PER_OPERATION,
            "training_seconds": training_operations * SECONDS_PER_OPERATION, "tuning_seconds": 0,
        },
        "baselines": [
            {"name": "Explicit Euler", "hardware": HARDWARE, "runs": euler, "justification": "simplest scheme"},
            {"name": "Crank-Nicolson", "hardware": HARDWARE, "runs": crank,
             "justification": "second order in space and time, unconditionally stable, linear cost per step"},
        ],
        "claim": {"speedup": 1.0, "scope": "per-query"},
    }
    fair = check(honest)
    fair_speedup = fair["supported"]["per-query"]
    headline = euler[-1]["seconds"][0] / learned["seconds"][0]
    honest["claim"]["speedup"] = float(f"{fair_speedup:.2g}")
    honest_report = check(honest)
    amortised = copy.deepcopy(honest)
    amortised["claim"] = {"speedup": fair["supported"]["amortised"], "scope": "amortised"}

    def fine_grids_only(c: dict[str, Any]) -> None:
        c["baselines"] = [{**c["baselines"][1], "runs": crank[-3:]}]
        c["claim"]["speedup"] = crank[-2]["seconds"][0] / learned["seconds"][0]

    def slow_baseline_only(c: dict[str, Any]) -> None:
        c["baselines"] = c["baselines"][:1]
        c["claim"]["speedup"] = check({**c, "claim": {"speedup": 1.0, "scope": "per-query"}})["supported"]["per-query"]

    def no_training_cost(c: dict[str, Any]) -> None:
        del c["surrogate"]["training_seconds"], c["surrogate"]["data_seconds"]

    def surrogate_on_gpu(c: dict[str, Any]) -> None:
        c["surrogate"]["hardware"] = "1 GPU"

    def whole_run_claim(c: dict[str, Any]) -> None:
        calls = 1000
        replaced = calls * crank[2]["seconds"][0]
        c["host"] = {"total_seconds": replaced / 0.169, "replaced_seconds": replaced, "calls": calls,
                     "fallback_fraction": 0.0, "gate_seconds": 0.0}
        c["claim"]["scope"] = "end-to-end"

    defects = [
        ("over-resolved-baseline", fine_grids_only, "baseline-over-resolved"),
        ("slow-baseline", slow_baseline_only, "weak-baseline"),
        ("training-cost-left-out", no_training_cost, "fixed-cost-missing"),
        ("mismatched-hardware", surrogate_on_gpu, "different-hardware"),
        ("runtime-share-ignored", whole_run_claim, "claim-too-high"),
    ]
    mutations = []
    for name, edit, expected in defects:
        broken = copy.deepcopy(honest)
        edit(broken)
        report = check(broken)
        codes = [i["code"] for i in report["issues"]]
        mutations.append({"name": name, "claimed": broken["claim"]["speedup"], "scope": broken["claim"]["scope"],
                          "issues": codes, "host": report.get("host"), "detected": not report["passed"] and expected in codes})

    limit = mutations[-1]["host"]["limit"]
    euler_exponent = exponent(read_runs(honest["baselines"][0]))
    checks = [
        {"name": "surrogate-is-accurate", "error": learned["error"], "passed": learned["error"] < 0.02},
        {"name": "explicit-euler-exponent", "value": euler_exponent, "expected": 2 / 3, "passed": abs(euler_exponent - 2 / 3) < 0.07},
        {"name": "honest-claim-passes", "issues": honest_report["issues"], "passed": honest_report["passed"]},
        {"name": "honest-amortised-claim-passes", "passed": check(amortised)["passed"]},
        {"name": "crank-nicolson-decides", "baseline": fair["deciding_baseline"], "passed": fair["deciding_baseline"] == "Crank-Nicolson"},
        {"name": "headline-shrinks", "headline": headline, "supported": fair_speedup, "passed": headline > 20 * fair_speedup > 0},
        {"name": "runtime-share-limit", "value": limit, "passed": abs(limit - 1 / (1 - 0.169)) < 1e-9},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    print(json.dumps({
        "skill": "audit-speedup-claim",
        "headline_speedup": headline,
        "supported": fair["supported"],
        "break_even_queries": fair["break_even_queries"],
        "supported_statement": honest_report["supported_statement"],
        "runs": {"surrogate": [learned], "explicit_euler": euler, "crank_nicolson": crank},
        "exponents": fair["time_to_accuracy_exponent"],
        "checks": checks,
        "mutations": mutations,
        "passed": passed,
    }, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
