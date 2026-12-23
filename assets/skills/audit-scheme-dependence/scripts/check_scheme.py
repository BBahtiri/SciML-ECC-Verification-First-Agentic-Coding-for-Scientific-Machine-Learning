"""Check whether a learned model reproduces the physics or the error of the solver it was trained on.

Usage:
    python check_scheme.py COMPARISON.json

COMPARISON.json follows references/comparison-format.md. It holds the same
quantity at the same points from the model, from the solver that made the
training data and from a converged reference, and optionally from a second
scheme and from the model with a finer time step or grid.

Three differences decide: model minus training solver, which is what a test
set measures; training solver minus reference, the error in the data; and
model minus reference, the error that counts. The script finds how much of
the last one is the solver's own error, projected point by point.

Prints a JSON report whose issues and warnings each carry a code. Exits 0
when nothing contradicts the claim, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

REFERENCE = 0.3  # error of the reference over the error of the model that it may judge
UNDERSTATED = 1.5  # error against the reference over the claimed one
SHARE = 0.5  # part of the solver's error that is found in the model, or in the second scheme
ALIGNED = 0.7  # cosine between two error fields that count as the same error
BAKED_IN = 3.0  # error after refinement over the error at the training resolution
DROP = 2.0  # error against the second scheme over the one against the reference

Field = list[float]


def dot(a: Field, b: Field) -> float:
    return math.fsum(x * y for x, y in zip(a, b))


def minus(a: Field, b: Field) -> Field:
    return [x - y for x, y in zip(a, b)]


def collect(cases: list[dict[str, Any]], key: str) -> Field | None:
    """All values of one field, case after case, or None if no case has it."""
    present = [key in case for case in cases]
    if not any(present):
        return None
    if not all(present):
        raise ValueError(f"{key} is missing in some cases")
    out: Field = []
    for case in cases:
        values = [float(v) for v in case[key]]
        if len(values) != len(case["reference"]):
            raise ValueError(f"{case.get('name', 'a case')}: {key} and reference differ in length")
        out += values
    return out


def check(data: dict[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def issue(code: str, message: str) -> None:
        issues.append({"code": code, "message": message})

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    claim = data.get("claim", "equation")
    if claim not in ("equation", "solver"):
        raise ValueError('claim must be "equation" or "solver"')
    cases = data["cases"]
    model, own, reference = (collect(cases, key) for key in ("model", "own", "reference"))
    if model is None or own is None or reference is None:
        raise ValueError("every case needs model, own and reference")

    # Errors are relative to how much the reference varies, so an offset such as 293 kelvin does not hide them.
    spread: Field = []
    for case in cases:
        mean = math.fsum(case["reference"]) / len(case["reference"])
        spread += [v - mean for v in case["reference"]]
    scale = math.sqrt(dot(spread, spread))
    if not scale > 0:
        raise ValueError("the reference is constant")

    def size(field: Field) -> float:
        return math.sqrt(dot(field, field)) / scale

    of_model, of_data = minus(model, reference), minus(own, reference)
    if not all(math.isfinite(v) for v in of_model + of_data):
        raise ValueError("a value is not finite")

    def shared(field: Field) -> tuple[float, float]:
        """Part of the training solver's error found in this error field, and the cosine between the two."""
        product, a, b = dot(field, of_data), dot(of_data, of_data), dot(field, field)
        return (product / a if a > 0 else 0.0), (product / math.sqrt(a * b) if a > 0 and b > 0 else 0.0)

    error, own_error, data_error = size(of_model), size(minus(model, own)), size(of_data)
    share, cosine = shared(of_model)
    measured: dict[str, Any] = {"error_against_own_solver": own_error, "error_of_own_solver": data_error, "error_against_reference": error,
                                "share_of_solver_error_in_model": share, "alignment_with_solver_error": cosine}

    # The reference has to be better than what it judges.
    reference_error = 0.0
    judged = data_error if claim == "solver" else error
    if (coarser := collect(cases, "reference_coarser")) is not None:
        reference_error = size(minus(coarser, reference)) / (2 ** float(data.get("reference_order", 1)) - 1)
    elif "reference_error" in data:
        reference_error = float(data["reference_error"])
    else:
        issue("reference-not-checked", "give the reference on a grid twice as coarse, or its error if you know it; an exact solution has the error 0")
    measured["error_of_reference"] = reference_error
    if reference_error > REFERENCE * judged:
        issue("reference-not-converged", f"the reference is itself off by about {reference_error:.2%}, too much to judge an error of {judged:.2%}")

    claimed = float(data.get("claimed_error", own_error))
    if claim == "equation":
        if error - reference_error > UNDERSTATED * claimed:
            issue("error-understated", f"the error is {error:.2%} against the reference, not {claimed:.2%}")
        if share > SHARE and cosine > ALIGNED:
            issue("learned-the-scheme", f"the model contains {share:.0%} of its training solver's error, which is {data_error:.2%}")
    elif own_error > UNDERSTATED * claimed:
        issue("error-understated", f"the model differs from its solver by {own_error:.2%}, not {claimed:.2%}")

    # A second scheme can acquit a bad model and condemn a good one.
    if (other := collect(cases, "other")) is not None:
        of_other = minus(other, reference)
        other_share, other_cosine = shared(of_other)
        against, other_error = size(minus(model, other)), size(of_other)
        measured["second_scheme"] = {"error_against_it": against, "its_own_error": other_error, "share_of_solver_error_in_it": other_share, "alignment_with_solver_error": other_cosine}
        if other_share > SHARE and other_cosine > ALIGNED:
            issue("schemes-too-similar", f"the second scheme contains {other_share:.0%} of the training solver's error, so agreement with it proves nothing")
        if against > DROP * error:  # then the second scheme must be off by more than half of the difference
            warn("second-scheme-is-wrong", f"the model differs from the second scheme by {against:.2%}, but that scheme is itself off by {other_error:.2%}")

    # A model of the equation does not depend on the step or the grid it was trained with.
    refined = data.get("refined", [])
    for run in refined:
        points = {case.get("name"): case["model"] for case in run["cases"]}
        values: Field = []
        for case in cases:
            if len(points.get(case.get("name"), [])) != len(case["reference"]):
                raise ValueError(f"refined {run['changed']}: every case needs the model at the points of the reference")
            values += [float(v) for v in points[case.get("name")]]
        after = size(minus(values, reference)) if all(math.isfinite(v) for v in values) else math.inf
        measured.setdefault("refined", {})[run["changed"]] = after if math.isfinite(after) else "not finite"
        if claim == "equation" and after - reference_error > BAKED_IN * error:
            issue("resolution-baked-in", f"with a finer {run['changed']} the error grows from {error:.2%} to {after:.2%}; the model holds only for the {run['changed']} it was trained with")
    if claim == "equation" and not refined:
        warn("not-refined", "nothing shows that the model holds for another time step or grid")

    solver = data.get("own_solver", "its training solver")
    if issues:
        statement = "None. Resolve the issues first."
    elif claim == "solver":
        statement = f"The model reproduces {solver} to {own_error:.2%}. That solver is itself off by {data_error:.2%}."
    else:
        tested = " and ".join(run["changed"] for run in refined)
        statement = f"The model solves the equation with an error of {error:.2%}, measured against a converged reference" + (f", also with a finer {tested}." if tested else ", at the time step and grid it was trained with.")
    return {"quantity": data.get("quantity"), "claim": claim, "measured": measured, "issues": issues, "warnings": warnings, "supported_statement": statement, "passed": not issues}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check whether a learned model reproduces the physics or its training solver's error")
    parser.add_argument("comparison", type=Path)
    args = parser.parse_args(argv)
    try:
        report = check(json.loads(args.comparison.read_text(encoding="utf-8")))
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
