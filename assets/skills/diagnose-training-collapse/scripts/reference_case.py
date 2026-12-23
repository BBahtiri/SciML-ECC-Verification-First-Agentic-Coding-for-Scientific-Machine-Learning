"""Reference case for diagnose-training-collapse, in pure Python.

Seven small networks are trained on problems with a known solution. Each one
fails for a different, known reason. triage.py sees the measurements only,
never the error or the reason.

Evidence reported:

* the cause is named first, from the measurements alone. A network that is
  too small is the exception: it looks like missing high frequencies or like
  nothing known, and the advice for both ends with a wider network;
* the change it proposes, at the same number of steps, lowers the error at
  least threefold, and the cause is not found again;
* gradient norms tell a starved condition early in the training only. At the
  end the terms balance, however wrong the solution is.

Usage:
    python reference_case.py            # one seed, about 10 seconds
    python reference_case.py --table 8  # every cause and change for 8 seeds, about 90 seconds
    python reference_case.py --example boundary-loss-outweighed  # one file for triage.py

Prints a JSON report and exits 0 only when every check passes. With --table
it prints how often the cause was named and the median errors after the
proposed change, after four times the points and after four times the steps.
The thresholds were set on lower seeds than the 300 where the table starts.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from statistics import median
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from small_pinn import Problem, Training, train  # noqa: E402
from triage import triage  # noqa: E402

PI = math.pi


def boundary_value(waves: float, sign: float = 1.0) -> Problem:
    """-u'' = f with both boundary values in the loss."""
    return Problem(exact=lambda x: math.sin(waves * PI * x) + 1 + x, f=lambda x: sign * (waves * PI) ** 2 * math.sin(waves * PI * x),
                   a2=-1.0, conditions={"left": (0.0, 1.0), "right": (1.0, 2.0)})


def two_scales(fast: int) -> Problem:
    """u' + u = f with a slow and a fast wave in the solution. The initial value is built in."""
    def exact(x: float) -> float:
        return math.sin(2 * PI * x) + 0.3 * math.sin(2 * PI * fast * x)

    return Problem(exact=exact, f=lambda x: 2 * PI * math.cos(2 * PI * x) + 0.6 * PI * fast * math.cos(2 * PI * fast * x) + exact(x),
                   a1=1.0, g=lambda u: u, dg=lambda u: 1.0, start_value=0.0)


def switch() -> Problem:
    """u' = 4 (u - u^3) leaves the unstable rest at 0 and settles at 1. The initial value is built in."""
    start = 0.2
    c = start / math.sqrt(1 - start**2)
    return Problem(exact=lambda t: c * math.exp(4 * t) / math.sqrt(1 + (c * math.exp(4 * t)) ** 2), f=lambda t: 0.0,
                   a1=1.0, g=lambda u: -4 * (u - u**3), dg=lambda u: -4 * (1 - 3 * u * u), end=4.0, start_value=start, in_time=True)


BASE = Training()
WIDE = replace(BASE, neurons=28, points=48)
# name: (causes that count as found, failing problem and training, the same after the proposed change)
CASES: dict[str, tuple[tuple[str, ...], tuple[Problem, Training], tuple[Problem, Training]]] = dict([
    ("equation-with-wrong-sign", (("equation-wrong",), (boundary_value(3, -1.0), replace(BASE, condition_weight=100)), (boundary_value(3), replace(BASE, condition_weight=100)))),
    ("collocation-points-too-sparse", (("too-few-points",), (two_scales(4), replace(BASE, points=10, frequency=12)), (two_scales(4), replace(BASE, points=40, frequency=12)))),
    ("boundary-loss-outweighed", (("condition-starved",), (boundary_value(6), BASE), (boundary_value(6), replace(BASE, condition_weight=100)))),
    ("late-solution-at-rest", (("early-times-unsolved",), (switch(), BASE), (switch(), replace(BASE, windows=4)))),
    ("high-frequencies-never-learnt", (("high-frequencies-missing",), (two_scales(8), WIDE), (two_scales(8), replace(WIDE, frequency=18)))),
    ("training-stopped-early", (("still-learning",), (boundary_value(3), replace(BASE, condition_weight=100, steps=300)), (boundary_value(3), replace(BASE, condition_weight=100, steps=1200)))),
    ("network-too-small", (("unexplained", "high-frequencies-missing"), (two_scales(8), replace(WIDE, neurons=8, frequency=18)), (two_scales(8), replace(WIDE, frequency=18)))),
])


