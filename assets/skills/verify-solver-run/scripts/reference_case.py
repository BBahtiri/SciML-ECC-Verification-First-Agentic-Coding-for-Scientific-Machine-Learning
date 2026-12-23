"""Reference case for verify-solver-run, in pure Python.

Problem: a wall of two layers. The inner layer absorbs radiation, which
decays exponentially with depth, and is insulated on its inner face. The
absorbed power is known from the radiation model. The
heat leaves through an insulating layer and by convection to the air. The
wall starts at air temperature and warms up to a steady state. The peak
temperature follows by hand from adding up resistances:

    T_peak = T_air + Q / h + Q L2 / k2 + q0 d (L1 - d (1 - exp(-L1 / d))) / k1,
    Q = q0 d (1 - exp(-L1 / d)).

Solver: finite volumes, backward Euler, successive over-relaxation in every
step. It writes a log and always ends with exit code 0.

Evidence reported:

* the correct run passes all eight gates;
* on meshes that cut through a layer, two levels agree although both are
  wrong, so three levels are asked for;
* seven planted mistakes also end with exit code 0 and give a smooth
  temperature field, but the peak temperature is wrong. Each is caught by
  its own gate.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_run import check  # noqa: E402

L1, L2 = 0.06, 0.04  # m
K1, K2 = 1.5, 0.2  # W/(m K)
CAPACITY = 2.0e6  # J/(m^3 K)
H, AIR = 10.0, 20.0  # W/(m^2 K), degrees C
Q0, DEPTH = 20e3, 0.02  # W/m^3, m
DAY = 86400.0


@dataclass(frozen=True)
class Setup:
    cells: int = 40
    end_time: float = 8 * DAY
    step: float = 7200.0
    tolerance: float = 1e-8
    max_iterations: int = 5000
    max_steps: int = 10_000
    inner_conductivity: float = K1
    radiation_cells: int | None = None  # take the source from a coarser grid, nearest value
    convection: bool = True


def absorbed_power(start: float = 0.0, end: float = L1) -> float:
    """W/m^2 absorbed between two depths."""
    return Q0 * DEPTH * (math.exp(-start / DEPTH) - math.exp(-end / DEPTH))


def exact_peak() -> float:
    absorbed = absorbed_power()
    inner = Q0 * DEPTH * (L1 - DEPTH * (1 - math.exp(-L1 / DEPTH))) / K1
    return AIR + absorbed / H + absorbed * L2 / K2 + inner


def solve(setup: Setup) -> dict[str, Any]:
    n, width = setup.cells, (L1 + L2) / setup.cells
    inner = round(n * L1 / (L1 + L2))  # exact only when the cells follow the layers
    conductivity = [setup.inner_conductivity if i < inner else K2 for i in range(n)]
    if setup.radiation_cells is None:
        source = [absorbed_power(i * width, L1 if i == inner - 1 else (i + 1) * width) for i in range(inner)]
    else:
        coarse = L1 / setup.radiation_cells
        source = [Q0 * math.exp(-(int((i + 0.5) * width / coarse) + 0.5) * coarse / DEPTH) * width for i in range(inner)]
    source += [0.0] * (n - inner)
    link = [2 * a * b / (a + b) / width for a, b in zip(conductivity, conductivity[1:])]
    surface = 1 / (width / 2 / K2 + (1 / H if setup.convection else 0.0))
    storage = CAPACITY * width / setup.step

    temperature, time, released = [AIR] * n, 0.0, 0.0
    solves, history, log = [], [], [f"k_inner = {setup.inner_conductivity:g}", f"h = {H:g}"]
    while time < setup.end_time * (1 - 1e-9) and len(solves) < setup.max_steps:
        old = temperature[:]
        for iteration in range(1, setup.max_iterations + 1):
            change = 0.0
            for i in range(n):
                diagonal, right = storage, storage * old[i] + source[i]
                if i > 0:
                    diagonal += link[i - 1]
                    right += link[i - 1] * temperature[i - 1]
                if i < n - 1:
                    diagonal += link[i]
                    right += link[i] * temperature[i + 1]
                else:
                    diagonal += surface
                    right += surface * AIR
                residual = right - diagonal * temperature[i]
                change = max(change, abs(residual))
                temperature[i] += 1.8 * residual / diagonal
            if change / max(source) <= setup.tolerance:
                break
        time += setup.step
        released += surface * (temperature[-1] - AIR) * setup.step
        solves.append({"at": time, "residual": change / max(source), "iterations": iteration})
        history.append(temperature[0])
        log.append(f"time {time:g}  iterations {iteration}  residual {change / max(source):.3e}  peak {temperature[0]:.4f}")
    log.append("End")
    return {
        "peak": temperature[0], "lowest": min(temperature), "highest": max(temperature), "time": time, "solves": solves, "history": history,
        "generated": absorbed_power() * time, "released": released, "stored": sum(CAPACITY * width * (t - AIR) for t in temperature),
        "used": {"inner conductivity": setup.inner_conductivity, "heat transfer coefficient": H}, "log": "\n".join(log),
    }


def run_file(setup: Setup, levels: tuple[int, ...] = (10, 20, 40)) -> tuple[dict[str, Any], str]:
    """What an agent would write down after the run and its refinement study."""
    result = solve(setup)
    peaks = {n: result["peak"] if n == setup.cells else solve(replace(setup, cells=n))["peak"] for n in levels}
    data = {
        "case": "two-layer wall",
        "answer": "steady",
        "results": {"peak temperature rise": result["peak"] - AIR},
        "completion": {"exit_code": 0, "end_time": setup.end_time, "reached_time": result["time"]},
        "inputs": {"requested": {"inner conductivity": K1, "heat transfer coefficient": H}, "used": result["used"]},
        "solves": {"tolerance": 1e-8, "steps": result["solves"]},
        "steady": {"peak temperature": {"history": result["history"], "tolerance": 0.001}},
        "balances": {"heat": {"generated": result["generated"], "out": result["released"], "stored": result["stored"], "tolerance": 0.001}},
        "refinement": {"mesh": {"order": 2, "tolerance": 0.01, "levels": [{"size": (L1 + L2) / n, "values": {"peak temperature rise": p - AIR}} for n, p in peaks.items()]}},
        "bounds": {"temperature": {"lowest": result["lowest"], "highest": result["highest"], "allowed": [AIR - 1e-6, 1000.0]}},
        "reference": {"peak temperature rise": {"value": exact_peak() - AIR, "tolerance": 0.01, "source": "sum of thermal resistances, by hand"}},
    }
    return data, result["log"]


def main() -> int:
    good = Setup()
    data, log = run_file(good)
    report = check(data, log)
    rise = exact_peak() - AIR

    defects = [
        ("step-limit-ends-the-run", replace(good, max_steps=18), "run-did-not-finish"),
        ("end-time-before-steady-state", replace(good, end_time=2 * DAY), "still-changing"),
        ("iteration-limit-ignored", replace(good, max_iterations=20), "solve-not-converged"),
        ("material-from-the-defaults", replace(good, inner_conductivity=0.5), "input-not-used"),
        ("heat-lost-in-the-transfer", replace(good, radiation_cells=3), "balance-not-closed"),
        ("mesh-misses-the-layers", replace(good, cells=4), "not-converging"),
        ("wrong-boundary-condition", replace(good, convection=False), "misses-reference"),
    ]
    mutations = []
    for name, setup, expected in defects:
        broken, broken_log = run_file(setup, levels=(4, 8, 16) if setup.cells == 4 else (10, 20, 40))
        found = check(broken, broken_log)
        codes = [i["code"] for i in found["issues"]]
        without_reference = [c for c in codes if c != "misses-reference"]
        mutations.append({"name": name, "exit_code": 0, "error": broken["results"]["peak temperature rise"] / rise - 1,
                          "issues": codes, "issues_without_reference": without_reference, "detected": expected in codes})

    pair = [solve(replace(good, cells=n))["peak"] - AIR for n in (8, 16)]
    checks = [
        {"name": "correct-run-passes-every-gate", "gates": report["gates"], "issues": report["issues"], "warnings": report["warnings"],
         "statement": report["supported_statement"], "passed": report["passed"] and not report["warnings"]},
        {"name": "error-estimate-covers-the-true-error", "true_error": abs(data["results"]["peak temperature rise"] / rise - 1),
         **report["refinement"]["mesh: peak temperature rise"],
         "passed": abs(data["results"]["peak temperature rise"] / rise - 1) <= report["refinement"]["mesh: peak temperature rise"]["estimated_error"]},
        {"name": "two-levels-can-agree-and-be-wrong", "difference": abs(pair[1] / pair[0] - 1), "error": abs(pair[1] / rise - 1),
         "passed": abs(pair[1] / pair[0] - 1) < 0.002 and abs(pair[1] / rise - 1) > 0.02},
        {"name": "only-the-reference-sees-a-wrong-boundary-condition",
         "passed": [m["name"] for m in mutations if not m["issues_without_reference"]] == ["wrong-boundary-condition"]},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    print(json.dumps({"skill": "verify-solver-run", "peak_temperature_exact": exact_peak(), "peak_temperature": data["results"]["peak temperature rise"] + AIR,
                      "checks": checks, "mutations": mutations, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
