"""Sampling designs for solver parameter sweeps, with split assignment.

Pure Python. Designs:

* ``lhs``: Latin hypercube, one sample per stratum in every parameter;
* ``halton``: a low-discrepancy sequence (bases 2, 3, 5, ...), skipping the
  first point;
* ``grid``: a full factorial grid with ``levels`` values per parameter.

Parameters may be sampled on a ``linear`` or ``log`` scale. Cases are split
into train, validation and test sets either at random or, for an
extrapolation test, by holding out the top fraction of one parameter's range.

Usage:
    python design.py SWEEP.json > cases.json

SWEEP.json:
    {"parameters": {"q": {"range": [500, 1500]}, "EA": {"range": [1e6, 1e8], "scale": "log"}},
     "fixed": {"L": 2.0},
     "design": "lhs", "samples": 64, "seed": 0,
     "split": {"strategy": "random", "validation": 0.15, "test": 0.15}}
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

PRIMES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47)


def latin_hypercube(samples: int, dims: int, rng: random.Random) -> list[list[float]]:
    columns = []
    for _ in range(dims):
        strata = [(i + rng.random()) / samples for i in range(samples)]
        rng.shuffle(strata)
        columns.append(strata)
    return [[columns[d][i] for d in range(dims)] for i in range(samples)]


def radical_inverse(index: int, base: int) -> float:
    result, fraction = 0.0, 1.0 / base
    while index > 0:
        index, digit = divmod(index, base)
        result += digit * fraction
        fraction /= base
    return result


def halton(samples: int, dims: int) -> list[list[float]]:
    if dims > len(PRIMES):
        raise ValueError(f"halton supports at most {len(PRIMES)} parameters")
    return [[radical_inverse(i + 1, PRIMES[d]) for d in range(dims)] for i in range(samples)]


def grid(levels: int, dims: int) -> list[list[float]]:
    if levels < 2:
        raise ValueError("a grid needs at least two levels")
    axis = [i / (levels - 1) for i in range(levels)]
    return [list(point) for point in itertools.product(axis, repeat=dims)]


def to_value(unit: float, spec: dict[str, Any]) -> float:
    low, high = (float(v) for v in spec["range"])
    if spec.get("scale", "linear") == "log":
        if low <= 0 or high <= 0:
            raise ValueError("a log scale needs a positive range")
        return math.exp(math.log(low) + unit * (math.log(high) - math.log(low)))
    return low + unit * (high - low)


def assign_splits(cases: list[dict[str, Any]], split: dict[str, Any], rng: random.Random) -> None:
    strategy = split.get("strategy", "random")
    validation, test = float(split.get("validation", 0.15)), float(split.get("test", 0.15))
    if strategy == "random":
        order = list(range(len(cases)))
        rng.shuffle(order)
        n_test, n_val = round(test * len(cases)), round(validation * len(cases))
        for rank, index in enumerate(order):
            cases[index]["split"] = "test" if rank < n_test else "validation" if rank < n_test + n_val else "train"
    elif strategy == "extrapolation":
        name = split["parameter"]
        values = sorted(case["parameters"][name] for case in cases)
        threshold = values[max(0, math.ceil((1 - test) * len(values)) - 1)]
        inside = [c for c in cases if c["parameters"][name] <= threshold]
        for case in cases:
            case["split"] = "test" if case["parameters"][name] > threshold else "train"
        order = list(range(len(inside)))
        rng.shuffle(order)
        for rank in order[: round(validation * len(cases))]:
            inside[rank]["split"] = "validation"
    else:
        raise ValueError(f"unknown split strategy {strategy!r}")


def build(sweep: dict[str, Any]) -> list[dict[str, Any]]:
    names = sorted(sweep["parameters"])
    rng = random.Random(int(sweep.get("seed", 0)))
    design = sweep.get("design", "lhs")
    if design == "lhs":
        units = latin_hypercube(int(sweep["samples"]), len(names), rng)
    elif design == "halton":
        units = halton(int(sweep["samples"]), len(names))
    elif design == "grid":
        units = grid(int(sweep["levels"]), len(names))
    else:
        raise ValueError(f"unknown design {design!r}")
    fixed = {key: float(value) for key, value in sweep.get("fixed", {}).items()}
    cases = []
    for index, point in enumerate(units):
        parameters = {**fixed, **{name: to_value(u, sweep["parameters"][name]) for name, u in zip(names, point)}}
        cases.append({"id": f"case-{index:05d}", "parameters": parameters, "group": f"case-{index:05d}"})
    assign_splits(cases, sweep.get("split", {}), rng)
    return cases


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sampling design for a solver sweep")
    parser.add_argument("sweep", type=Path)
    args = parser.parse_args(argv)
    try:
        cases = build(json.loads(args.sweep.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps({"cases": cases}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
