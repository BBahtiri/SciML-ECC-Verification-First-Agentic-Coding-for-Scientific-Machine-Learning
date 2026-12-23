"""Reference case for audit-scheme-dependence, in pure Python.

Problem: the viscous Burgers equation u_t + (u^2/2)_x = nu u_xx on [0, 1),
periodic, solved exactly by the Cole-Hopf transform.

Models: one learned flux between neighbouring grid cells, linear in ten
features of four cell values, fitted by least squares. Only the training
data differ:

* data of a first-order upwind solver on the same 64 cells. The solver adds
  numerical diffusion, and the model learns it: the fitted coefficient is the
  -1/2 of the upwind flux, where the equation has 0;
* converged data, which give a model of the equation.

Evidence reported:

* the model trained on upwind data agrees with its solver almost perfectly
  and has the full error of the solver;
* testing on a second scheme does not settle the matter: it ranks the two
  models the wrong way round, because the second scheme is wrong in the same
  way as the first;
* the model of the equation passes every check, with half the time step and
  on a finer grid too;
* every planted mistake is caught by its own issue.

Usage:
    python reference_case.py                # one set of random fields, about 5 seconds
    python reference_case.py --table 20     # the same for 20 sets
    python reference_case.py --example good # the file for the model that passes

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import argparse
import cmath
import json
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_scheme import check  # noqa: E402

PI = math.pi
CELLS, STEP, END = 64, 0.004, 0.4
NU = 0.01

Field = list[float]
Waves = tuple[float, list[tuple[float, float]]]  # mean, then amplitude and phase of modes 1, 2 and 3
Rate = Callable[[Field], Field]
Stepper = Callable[[Rate, Field, float], Field]


def draw(rng: random.Random) -> Waves:
    return rng.uniform(0.9, 1.1), [(rng.uniform(0.1, 0.3) / (1.0 if k < 3 else 1.5), rng.uniform(0, 2 * PI)) for k in (1, 2, 3)]


def initial(waves: Waves, cells: int = CELLS) -> Field:
    mean, modes = waves
    return [mean + sum(a * math.sin(2 * PI * k * i / cells + p) for k, (a, p) in enumerate(modes, 1)) for i in range(cells)]


class Exact:
    """Cole-Hopf: u = mean - 2 nu (log h)_x, where h solves the heat equation."""

    def __init__(self, waves: Waves, points: int = 256, modes: int = 48) -> None:
        self.mean, parts = waves
        potential = [sum(-a / (2 * PI * k) * (math.cos(2 * PI * k * j / points + p) - math.cos(p)) for k, (a, p) in enumerate(parts, 1)) for j in range(points)]
        h = [math.exp(-v / (2 * NU)) for v in potential]
        self.h = [sum(v * cmath.exp(-2j * PI * k * j / points) for j, v in enumerate(h)) / points for k in range(modes)]

    def __call__(self, time: float, cells: int = CELLS) -> Field:
        decayed = [(2 * PI * k, 2 * h * math.exp(-NU * (2 * PI * k) ** 2 * time)) for k, h in enumerate(self.h) if k]
        out = []
        for i in range(cells):
            x, value, slope = i / cells - self.mean * time, self.h[0].real, 0.0
            for w, h in decayed:
                term = h * cmath.exp(1j * w * x)
                value += term.real
                slope -= w * term.imag
            out.append(self.mean - 2 * NU * slope / value)
        return out


def upwind(u: Field) -> Field:
    n, f = len(u), [v * v / 2 for v in u]
    return [-(f[i] - f[i - 1]) * n + NU * (u[i - 1] - 2 * u[i] + u[(i + 1) % n]) * n * n for i in range(n)]


def central(u: Field) -> Field:
    n, f = len(u), [v * v / 2 for v in u]
    return [-(f[(i + 1) % n] - f[i - 1]) * n / 2 + NU * (u[i - 1] - 2 * u[i] + u[(i + 1) % n]) * n * n for i in range(n)]


def euler(rate: Rate, u: Field, step: float) -> Field:
    return [a + step * b for a, b in zip(u, rate(u))]


def heun(rate: Rate, u: Field, step: float) -> Field:
    first = rate(u)
    second = rate([a + step * b for a, b in zip(u, first)])
    return [a + step / 2 * (b + c) for a, b, c in zip(u, first, second)]


def solve(stepper: Stepper, rate: Rate, waves: Waves, cells: int = CELLS, step: float = STEP) -> list[Field]:
    states = [initial(waves, cells)]
    for _ in range(round(END / step)):
        states.append(stepper(rate, states[-1], step))
    return states


class LearnedFlux:
    """u_t = -(F_(i+1/2) - F_(i-1/2)) / dx, with F linear in ten features of the four nearest cells."""

    def __init__(self, knows_spacing: bool = True) -> None:
        self.knows_spacing = knows_spacing
        self.weights: Field = []

    def features(self, u: Field) -> list[Field]:
        n = len(u)
        finer = n / CELLS if self.knows_spacing else 1.0  # a gradient needs the grid spacing
        out = []
        for i in range(n):
            a, b, c, d = u[i - 1], u[i], u[(i + 1) % n], u[(i + 2) % n]
            middle, jump, third = (b + c) / 2, c - b, d - 3 * c + 3 * b - a
            out.append([middle, middle * middle, jump * finer, middle * jump, middle * middle * jump, third * finer, middle * third,
                        jump * jump, (b - a) * (d - c), middle * (a - b - c + d)])
        return out

    def fit(self, samples: list[tuple[Field, Field]]) -> "LearnedFlux":
        """samples: states and the rate of change that belongs to them."""
        size = len(self.features(samples[0][0])[0])
        normal, right = [[0.0] * size for _ in range(size)], [0.0] * size
        for u, rate in samples:
            flux = self.features(u)
            for i, target in enumerate(rate):
                row = [(p - q) * len(u) for p, q in zip(flux[i - 1], flux[i])]
                for r in range(size):
                    right[r] += row[r] * target
                    for s in range(size):
                        normal[r][s] += row[r] * row[s]
        norm = [math.sqrt(normal[r][r]) for r in range(size)]
        a = [[normal[r][s] / norm[r] / norm[s] + (1e-10 if r == s else 0.0) for s in range(size)] + [right[r] / norm[r]] for r in range(size)]
        for col in range(size):
            pivot = max(range(col, size), key=lambda r: abs(a[r][col]))
            a[col], a[pivot] = a[pivot], a[col]
            for r in range(size):
                if r != col:
                    factor = a[r][col] / a[col][col]
                    a[r] = [x - factor * y for x, y in zip(a[r], a[col])]
        self.weights = [a[r][size] / a[r][r] / norm[r] for r in range(size)]
        return self

    def __call__(self, u: Field) -> Field:
        flux = [sum(w * v for w, v in zip(self.weights, row)) for row in self.features(u)]
        return [(flux[i - 1] - flux[i]) * len(u) for i in range(len(u))]


def difference(now: Field, later: Field, time: float) -> Field:
    return [(b - a) / time for a, b in zip(now, later)]


def study(seed: int) -> dict[str, Any]:
    """Train the models and build one comparison file for each situation."""
    rng = random.Random(seed)
    training, tests = [draw(rng) for _ in range(8)], [draw(rng) for _ in range(4)]
    from_upwind, from_exact, one_step = [], [], []
    for waves in training:
        states, exact = solve(euler, upwind, waves), Exact(waves)
        for n in range(2, len(states) - 1, 5):
            now, tiny = exact(n * STEP), 1e-4
            from_upwind.append((states[n], difference(states[n], states[n + 1], STEP)))
            from_exact.append((now, difference(exact(n * STEP - tiny), exact(n * STEP + tiny), 2 * tiny)))
            one_step.append((now, difference(now, exact((n + 1) * STEP), STEP)))
    scheme, good = LearnedFlux().fit(from_upwind), LearnedFlux().fit(from_exact)
    stepwise, fixed_grid = LearnedFlux().fit(one_step), LearnedFlux(knows_spacing=False).fit(from_exact)

    def rollout(stepper: Stepper, model: Rate, cells: int = CELLS, step: float = STEP) -> list[Field]:
        return [solve(stepper, model, waves, cells, step)[-1][:: cells // CELLS] for waves in tests]

    names = [f"test {i + 1}" for i in range(len(tests))]
    coarse = rollout(euler, upwind)
    truth = [Exact(waves)(END) for waves in tests]

    def file(model: list[Field], own: list[Field], **fields: list[Field]) -> dict[str, Any]:
        columns = {"model": model, "own": own, "reference": truth, **fields}
        solver = "first-order upwind, 64 cells" if own is coarse else "a converged solution, sampled at 64 cells"
        return {"quantity": "velocity at t = 0.4", "own_solver": solver, "reference_error": 0.0,
                "cases": [{"name": name, **{key: values[i] for key, values in columns.items()}} for i, name in enumerate(names)]}

    def refined(stepper: Stepper, model: Rate, both: bool = True) -> list[dict[str, Any]]:
        runs = [("time step", CELLS, STEP / 2)] + ([("grid", 2 * CELLS, STEP / 4)] if both else [])
        return [{"changed": what, "cases": [{"name": n, "model": v} for n, v in zip(names, rollout(stepper, model, cells, step))]} for what, cells, step in runs]

    copy, equation = rollout(euler, scheme), rollout(heun, good)
    finer_upwind = rollout(euler, upwind, 2 * CELLS, STEP / 4)
    from_finer = file(copy, coarse, reference=finer_upwind, reference_coarser=coarse)
    del from_finer["reference_error"]
    similar = rollout(heun, upwind)
    return {
        "diffusion": {"learned_from_upwind": scheme.weights[3], "learned_from_converged": good.weights[3], "upwind_flux": -0.5, "equation": 0.0},
        "good": file(equation, truth) | {"refined": refined(heun, good)},
        "good_against_similar": file(equation, truth, other=similar) | {"refined": refined(heun, good)},
        "copy_against_central": file(copy, coarse, other=rollout(heun, central)),
        "mistakes": {
            "tested-on-its-own-solver": file(copy, coarse),
            "second-scheme-equally-diffusive": file(copy, coarse, other=similar),
            "reference-one-grid-finer": from_finer,
            "time-step-baked-in": file(rollout(euler, stepwise), truth) | {"refined": refined(euler, stepwise, both=False)},
            "grid-spacing-baked-in": file(rollout(heun, fixed_grid), truth) | {"refined": refined(heun, fixed_grid)},
        },
    }


# mistake: issues that name it
PLANTED = dict([
    ("tested-on-its-own-solver", {"error-understated", "learned-the-scheme"}),
    ("second-scheme-equally-diffusive", {"schemes-too-similar"}),
    ("reference-one-grid-finer", {"reference-not-converged"}),
    ("time-step-baked-in", {"resolution-baked-in"}),
    ("grid-spacing-baked-in", {"resolution-baked-in"}),
])


def evaluate(seed: int) -> dict[str, Any]:
    result = study(seed)
    good, good_swap, independent = (check(result[name]) for name in ("good", "good_against_similar", "copy_against_central"))
    copy_swap = check(result["mistakes"]["second-scheme-equally-diffusive"])
    mutations = []
    for name, expected in PLANTED.items():
        report = check(result["mistakes"][name])
        found = {i["code"] for i in report["issues"]}
        mutations.append({"name": name, "issues": sorted(found), "error_against_own_solver": report["measured"]["error_against_own_solver"],
                          "error_against_reference": report["measured"]["error_against_reference"], "refined": report["measured"].get("refined"), "detected": expected <= found})
    diffusion = result["diffusion"]
    swap = {name: {"against_second_scheme": r["measured"]["second_scheme"]["error_against_it"], "against_reference": r["measured"]["error_against_reference"]}
            for name, r in (("trained_on_upwind", copy_swap), ("trained_on_converged", good_swap))}
    checks = [
        {"name": "a-model-of-the-equation-passes", "measured": good["measured"], "passed": good["passed"] and not good["warnings"]},
        {"name": "a-wrong-second-scheme-does-not-condemn-it", "warnings": [w["code"] for w in good_swap["warnings"]],
         "passed": good_swap["passed"] and [w["code"] for w in good_swap["warnings"]] == ["second-scheme-is-wrong"]},
        {"name": "an-independent-second-scheme-is-accepted", "second_scheme": independent["measured"]["second_scheme"],
         "passed": "schemes-too-similar" not in {i["code"] for i in independent["issues"]}},
        {"name": "numerical-diffusion-is-learned", **diffusion,
         "passed": abs(diffusion["learned_from_upwind"] + 0.5) < 0.05 and abs(diffusion["learned_from_converged"]) < 0.05},
        {"name": "a-second-scheme-ranks-the-models-wrongly", **swap,
         "passed": swap["trained_on_upwind"]["against_second_scheme"] < swap["trained_on_converged"]["against_second_scheme"]
         and swap["trained_on_upwind"]["against_reference"] > 10 * swap["trained_on_converged"]["against_reference"]},
    ]
    return {"skill": "audit-scheme-dependence", "checks": checks, "mutations": mutations,
            "passed": all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reference case for audit-scheme-dependence")
    parser.add_argument("--table", type=int, metavar="SETS", help="repeat the case for this many sets of random fields")
    parser.add_argument("--example", choices=["good", *PLANTED], help="print one comparison file")
    args = parser.parse_args(argv)
    if args.example:
        result = study(1)
        print(json.dumps(result["good"] if args.example == "good" else result["mistakes"][args.example]))
        return 0
    if args.table:
        with ProcessPoolExecutor() as pool:
            reports = list(pool.map(evaluate, range(300, 300 + args.table)))
        rows = {name: {"detected": sum(r["mutations"][i]["detected"] for r in reports),
                       "median_error_against_own_solver": median(r["mutations"][i]["error_against_own_solver"] for r in reports),
                       "median_error_against_reference": median(r["mutations"][i]["error_against_reference"] for r in reports)} for i, name in enumerate(PLANTED)}
        print(json.dumps({"sets": args.table, "checks_passed": {c["name"]: sum(r["checks"][i]["passed"] for r in reports) for i, c in enumerate(reports[0]["checks"])}, "mistakes": rows}, indent=2))
        return 0
    report = evaluate(1)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