def run(job: tuple[str, str, int]) -> dict[str, Any]:
    name, variant, seed = job
    _, (problem, setup), (better_problem, better) = CASES[name]
    if variant == "changed":
        problem, setup = better_problem, better
    elif variant == "points":
        setup = replace(setup, points=4 * setup.points)
    elif variant == "steps":
        setup = replace(setup, steps=4 * setup.steps)
    data, error = train(problem, replace(setup, seed=seed))
    return {"error": error, **triage(data)}


def table(first: int, count: int) -> dict[str, Any]:
    seeds = range(first, first + count)
    jobs = [(name, variant, seed) for name in CASES for variant in ("failing", "changed", "points", "steps") for seed in seeds]
    with ProcessPoolExecutor() as pool:
        results = dict(zip(jobs, pool.map(run, jobs)))
    rows = {}
    for name, (causes, *_) in CASES.items():
        errors = {v: [results[name, v, s]["error"] for s in seeds] for v in ("failing", "changed", "points", "steps")}
        rows[name] = {
            "cause_named_first": sum(results[name, "failing", s]["next"]["cause"] in causes for s in seeds),
            "named_instead": [results[name, "failing", s]["next"]["cause"] for s in seeds if results[name, "failing", s]["next"]["cause"] not in causes],
            "found_after_the_change": [results[name, "changed", s]["next"]["cause"] for s in seeds if results[name, "changed", s]["next"]["cause"]],
            "median_error": {v: median(e) for v, e in errors.items()},
            "improved_threefold": {v: sum(a > 3 * b for a, b in zip(errors["failing"], errors[v])) for v in ("changed", "points", "steps")},
        }
    return {"seeds": count, "first_seed": first, "cases": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reference case for diagnose-training-collapse")
    parser.add_argument("--table", type=int, metavar="SEEDS", help="measure every cause and change over several seeds")
    parser.add_argument("--first-seed", type=int, default=300)
    parser.add_argument("--example", choices=list(CASES), help="print the measurements of one failing run")
    args = parser.parse_args(argv)
    if args.table:
        print(json.dumps(table(args.first_seed, args.table), indent=2))
        return 0
    if args.example:
        problem, setup = CASES[args.example][1]
        print(json.dumps(train(problem, setup)[0], indent=2))
        return 0

    failing = {name: run((name, "failing", 0)) for name in CASES}
    changed = {name: run((name, "changed", 0)) for name in CASES}
    mutations = [{"name": name, "issues": [i["code"] for i in failing[name]["issues"]], "error": failing[name]["error"],
                  "error_after_the_change": changed[name]["error"], "detected": failing[name]["next"]["cause"] in causes}
                 for name, (causes, *_) in CASES.items()]
    starved, cured = ({n: c for n, c in r["boundary-loss-outweighed"]["measured"]["conditions"].items()} for r in (failing, changed))
    checks = [
        {"name": "the-proposed-change-helps", "improvement": {m["name"]: m["error"] / m["error_after_the_change"] for m in mutations},
         "passed": all(m["error"] > 3 * m["error_after_the_change"] and changed[m["name"]]["next"]["cause"] != failing[m["name"]]["next"]["cause"] for m in mutations)},
        {"name": "gradient-norms-tell-early-only", "starved": starved, "after_the_change": cured,
         "passed": all(min(c["gradient_ratio_at_start"], c["largest_ratio_in_first_third"]) > 10 > c["gradient_ratio_at_end"] for c in starved.values())
         and all(c["gradient_ratio_at_start"] < 10 for c in cured.values())},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    print(json.dumps({"skill": "diagnose-training-collapse", "checks": checks, "mutations": mutations, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
