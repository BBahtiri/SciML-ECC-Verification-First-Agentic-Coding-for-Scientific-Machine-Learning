"""Reference case for audit-test-suite, in pure Python.

Problem: a small solver for u_t + c u_x = nu u_xx + s on [0, 1] with a given
value on the left and a given slope on the right, upwind in space and
explicit in time. It is correct, and six test suites for it pass.

Evidence reported:

* a suite with a manufactured solution, two grids and both flow directions
  notices every wrong version of the solver that changes the results by more
  than 1%;
* a suite that only looks whether the solver runs notices almost none, and
  the same is true for one that computes the expected values with the solver;
* the same test finds far more mistakes with a tighter tolerance;
* every planted weakness of a test suite is caught by its own issue.

Usage:
    python reference_case.py                # about 20 seconds on four cores
    python reference_case.py --write FOLDER # the project with its test suites and plans

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_tests import check  # noqa: E402

SOLVER = '''"""u_t + c u_x = nu u_xx + s on [0, 1], upwind, explicit Euler."""


def flux(u, i, dx, c, nu):
    """Flux between cells i and i + 1."""
    upwind = u[i] if c > 0 else u[i + 1]
    return c * upwind - nu * (u[i + 1] - u[i]) / dx


def step(u, t, dt, dx, c, nu, source, left, slope):
    n = len(u)
    fluxes = [flux(u, i, dx, c, nu) for i in range(n - 1)]
    u_new = list(u)
    for i in range(1, n - 1):
        u_new[i] = u[i] - dt * (fluxes[i] - fluxes[i - 1]) / dx + dt * source(i * dx, t)
    u_new[0] = left(t + dt)
    u_new[-1] = u_new[-2] + slope(t + dt) * dx
    return u_new


def solve(initial, cells, end, c, nu, source, left, slope):
    dx = 1 / cells
    steps = round(end * 4 * nu * cells**2)
    dt = end / steps
    u = [initial(i * dx) for i in range(cells + 1)]
    for k in range(steps):
        u = step(u, k * dt, dt, dx, c, nu, source, left, slope)
    return u


def energy(u, dx):
    """Integral of u^2 / 2 by the trapezoidal rule."""
    squares = [v**2 / 2 for v in u]
    return dx * (sum(squares) - (squares[0] + squares[-1]) / 2)
'''

COMMON = '''import math, random, sys
from {module} import energy, flux, solve, step

NU = 0.1


def exact(x, t):
    return 1.5 + math.exp(-t) * math.sin(2 * x + 0.4) + x * t


def run(cells, c):
    """Solve for the chosen solution; source and boundary data are derived by hand."""
    wave = lambda x, t: math.exp(-t) * math.sin(2 * x + 0.4)
    slope = lambda x, t: 2 * math.exp(-t) * math.cos(2 * x + 0.4) + t
    source = lambda x, t: -wave(x, t) + x + c * slope(x, t) + 4 * NU * wave(x, t)
    return solve(lambda x: exact(x, 0), cells, 0.5, c, NU, source, lambda t: exact(0, t), lambda t: slope(1, t))


def error(cells, c):
    """Largest error, relative to how much the solution varies."""
    truth = [exact(i / cells, 0.5) for i in range(cells + 1)]
    return max(abs(a - b) for a, b in zip(run(cells, c), truth)) / (max(truth) - min(truth))


'''

RUNNER = '''

if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
'''

PROBE = COMMON.format(module="solver") + '''import json

print(json.dumps({"right": run(20, 1.0), "left": run(20, -1.0), "energy": energy(run(20, 1.0), 0.05)}))
'''

ORDER = '''def test_order_{name}():
    coarse, fine = error(10, {c}), error(20, {c})
    assert coarse / fine > 1.9  # first order
    assert abs(fine - {known}) < 0.001  # the error that this scheme has, known since the order was checked


'''

ENERGY = '''def test_energy_of_a_parabola():
    assert abs(energy([1.0, 2.0, 4.0], 0.5) - 3.125) < 1e-12
'''

SUITES = {
    "good": ORDER.format(name="flow_to_the_right", c=1.0, known=0.058) + ORDER.format(name="flow_to_the_left", c=-1.0, known=0.0927) + ENERGY,
    "only-checks-that-it-runs": '''def test_it_runs():
    for c in (1.0, -1.0):
        u = run(20, c)
        assert len(u) == 21 and all(math.isfinite(v) for v in u)
        assert energy(u, 0.05) > 0
''',
    "tolerance-of-ten-percent": '''def test_error():
    assert error(20, 1.0) < 0.1 and error(20, -1.0) < 0.1
''' + "\n\n" + ENERGY,
    "constant-state-only": '''def test_a_constant_state_stays_constant():
    for c in (1.0, -1.0):
        u = solve(lambda x: 2.0, 20, 0.5, c, NU, lambda x, t: 0.0, lambda t: 2.0, lambda t: 0.0)
        assert max(abs(v - 2.0) for v in u) < 1e-12
    assert abs(energy(u, 0.05) - 2.0) < 1e-12
''',
    "expected-value-from-the-code": '''def test_solve_repeats_step():
    source, left, slope = (lambda x, t: x), (lambda t: 1.0), (lambda t: 0.0)
    u = [1.0 + i / 20 for i in range(21)]
    steps = round(0.5 * 4 * NU * 20**2)
    for k in range(steps):
        u = step(u, k * 0.5 / steps, 0.5 / steps, 0.05, 1.0, NU, source, left, slope)
    assert solve(lambda x: 1.0 + x, 20, 0.5, 1.0, NU, source, left, slope) == u


def test_energy():
    u = run(20, 1.0)
    assert energy(u, 0.05) == 0.05 * (sum(v**2 / 2 for v in u) - (u[0] ** 2 / 2 + u[-1] ** 2 / 2) / 2)
''',
    "one-flow-direction": ORDER.format(name="flow_to_the_right", c=1.0, known=0.058) + ENERGY,
}

# Wrong versions that no rule for single symbols can make, because they need the meaning of the code.
OWN = [
    {"name": "viscosity in the wrong unit", "file": "solver.py", "replace": "    dx = 1 / cells\n", "with": "    dx = 1 / cells\n    nu = nu / 10\n"},
    {"name": "slope with the outward normal reversed", "file": "solver.py", "replace": "u_new[-2] + slope(t + dt) * dx", "with": "u_new[-2] - slope(t + dt) * dx"},
    {"name": "slope used as a value", "file": "solver.py", "replace": "u_new[-2] + slope(t + dt) * dx", "with": "slope(t + dt)"},
]
OLD_TIME = "solver.py:step:term:t + dt -> t"
TIGHTER = (0.4, 0.2, 0.1)


def write(folder: Path) -> dict[str, Path]:
    """The project with one test file and one plan for each suite."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "solver.py").write_text(SOLVER, encoding="utf-8")
    (folder / "installed_solver.py").write_text(SOLVER, encoding="utf-8")
    (folder / "probe.py").write_text(PROBE, encoding="utf-8")
    plans = {}

    def suite(name: str, tests: str, module: str = "solver", own: list[dict[str, str]] = OWN) -> None:
        file = f"test_{name.replace('-', '_').replace('.', '_')}.py"
        (folder / file).write_text(COMMON.format(module=module) + tests.strip() + "\n" + RUNNER, encoding="utf-8")
        plans[name] = folder / f"plan-{name}.json"
        plans[name].write_text(json.dumps({"targets": [{"file": "solver.py"}], "tests": ["python", file], "probe": ["python", "probe.py"], "own": own,
                                           "leave_out": ["plan-*.json"]}, indent=2), encoding="utf-8")

    for name, tests in SUITES.items():
        suite(name, tests)
    for limit in TIGHTER:
        suite(f"tolerance-{limit}", f"def test_error():\n    assert error(20, 1.0) < {limit} and error(20, -1.0) < {limit}\n")
    suite("tests-an-installed-copy", SUITES["good"], "installed_solver")
    suite("wrong-version-never-applied", SUITES["good"], own=[*OWN[:2], {"name": "no source", "file": "solver.py", "replace": "+ dt * source(x, t)", "with": ""}])
    return plans


