"""run-physics-audit adapter: the AT2 phase-field bar solved by MOOSE.

    python .sciml-ecc/skills/run-physics-audit/scripts/run_audit.py \
        --spec .sciml-ecc/skills/audit-multiphysics-coupling/references/phase-field-bar.json \
        --model .sciml-ecc/skills/run-moose-solver/scripts/adapter_phase_field.py

Snapshots (the parameter ``t``, pseudo-time 0 to 2) come from one cached run
per parameter set along the spec's load path in steps of 0.0025, the step of
audit-multiphysics-coupling's PhaseFieldBar, linear in time between steps. Cases with ``times`` run their
own history, one load step per time, with the end displacement from
``loads["ubar"]`` or from the load path, as the pure-Python solver does.
ELEMENTS elements (env SCIML_MOOSE_PF_ELEMENTS, default 20; ``resolution``
sets it). u and d are linear between nodes; the stress is MOOSE's element
value, constant in each element.
"""

from __future__ import annotations

import bisect
import math
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import moose_problems as mp  # noqa: E402

PROBLEM = "phase-field-bar"
ELEMENTS = int(os.environ.get("SCIML_MOOSE_PF_ELEMENTS", "20"))
CACHE: dict[tuple, dict[str, Any]] = {}


def load_path(t: float) -> float:
    return max(min(t, 2 - t), 2 * t - 2.5)


def peak_displacement(p: dict[str, float]) -> float:
    return float(p["lam"]) * math.sqrt(float(p["Gc"]) / (3 * float(p["E"]) * float(p["l"]))) * float(p["L"])


def at_points(fields: dict[str, Any], row: int | tuple[int, float], xs: list[float]) -> dict[str, list[float]]:
    def values(name: str) -> list[float]:
        if isinstance(row, int):
            return fields[name][row]
        k, w = row
        return [(1 - w) * a + w * b for a, b in zip(fields[name][k], fields[name][k + 1])]

    u, d, sigma = values("u"), values("d"), values("sigma")
    nodes, centres = fields["x"], fields["x_centres"]
    h = nodes[-1] / len(centres)
    elements = [min(max(int(x / h), 0), len(centres) - 1) for x in xs]
    return {"u": [mp.interpolate(nodes, u, x) for x in xs], "d": [mp.interpolate(nodes, d, x) for x in xs],
            "sigma": [sigma[e] for e in elements]}


def trajectory(parameters: dict[str, float], elements: int) -> dict[str, Any]:
    """The cached run along the spec's load path, pseudo-time 0 to 2."""
    base = {k: float(v) for k, v in parameters.items() if k != "t"}
    key = (elements, *sorted(base.items()))
    if key not in CACHE:
        CACHE[key] = mp.run(PROBLEM, base, elements)
    return CACHE[key]


def snapshot(parameters: dict[str, float], xs: list[float], elements: int) -> dict[str, list[float]]:
    fields = trajectory(parameters, elements)
    times = fields["times"]
    t = min(max(float(parameters["t"]), times[0]), times[-1])
    k = min(bisect.bisect_right(times, t) - 1, len(times) - 2)
    return at_points(fields, (k, (t - times[k]) / (times[k + 1] - times[k])), xs)


def history(parameters: dict[str, float], xs: list[float], times: list[float], loads: dict[str, list[float]],
            elements: int) -> dict[str, list[Any]]:
    base = {k: float(v) for k, v in parameters.items() if k != "t"}
    ubars = list(loads["ubar"]) if "ubar" in loads else [peak_displacement(base) * load_path(t) for t in times]
    fields = mp.run(PROBLEM, base, elements, load_history=list(zip(times, ubars)))
    rows: dict[str, list[Any]] = {"u": [], "d": [], "sigma": []}
    for k in range(len(times)):
        values = at_points(fields, k, xs)
        for name in rows:
            rows[name].append(values[name])
    return rows


def predict(case: dict[str, Any]) -> dict[str, list[Any]]:
    elements = int(case.get("resolution", ELEMENTS))
    xs = [point[0] for point in case["points"]]
    if "times" in case:
        return history(case["parameters"], xs, case["times"], case.get("loads", {}), elements)
    return snapshot(case["parameters"], xs, elements)
