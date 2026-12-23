"""Find leakage between the training, validation and test samples of trajectories.

Usage:
    python check_splits.py SPLITS.json [--expect-hash HASH] [--max-samples 600]

SPLITS.json lists every sample with its split, its group (the trajectory,
specimen or simulation it was cut from), its time and its model input;
references/splits-format.md describes it. The script checks that

* no group crosses splits (strategy "by-group"), or that every group is cut
  once in time with a gap longer than the data's own memory (strategy
  "by-time", for forecasting a system you have already seen);
* no test group continues or overlaps a training group in time and state,
  which happens when windows of one trajectory were given their own labels;
* no test group is a copied and slightly changed training group. A copy is
  far closer to the training inputs than separate training groups are to
  each other, and moves in step with one of them;
* the scaler was fitted on the training samples only.

It also prints a hash of the split membership, to store with the results
and to compare later with --expect-hash.

Prints a JSON report whose issues each carry a code. Exits 0 when there are
no issues, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

SPLITS = ("train", "validation", "test")
STRATEGIES = ("by-group", "by-time")
COPY = 0.05  # median distance to training, relative to the distance between training groups
CLOSE = 0.25  # the same, for a warning: a noisier copy, or an honest neighbour
IN_STEP = 0.6  # share of steps in which the nearest training sample advances with the test sample
IDENTICAL = 0.01  # the distance that counts for groups too short to judge steps
SCALER_TOLERANCE = 1e-3  # in units of the training standard deviation

Vector = list[float]


def statistics(rows: list[Vector], kind: str) -> tuple[Vector, Vector]:
    """Offset and width of a scaler: mean and standard deviation, or minimum and range."""
    columns = list(zip(*rows))
    if kind == "minmax":
        return [min(c) for c in columns], [max(c) - min(c) for c in columns]
    means = [sum(c) / len(c) for c in columns]
    return means, [math.sqrt(sum((v - m) ** 2 for v in c) / len(c)) for c, m in zip(columns, means)]


def memory(series: list[tuple[float, Vector]]) -> float | None:
    """Time after which the autocorrelation of a trajectory first falls below 1/e, assuming even spacing."""
    series = sorted(series, key=lambda item: item[0])
    n = len(series)
    if n < 4:
        return None
    columns = [[v - sum(c) / n for v in c] for c in zip(*(state for _, state in series))]
    columns = [c for c in columns if sum(v * v for v in c) > 0]
    if not columns:
        return None
    step = (series[-1][0] - series[0][0]) / (n - 1)
    for lag in range(1, n):
        value = sum(sum(a * b for a, b in zip(c, c[lag:])) / sum(v * v for v in c) for c in columns) / len(columns)
        if value < 1 / math.e:
            return lag * step
    return n * step


def continued(first: list[tuple[float, Vector]], second: list[tuple[float, Vector]]) -> bool:
    """Whether two groups, sorted by time, look like pieces of one trajectory: joined end to start, or equal where they overlap."""
    steps = [(b[0] - a[0], math.dist(a[1], b[1])) for part in (first, second) for a, b in zip(part, part[1:])]
    if not steps:
        return False
    time_step, stride = median(t for t, _ in steps), median(d for _, d in steps)
    for a, b in ((first, second), (second, first)):
        if 0 < b[0][0] - a[-1][0] <= 1.5 * time_step:
            return math.dist(a[-1][1], b[0][1]) <= 2 * stride
    by_time = {round(t / time_step, 3): x for t, x in first} if time_step > 0 else {}
    shared = [math.dist(by_time[k], x) for k, x in ((round(t / time_step, 3), x) for t, x in second) if k in by_time] if by_time else []
    return len(shared) >= 2 and max(shared) <= 1e-6


def membership_hash(samples: list[dict[str, Any]]) -> str:
    lines = sorted(f"{s['id']}\t{s['group']}\t{s['split']}" for s in samples)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def check(data: dict[str, Any], expected_hash: str | None = None, max_samples: int = 600) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def issue(code: str, message: str) -> None:
        issues.append({"code": code, "message": message})

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    samples, strategy = data["samples"], data["strategy"]
    if strategy not in STRATEGIES:
        raise ValueError(f"strategy must be one of {', '.join(STRATEGIES)}")
    ids = [str(s["id"]) for s in samples]
    if len(set(ids)) != len(ids):
        issue("duplicate-id", "a sample id appears twice")
    size = len(samples[0]["input"]) if samples else 0
    for s in samples:
        if s["split"] not in SPLITS:
            raise ValueError(f"sample {s['id']} has split {s['split']!r}")
        if len(s["input"]) != size or size == 0 or not all(math.isfinite(v) for v in s["input"]):
            raise ValueError(f"sample {s['id']} needs {size} finite input values")
    by_split = {split: [s for s in samples if s["split"] == split] for split in SPLITS}
    if not by_split["train"] or not by_split["test"]:
        raise ValueError("give at least one training and one test sample")
    if not by_split["validation"]:
        warn("no-validation-set", "without a validation set, model selection tends to happen on the test set")

    groups: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for s in samples:
        groups.setdefault(str(s["group"]), {}).setdefault(s["split"], []).append(s)

    # Groups and time blocks.
    crossing = sorted(g for g, parts in groups.items() if len(parts) > 1)
    if strategy == "by-group":
        if crossing:
            issue("group-crosses-splits", f"{len(crossing)} of {len(groups)} groups have samples in more than one split, for example {crossing[0]}")
    else:
        interleaved, narrow, unknown = [], [], []
        for name in crossing:
            parts = groups[name]
            present = [p for p in SPLITS if p in parts]
            # The first part only: samples dropped to make the gap would break the even spacing.
            own = float(data["gap"]) if "gap" in data else memory([(float(s["time"]), s["input"]) for s in parts[present[0]]])
            if own is None:
                unknown.append(name)
            for earlier, later in zip(present, present[1:]):
                gap = min(float(s["time"]) for s in parts[later]) - max(float(s["time"]) for s in parts[earlier])
                if gap <= 0:
                    interleaved.append(name)
                elif own is not None and gap < own:
                    narrow.append((gap / own, gap, own, name))
        if interleaved:
            issue("times-interleaved", f"in {len(set(interleaved))} groups later splits do not lie wholly after earlier ones, for example {interleaved[0]}")
        if narrow:
            _, gap, own, name = min(narrow)
            issue("gap-too-short", f"in {len({n for *_, n in narrow})} groups the gap between splits is shorter than the memory of the data, for example {gap:.3g} against {own:.3g} in {name}")
        if unknown:
            warn("gap-not-tested", f"the memory of {len(unknown)} groups could not be estimated from their inputs, for example {unknown[0]}; give a gap")

    # Distances, in units of the training spread.
    _, widths = statistics([s["input"] for s in by_split["train"]], "standard")

    def curves(split: str) -> dict[str, list[tuple[float, Vector]]]:
        out: dict[str, list[tuple[float, Vector]]] = {}
        for s in by_split[split]:
            out.setdefault(str(s["group"]), []).append((float(s["time"]), [v / w if w > 0 else 0.0 for v, w in zip(s["input"], widths)]))
        return {g: sorted(c, key=lambda item: item[0]) for g, c in out.items()}

    training = curves("train")
    if strategy == "by-group":
        for split in ("validation", "test"):
            joined = [(g, h) for g, c in curves(split).items() for h, other in training.items() if g != h and continued(c, other)]
            if joined:
                issue("continues-training-group", f"{len({g for g, _ in joined})} {split} groups continue or overlap a training group, for example {joined[0][0]} and {joined[0][1]}: windows of one trajectory need one label")

    proximity: dict[str, Any] = {"between_training_groups": None, "groups": {}}
    if strategy == "by-group" and len(training) < 2:
        warn("near-duplicates-not-tested", "all training samples come from one group, so there is no distance between groups to compare with")
    elif strategy == "by-group":
        known = [(x, g, t) for g, curve in training.items() for t, x in curve]
        probe = known if len(known) <= max_samples // 2 else random.Random(0).sample(known, max_samples // 2)
        usual = median(min(math.dist(x, y) for y, h, _ in known if h != g) for x, g, _ in probe)
        proximity["between_training_groups"] = usual
        for split in ("validation", "test"):
            candidates = {g: c for g, c in curves(split).items() if g not in training}
            copies, neighbours = [], []
            for name, curve in sorted(candidates.items()):
                # Consecutive samples, from the middle of the group.
                length = min(len(curve), max(12, max_samples // len(candidates)))
                start = (len(curve) - length) // 2
                part = curve[start : start + length]
                nearest = [min((math.dist(x, y), h, t) for y, h, t in known) for _, x in part]
                ratio = median(d for d, _, _ in nearest) / usual if usual > 0 else 0.0
                in_step = None
                if length >= 5:
                    moves = [(b[0] - a[0], n[2] - m[2], m[1] == n[1]) for a, b, m, n in zip(part, part[1:], nearest, nearest[1:])]
                    in_step = sum(same and abs(moved - step) < 0.5 * step for step, moved, same in moves) / len(moves)
                proximity["groups"][name] = {"split": split, "relative_distance": ratio, "in_step": in_step}
                found = (ratio, name, Counter(h for _, h, _ in nearest).most_common(1)[0][0])
                if in_step is None:
                    copies += [found] if ratio < IDENTICAL else []
                elif in_step >= IN_STEP and ratio < CLOSE:
                    (copies if ratio < COPY else neighbours).append(found)
            if copies:
                ratio, name, source = min(copies)
                issue("near-duplicates", f"{len(copies)} {split} groups repeat a training group, for example {name} follows {source} at {ratio:.2g} of the usual distance between groups: a copy, or a case that tests nothing new")
            if neighbours:
                ratio, name, source = min(neighbours)
                warn("close-to-training", f"{len(neighbours)} {split} groups move closely along a training group, for example {name} along {source} at {ratio:.2g} of the usual distance: find out whether one was made from the other")

    # Scaler.
    scaler = data.get("scaler")
    scaler_report = None
    if scaler is None:
        warn("scaler-not-given", "the fitted scaler was not given, so leakage through normalisation was not tested")
    else:
        kind = scaler.get("kind", "standard")
        if kind not in ("standard", "minmax"):
            raise ValueError("scaler kind must be standard or minmax")
        offset, width = [float(v) for v in scaler["offset"]], [float(v) for v in scaler["width"]]
        if len(offset) != size or len(width) != size:
            raise ValueError(f"the scaler needs {size} offsets and widths")

        def mismatch(rows: list[dict[str, Any]]) -> float:
            o, w = statistics([s["input"] for s in rows], kind)
            return max(max(abs(a - b), abs(c - d)) / (u if u > 0 else 1.0) for a, b, c, d, u in zip(offset, o, width, w, widths))

        off = {"training_only": mismatch(by_split["train"]), "training_and_validation": mismatch(by_split["train"] + by_split["validation"]), "all_samples": mismatch(samples)}
        scaler_report = off
        if off["training_only"] > SCALER_TOLERANCE:
            best = min(off, key=lambda key: off[key])
            if best != "training_only" and off[best] <= SCALER_TOLERANCE:
                issue("scaler-fitted-on-test-data", f"the scaler matches the statistics of {best.replace('_', ' ')}, not those of the training samples")
            else:
                issue("scaler-unexplained", f"the scaler differs from the training statistics by {off['training_only']:.2g} standard deviations and matches no other set")

    digest = membership_hash(samples)
    if expected_hash is not None and digest != expected_hash:
        issue("membership-changed", "the split membership differs from the stored hash")
    return {
        "strategy": strategy,
        "samples": {split: len(part) for split, part in by_split.items()},
        "groups": {split: len({str(s["group"]) for s in part}) for split, part in by_split.items()},
        "proximity": proximity,
        "scaler_mismatch": scaler_report,
        "membership_sha256": digest,
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find leakage between splits of trajectories")
    parser.add_argument("splits", type=Path)
    parser.add_argument("--expect-hash", help="membership hash stored with earlier results")
    parser.add_argument("--max-samples", type=int, default=600, help="about how many samples of each split are compared with all training samples")
    args = parser.parse_args(argv)
    try:
        report = check(json.loads(args.splits.read_text(encoding="utf-8")), args.expect_hash, args.max_samples)
    except KeyError as error:
        print(json.dumps({"error": f"missing field {error}"}))
        return 2
    except (OSError, ValueError, TypeError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
