"""Check whether fine-tuning a pretrained model is worth it for a new problem.

Usage:
    python check_fine_tuning.py STUDY.json

STUDY.json follows references/study-format.md. It says what the pretraining
data cover, what the model is needed for, which cases it is tested on, and
the errors of four models on these cases: the fine-tuned one, the same
network trained from scratch, a small model trained from scratch, and
persistence, which predicts that nothing changes.

Before training, set "stage" to "plan" and leave the models out. The script
then lists what the pretraining does not cover and which test cases are
missing.

Prints a JSON report whose issues each carry a code. Exits 0 when nothing
contradicts the plan or the result, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Callable
from pathlib import Path
from statistics import median
from typing import Any

CATEGORIES = ("equation", "boundary", "field")
IN_TIME = ("time_step", "horizon")
REQUIRED = (*CATEGORIES, *IN_TIME, "cells")
CHANCE = 0.05  # largest probability that equally good models give such a ranking of the runs
END = 0.1  # part of a target range within which its end counts as tested
SMALLEST, LARGEST = 1e-12, 1e9  # errors are cut here, so that exact and diverged runs can be averaged
TRAINED = {"from_scratch": "the same network trained from scratch", "small": "the small model"}
NAMES = {**TRAINED, "persistence": "persistence"}

Case = dict[str, Any]


def spread(value: Any) -> list[str] | tuple[float, float] | None:
    """A list of names, a range, or None when nothing is covered."""
    if value is None or value == []:
        return None
    if isinstance(value, dict):
        low, high = float(value["min"]), float(value["max"])
        if not low <= high:
            raise ValueError(f"min {low} is above max {high}")
        return low, high
    if isinstance(value, (int, float)):
        return float(value), float(value)
    names = [value] if isinstance(value, str) else list(value)
    if not all(isinstance(name, str) for name in names):
        raise ValueError(f"{names}: write a range as min and max")
    return names


def orderings(ours: int, theirs: int, lost: int) -> int:
    """In how many orderings of two groups of runs do exactly this many pairs go to theirs?"""
    table = [[int(u == 0) for u in range(lost + 1)] for _ in range(ours + 1)]
    for size in range(1, theirs + 1):
        for count in range(1, ours + 1):
            for u in range(size, lost + 1):
                table[count][u] += table[count - 1][u - size]
    return table[ours][lost]


def chance(ours: list[float], theirs: list[float]) -> float:
    """Exact one-sided rank test: how often do equally good models look at least this good by luck?"""
    lost = sum(a >= b for a in ours for b in theirs)
    return sum(orderings(len(ours), len(theirs), u) for u in range(lost + 1)) / math.comb(len(ours) + len(theirs), len(ours))


def check(data: dict[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []

    def issue(code: str, message: str) -> None:
        issues.append({"code": code, "message": message})

    stage = data.get("stage", "result")
    if stage not in ("plan", "result"):
        raise ValueError('stage must be "plan" or "result"')
    covered, target, cases = data["pretraining"]["covers"], data["target"], data["cases"]
    required = [key for key in REQUIRED if not (data.get("steady") and key in IN_TIME)]
    if unstated := [key for key in required if spread(target.get(key)) is None]:
        raise ValueError(f"target needs {', '.join(unstated)}")
    if unstated := [key for key in target if key not in covered]:
        issue("coverage-not-stated", f"look up what the pretraining data cover in {', '.join(unstated)}; write null if nobody knows")
    if not data["pretraining"]["datasets"]:
        issue("coverage-not-stated", "name the datasets of the pretraining; without them nobody can tell whether the test cases are new")

    def value(case: Case, key: str) -> Any:
        """A case may leave out what is the same everywhere in the target."""
        wanted = spread(target[key])
        if key in case:
            found = case[key]
        elif isinstance(wanted, list) and len(wanted) == 1 or isinstance(wanted, tuple) and wanted[0] == wanted[1]:
            found = wanted[0]
        else:
            raise ValueError(f"case {case['name']} needs {key}")
        inside = found in wanted if isinstance(wanted, list) else wanted is not None and wanted[0] <= found <= wanted[1]
        if not inside:
            raise ValueError(f"case {case['name']} is outside the target in {key}; leave it out or extend the target")
        return found

    if len({case["name"] for case in cases}) != len(cases) or not cases:
        raise ValueError("cases need different names")
    known = {str(name).strip().casefold() for name in data["pretraining"]["datasets"]}
    seen = [case for case in cases if str(case["dataset"] if "dataset" in case else data["dataset"]).strip().casefold() in known]
    if seen:
        issue("test-data-in-pretraining", f"{len(seen)} of {len(cases)} cases come from a dataset the model was pretrained on; they are left out below")
    cases = [case for case in cases if case not in seen]

    # Which parts of the target did the pretraining not cover, and which are not tested?
    gaps: list[tuple[str, list[Case]]] = []
    untested = []
    for key in target:
        wanted, had = spread(target[key]), spread(covered.get(key))
        values = [(case, value(case, key)) for case in cases]
        parts: list[tuple[str, bool, Callable[[Any], bool], Callable[[Any], bool]]] = []  # name, covered, belongs to it, tests it
        if isinstance(wanted, list):
            parts = [(f"{key} {name}", isinstance(had, list) and name in had, lambda v, n=name: v == n, lambda v, n=name: v == n) for name in wanted]
        elif wanted is not None:
            low, high = wanted
            floor, ceiling = had if isinstance(had, tuple) else (math.inf, -math.inf)
            near = END * (high - low)
            parts = [(f"{key} up to {high:g}", high <= ceiling, lambda v: v > ceiling, lambda v: v >= high - near)]
            if low < high:
                parts.append((f"{key} down to {low:g}", low >= floor, lambda v: v < floor, lambda v: v <= low + near))
        for name, inside, belongs, tests in parts:
            if not any(tests(v) for _, v in values):
                untested.append(name + ("" if inside else " (not in the pretraining data either)"))
            if not inside and key in covered:
                gaps.append((name, [case for case, v in values if belongs(v)]))
    if untested:
        issue("target-not-tested", f"no test case for {'; '.join(untested)}")

    report: dict[str, Any] = {"stage": stage, "outside_pretraining": [name for name, _ in gaps]}
    statement = "None. Resolve the issues first."
    if stage == "plan":
        if not issues:
            statement = "The plan can start. Compute the error of persistence and train the small model first: the fine-tuned model has to beat both."
        return report | {"issues": issues, "supported_statement": statement, "passed": not issues}

    models = data["models"]
    if missing := [NAMES[name] for name in NAMES if name not in models]:
        issue("baseline-missing", f"compare with {', '.join(missing)}")
    ours = models["fine_tuned"]
    for name in TRAINED:
        less = [key for key in ("samples", "steps", "settings_tried") if name in models and models[name][key] < ours[key]]
        if less:
            issue("baseline-had-less-budget", f"{TRAINED[name]} got less than the fine-tuned model: " + ", ".join(f"{models[name][k]} instead of {ours[k]} {k.replace('_', ' ')}" for k in less))

    def scores(name: str, chosen: list[Case]) -> list[float]:
        """One number per run: the geometric mean of the errors, in which every case has the same weight."""
        errors = [[float(run[case["name"]]) for case in chosen] for run in models[name]["runs"]]
        if not errors or any(math.isnan(e) or e < 0 for run in errors for e in run):
            raise ValueError(f"{name} needs runs with errors that are not negative")
        return [math.exp(math.fsum(math.log(min(max(e, SMALLEST), LARGEST)) for e in run) / len(run)) for run in errors]

    for name in ("fine_tuned", *TRAINED):
        runs = models[name]["runs"] if name in models else []
        if any(a == b for i, a in enumerate(runs) for b in runs[:i]):
            issue("repeated-run", f"two runs of {NAMES.get(name, 'the fine-tuned model')} have the same errors; every run needs its own random start and training samples")

    if cases:
        mine = scores("fine_tuned", cases)
        error = median(mine)
        report["error"] = {"fine_tuned": error}
        report["times_better_than"], report["chance"] = {}, {}
        for name in NAMES:
            if name not in models:
                continue
            theirs = scores(name, cases)
            other = median(theirs)
            report["error"][name], report["times_better_than"][name] = other, other / error
            if name == "persistence":
                if max(mine) >= other:
                    issue("worse-than-persistence", f"the error is up to {max(mine):.2%}; predicting no change has {other:.2%}")
                continue
            luck = report["chance"][name] = chance(mine, theirs)
            code = "no-gain-from-pretraining" if name == "from_scratch" else "small-model-as-good"
            if error >= other:
                issue(code, f"{TRAINED[name]} has an error of {other:.2%}, the fine-tuned model {error:.2%}")
            elif 1 / math.comb(len(mine) + len(theirs), len(mine)) > CHANCE:
                issue("too-few-runs", f"{len(mine)} runs against {len(theirs)} of {TRAINED[name]} cannot show a difference; make at least 3 of each")
            elif luck > CHANCE:
                issue(code, f"the runs overlap with those of {TRAINED[name]}: equally good models give such a result in {luck:.0%} of all studies")

        # A good average can come from the cases that the pretraining covers.
        report["gaps"] = {}
        rivals = [name for name in NAMES if name in models]
        for name, chosen in gaps:
            if not 0 < len(chosen) < len(cases) or not rivals:
                continue
            here = median(scores("fine_tuned", chosen))
            best, rival = min((median(scores(r, chosen)), r) for r in rivals)
            report["gaps"][name] = {"cases": len(chosen), "fine_tuned": here, "best_baseline": NAMES[rival], "its_error": best}
            if here >= best:
                issue("gap-not-bridged", f"on {name}, which the pretraining does not cover, the fine-tuned model has an error of {here:.2%} and {NAMES[rival]} {best:.2%}")
        if not issues:
            better = report["times_better_than"]
            statement = (f"With {ours['samples']} training samples the fine-tuned model has an error of {error:.2%}. This is {better['from_scratch']:.1f} times better than the same network trained from scratch, "
                         f"{better['small']:.1f} times better than a small model and {better['persistence']:.1f} times better than persistence.")
            if gaps:
                statement += f" It holds outside the pretraining data for {'; '.join(name for name, _ in gaps)}."
    return report | {"issues": issues, "supported_statement": statement, "passed": not issues}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check whether fine-tuning a pretrained model is worth it for a new problem")
    parser.add_argument("study", type=Path)
    args = parser.parse_args(argv)
    try:
        report = check(json.loads(args.study.read_text(encoding="utf-8")))
    except KeyError as error:
        print(json.dumps({"error": f"missing field {error}"}))
        return 2
    except (OSError, ValueError, TypeError, AttributeError, ZeroDivisionError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
