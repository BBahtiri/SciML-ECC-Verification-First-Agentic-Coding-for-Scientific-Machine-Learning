"""Reference case for design-path-dependent-splits, in pure Python.

Data: 30 specimens of an elastic-plastic bar with linear kinematic
hardening. Each has its own yield stress and hardening modulus and follows
its own strain history, a few times the yield strain, so that a step can be
elastic or plastic depending on what came before. A sample is one time step: the inputs are
strain, strain increment, yield stress and hardening modulus, the target is
the stress. The plastic strain, which the stress depends on, is hidden.

Surrogate: the mean of the three nearest training samples. It stands for any
flexible model that can remember its training data.

Evidence reported:

* the same surrogate scored in five folds of random snapshots and in five
  folds of whole specimens: only the second number says how it does on new
  specimens, and it differs a lot from fold to fold;
* a split by specimen, and a split in time with a gap, pass every check;
* five seeded mistakes are caught, each by its own issue: random snapshots,
  windows that got their own group labels, a scaler fitted on all samples, a
  noisy copy of a training specimen in the test set, and a forecast split
  without a gap.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import copy
import heapq
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_splits import check, statistics  # noqa: E402

SPECIMENS, STEPS = 30, 60
YOUNG = 200e3  # MPa

Sample = dict[str, Any]


def specimen(index: int, rng: random.Random, strain_range: tuple[float, float] = (1.0, 2.5)) -> list[Sample]:
    """One loading history; strain_range is its amplitude in units of the yield strain."""
    yield_stress, hardening = rng.uniform(150, 450), rng.uniform(5e3, 40e3)
    amplitude = rng.uniform(*strain_range) * yield_stress / YOUNG
    slow, fast = (rng.uniform(1.5, 3.0), rng.uniform(0, 2 * math.pi)), (rng.uniform(4.0, 7.0), rng.uniform(0, 2 * math.pi))
    weight = rng.uniform(0.3, 0.8)

    def history(s: float) -> float:
        return math.sin(2 * math.pi * slow[0] * s + slow[1]) + weight * math.sin(2 * math.pi * fast[0] * s + fast[1])

    plastic, previous, samples = 0.0, 0.0, []
    for step in range(STEPS):
        strain = amplitude * (history(step / (STEPS - 1)) - history(0.0))
        trial = YOUNG * (strain - plastic) - hardening * plastic
        excess = abs(trial) - yield_stress
        if excess > 0:
            plastic += math.copysign(excess / (YOUNG + hardening), trial)
        samples.append({"id": f"{index:02d}-{step:02d}", "group": f"specimen {index:02d}", "time": step,
                        "input": [strain, strain - previous, yield_stress, hardening], "target": YOUNG * (strain - plastic)})
        previous = strain
    return samples


def with_scaler(samples: list[Sample], fit_on: tuple[str, ...] = ("train",), **extra: Any) -> dict[str, Any]:
    offset, width = statistics([s["input"] for s in samples if s["split"] in fit_on], "standard")
    return {"strategy": "by-group", "samples": samples, "scaler": {"kind": "standard", "offset": offset, "width": width}, **extra}


def fold_scores(samples: list[Sample], fold_of: Callable[[Sample], int], folds: int = 5) -> dict[str, float]:
    """R^2 of the three-nearest-neighbour surrogate, pooled over folds and in the worst and best fold.

    Every specimen is tested, on every fourth time step to save time.
    """
    pairs: list[list[tuple[float, float]]] = [[] for _ in range(folds)]
    for k in range(folds):
        train = [s for s in samples if fold_of(s) != k]
        _, width = statistics([s["input"] for s in train], "standard")
        known = [([v / w for v, w in zip(s["input"], width)], s["target"]) for s in train]
        for s in samples:
            if fold_of(s) == k and s["time"] % 4 == 0:
                here = [v / w for v, w in zip(s["input"], width)]
                nearest = heapq.nsmallest(3, [(math.dist(here, x), y) for x, y in known])
                pairs[k].append((s["target"], sum(y for _, y in nearest) / 3))

    def r2(values: list[tuple[float, float]]) -> float:
        mean = sum(y for y, _ in values) / len(values)
        return 1 - sum((y - p) ** 2 for y, p in values) / sum((y - mean) ** 2 for y, _ in values)

    single = [r2(part) for part in pairs]
    return {"r2": r2([pair for part in pairs for pair in part]), "worst_fold": min(single), "best_fold": max(single)}


def main() -> int:
    rng = random.Random(4)
    samples = [s for i in range(SPECIMENS) for s in specimen(i, rng)]
    order = list(range(SPECIMENS))
    rng.shuffle(order)
    part = {f"specimen {i:02d}": "test" if k < 6 else "validation" if k < 10 else "train" for k, i in enumerate(order)}

    def assign(rule: Callable[[Sample], str | None]) -> list[Sample]:
        return [{**s, "split": rule(s)} for s in samples if rule(s) is not None]

    by_specimen = with_scaler(assign(lambda s: part[s["group"]]))
    draw = random.Random(8)
    lottery = {s["id"]: draw.choices(("train", "validation", "test"), (20, 4, 6))[0] for s in samples}
    snapshots = with_scaler(assign(lambda s: lottery[s["id"]]))

    def in_time(gap: int) -> dict[str, Any]:
        first, second = 34, 34 + gap + 6
        rule = lambda s: ("train" if s["time"] < first else "validation" if first + gap <= s["time"] < second  # noqa: E731
                          else "test" if s["time"] >= second + gap else None)
        return with_scaler(assign(rule), strategy="by-time")

    honest, forecast = check(by_specimen), check(in_time(6))

    def windows() -> dict[str, Any]:
        labels = random.Random(2)
        split_of = {(g, w): labels.choices(("train", "validation", "test"), (20, 4, 6))[0] for g in part for w in range(STEPS // 10)}
        return with_scaler([{**s, "group": f"{s['group']} window {s['time'] // 10}", "split": split_of[s["group"], s["time"] // 10]} for s in samples])

    def scaler_on_everything() -> dict[str, Any]:
        return with_scaler(copy.deepcopy(by_specimen["samples"]), fit_on=("train", "validation", "test"))

    def noisy_copy() -> dict[str, Any]:
        noise = random.Random(6)
        source = next(g for g, split in part.items() if split == "train")
        extra = [{**s, "id": f"copy-{s['id']}", "group": "specimen 99", "split": "test", "input": [v * (1 + noise.gauss(0, 0.002)) for v in s["input"]]}
                 for s in by_specimen["samples"] if s["group"] == source]
        return with_scaler(by_specimen["samples"] + extra)

    defects = [
        ("trajectory-split-leakage", lambda: snapshots, "group-crosses-splits"),
        ("windows-labelled-as-groups", windows, "continues-training-group"),
        ("scaler-fitted-on-all-samples", scaler_on_everything, "scaler-fitted-on-test-data"),
        ("noisy-copy-in-test-set", noisy_copy, "near-duplicates"),
        ("forecast-split-without-gap", lambda: in_time(0), "gap-too-short"),
    ]
    mutations = []
    for name, build, expected in defects:
        codes = [i["code"] for i in check(build())["issues"]]
        mutations.append({"name": name, "issues": codes, "detected": expected in codes})

    shuffled = random.Random(12)
    fold_of_sample = {s["id"]: shuffled.randrange(5) for s in samples}
    fold_of_specimen = {f"specimen {i:02d}": k % 5 for k, i in enumerate(order)}
    snapshot_score = fold_scores(samples, lambda s: fold_of_sample[s["id"]])
    specimen_score = fold_scores(samples, lambda s: fold_of_specimen[s["group"]])
    checks = [
        {"name": "split-by-specimen-passes", "issues": honest["issues"], "proximity": honest["proximity"], "passed": honest["passed"]},
        {"name": "split-in-time-with-gap-passes", "issues": forecast["issues"], "passed": forecast["passed"]},
        {"name": "random-snapshots-flatter-the-surrogate", "random_snapshots": snapshot_score, "unseen_specimens": specimen_score,
         "passed": specimen_score["r2"] < snapshot_score["r2"] - 0.15},
        {"name": "membership-hash-is-stable", "passed": check(by_specimen, honest["membership_sha256"])["passed"]
         and not check(snapshots, honest["membership_sha256"])["passed"]},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    print(json.dumps({"skill": "design-path-dependent-splits", "samples": honest["samples"], "groups": honest["groups"],
                      "checks": checks, "mutations": mutations, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
