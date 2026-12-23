"""Judge an autoregressive surrogate by its long rollouts, not by its one-step error.

Usage:
    python check_rollout.py ROLLOUTS.json

ROLLOUTS.json holds, for each test trajectory, the reference states and the
model's own rollout from the same initial state (each prediction fed back as
the next input); references/rollout-format.md describes every field. For
each trajectory the script reports

* the error at every step, relative to the size of the reference's
  fluctuations, and the first step at which the rollout is lost: non-finite,
  ten times larger than the reference ever is, or above the error limit;
* the same error for persistence, the forecast that nothing changes, and for
  an optional second baseline such as a coarse solver;
* the drift of each stated invariant, next to the reference's own drift;
* the energy per octave of wavenumbers against the reference, which shows
  noise piling up at small scales or fine structure being smoothed away;
* whether the error still grows exponentially at the end of the rollout, and
  the step at which it would then reach the limit.

Prints a JSON report whose issues each carry a code. Exits 0 when there are
no issues, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

HORIZON_FACTOR = 10  # evaluate at least this many training horizons
BLOW_UP = 10.0  # times the largest reference amplitude
SPECTRUM_FACTOR = 3.0  # largest accepted ratio of band energies
SPECTRUM_FLOOR = 1e-6  # share of the total energy below which a band is ignored
INVARIANT_KINDS = ("conserved", "non-increasing")

State = list[float]


def rms(values: State) -> float:
    return math.sqrt(sum(v * v for v in values) / len(values))


def distance(a: State, b: State) -> float:
    return rms([x - y for x, y in zip(a, b)])


def finite(state: State) -> bool:
    return all(math.isfinite(v) for v in state)


def states(raw: Any, name: str, size: int | None = None) -> list[State]:
    if not isinstance(raw, list) or len(raw) < 2:
        raise ValueError(f"{name} needs at least two states")
    out = [[float(v) for v in state] for state in raw]
    width = size if size is not None else len(out[0])
    if width == 0 or any(len(state) != width for state in out):
        raise ValueError(f"{name} has states of different sizes")
    return out


def octave_energy(state: State, line: int, periodic: bool) -> list[float]:
    """Energy per octave of wavenumbers along the last axis, summed over all lines."""
    bands = [0.0] * max(1, math.ceil(math.log2(line // 2 + 1)))
    window = [1.0] * line if periodic else [math.sin(math.pi * (i + 0.5) / line) ** 2 for i in range(line)]
    cosine = [math.cos(2 * math.pi * i / line) for i in range(line)]
    sine = [math.sin(2 * math.pi * i / line) for i in range(line)]
    for start in range(0, len(state), line):
        row = state[start : start + line]
        mean = sum(row) / line
        row = [(v - mean) * w for v, w in zip(row, window)]
        for k in range(1, line // 2 + 1):
            real = sum(v * cosine[i * k % line] for i, v in enumerate(row))
            imaginary = sum(v * sine[i * k % line] for i, v in enumerate(row))
            weight = 1.0 if 2 * k == line else 2.0
            bands[int(math.log2(k))] += weight * (real * real + imaginary * imaginary) / line**2
    return bands


def amount(state: State, invariant: dict[str, Any]) -> float:
    power = int(invariant.get("power", 1))
    weights = invariant.get("weights") or [1.0] * len(state)
    if len(weights) != len(state):
        raise ValueError(f"invariant {invariant['name']} has {len(weights)} weights for {len(state)} values")
    return sum(w * v**power for w, v in zip(weights, state)) / sum(weights)


def violation(history: list[float], kind: str) -> float:
    if kind == "conserved":
        return max(abs(q - history[0]) for q in history)
    return max((b - a for a, b in zip(history, history[1:])), default=0.0)


def growth(errors: list[float], limit: float) -> dict[str, float] | None:
    """Exponential growth over the second half, if it explains the errors better than a power law."""
    start = max(1, len(errors) // 2)
    points = [(n, math.log(e)) for n, e in enumerate(errors) if n >= start and e > 0]
    if len(points) < 5:
        return None

    def fit(xs: list[float], ys: list[float]) -> tuple[float, float, float]:
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
        return slope, my - slope * mx, sum((y - my - slope * (x - mx)) ** 2 for x, y in zip(xs, ys))

    ys = [y for _, y in points]
    rate, offset, exponential_misfit = fit([float(n) for n, _ in points], ys)
    power, _, power_misfit = fit([math.log(n) for n, _ in points], ys)
    if power <= 1.5 or exponential_misfit >= power_misfit:
        return None  # saturating, linear or polynomial growth
    return {"factor_per_step": math.exp(rate), "steps_to_double": math.log(2) / rate,
            "projected_step_at_limit": max(float(len(errors) - 1), (math.log(limit) - offset) / rate)}


def audit_trajectory(trajectory: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    name = str(trajectory["name"])
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def issue(code: str, message: str) -> None:
        issues.append({"code": code, "message": f"{name}: {message}"})

    reference = states(trajectory["reference"], f"{name} reference")
    prediction = states(trajectory["prediction"], f"{name} prediction", len(reference[0]))
    if not all(finite(s) for s in reference):
        raise ValueError(f"{name} reference has non-finite values")
    if len(prediction) > len(reference):
        raise ValueError(f"{name} predicts more steps than the reference has")
    steps = len(prediction) - 1
    reference = reference[: steps + 1]
    limit = float(data["error_limit"])

    mean = sum(sum(s) / len(s) for s in reference) / len(reference)
    scale = math.sqrt(sum(rms([v - mean for v in s]) ** 2 for s in reference) / len(reference))
    if scale == 0:
        raise ValueError(f"{name} reference is constant, so a relative error is undefined")
    if not finite(prediction[0]) or distance(prediction[0], reference[0]) > 1e-6 * scale:
        issue("different-initial-state", "the rollout does not start from the reference's initial state")

    largest = max(rms(s) for s in reference)
    lost_at = next((n for n, s in enumerate(prediction) if not finite(s) or rms(s) > BLOW_UP * largest), None)
    kept = lost_at if lost_at is not None else steps + 1  # states that can be measured
    errors = [distance(p, r) / scale for p, r in zip(prediction[:kept], reference)]
    persistence = [distance(reference[0], r) / scale for r in reference]
    judged = min(int(data.get("predictability_steps", steps)), steps)
    above = next((n for n, e in enumerate(errors[: judged + 1]) if e > limit), None)
    stable = min(n for n in (lost_at, above, steps + 1) if n is not None) - 1

    if lost_at is not None:
        issue("unstable", f"the rollout blows up at step {lost_at} of {steps}, after a one-step error of {errors[1] if kept > 1 else math.inf:.2g}")
    elif above is not None:
        issue("error-above-limit", f"the error passes {limit:g} at step {above} of {judged}")

    window = range(1, min(kept, judged + 1))
    model_mean = sum(errors[n] for n in window) / len(window) if len(window) else math.inf
    persistence_mean = sum(persistence[n] for n in window) / len(window) if len(window) else 0.0
    if model_mean >= persistence_mean:
        issue("worse-than-persistence", f"mean error {model_mean:.3g}, against {persistence_mean:.3g} for assuming that nothing changes")
    baseline_mean = None
    if "baseline" in trajectory:
        baseline = states(trajectory["baseline"], f"{name} baseline", len(reference[0]))
        if len(baseline) < len(prediction):
            raise ValueError(f"{name} baseline is shorter than the prediction")
        baseline_mean = sum(distance(baseline[n], reference[n]) / scale for n in window) / len(window) if len(window) else 0.0
        if model_mean >= baseline_mean:
            issue("worse-than-baseline", f"mean error {model_mean:.3g}, against {baseline_mean:.3g} for the given baseline")

    invariants = []
    for invariant in data.get("invariants", []):
        kind = invariant["kind"]
        if kind not in INVARIANT_KINDS:
            raise ValueError(f"invariant kind must be one of {', '.join(INVARIANT_KINDS)}")
        history, truth = [amount(s, invariant) for s in prediction[:kept]], [amount(s, invariant) for s in reference]
        size = max(abs(truth[0]), scale ** int(invariant.get("power", 1)))
        drift, own, tolerance = violation(history, kind) / size, violation(truth, kind) / size, float(invariant["tolerance"])
        invariants.append({"name": invariant["name"], "kind": kind, "violation": drift, "reference_violation": own, "tolerance": tolerance})
        if own > tolerance:
            warnings.append({"code": "reference-violates-invariant", "message": f"{name}: the reference itself breaks {invariant['name']} by {own:.3g}; check the solver or the statement"})
        if drift > tolerance:
            issue("invariant-drift", f"{invariant['name']} ({kind}) is broken by {drift:.3g}, tolerance {tolerance:g}")

    line = int(data.get("line_length", len(reference[0])))
    if line < 8 or len(reference[0]) % line:
        raise ValueError("line_length must be at least 8 and divide the state size")
    last = kept - 1
    spectrum = None
    if last >= 1:
        periodic = bool(data.get("periodic", False))
        model_bands, true_bands = octave_energy(prediction[last], line, periodic), octave_energy(reference[last], line, periodic)
        floor = SPECTRUM_FLOOR * sum(true_bands)
        ratios = [(m + floor) / (t + floor) for m, t in zip(model_bands, true_bands)] if floor > 0 else []
        spectrum = {"step": last, "octaves_from_wavenumber": [2**i for i in range(len(ratios))], "energy_ratio": ratios}
        high = [2**i for i, r in enumerate(ratios) if r > SPECTRUM_FACTOR]
        low = [2**i for i, r in enumerate(ratios) if r < 1 / SPECTRUM_FACTOR]
        if high:
            issue("spectrum-pile-up", f"energy at wavenumbers from {high[0]} is up to {max(ratios):.3g} times the reference at step {last}")
        if low:
            issue("spectrum-lost", f"energy at wavenumbers from {low[0]} falls to {min(ratios):.3g} of the reference at step {last}")

    trend = growth(errors[: judged + 1], limit) if lost_at is None else None
    if trend is not None:
        warnings.append({"code": "error-grows-exponentially", "message": f"{name}: the error doubles every {trend['steps_to_double']:.0f} steps and reaches {limit:g} near step {trend['projected_step_at_limit']:.0f}"})

    shown = sorted({n for n in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, kept - 1) if 1 <= n < kept})
    return {
        "name": name,
        "steps": steps,
        "one_step_error": errors[1] if kept > 1 else None,
        "final_error": errors[-1] if lost_at is None else None,
        "largest_error": max(errors) if lost_at is None else None,
        "stable_steps": stable,
        "errors": {str(n): errors[n] for n in shown},
        "mean_error": {"model": model_mean if math.isfinite(model_mean) else None, "persistence": persistence_mean, "baseline": baseline_mean},
        "invariants": invariants,
        "spectrum": spectrum,
        "growth": trend,
        "issues": issues,
        "warnings": warnings,
    }


def check(data: dict[str, Any]) -> dict[str, Any]:
    if not data["trajectories"]:
        raise ValueError("give at least one trajectory")
    rows = [audit_trajectory(t, data) for t in data["trajectories"]]
    issues = [i for row in rows for i in row.pop("issues")]
    warnings = [w for row in rows for w in row.pop("warnings")]
    needed = max(HORIZON_FACTOR * int(data["training_horizon"]), int(data.get("deployment_steps", 0)))
    shortest = min(row["steps"] for row in rows)
    if shortest < needed:
        issues.insert(0, {"code": "horizon-too-short", "message": f"rollouts of {shortest} steps cannot show stability; run at least {needed} ({HORIZON_FACTOR} training horizons, or the steps needed in use)"})
    if not data.get("invariants"):
        warnings.append({"code": "no-invariants", "message": "no conserved or decaying quantity is stated; most physical systems have one"})
    if len(rows) < 3:
        warnings.append({"code": "few-trajectories", "message": f"{len(rows)} test trajectories; use at least three from unseen initial states"})
    return {
        "needed_steps": needed,
        "stable_steps": min(row["stable_steps"] for row in rows),
        "worst_one_step_error": max((row["one_step_error"] for row in rows if row["one_step_error"] is not None), default=None),
        "trajectories": rows,
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Judge an autoregressive surrogate by its long rollouts")
    parser.add_argument("rollouts", type=Path)
    args = parser.parse_args(argv)
    try:
        report = check(json.loads(args.rollouts.read_text(encoding="utf-8")))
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
