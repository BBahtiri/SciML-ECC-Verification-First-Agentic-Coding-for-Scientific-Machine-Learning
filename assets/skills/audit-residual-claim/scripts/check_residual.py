"""Judge candidate solutions by their error and constraints, not by their residual.

Usage:
    python check_residual.py CANDIDATES.json

CANDIDATES.json lists one or more trained candidates with their pointwise
residuals per term (equation, boundary, initial, interface) and an error
from an independent source; references/candidate-format.md describes every
field. The script

* reports root mean square, maximum and the place of the maximum for every
  term, so that one averaged loss cannot hide a violated condition;
* accepts a candidate only when each condition holds within its tolerance,
  and ranks the accepted ones by error. The equation residual never ranks;
* compares that ranking with the one the residual would give, and counts the
  pairs in which the lower residual belongs to the larger error;
* checks an a-posteriori bound, error <= C * max residual + D * max
  condition violation, against the measured error where both exist, and
  uses it as the error where no reference exists.

Prints a JSON report whose issues each carry a code. Exits 0 when there are
no issues, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from itertools import combinations
from pathlib import Path
from typing import Any

SOURCES = ("analytical", "manufactured", "reference-solver", "measurement")
SELECTION_MARGIN = 1.1  # a selected error up to 10% above the best is not worth an issue
REFERENCE_FACTOR = 3.0  # the reference must be this much more accurate than what it judges
CONCENTRATED = 5.0  # maximum over root mean square that is worth a look


def numbers(values: Any, name: str) -> list[float]:
    if not isinstance(values, list) or not values:
        raise ValueError(f"{name} must be a non-empty list")
    out = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{name} holds {v!r}, expected numbers")
        out.append(float(v))
    return out


def summarise(term: dict[str, Any], name: str) -> dict[str, Any]:
    values = numbers(term["values"], f"{name} values")
    if not all(math.isfinite(v) for v in values):
        return {"rms": math.inf, "max": math.inf, "max_at": None, "points": len(values)}
    scale = float(term.get("scale", 1.0))
    if not scale > 0:
        raise ValueError(f"{name} scale must be positive")
    points = term.get("points")
    if points is not None and len(points) != len(values):
        raise ValueError(f"{name} has {len(points)} points and {len(values)} values")
    weights = numbers(term["weights"], f"{name} weights") if "weights" in term else [1.0] * len(values)
    if len(weights) != len(values):
        raise ValueError(f"{name} has {len(weights)} weights and {len(values)} values")
    worst = max(range(len(values)), key=lambda i: abs(values[i]))
    rms = math.sqrt(sum(w * v * v for w, v in zip(weights, values)) / sum(weights))
    return {"rms": rms / scale, "max": abs(values[worst]) / scale, "max_at": points[worst] if points else worst, "points": len(values)}


def error_of(candidate: dict[str, Any], bound: dict[str, Any] | None, equation: dict[str, Any], conditions: dict[str, Any]) -> dict[str, Any]:
    """The candidate's error from its independent source, else from the bound, else none.

    Pass no bound when a condition is unreported: the bound needs every term.
    """
    out: dict[str, Any] = {"source": None, "rms": None, "max": None, "bound": None}
    if bound is not None:
        worst = max((c["max"] for c in conditions.values()), default=0.0)
        out["bound"] = float(bound["residual_constant"]) * equation["max"] + float(bound["condition_constant"]) * worst
    block = candidate.get("error")
    if block is not None:
        if block["source"] not in SOURCES:
            raise ValueError(f"error source must be one of {', '.join(SOURCES)}")
        out.update({k: v for k, v in summarise(block, "error").items() if k != "points"}, source=block["source"],
                   reference_error=block.get("reference_error"))
    elif out["bound"] is not None:
        out.update(source="bound", max=out["bound"])
    return out


def check(data: dict[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def issue(code: str, message: str) -> None:
        issues.append({"code": code, "message": message})

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    tolerances: dict[str, float] = {k: float(v) for k, v in data["condition_tolerances"].items()}
    bound = data.get("bound")
    if bound is not None and not bound.get("derivation"):
        issue("bound-not-derived", "a bound counts only with the derivation or source of its constants")
    names = [c["name"] for c in data["candidates"]]
    if not names or len(set(names)) != len(names):
        raise ValueError("give at least one candidate, each with its own name")

    rows: dict[str, dict[str, Any]] = {}
    for candidate in data["candidates"]:
        name = candidate["name"]
        equation = summarise(candidate["equation"], f"{name} equation")
        conditions = {k: summarise(v, f"{name} {k}") for k, v in candidate.get("conditions", {}).items()}
        unreported = sorted(set(tolerances) - set(conditions))
        if unreported:
            issue("condition-not-reported", f"{name} reports no separate residual for {', '.join(unreported)}")
        violated = [k for k, c in conditions.items() if k in tolerances and c["max"] > tolerances[k]]
        error = error_of(candidate, None if unreported else bound, equation, conditions)
        rows[name] = {"equation": equation, "conditions": conditions, "violated": violated,
                      "admissible": not violated and not unreported, "error": error}
        if equation["rms"] > 0 and math.isfinite(equation["max"]) and equation["max"] > CONCENTRATED * equation["rms"]:
            warn("residual-concentrated", f"the residual of {name} peaks at {equation['max_at']}, {equation['max'] / equation['rms']:.0f} times its root mean square: look at the error there")
        if error["bound"] is not None and error["source"] not in (None, "bound") and error["max"] > error["bound"] * (1 + 1e-9):
            issue("bound-violated", f"{name} has a measured error of {error['max']:.3g}, above the bound {error['bound']:.3g}: the bound's constants are wrong for this problem")
        reference_error = error.get("reference_error")
        if error["source"] == "reference-solver":
            if reference_error is None:
                issue("reference-error-missing", f"state the discretisation error of the reference used for {name}")
            elif error["rms"] < REFERENCE_FACTOR * float(reference_error):
                issue("reference-too-coarse", f"the error of {name} ({error['rms']:.3g}) is within {REFERENCE_FACTOR:g} times the reference's own error ({float(reference_error):.3g})")

    # Rank by error where every candidate has one of the same kind; never by residual.
    measured = {n for n, r in rows.items() if r["error"]["rms"] is not None}
    if measured == set(rows):
        key, basis = (lambda n: rows[n]["error"]["rms"]), "measured error (rms)"
    elif all(r["error"]["max"] is not None for r in rows.values()):
        key, basis = (lambda n: rows[n]["error"]["max"]), "error or bound (max)"
    else:
        key, basis = None, None
    by_residual = sorted(rows, key=lambda n: rows[n]["equation"]["rms"])
    by_error = sorted(rows, key=key) if key else None
    accepted = [n for n in by_error if rows[n]["admissible"]] if by_error else None
    inversions = [[a, b] for a, b in combinations(by_residual, 2)
                  if key and rows[a]["equation"]["rms"] < rows[b]["equation"]["rms"] and key(a) > key(b)]
    if inversions:
        warn("residual-misranks", f"in {len(inversions)} of {len(names) * (len(names) - 1) // 2} pairs the lower residual has the larger error")

    selected = data.get("selected", names[0] if len(names) == 1 else None)
    if selected is not None:
        if selected not in rows:
            raise ValueError(f"selected candidate {selected!r} is not listed")
        row = rows[selected]
        if row["violated"]:
            worst = max(row["violated"], key=lambda k: row["conditions"][k]["max"] / tolerances[k])
            issue("condition-violated", f"{selected} misses {worst} by {row['conditions'][worst]['max']:.3g}, tolerance {tolerances[worst]:.3g}, whatever its equation residual")
        if key is None and len(rows) > 1:
            issue("selected-without-error", "the choice between candidates rests on residuals alone; give an error or a bound for each")
        elif accepted and selected != accepted[0] and key(selected) > SELECTION_MARGIN * key(accepted[0]):
            issue("wrong-candidate-selected", f"{accepted[0]} has an error of {key(accepted[0]):.3g}, {selected} has {key(selected):.3g}")

    claimed = data.get("claimed_error")
    if claimed is not None:
        if selected is None:
            raise ValueError("claimed_error needs `selected` when there are several candidates")
        error = rows[selected]["error"]
        value = error["rms"] if error["rms"] is not None else error["max"]
        if value is None:
            issue("accuracy-from-residual", f"{selected} claims an error of {float(claimed):.3g} with no reference, manufactured solution or bound behind it")
        elif value > float(claimed) * (1 + 1e-9):
            issue("claim-too-low", f"{selected} claims an error of {float(claimed):.3g}, the evidence gives {value:.3g}")

    return {
        "candidates": rows,
        "ranked_by": basis,
        "ranking": accepted,
        "ranking_by_residual": by_residual,
        "inverted_pairs": inversions,
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Judge candidate solutions by error and constraints, not by residual")
    parser.add_argument("candidates", type=Path)
    args = parser.parse_args(argv)
    try:
        report = check(json.loads(args.candidates.read_text(encoding="utf-8")))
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
