"""Error bands with a coverage guarantee, and flags for inputs outside the training data.

Pure Python. Three tools:

* split conformal intervals: from absolute residuals on a calibration set
  that the model never saw, ``prediction +/- q`` covers a new target with
  probability at least 1 - alpha, if calibration and new data are
  exchangeable;
* normalised conformal intervals: the same with scores ``|residual| / spread``
  (an ensemble standard deviation, say), so bands widen where the model is
  unsure;
* an out-of-distribution flag: an input is flagged when it leaves the box of
  the training inputs or lies farther from its nearest training input than
  any training input lies from its own nearest neighbour, times a margin.

Usage:
    python uncertainty.py --calibration CAL.json --test TEST.json [--alpha 0.1] [--training TRAIN.json]

Each JSON file holds ``predictions`` and ``targets`` (lists of numbers) and
optionally ``spread`` and ``inputs`` (lists of coordinate lists). Prints a
JSON report with the interval half-width, the coverage on the test set and,
with --training, the share of test inputs flagged as outside the training
data. Exits 0 when the test coverage is at least 1 - alpha - slack.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Sequence


def conformal_quantile(scores: Sequence[float], alpha: float) -> float:
    """The ceil((n + 1)(1 - alpha))-th smallest score; infinite if n is too small."""
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must lie in (0, 1)")
    n = len(scores)
    rank = math.ceil((n + 1) * (1.0 - alpha))
    if rank > n:
        return math.inf
    return sorted(scores)[rank - 1]


def split_conformal(
    calibration_predictions: Sequence[float], calibration_targets: Sequence[float], alpha: float
) -> float:
    """Half-width q of the interval prediction +/- q."""
    scores = [abs(y - p) for p, y in zip(calibration_predictions, calibration_targets)]
    return conformal_quantile(scores, alpha)


def normalised_conformal(
    calibration_predictions: Sequence[float],
    calibration_targets: Sequence[float],
    calibration_spread: Sequence[float],
    alpha: float,
    floor: float = 1e-12,
) -> float:
    """Factor q of the interval prediction +/- q * spread."""
    scores = [
        abs(y - p) / max(s, floor)
        for p, y, s in zip(calibration_predictions, calibration_targets, calibration_spread)
    ]
    return conformal_quantile(scores, alpha)


def coverage(
    predictions: Sequence[float], targets: Sequence[float], half_widths: Sequence[float]
) -> float:
    inside = sum(abs(y - p) <= w for p, y, w in zip(predictions, targets, half_widths))
    return inside / len(targets)


def ensemble_summary(members: Sequence[Sequence[float]]) -> tuple[list[float], list[float]]:
    """Mean and sample standard deviation over ensemble members, point by point."""
    count = len(members)
    if count < 2:
        raise ValueError("an ensemble needs at least two members")
    means, spreads = [], []
    for values in zip(*members):
        mean = sum(values) / count
        means.append(mean)
        spreads.append(math.sqrt(sum((v - mean) ** 2 for v in values) / (count - 1)))
    return means, spreads


def distance(a: Sequence[float], b: Sequence[float], scales: Sequence[float]) -> float:
    return math.sqrt(sum(((x - y) / s) ** 2 for x, y, s in zip(a, b, scales)))


class TrainingDomain:
    """Box and nearest-neighbour envelope of the training inputs."""

    def __init__(self, inputs: Sequence[Sequence[float]], margin: float = 1.5) -> None:
        if len(inputs) < 2:
            raise ValueError("need at least two training inputs")
        dims = len(inputs[0])
        self.inputs = [list(point) for point in inputs]
        self.low = [min(p[d] for p in inputs) for d in range(dims)]
        self.high = [max(p[d] for p in inputs) for d in range(dims)]
        self.scales = [(h - l) or 1.0 for l, h in zip(self.low, self.high)]
        self.reach = margin * max(self.nearest(point, skip_self=True) for point in self.inputs)

    def nearest(self, point: Sequence[float], skip_self: bool = False) -> float:
        best = math.inf
        for other in self.inputs:
            d = distance(point, other, self.scales)
            if skip_self and d == 0.0:
                continue
            best = min(best, d)
        return best

    def flag(self, point: Sequence[float]) -> dict[str, object]:
        outside_box = [
            d for d, (value, l, h) in enumerate(zip(point, self.low, self.high)) if value < l or value > h
        ]
        gap = self.nearest(point)
        return {
            "outside": bool(outside_box) or gap > self.reach,
            "outside_box_dimensions": outside_box,
            "nearest_distance": gap,
            "reach": self.reach,
        }


def load(path: Path) -> dict[str, list]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if len(data["predictions"]) != len(data["targets"]):
        raise ValueError(f"{path}: predictions and targets differ in length")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Conformal error bands and out-of-distribution flags")
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--test", type=Path, required=True)
    parser.add_argument("--training", type=Path)
    parser.add_argument("--alpha", type=float, default=0.1)
    parser.add_argument("--slack", type=float, default=0.03, help="allowed shortfall in test coverage")
    args = parser.parse_args(argv)
    try:
        cal, test = load(args.calibration), load(args.test)
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"error": str(error)}))
        return 2

    report: dict[str, object] = {"alpha": args.alpha, "calibration_size": len(cal["targets"])}
    half_width = split_conformal(cal["predictions"], cal["targets"], args.alpha)
    widths = [half_width] * len(test["targets"])
    report["split_conformal"] = {
        "half_width": half_width,
        "test_coverage": coverage(test["predictions"], test["targets"], widths),
    }
    if "spread" in cal and "spread" in test:
        factor = normalised_conformal(cal["predictions"], cal["targets"], cal["spread"], args.alpha)
        scaled = [factor * s for s in test["spread"]]
        report["normalised_conformal"] = {
            "factor": factor,
            "mean_half_width": sum(scaled) / len(scaled),
            "test_coverage": coverage(test["predictions"], test["targets"], scaled),
        }
    if args.training is not None and "inputs" in test:
        domain = TrainingDomain(json.loads(args.training.read_text(encoding="utf-8"))["inputs"])
        flags = [domain.flag(point)["outside"] for point in test["inputs"]]
        report["outside_training_share"] = sum(flags) / len(flags)
    target = 1.0 - args.alpha - args.slack
    coverages = [block["test_coverage"] for key, block in report.items() if isinstance(block, dict)]
    report["passed"] = all(c >= target for c in coverages)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
