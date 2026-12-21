"""Reference case for quantify-uncertainty, in pure Python.

Data: y = sin(2 pi x) + noise on [0, 1], with a noise level that grows from
0.05 to 0.20 across the interval. The model is a five-nearest-neighbour
regressor; the ensemble is five bootstrap copies of it. Training,
calibration and test sets are drawn separately with a fixed seed.

Evidence reported:

* split and normalised conformal intervals reach 90% coverage on the test
  set, within 3 points;
* the finite-sample rank rule gives an infinite interval when the
  calibration set is too small;
* the training-domain flag marks extrapolated inputs and leaves in-range
  inputs alone;
* three seeded mistakes are caught: calibrating on training residuals,
  reading an ensemble spread as a 90% interval, and trusting the interval
  outside the training range.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from uncertainty import (  # noqa: E402
    TrainingDomain,
    conformal_quantile,
    coverage,
    ensemble_summary,
    normalised_conformal,
    split_conformal,
)

ALPHA = 0.1
SLACK = 0.03
NEIGHBOURS = 5


def truth(x: float) -> float:
    return math.sin(2 * math.pi * x)


def noise_level(x: float) -> float:
    return 0.05 + 0.15 * min(max(x, 0.0), 1.0)


def sample(rng: random.Random, count: int, low: float = 0.0, high: float = 1.0) -> list[tuple[float, float]]:
    points = []
    for _ in range(count):
        x = rng.uniform(low, high)
        points.append((x, truth(x) + rng.gauss(0.0, noise_level(x))))
    return points


class NearestNeighbours:
    def __init__(self, data: list[tuple[float, float]], k: int = NEIGHBOURS) -> None:
        self.data = sorted(data)
        self.k = k

    def predict(self, x: float) -> float:
        nearest = sorted(self.data, key=lambda item: abs(item[0] - x))[: self.k]
        return sum(y for _, y in nearest) / len(nearest)


def main() -> int:
    rng = random.Random(7)
    train, calibration, test = sample(rng, 200), sample(rng, 500), sample(rng, 2000)
    outside = sample(rng, 200, 1.1, 1.4)

    model = NearestNeighbours(train)
    members = [NearestNeighbours([rng.choice(train) for _ in train]) for _ in range(5)]

    def predictions(data: list[tuple[float, float]]) -> list[float]:
        return [model.predict(x) for x, _ in data]

    def spreads(data: list[tuple[float, float]]) -> list[float]:
        _, spread = ensemble_summary([[m.predict(x) for x, _ in data] for m in members])
        return spread

    targets = {name: [y for _, y in data] for name, data in (("cal", calibration), ("test", test), ("train", train), ("outside", outside))}
    cal_pred, test_pred = predictions(calibration), predictions(test)
    cal_spread, test_spread = spreads(calibration), spreads(test)

    half_width = split_conformal(cal_pred, targets["cal"], ALPHA)
    split_coverage = coverage(test_pred, targets["test"], [half_width] * len(test))
    factor = normalised_conformal(cal_pred, targets["cal"], cal_spread, ALPHA)
    normalised_widths = [factor * s for s in test_spread]
    normalised_coverage = coverage(test_pred, targets["test"], normalised_widths)

    def regime_coverage(widths: list[float], low: float, high: float) -> float:
        rows = [(p, y, w) for (x, y), p, w in zip(test, test_pred, widths) if low <= x < high]
        return coverage([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows])

    regimes = {
        "split_low_noise_half": regime_coverage([half_width] * len(test), 0.0, 0.5),
        "split_high_noise_half": regime_coverage([half_width] * len(test), 0.5, 1.0),
        "normalised_low_noise_half": regime_coverage(normalised_widths, 0.0, 0.5),
        "normalised_high_noise_half": regime_coverage(normalised_widths, 0.5, 1.0),
    }

    domain = TrainingDomain([[x] for x, _ in train])
    inside_flagged = sum(domain.flag([x])["outside"] for x, _ in test) / len(test)
    outside_flagged = sum(domain.flag([x])["outside"] for x, _ in outside) / len(outside)

    target = 1.0 - ALPHA
    checks = [
        {"name": "split-conformal-coverage", "value": split_coverage, "passed": abs(split_coverage - target) <= SLACK},
        {"name": "normalised-conformal-coverage", "value": normalised_coverage, "passed": abs(normalised_coverage - target) <= SLACK},
        {
            "name": "finite-sample-rank-rule",
            "passed": conformal_quantile(list(range(9)), ALPHA) == 8 and math.isinf(conformal_quantile(list(range(8)), ALPHA)),
        },
        {"name": "in-range-inputs-not-flagged", "value": inside_flagged, "passed": inside_flagged <= 0.05},
        {"name": "extrapolated-inputs-flagged", "value": outside_flagged, "passed": outside_flagged >= 0.95},
    ]

    train_width = split_conformal(predictions(train), targets["train"], ALPHA)
    train_calibrated = coverage(test_pred, targets["test"], [train_width] * len(test))
    gaussian = coverage(test_pred, targets["test"], [1.645 * s for s in test_spread])
    outside_coverage = coverage(predictions(outside), targets["outside"], [half_width] * len(outside))
    mutations = [
        {"name": "calibrate-on-training-residuals", "coverage": train_calibrated, "detected": train_calibrated < target - SLACK},
        {"name": "ensemble-spread-as-interval", "coverage": gaussian, "detected": gaussian < target - SLACK},
        {"name": "interval-trusted-outside-training-range", "coverage": outside_coverage, "detected": outside_coverage < target - SLACK},
    ]

    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    report = {
        "skill": "quantify-uncertainty",
        "alpha": ALPHA,
        "split_half_width": half_width,
        "normalised_factor": factor,
        "mean_normalised_half_width": sum(normalised_widths) / len(normalised_widths),
        "per_regime_coverage": regimes,
        "checks": checks,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
