"""Name the cause of a failed PINN training from measurements, before anything is changed.

Usage:
    python triage.py MEASUREMENTS.json

MEASUREMENTS.json holds what references/measurements.md tells you to log:
the residual on a known field, the loss and gradient norm of every term from
the first step on, the mismatch of every condition, and the residual on
fresh, evenly spaced points at the start and the end. The script tests, in
the order in which causes have to be removed:

* equation-wrong: a field that solves the equation has a residual;
* not-finite: a logged value is not a number;
* too-few-points: the residual between the training points is far larger;
* high-frequencies-missing: the residual fell at low frequencies only. A
  network that is too small often looks the same;
* condition-starved: the boundary or initial condition that is missed most
  had a far smaller gradient than the equation, at the start and once more
  in the first third;
* early-times-unsolved: the residual sits in the first tenth of the time;
* still-learning: the loss was still falling when training ended;
* unexplained: the residual stays large and none of the above shows, which
  points to a network that is too small or an optimizer that is stuck.

The first cause in the list is the one to remove first. Measure again before
you go on to the next.

Prints a JSON report whose issues each carry a code. Exits 0 when no cause
was found, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from statistics import median
from typing import Any

EQUATION = 1e-3  # residual on a known field, relative to the largest term
RESIDUAL = 0.1  # below this, relative to the largest term, the residual is no reason for a failure
UNFINISHED = 0.05  # the same for a loss that is still falling
BETWEEN = 3.0  # residual on fresh points over that on training points
MISMATCH = 0.02  # of a condition, relative to the range of the solution
STARVED = 10.0  # gradient norm of the equation over that of the condition
EARLY = 0.5  # share of the squared residual in the first tenth of the time
LEFT, GONE = 0.8, 0.2  # share of a frequency band's residual that is left: not learnt, learnt
PRESENT, TRACE = 0.05, 0.005  # share of the starting residual that makes a band count as not learnt, as learnt
FALLING = 1.05  # median loss in the fourth fifth of the steps over that in the last fifth

ADVICE = {
    "equation-wrong": ("Correct the residual or its derivatives. Test it with add-manufactured-solution-test.",
                       "The residual of the known field drops to rounding error. Discard every earlier run."),
    "not-finite": ("Find the first step and term that is not finite. Look at divisions, roots and logarithms of the output, then halve the learning rate.",
                   "Every logged value stays finite."),
    "too-few-points": ("Draw new collocation points every few steps, or use several times as many.",
                       "The residual on fresh points falls to that on the training points."),
    "high-frequencies-missing": ("Add Fourier features or widen the input weights to the highest frequency in the data, or split the domain. If the input weights cover them already, double the width.",
                                 "The residual in the upper bands falls like that in the lower ones."),
    "condition-starved": ("Build the condition into the network. If that is impossible, weight its loss by the ratio of the gradient norms at the start.",
                          "The mismatch falls below 2%; the residual may rise a little."),
    "early-times-unsolved": ("March through time: train on short windows, each starting from the end of the last. Causal weights are the alternative.",
                             "The residual spreads evenly over time, and the solution leaves the resting state."),
    "still-learning": ("Train longer, then finish with a quasi-Newton optimizer.",
                       "The loss flattens. If the error does not follow, measure again."),
    "unexplained": ("Double the width of the network and change nothing else. If that does not help, go back and try a quasi-Newton optimizer.",
                    "The residual falls in all bands at once."),
}


def bands(values: list[float]) -> list[float]:
    """Power in octaves of the cycles along the line: 1, 2-3, 4-7, 8-15 and so on. The mean is left out."""
    n = len(values)
    mean = sum(values) / n
    tapered = [(v - mean) * (1 - math.cos(2 * math.pi * (i + 0.5) / n)) for i, v in enumerate(values)]
    power: list[float] = []
    for k in range(1, n // 2):
        real = sum(v * math.cos(2 * math.pi * k * i / n) for i, v in enumerate(tapered))
        imaginary = sum(v * math.sin(2 * math.pi * k * i / n) for i, v in enumerate(tapered))
        octave = int(math.log2(k))
        if octave == len(power):
            power.append(0.0)
        power[octave] += real * real + imaginary * imaginary
    return power


def numbers(data: Any) -> list[float]:
    if isinstance(data, dict):
        return [v for value in data.values() for v in numbers(value)]
    if isinstance(data, list):
        return [v for value in data for v in numbers(value)]
    return [float(data)] if isinstance(data, (int, float)) and not isinstance(data, bool) else []


def triage(data: dict[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    measured: dict[str, Any] = {}

    def issue(code: str, message: str) -> None:
        issues.append({"code": code, "message": message})

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    # 1. The equation itself.
    if known := data.get("equation_check"):
        largest = float(known["largest_term"])
        if not largest > 0:
            raise ValueError("equation_check needs the size of the largest term")
        measured["residual_of_known_field"] = ratio = abs(float(known["residual"])) / largest
        if not ratio <= EQUATION:
            issue("equation-wrong", f"a field that solves the equation leaves a residual of {ratio:.2g} times its largest term")
    else:
        warn("not-measured", "equation_check is missing: a wrong equation looks like any other failure, so check it first")

    if not all(math.isfinite(v) for v in numbers(data)):
        issue("not-finite", "a logged value is not finite")
        return report(measured, issues, warnings)

    # 2. The residual on fresh points.
    residual, history = data["residual"], data["history"]
    scale, fresh, trained = float(residual["largest_term"]), float(residual["fresh_points"]), float(residual["training_points"])
    if not scale > 0:
        raise ValueError("residual needs the size of the largest term")
    measured["relative_residual"] = relative = fresh / scale
    measured["fresh_over_training_points"] = between = fresh / trained if trained > 0 else math.inf
    matters = relative > RESIDUAL
    if matters and between > BETWEEN:
        issue("too-few-points", f"the residual is {between:.3g} times larger between the training points than on them")

    # 3. Frequencies. They come before the conditions, which a network without the fast part cannot meet.
    for line in residual["lines"]:
        start, end = [float(v) for v in line["start"]], [float(v) for v in line["end"]]
        if len(start) != len(end) or len(start) < 32:
            raise ValueError("a line needs the same 32 or more points at the start and the end")
        before, after = bands(start), bands(end)
        counted = {k: math.sqrt(a / b) for k, (b, a) in enumerate(zip(before, after)) if b > TRACE * sum(before)}
        measured.setdefault("left_per_band", {})[line["axis"]] = {f"{2**k}-{2 ** (k + 1) - 1} cycles": v for k, v in counted.items()}
        stuck = [k for k, v in counted.items() if v > LEFT and before[k] > PRESENT * sum(before)]
        if matters and stuck and any(v < GONE for k, v in counted.items() if k < min(stuck)):
            issue("high-frequencies-missing", f"along {line['axis']}, {counted[min(stuck)]:.0%} of the residual with {2 ** min(stuck)} or more cycles is left, while slower parts were learnt")

    # 4. Conditions against the equation, early in the training.
    terms, steps = history["terms"], [float(s) for s in history["step"]]
    if len(steps) < 6 or any(len(t[k]) != len(steps) for t in terms.values() for k in ("loss", "gradient_norm")):
        raise ValueError("history needs at least six steps, with a loss and a gradient norm of every term at each")
    worst = 0.0
    for name, condition in data.get("conditions", {}).items():
        mismatch = float(condition["mismatch"]) / float(condition["scale"])
        entry: dict[str, float] = {"mismatch": mismatch}
        measured.setdefault("conditions", {})[name] = entry
        if name not in terms or "equation" not in terms:
            raise ValueError(f"history needs the terms equation and {name}")
        ratios = [a / b if b > 0 else math.inf for a, b in zip(terms["equation"]["gradient_norm"], terms[name]["gradient_norm"])]
        # The start alone proves little: some problems recover within a few steps, and some conditions happen to hold at step 0.
        early_ratios = [r for s, r in zip(steps[1:], ratios[1:]) if s <= steps[-1] / 3] or ratios[1:2]
        entry["gradient_ratio_at_start"], entry["largest_ratio_in_first_third"], entry["gradient_ratio_at_end"] = ratios[0], max(early_ratios), ratios[-1]
        if mismatch > worst:
            worst, missed_most, starved = mismatch, name, min(ratios[0], max(early_ratios))
    missed = worst > MISMATCH
    if missed and steps[0] > 0.01 * steps[-1]:
        warn("start-not-logged", f"the first gradient norms are from step {steps[0]:g}; terms balance each other later, so log step 0")
    elif missed and starved > STARVED:
        issue("condition-starved", f"{missed_most} is missed by {worst:.1%} of the solution's range, and its gradient was {starved:.3g} times or more smaller than the equation's early in the training")

    # 5. Time.
    if profile := [float(v) for v in residual.get("in_time", [])]:
        if len(profile) < 10:
            raise ValueError("in_time needs at least ten equal slices")
        first = max(1, round(len(profile) / 10))
        total = sum(v * v for v in profile)
        measured["residual_share_of_first_tenth"] = early = sum(v * v for v in profile[:first]) / total if total > 0 else 0.0
        if matters and early > EARLY:
            issue("early-times-unsolved", f"{early:.0%} of the squared residual lies in the first tenth of the time; later times satisfy the equation but start from a wrong state")
    elif any(line["axis"] == "time" for line in residual["lines"]):
        warn("not-measured", "in_time is missing for a problem in time")

    # 6. Time to train.
    total_loss = [sum(float(t["loss"][i]) for t in terms.values()) for i in range(len(steps))]
    fourth, last = ([v for s, v in zip(steps, total_loss) if a * steps[-1] < s <= b * steps[-1]] for a, b in ((0.6, 0.8), (0.8, 1.0)))
    if not fourth:
        raise ValueError("history needs a step between 60% and 80% of the training")
    measured["loss_fall_over_last_fifth"] = fall = median(fourth) / median(last) if median(last) > 0 else 1.0
    if (relative > UNFINISHED or missed) and fall > FALLING:
        issue("still-learning", f"the loss still fell {fall:.3g}-fold from the fourth to the last fifth of the steps")
    if (matters or missed) and not issues:
        issue("unexplained", f"the residual stays at {relative:.1%} of the largest term, and no measured cause explains it" if matters else "a condition is missed, and no measured cause explains it")
    return report(measured, issues, warnings)


def report(measured: dict[str, Any], issues: list[dict[str, str]], warnings: list[dict[str, str]]) -> dict[str, Any]:
    first = issues[0]["code"] if issues else None
    if first:
        change, signal = ADVICE[first]
        following = {"cause": first, "change": change, "expected_signal": signal}
    else:
        following = {"cause": None, "change": "The residual is small and the conditions are met. A small residual is not a small error: use audit-residual-claim.",
                     "expected_signal": "An independent error, not a lower loss."}
    return {"next": following, "measured": measured, "issues": issues, "warnings": warnings, "passed": not issues}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Name the cause of a failed PINN training from measurements")
    parser.add_argument("measurements", type=Path)
    args = parser.parse_args(argv)
    try:
        result = triage(json.loads(args.measurements.read_text(encoding="utf-8")))
    except KeyError as error:
        print(json.dumps({"error": f"missing field {error}"}))
        return 2
    except (OSError, ValueError, TypeError, AttributeError, ZeroDivisionError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
