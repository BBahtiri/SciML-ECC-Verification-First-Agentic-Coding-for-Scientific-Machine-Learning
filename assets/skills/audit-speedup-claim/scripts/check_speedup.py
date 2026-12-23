"""Check a "faster than the solver" claim at matched accuracy, with every cost counted.

Usage:
    python check_speedup.py CLAIM.json [--margin 0.05]

CLAIM.json holds the claim, the measured runs of the surrogate and of one or
more baselines, and the costs around them; references/claim-format.md lists
every field. From these the script computes

* the time each baseline needs to reach the surrogate's error, by log-log
  interpolation between its own runs, and the speedup against the fastest
  baseline at that error;
* the number of queries after which data generation, training and tuning are
  paid back, and the speedup once they are spread over the stated queries;
* for a surrogate inside a larger simulation, the limit set by the replaced
  part's share of the runtime, and the speedup of the whole run including
  the uncertainty gate and the calls that fall back to the solver;
* how fast the deciding baseline turns time into accuracy. A second-order
  method with cost proportional to its unknowns has error ~ time^(-2/(d+1))
  for a transient problem in d space dimensions and time^(-2/d) for a steady
  one. A baseline well below that is a weak baseline.

Prints a JSON report whose issues each carry a code. Exits 0 when there are
no issues and the claim is within the supported speedup, 1 otherwise, 2 on
usage errors.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

SCOPES = ("per-query", "amortised", "end-to-end")
MIN_RUNS = 3  # accuracy levels per baseline
MIN_REPEATS = 3  # timings per run
WEAK_FRACTION = 0.85  # of the reference exponent; explicit Euler reaches 2/3 to 4/5 of it


@dataclass(frozen=True)
class Run:
    label: str
    error: float
    seconds: float
    repeats: int


def positive(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a positive number, got {value!r}")
    return float(value)


def cost(block: dict[str, Any], key: str) -> float:
    value = block[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{key} must be zero or a positive number, got {value!r}")
    return float(value)


def read_runs(method: dict[str, Any]) -> list[Run]:
    runs = []
    for index, entry in enumerate(method["runs"]):
        label = str(entry.get("label", index))
        raw = entry["seconds"]
        timings = [positive(v, f"{method['name']} {label} seconds") for v in (raw if isinstance(raw, list) else [raw])]
        if not timings:
            raise ValueError(f"{method['name']} {label} has no timings")
        runs.append(Run(label, positive(entry["error"], f"{method['name']} {label} error"), median(timings), len(timings)))
    if not runs:
        raise ValueError(f"{method['name']} has no runs")
    return runs


def efficient(runs: list[Run]) -> list[Run]:
    """Runs that no other run beats in both error and time, from fast to accurate."""
    front: list[Run] = []
    for run in sorted(runs, key=lambda r: (r.seconds, r.error)):
        if not front or run.error < front[-1].error:
            front.append(run)
    return front


def time_at(runs: list[Run], error: float) -> tuple[float | None, str]:
    """Time to reach ``error``: interpolated, only bounded from above, or not reached."""
    front = efficient(runs)
    if error > front[0].error:
        return front[0].seconds, "upper-bound"
    if error < front[-1].error:
        return None, "not-reached"
    for fast, accurate in zip(front, front[1:]):
        if accurate.error <= error <= fast.error:
            weight = math.log(fast.error / error) / math.log(fast.error / accurate.error)
            return fast.seconds * (accurate.seconds / fast.seconds) ** weight, "interpolated"
    return front[0].seconds, "interpolated"  # a single run at exactly this error


def exponent(runs: list[Run]) -> float | None:
    """q in error ~ time^(-q), by least squares over the efficient runs."""
    front = efficient(runs)
    if len(front) < MIN_RUNS:
        return None
    xs, ys = [math.log(r.seconds) for r in front], [math.log(r.error) for r in front]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    return -sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)


def reference_exponent(problem: dict[str, Any]) -> float | None:
    """The exponent of a second-order method whose cost grows with its unknowns, for smooth solutions."""
    if not problem.get("smooth", False):
        return None
    dimension = int(positive(problem["space_dimension"], "space_dimension"))
    return 2.0 / (dimension + (1 if problem["transient"] else 0))


def host_speedup(host: dict[str, Any], seconds_per_call: float) -> dict[str, Any]:
    total, replaced = positive(host["total_seconds"], "total_seconds"), positive(host["replaced_seconds"], "replaced_seconds")
    calls = positive(host["calls"], "calls")
    if replaced > total:
        raise ValueError("replaced_seconds is larger than total_seconds")
    fallback, gate = cost(host, "fallback_fraction"), cost(host, "gate_seconds")
    predicted = total - replaced + calls * seconds_per_call + fallback * replaced + gate
    measured = host.get("measured_total_seconds")
    return {
        "runtime_share": replaced / total,
        "limit": total / (total - replaced) if replaced < total else math.inf,
        "break_even_fallback_fraction": 1.0 - (calls * seconds_per_call + gate) / replaced,
        "predicted": total / predicted,
        "speedup": total / positive(measured, "measured_total_seconds") if measured is not None else total / predicted,
        "measured": measured is not None,
    }


def check(claim_file: dict[str, Any], margin: float = 0.05) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def issue(code: str, message: str) -> None:
        issues.append({"code": code, "message": message})

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    claim, surrogate, baselines = claim_file["claim"], claim_file["surrogate"], claim_file["baselines"]
    claimed, scope = positive(claim["speedup"], "claim speedup"), claim["scope"]
    if scope not in SCOPES:
        raise ValueError(f"claim scope must be one of {', '.join(SCOPES)}")
    if not baselines:
        raise ValueError("give at least one baseline")
    if not claim_file.get("error_metric"):
        issue("error-metric-missing", "name the error metric and the reference it is measured against; both sides must use it")

    surrogate_runs = read_runs(surrogate)
    baseline_runs = {b["name"]: read_runs(b) for b in baselines}
    by_name = {b["name"]: b for b in baselines}
    if len(by_name) != len(baselines):
        raise ValueError("baseline names must be unique")

    # Matched accuracy: the fastest baseline at each surrogate run's error.
    table = []
    for run in surrogate_runs:
        reached = {name: time_at(runs, run.error) for name, runs in baseline_runs.items()}
        usable = {name: (t, status) for name, (t, status) in reached.items() if t is not None}
        name = min(usable, key=lambda n: usable[n][0]) if usable else None
        table.append({
            "surrogate_run": run.label,
            "error": run.error,
            "surrogate_seconds": run.seconds,
            "baseline_seconds": {n: {"seconds": t, "status": status} for n, (t, status) in reached.items()},
            "deciding_baseline": name,
            "speedup": usable[name][0] / run.seconds if name else None,
        })
    comparable = [row for row in table if row["deciding_baseline"] is not None]
    if not comparable:
        issue("accuracy-not-matched", "no baseline was run accurately enough to match the surrogate: refine a baseline until it reaches the surrogate's error")

    report: dict[str, Any] = {"claim": claim, "matched_accuracy": table}
    supported: dict[str, float | None] = dict.fromkeys(SCOPES)
    best = max(comparable, key=lambda row: row["speedup"]) if comparable else None
    if best is not None:
        name, error, seconds = best["deciding_baseline"], best["error"], best["surrogate_seconds"]
        deciding = by_name[name]
        baseline_seconds = best["baseline_seconds"][name]["seconds"]
        supported["per-query"] = best["speedup"]
        report["deciding_run"] = best["surrogate_run"]
        report["deciding_baseline"] = name

        if best["baseline_seconds"][name]["status"] == "upper-bound":
            text = f"every run of {name} is more accurate than the surrogate (error {error:.3g}), so the speedup is only an upper bound"
            if deciding.get("coarsest_reason"):
                warn("baseline-over-resolved", f"{text}; coarser runs were ruled out: {deciding['coarsest_reason']}")
            else:
                issue("baseline-over-resolved", f"{text}: coarsen it until its error matches")
        for other, entry in best["baseline_seconds"].items():
            if other != name and entry["status"] == "upper-bound":
                warn("other-baseline-over-resolved", f"{other} was only run finer than needed and may be faster than {name} at this error")
        if len(baseline_runs[name]) < MIN_RUNS:
            issue("too-few-accuracy-levels", f"{name} has {len(baseline_runs[name])} runs; give at least {MIN_RUNS} accuracy levels")
        if not deciding.get("justification"):
            issue("baseline-not-justified", f"say why {name} is the method a practitioner would choose for this problem and accuracy")
        if deciding["hardware"] != surrogate["hardware"]:
            issue("different-hardware", f"the surrogate ran on {surrogate['hardware']} and {name} on {deciding['hardware']}: time both on the same hardware")

        expected, observed = reference_exponent(claim_file["problem"]), exponent(baseline_runs[name])
        report["time_to_accuracy_exponent"] = {"observed": observed, "second_order_reference": expected}
        if expected is None:
            warn("weak-baseline-not-tested", "the solution is not marked smooth, so the weak-baseline test was skipped")
        elif observed is not None and observed < WEAK_FRACTION * expected:
            text = f"{name} gains accuracy slowly: error ~ time^-{observed:.2f}, against {expected:.2f} for a second-order method with linear cost"
            if deciding.get("slow_reason"):
                warn("weak-baseline", f"{text}; stated reason: {deciding['slow_reason']}")
            else:
                issue("weak-baseline", f"{text}: add a higher-order, implicit, adaptive or multigrid method")

        # Fixed costs.
        missing = [key for key in ("data_seconds", "training_seconds", "tuning_seconds") if key not in surrogate]
        queries = claim_file.get("queries")
        if missing:
            issue("fixed-cost-missing", f"the surrogate records no {', '.join(missing)} (use 0 only when it is zero)")
        else:
            fixed = sum(cost(surrogate, key) for key in ("data_seconds", "training_seconds", "tuning_seconds"))
            gain = baseline_seconds - seconds
            report["fixed_seconds"] = fixed
            report["break_even_queries"] = math.ceil(fixed / gain) if gain > 0 else None
            if queries is None:
                issue("queries-missing", "state how many queries the surrogate will answer")
            else:
                count = positive(queries, "queries")
                supported["amortised"] = count * baseline_seconds / (fixed + count * seconds)
                if gain <= 0 or count * gain < fixed:
                    warn("not-paid-back", f"{count:g} queries do not repay the {fixed:.3g} s spent before the first one")

        host = claim_file.get("host")
        if host is not None:
            report["host"] = host_speedup(host, seconds)
            supported["end-to-end"] = report["host"]["speedup"]
            if not report["host"]["measured"]:
                warn("closed-loop-not-measured", "the whole-run speedup is a prediction; measure the coupled run, which may need more iterations or fall back more often")
        elif scope == "end-to-end":
            issue("host-missing", "an end-to-end claim needs the runtime profile of the whole simulation")

    timed_once = [f"{m['name']} {r.label}" for m, runs in [(surrogate, surrogate_runs), *((by_name[n], r) for n, r in baseline_runs.items())]
                  for r in runs if r.repeats < MIN_REPEATS]
    if timed_once:
        issue("too-few-timings", f"fewer than {MIN_REPEATS} timings for {', '.join(timed_once)}")

    value = supported[scope]
    if value is not None and claimed > value * (1.0 + margin):
        issue("claim-too-high", f"the claim is {claimed:.3g}x {scope}, the runs support {value:.3g}x")

    report.update({
        "supported": supported,
        "supported_statement": statement(surrogate, best, supported, report) if best else None,
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    })
    return report


def statement(surrogate: dict[str, Any], best: dict[str, Any], supported: dict[str, float | None], report: dict[str, Any]) -> str:
    speed = supported["per-query"]
    ratio = f"{speed:.3g} times faster" if speed >= 1 else f"{1 / speed:.3g} times slower"
    text = f"{surrogate['name']} is {ratio} per query than {best['deciding_baseline']} at an error of {best['error']:.2g} on {surrogate['hardware']}"
    if report.get("break_even_queries") is not None:
        text += f", and repays its data, training and tuning after {report['break_even_queries']} queries"
    elif "fixed_seconds" in report:
        text += ", and never repays its data, training and tuning"
    if supported["end-to-end"] is not None:
        kind = "measured" if report["host"]["measured"] else "predicted"
        text += f". The whole simulation runs {supported['end-to-end']:.3g} times as fast ({kind}; limit {report['host']['limit']:.3g})"
    return text + "."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a speedup claim at matched accuracy")
    parser.add_argument("claim", type=Path)
    parser.add_argument("--margin", type=float, default=0.05, help="rounding allowed in the claimed speedup")
    args = parser.parse_args(argv)
    try:
        report = check(json.loads(args.claim.read_text(encoding="utf-8")), args.margin)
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
