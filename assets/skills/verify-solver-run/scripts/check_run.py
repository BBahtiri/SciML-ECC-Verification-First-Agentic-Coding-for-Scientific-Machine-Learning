"""Decide whether a finished solver run may be reported as a result.

Usage:
    python check_run.py RUN.json [--log SOLVER.log]

RUN.json holds what the run was asked to do and what it reported;
references/run-format.md describes it. The script checks eight gates:

* completion: exit code zero and the end time reached;
* inputs: the values the solver echoes are the values that were asked for;
* solves: every linear or nonlinear solve met its tolerance;
* steady: for a steady answer, the monitored quantities stopped changing;
* balances: what enters, is generated, leaves and is stored adds up;
* refinement: the numerical error estimated from three levels is small;
* bounds: the extreme values are physically possible;
* reference: the results agree with a value from outside the solver.

A gate without data fails, unless "waived" gives a reason. The report says
which statement the run supports. With --log the solver's own output is
searched for failures as well.

Prints a JSON report whose issues each carry a code. Exits 0 when there are
no issues, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

GATES = ("completion", "inputs", "solves", "steady", "balances", "refinement", "bounds", "reference")
LOOSE = 0.05  # relative tolerances above this draw a warning
SAFETY = 1.25  # factor of the grid convergence index for three or more levels
TAIL = 0.2  # share of a monitored history that must be flat

FATAL = re.compile(r"(?<![\w.])[-+]?nan(?![\w.])|fatal error|floating point exception|segmentation fault|has not been completed", re.I)
COMPLAINT = re.compile(r"did not converge|not converged|diverged|convergence failure|time ?step (?:was )?cut|cutting (?:the )?time ?step", re.I)


def relative(difference: float, scale: float) -> float:
    return abs(difference) / scale if scale > 0 else (0.0 if difference == 0 else math.inf)


def observed_order(sizes: list[float], values: list[float]) -> float | None:
    """Order p from three levels, finest last, also for unequal ratios. None when the differences do not shrink."""
    coarse, middle, fine = values
    first, second = middle - coarse, fine - middle
    if first * second <= 0:
        return None

    def mismatch(p: float) -> float:
        return (sizes[0] ** p - sizes[1] ** p) / (sizes[1] ** p - sizes[2] ** p) - first / second

    low, high = 0.05, 12.0
    if mismatch(low) > 0:
        return None
    if mismatch(high) < 0:
        return high
    for _ in range(80):
        centre = (low + high) / 2
        low, high = (centre, high) if mismatch(centre) < 0 else (low, centre)
    return (low + high) / 2


def numerical_error(sizes: list[float], values: list[float], result: float, formal_order: float) -> tuple[float, float | None]:
    """Relative error of the result, estimated from the three finest levels, and the observed order."""
    order = observed_order(sizes, values)
    ratio = sizes[1] / sizes[2]
    # An observed order above the formal one would make the estimate too kind.
    used = min(order, formal_order) if order is not None else 1.0
    limit = values[2] + (values[2] - values[1]) / (ratio**used - 1)
    return SAFETY * relative(result - limit, abs(limit)), order


def check(run: dict[str, Any], log: str | None = None) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    failed: set[str] = set()

    def issue(code: str, message: str, gate: str) -> None:
        issues.append({"code": code, "message": message})
        failed.add(gate)

    def warn(code: str, message: str) -> None:
        warnings.append({"code": code, "message": message})

    def tolerance(entry: dict[str, Any], name: str) -> float:
        value = float(entry["tolerance"])
        if not value > 0:
            raise ValueError(f"the tolerance of {name} must be positive")
        if value > LOOSE:
            warn("loose-tolerance", f"{name} passes with an error of up to {value:.0%}; say why that is enough")
        return value

    answer = run["answer"]
    if answer not in ("steady", "transient"):
        raise ValueError("answer must be steady or transient")
    results = {name: float(value) for name, value in run["results"].items()}
    if not results:
        raise ValueError("results needs at least one quantity")
    waived = {name: str(reason).strip() for name, reason in run.get("waived", {}).items()}
    for name, reason in waived.items():
        if name not in GATES or name == "completion":
            raise ValueError(f"{name} cannot be waived")
        if len(reason) < 10:
            raise ValueError(f"waiving {name} needs a reason")
    needed = [g for g in GATES if g != "steady" or answer == "steady"]
    for name in needed:
        if not run.get(name) and name not in waived:
            issue("gate-missing", f"nothing was given for {name}; check it, or waive it with a reason", name)
        elif run.get(name) and name in waived:
            raise ValueError(f"{name} is both given and waived")
    for name, value in results.items():
        if not math.isfinite(value):
            issue("not-finite", f"{name} is {value}", "completion")

    if done := run.get("completion"):
        if int(done["exit_code"]) != 0:
            issue("run-did-not-finish", f"the solver ended with exit code {done['exit_code']}", "completion")
        if "end_time" in done and float(done["reached_time"]) < float(done["end_time"]) * (1 - 1e-6):
            issue("run-did-not-finish", f"the run stopped at time {float(done['reached_time']):g} of {float(done['end_time']):g}", "completion")
        if answer == "transient" and "end_time" not in done:
            raise ValueError("a transient run needs end_time and reached_time")

    if inputs := run.get("inputs"):
        requested, used = inputs["requested"], inputs["used"]
        for name, value in requested.items():
            if name not in used:
                issue("input-not-echoed", f"the solver output does not show which {name} it used", "inputs")
            elif isinstance(value, (int, float)) and isinstance(used[name], (int, float)):
                if not math.isclose(value, used[name], rel_tol=1e-6):
                    issue("input-not-used", f"{name} was meant to be {value:g}, the solver used {used[name]:g}", "inputs")
            elif value != used[name]:
                issue("input-not-used", f"{name} was meant to be {value}, the solver used {used[name]}", "inputs")

    if solves := run.get("solves"):
        limit, steps = float(solves["tolerance"]), solves["steps"]
        if not steps:
            raise ValueError("solves needs at least one step")
        bad = [s for s in steps if not float(s["residual"]) <= limit]
        if bad:
            worst = max(bad, key=lambda s: float(s["residual"]) if math.isfinite(float(s["residual"])) else math.inf)
            issue("solve-not-converged", f"{len(bad)} of {len(steps)} solves missed the tolerance {limit:g}, the worst with {float(worst['residual']):.2g} at {worst['at']}", "solves")

    if answer == "steady":
        for name, entry in run.get("steady", {}).items():
            history, allowed = [float(v) for v in entry["history"]], tolerance(entry, f"the steadiness of {name}")
            tail = history[-max(5, math.ceil(TAIL * len(history))) :]
            if len(history) < 10:
                raise ValueError(f"the history of {name} needs at least ten values")
            change = relative(max(tail) - min(tail), max(abs(v) for v in history))
            if not change <= allowed:
                issue("still-changing", f"{name} still changed by {change:.2%} over the last {len(tail)} of {len(history)} values, allowed {allowed:.2%}", "steady")

    balances = {}
    for name, entry in run.get("balances", {}).items():
        terms = [float(entry.get(term, 0.0)) for term in ("in", "generated", "out", "stored")]
        gap = relative(terms[0] + terms[1] - terms[2] - terms[3], max(abs(t) for t in terms))
        balances[name] = gap
        if not gap <= tolerance(entry, f"the balance of {name}"):
            issue("balance-not-closed", f"{gap:.2%} of the {name} is unaccounted for, allowed {float(entry['tolerance']):.2%}", "balances")

    refinement: dict[str, Any] = {}
    if studies := run.get("refinement"):
        if answer == "transient" and "time step" not in studies:
            issue("gate-missing", "a transient answer needs a refinement of the time step", "refinement")
        if "mesh" not in studies:
            issue("gate-missing", "nothing was given for the refinement of the mesh", "refinement")
        for kind, study in studies.items():
            levels = sorted(study["levels"], key=lambda level: -float(level["size"]))
            sizes, allowed = [float(level["size"]) for level in levels], tolerance(study, f"the {kind} refinement")
            if len(set(sizes)) < 3:
                issue("too-few-levels", f"the {kind} refinement has {len(set(sizes))} levels; three are needed to estimate an error", "refinement")
                continue
            for name, result in results.items():
                values = [float(level["values"][name]) for level in levels]
                if not any(math.isclose(result, v, rel_tol=1e-6, abs_tol=1e-300) for v in values):
                    issue("refinement-of-another-run", f"{name} = {result:g} is not among the {kind} levels, so they say nothing about this run", "refinement")
                    continue
                error, order = numerical_error(sizes[-3:], values[-3:], result, float(study.get("order", 2)))
                refinement[f"{kind}: {name}"] = {"estimated_error": error, "observed_order": order}
                if order is None and relative(max(values[-3:]) - min(values[-3:]), abs(values[-1])) > 0.1 * allowed:
                    issue("not-converging", f"{name} does not settle under {kind} refinement: {', '.join(f'{v:.5g}' for v in values[-3:])}", "refinement")
                elif not error <= allowed:
                    issue("not-refined-enough", f"{name} carries an estimated {kind} error of {error:.2%}, allowed {allowed:.2%}", "refinement")

    for name, entry in run.get("bounds", {}).items():
        lowest, highest = (float(v) for v in entry["allowed"])
        if not (lowest <= float(entry["lowest"]) and float(entry["highest"]) <= highest):
            issue("out-of-bounds", f"{name} reaches from {float(entry['lowest']):g} to {float(entry['highest']):g}, possible is {lowest:g} to {highest:g}", "bounds")

    sources = []
    for name, entry in run.get("reference", {}).items():
        if name not in results:
            raise ValueError(f"the reference {name} is not among the results")
        if len(str(entry["source"]).strip()) < 5:
            raise ValueError(f"the reference {name} needs a source")
        sources.append(str(entry["source"]))
        value = float(entry["value"])
        difference = relative(results[name] - value, float(entry.get("scale", abs(value))))
        if not difference <= tolerance(entry, f"the comparison of {name}"):
            issue("misses-reference", f"{name} is {results[name]:.5g}, {difference:.2%} away from {value:.5g} ({entry['source']}), allowed {float(entry['tolerance']):.2%}", "reference")

    if log is not None:
        lines = list(enumerate(log.splitlines(), 1))
        for pattern, fatal in ((FATAL, True), (COMPLAINT, False)):
            hits = [(number, line.strip()) for number, line in lines if pattern.search(line)]
            if hits:
                message = f"{len(hits)} lines, first line {hits[0][0]}: {hits[0][1][:160]}"
                if fatal:
                    issue("log-shows-failure", message, "completion")
                else:
                    warn("log-complains", message)

    status = {g: "failed" if g in failed else "waived" if g in waived else "passed" for g in needed}
    if issues:
        statement = "The run does not support a result yet."
    else:
        parts = ["The run finished with the requested inputs" if status["inputs"] == "passed" else "The run finished"]
        parts.append("its numerical error is estimated and small" if status["refinement"] == "passed" else "its numerical error is unknown")
        parts.append(f"it agrees with: {'; '.join(dict.fromkeys(sources))}" if status["reference"] == "passed" else "it was not compared with anything outside the solver")
        statement = ", ".join(parts[:2]) + ", and " + parts[2] + "."
    return {
        "case": run["case"],
        "gates": status,
        "waived": waived,
        "balances": balances,
        "refinement": refinement,
        "supported_statement": statement,
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Decide whether a finished solver run may be reported as a result")
    parser.add_argument("run", type=Path)
    parser.add_argument("--log", type=Path, help="the solver's output, searched for failures")
    args = parser.parse_args(argv)
    try:
        log = args.log.read_text(encoding="utf-8", errors="replace") if args.log else None
        report = check(json.loads(args.run.read_text(encoding="utf-8")), log)
    except KeyError as error:
        print(json.dumps({"error": f"missing field {error}"}))
        return 2
    except (OSError, ValueError, TypeError, AttributeError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