# weakness of the test suite: issue that names it
PLANTED = dict([
    ("only-checks-that-it-runs", {"silent-error"}),
    ("tolerance-of-ten-percent", {"silent-error"}),
    ("constant-state-only", {"silent-error"}),
    ("expected-value-from-the-code", {"silent-error"}),
    ("one-flow-direction", {"silent-error"}),
    ("tests-an-installed-copy", {"tests-do-not-use-the-file"}),
    ("wrong-version-never-applied", {"own-change-not-applied"}),
])


def evaluate() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as home:
        folder = Path(home)
        reports = {name: check(json.loads(plan.read_text(encoding="utf-8")), folder) for name, plan in write(folder).items()}
    good = reports["good"]
    noticed = {name: f"{r['noticed']} of {r['noticed'] + r['unnoticed']}" for name, r in reports.items() if "noticed" in r}
    downwind = next(e for e in reports["tolerance-of-ten-percent"]["silent"] if e["kind"] == "branch")
    finds = [reports[f"tolerance-{limit}"]["noticed"] for limit in TIGHTER] + [good["noticed"]]
    known = {e["id"]: e["effect"] for kind in ("silent", "small", "idle") for e in good[kind]}
    checks = [
        {"name": "a-good-suite-notices-every-change-that-matters", "noticed": noticed["good"], "largest_unnoticed": good["small"][0]["effect"],
         "supported_statement": good["supported_statement"], "passed": good["passed"] and good["noticed"] > 0.9 * (good["noticed"] + good["unnoticed"])},
        {"name": "running-is-not-testing", "noticed": noticed["only-checks-that-it-runs"], "passed": reports["only-checks-that-it-runs"]["noticed"] < 0.1 * good["noticed"]},
        {"name": "the-code-cannot-check-itself", "noticed": noticed["expected-value-from-the-code"],
         "passed": reports["expected-value-from-the-code"]["noticed"] < 0.6 * good["noticed"]},
        {"name": "a-tighter-tolerance-finds-more", "noticed": dict(zip([*map(str, TIGHTER), "order and known error"], finds)), "passed": finds == sorted(set(finds))},
        {"name": "ten-percent-hide-the-wrong-upwind-side", "change": f"{downwind['before']} -> {downwind['after']}", "effect": downwind["effect"], "passed": downwind["effect"] > 0.1},
        {"name": "wrong-unit-normal-and-boundary-type-are-noticed", "changes": [entry["name"] for entry in OWN], "passed": not any(entry["name"] in known for entry in OWN)},
        {"name": "an-old-boundary-value-is-too-small-to-notice", "effect": known.get(OLD_TIME), "passed": 0 < known.get(OLD_TIME, 0) < 0.01},
    ]
    mutations = [{"name": name, "issues": sorted({i["code"] for i in reports[name]["issues"]}), "noticed": noticed.get(name),
                  "detected": expected <= {i["code"] for i in reports[name]["issues"]}} for name, expected in PLANTED.items()]
    return {"skill": "audit-test-suite", "checks": checks, "mutations": mutations, "passed": all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reference case for audit-test-suite")
    parser.add_argument("--write", type=Path, metavar="FOLDER", help="write the project with its test suites and plans, without running anything")
    args = parser.parse_args(argv)
    if args.write:
        print(json.dumps([str(plan) for plan in write(args.write).values()], indent=2))
        return 0
    report = evaluate()
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
