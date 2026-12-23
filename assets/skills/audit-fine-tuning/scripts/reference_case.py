"""Reference case for audit-fine-tuning, in pure Python.

Problem: the temperature in a metal ring or rod, u_t = k u_xx - h u, solved
exactly by sine series. A ring is periodic. The ends of a rod are held at
fixed temperatures, like walls.

Models: a learned update of each cell from its six neighbours and itself,
quadratic in the conductivity k, with 21 weights. The pretraining data are
rings without heat loss, h = 0. The new problem is rings and rods that lose
heat, and there are six samples to learn it from. The small model has three
weights and knows how the change depends on k.

Evidence reported:

* fine-tuning is worth it here: the study without mistakes passes;
* a network that treats every sample as a ring has a good average error when
  most test cases are rings, and fails on rods;
* pretraining on the wrong physics looks good against a network trained from
  scratch that was stopped early, and is worse than one that was not;
* a benchmark that was part of the pretraining data shows a gain that a new
  problem does not have;
* every planted mistake is caught by its own issue.

Usage:
    python reference_case.py                # one set of random fields, about 4 seconds
    python reference_case.py --table 20     # the same for 20 sets
    python reference_case.py --example good # the file for the study that passes

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_fine_tuning import check  # noqa: E402

PI = math.pi
CELLS, HORIZON = 32, 5  # lengths are in cells
LOSS = 0.004
USUAL, HIGH = (0.1, 0.4), (0.5, 0.7)  # conductivities
SAMPLES, STEPS, RUNS = 6, 100, 3

Field = list[float]


class Bar:
    """A ring or rod with a random initial temperature, and its exact temperature later."""

    def __init__(self, rng: random.Random, kind: str, loss: float = LOSS, flow: float = 0.0, conductivity: tuple[float, float] = USUAL,
                 step: float = 1.0, waves: int = 8, decay: float = 0.5) -> None:
        self.kind, self.conductivity = kind, rng.uniform(*conductivity)
        self.k, self.loss, self.flow = self.conductivity * step, loss * step, flow * step  # per time step
        ring = kind == "ring"
        self.waves = [((2 if ring else 1) * PI * m / CELLS, rng.gauss(0, 1) / m**decay, rng.uniform(0, 2 * PI) if ring else 0.0) for m in range(1, waves + 1)]
        self.mean = rng.uniform(-1, 1)
        self.ends = (rng.uniform(-1, 1), rng.uniform(-1, 1))

    def at(self, steps: int) -> Field:
        steepness = math.sqrt(self.loss / self.k)
        out = []
        for i in range(CELLS):
            x = i + 0.5
            if self.kind == "ring":
                value = self.mean * math.exp(-self.loss * steps)
            elif steepness > 0:
                value = (self.ends[0] * math.sinh(steepness * (CELLS - x)) + self.ends[1] * math.sinh(steepness * x)) / math.sinh(steepness * CELLS)
            else:
                value = self.ends[0] + (self.ends[1] - self.ends[0]) * x / CELLS
            for w, size, phase in self.waves:
                value += size * math.exp(-(self.k * w * w + self.loss) * steps) * math.sin(w * (x - self.flow * steps) + phase)
            out.append(value)
        return out


class Network:
    """The next temperature is the present one plus a weighted sum over the neighbours."""

    def __init__(self, knows_walls: bool = True, small: bool = False) -> None:
        self.knows_walls, self.small = knows_walls, small
        self.weights: Field = []

    def rows(self, u: Field, bar: Bar) -> list[Field]:
        if bar.kind == "ring" or not self.knows_walls:  # what lies beyond the last cell is the other end
            v = u[-3:] + u + u[:3]
        else:  # mirror the field at the wall so that the wall keeps its temperature
            a, b = bar.ends
            v = [2 * a - u[2], 2 * a - u[1], 2 * a - u[0], *u, 2 * b - u[-1], 2 * b - u[-2], 2 * b - u[-3]]
        t = (bar.k - 0.25) / 0.15
        out = []
        for i in range(3, CELLS + 3):
            if self.small:
                out.append([bar.k * (v[i - 1] - v[i]), bar.k * (v[i + 1] - v[i]), v[i]])
            else:
                near = [v[i + j] - v[i] for j in (-3, -2, -1, 1, 2, 3)] + [v[i]]
                out.append([x * power for power in (1.0, t, t * t) for x in near])
        return out

    def fit(self, samples: list[tuple[Bar, Field, Field]], steps: int, start: Field | random.Random) -> "Network":
        """Gradient descent with momentum on the squared error of one time step, from given or random weights."""
        table = [(row, b - a) for bar, now, later in samples for row, a, b in zip(self.rows(now, bar), now, later)]
        size = len(table[0][0])
        scale = [math.sqrt(sum(row[r] ** 2 for row, _ in table) / len(table)) for r in range(size)]
        columns = [[row[r] / scale[r] for row, _ in table] for r in range(size)]
        change = [y for _, y in table]
        curvature = [[sum(map(float.__mul__, p, q)) / len(table) for q in columns] for p in columns]
        pull = [sum(map(float.__mul__, p, change)) / len(table) for p in columns]
        weights = [start.gauss(0, 0.01) * s for s in scale] if isinstance(start, random.Random) else [w * s for w, s in zip(start, scale)]
        direction, largest = [1.0] * size, 1.0  # the largest eigenvalue sets the learning rate
        for _ in range(30):
            direction = [sum(map(float.__mul__, row, direction)) for row in curvature]
            largest = math.sqrt(sum(v * v for v in direction))
            direction = [v / largest for v in direction]
        speed = [0.0] * size
        for _ in range(steps):
            slope = [sum(map(float.__mul__, row, weights)) - p for row, p in zip(curvature, pull)]
            speed = [0.9 * s + g for s, g in zip(speed, slope)]
            weights = [w - s / largest for w, s in zip(weights, speed)]
        self.weights = [w / s for w, s in zip(weights, scale)]
        return self

    def error(self, bar: Bar, horizon: int) -> float:
        u = bar.at(0)
        for _ in range(horizon):
            u = [a + sum(map(float.__mul__, self.weights, row)) for a, row in zip(u, self.rows(u, bar))]
        return distance(u, bar.at(horizon))


def distance(u: Field, truth: Field) -> float:
    mean = sum(truth) / len(truth)
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(u, truth)) / sum((b - mean) ** 2 for b in truth))


def record(rng: random.Random, bars: list[Bar]) -> list[tuple[Bar, Field, Field]]:
    """Two time steps of each bar."""
    return [(bar, bar.at(n), bar.at(n + 1)) for bar in bars for n in (rng.randrange(HORIZON + 1), rng.randrange(HORIZON + 1))]


def study(seed: int) -> dict[str, Any]:
    """Pretrain three networks and build one study file for each situation."""
    rng = random.Random(seed)

    def bars(kinds: list[str], **options: Any) -> list[Bar]:
        return [Bar(rng, kind, **options) for kind in kinds]

    def pretrained(*parts: list[Bar]) -> Field:
        return Network().fit(record(rng, [bar for part in parts for bar in part]), 3000, rng).weights

    rings = bars(["ring"] * 40, loss=0.0)
    heat = pretrained(rings)
    moving = pretrained([Bar(rng, "ring", loss=0.0, flow=rng.uniform(0.3, 0.9)) for _ in range(40)])
    with_benchmark = pretrained(rings, bars(["rod"] * 20, conductivity=HIGH))
    both = ["ring", "rod"]

    def experiment(training: dict[str, Any], tests: list[Bar], start: Field = heat, horizon: int = HORIZON, scratch_steps: int = STEPS, knows_walls: bool = True) -> dict[str, Any]:
        """Errors of the four models. Each run has its own samples and random start, and all models of a run share the samples."""
        kinds, options = training.get("kinds", both), {k: v for k, v in training.items() if k != "kinds"}
        runs: dict[str, list[dict[str, float]]] = {"fine_tuned": [], "from_scratch": [], "small": []}
        names = [f"{bar.kind} {i + 1}" for i, bar in enumerate(tests)]
        for _ in range(RUNS):
            samples = record(rng, bars([kinds[i % len(kinds)] for i in range(SAMPLES)], **options))
            networks = {"fine_tuned": Network(knows_walls).fit(samples, STEPS, start), "from_scratch": Network(knows_walls).fit(samples, scratch_steps, rng),
                        "small": Network(small=True).fit(samples, STEPS, rng)}
            for name, network in networks.items():
                runs[name].append({n: network.error(bar, horizon) for n, bar in zip(names, tests)})
        models: dict[str, Any] = {name: {"samples": SAMPLES, "steps": scratch_steps if name == "from_scratch" else STEPS, "settings_tried": 1, "runs": r} for name, r in runs.items()}
        models["persistence"] = {"runs": [{n: distance(bar.at(0), bar.at(horizon)) for n, bar in zip(names, tests)}]}
        return models

    def file(tests: list[Bar], models: dict[str, Any], **changes: Any) -> dict[str, Any]:
        kinds = {"ring": "periodic", "rod": "fixed value"}
        covers = {"equation": ["heat equation"], "boundary": ["periodic"], "field": ["temperature"], "time_step": 1, "horizon": HORIZON, "cells": CELLS,
                  "conductivity": {"min": USUAL[0], "max": USUAL[1]}}
        found = sorted(bar.conductivity for bar in tests)
        target = {**covers, "equation": ["heat equation with loss"], "boundary": sorted({kinds[bar.kind] for bar in tests}), "conductivity": {"min": found[0], "max": found[-1]}}
        cases = [{"name": f"{bar.kind} {i + 1}", "boundary": kinds[bar.kind], "conductivity": bar.conductivity} for i, bar in enumerate(tests)]
        return {"stage": "result", "dataset": "own simulations", "pretraining": {"datasets": ["rings without loss"], "covers": covers | changes.pop("covers", {})},
                "target": target | changes.pop("target", {}), "cases": cases, "models": models} | changes

    tests = bars(both * 6)
    good = file(tests, experiment({}, tests))
    # Every sample is padded as a ring, and the average is taken over ten rings and two rods.
    mixed = bars(["ring"] * 10 + ["rod"] * 2)
    hidden = file(mixed, experiment({"kinds": ["ring"]}, mixed, knows_walls=False))
    only_rings = file(mixed[:10], {n: {**m, "runs": [{k: v for k, v in run.items() if "ring" in k} for run in m["runs"]]} for n, m in hidden["models"].items()},
                      target={"boundary": ["fixed value", "periodic"]})
    # The pretraining data are transported by a flow; the new problem has none.
    flow = {"covers": {"equation": ["advection-diffusion"]}}
    short, equal = (file(tests, experiment({}, tests, moving, scratch_steps=n), **flow) for n in (STEPS // 10, STEPS))
    quick = bars(both * 6, step=0.02)
    tiny = file(quick, experiment({"step": 0.02}, quick, horizon=1), target={"time_step": 0.02, "horizon": 0.02})
    smooth_options = {"waves": 3, "decay": 1.5}
    smooth = bars(["rod"] * 12, **smooth_options)
    easy = file(smooth, experiment({"kinds": ["rod"], **smooth_options}, smooth))
    benchmark = bars(["rod"] * 12, conductivity=HIGH)
    known, unknown = (file(benchmark, experiment({"kinds": ["rod"], "conductivity": HIGH}, benchmark, start), dataset="hot rods") for start in (with_benchmark, heat))
    known["pretraining"] = {"datasets": ["rings without loss", "Hot rods"], "covers": known["pretraining"]["covers"] | {
        "equation": ["heat equation", "heat equation with loss"], "boundary": ["periodic", "fixed value"], "conductivity": {"min": USUAL[0], "max": HIGH[1]}}}
    return {"good": good, "equal_steps": equal, "benchmark_not_pretrained": unknown, "mistakes": {
        "rods-hidden-in-average": hidden,
        "rods-never-tested": only_rings,
        "error-above-persistence": tiny,
        "scratch-stopped-early": short,
        "pretrained-on-other-physics": equal,
        "small-model-left-behind": easy,
        "benchmark-in-pretraining": known,
    }}


# mistake: issues that name it
PLANTED = dict([
    ("rods-hidden-in-average", {"gap-not-bridged"}),
    ("rods-never-tested", {"target-not-tested"}),
    ("error-above-persistence", {"worse-than-persistence"}),
    ("scratch-stopped-early", {"baseline-had-less-budget"}),
    ("pretrained-on-other-physics", {"no-gain-from-pretraining"}),
    ("small-model-left-behind", {"small-model-as-good"}),
    ("benchmark-in-pretraining", {"test-data-in-pretraining"}),
])


def evaluate(seed: int) -> dict[str, Any]:
    result = study(seed)
    good, plan, equal = check(result["good"]), check({**result["good"], "stage": "plan"}), check(result["equal_steps"])
    reports = {name: check(file) for name, file in result["mistakes"].items()}
    mutations = [{"name": name, "issues": sorted({i["code"] for i in reports[name]["issues"]}), "error": reports[name].get("error"),
                  "detected": expected <= {i["code"] for i in reports[name]["issues"]}} for name, expected in PLANTED.items()]
    hidden, early = reports["rods-hidden-in-average"], reports["scratch-stopped-early"]
    rods = hidden["gaps"]["boundary fixed value"]
    # The same benchmark, once as if nobody had noticed that the model was pretrained on it, once with a model that was not.
    known = result["mistakes"]["benchmark-in-pretraining"]
    unnoticed = check({**known, "pretraining": {**known["pretraining"], "datasets": ["rings without loss"]}})
    gain = {name: r["times_better_than"]["from_scratch"] for name, r in (("pretrained_on_it", unnoticed), ("not_pretrained_on_it", check(result["benchmark_not_pretrained"])))}
    checks = [
        {"name": "fine-tuning-is-worth-it-here", "error": good["error"], "times_better_than": good["times_better_than"], "passed": good["passed"]},
        {"name": "the-plan-names-what-is-new", "outside_pretraining": plan["outside_pretraining"],
         "passed": plan["passed"] and plan["outside_pretraining"] == ["equation heat equation with loss", "boundary fixed value"]},
        {"name": "the-average-hides-the-rods", "average": hidden["error"], "rods": rods,
         "passed": hidden["error"]["fine_tuned"] < hidden["error"]["small"] and rods["fine_tuned"] > rods["its_error"]},
        {"name": "the-gain-is-gone-with-equal-steps", "scratch_stopped_early": early["times_better_than"]["from_scratch"], "equal_steps": equal["times_better_than"]["from_scratch"],
         "passed": early["times_better_than"]["from_scratch"] > 2 * equal["times_better_than"]["from_scratch"]},
        {"name": "a-known-benchmark-inflates-the-gain", **gain, "passed": unnoticed["passed"] and gain["pretrained_on_it"] > gain["not_pretrained_on_it"]},
    ]
    return {"skill": "audit-fine-tuning", "checks": checks, "mutations": mutations, "passed": all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reference case for audit-fine-tuning")
    parser.add_argument("--table", type=int, metavar="SETS", help="repeat the case for this many sets of random fields")
    parser.add_argument("--example", choices=["good", *PLANTED], help="print one study file")
    args = parser.parse_args(argv)
    if args.example:
        result = study(1)
        print(json.dumps(result["good"] if args.example == "good" else result["mistakes"][args.example]))
        return 0
    if args.table:
        with ProcessPoolExecutor() as pool:
            reports = list(pool.map(evaluate, range(300, 300 + args.table)))
        gains = {name: median(r["checks"][0]["times_better_than"][name] for r in reports) for name in ("from_scratch", "small", "persistence")}
        print(json.dumps({"sets": args.table, "checks_passed": {c["name"]: sum(r["checks"][i]["passed"] for r in reports) for i, c in enumerate(reports[0]["checks"])},
                          "median_times_better_than": gains, "mistakes_detected": {name: sum(r["mutations"][i]["detected"] for r in reports) for i, name in enumerate(PLANTED)}}, indent=2))
        return 0
    report = evaluate(1)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
