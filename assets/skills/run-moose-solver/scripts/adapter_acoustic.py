"""run-physics-audit adapter: the acoustic-elastic bar solved by MOOSE.

    python .sciml-ecc/skills/run-physics-audit/scripts/run_audit.py \
        --spec .sciml-ecc/skills/audit-multiphysics-coupling/references/acoustic-elastic-bar.json \
        --model .sciml-ecc/skills/run-moose-solver/scripts/adapter_acoustic.py

One cached MOOSE run per parameter set and resolution, PER_PULSE elements
over the distance each medium's wave covers during the pulse (env
SCIML_MOOSE_PER_PULSE, default 40; ``resolution`` in a case sets it), to two
passes through both media or to ``t`` if later. Values are linear in time
between steps and linear in x between nodes; the bar's stress is averaged
from its elements to its nodes, the end nodes taking their one element, as in
audit-multiphysics-coupling's AcousticElasticFE. The bar's fields (u, v,
sigma) and the fluid's (p) are each defined on their own medium; outside it
the adapter returns the value at the interface.

Cases with ``times`` read the same run at each time. The pulse is the only
load: load histories are refused.
"""

from __future__ import annotations

import bisect
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import moose_problems as mp  # noqa: E402

PROBLEM = "acoustic-elastic-bar"
PER_PULSE = int(os.environ.get("SCIML_MOOSE_PER_PULSE", "40"))
CACHE: dict[tuple, dict[str, Any]] = {}


def solution(parameters: dict[str, float], per_pulse: int, until: float) -> dict[str, Any]:
    base = {k: float(v) for k, v in parameters.items() if k != "t"}
    key = (per_pulse, *sorted(base.items()))
    if key not in CACHE or CACHE[key]["times"][-1] < until:
        fields = mp.run(PROBLEM, base, per_pulse, [until])
        element = fields["sigma"]
        fields["sigma_nodes"] = [[row[0]] + [0.5 * (row[i - 1] + row[i]) for i in range(1, len(row))] + [row[-1]]
                                 for row in element]
        CACHE[key] = fields
    return CACHE[key]


def frame(fields: dict[str, Any], name: str, t: float) -> list[float]:
    times = fields["times"]
    if t <= times[0]:
        return list(fields[name][0])
    if t >= times[-1]:
        return list(fields[name][-1])
    k = bisect.bisect_right(times, t) - 1
    w = (t - times[k]) / (times[k + 1] - times[k])
    return [(1 - w) * a + w * b for a, b in zip(fields[name][k], fields[name][k + 1])]


def snapshot(parameters: dict[str, float], xs: list[float], per_pulse: int) -> dict[str, list[float]]:
    t = float(parameters["t"])
    fields = solution(parameters, per_pulse, t)
    a, L = float(parameters["a"]), float(parameters["L"])
    solid, fluid = fields["x_solid"], fields["x_fluid"]
    rows = {name: frame(fields, name, t) for name in ("u", "v", "sigma_nodes", "p")}
    out: dict[str, list[float]] = {"p": [], "u": [], "v": [], "sigma": []}
    for x in xs:
        in_bar = min(max(x, 0.0), a)
        out["p"].append(mp.interpolate(fluid, rows["p"], min(max(x, a), L)))
        out["u"].append(mp.interpolate(solid, rows["u"], in_bar))
        out["v"].append(mp.interpolate(solid, rows["v"], in_bar))
        out["sigma"].append(mp.interpolate(solid, rows["sigma_nodes"], in_bar))
    return out


def predict(case: dict[str, Any]) -> dict[str, list[Any]]:
    per_pulse = int(case.get("resolution", PER_PULSE))
    xs = [point[0] for point in case["points"]]
    parameters = case["parameters"]
    if "times" not in case:
        return snapshot(parameters, xs, per_pulse)
    if case.get("loads"):
        raise ValueError("the acoustic-elastic bar is driven by its pulse only; load histories are not supported")
    rows: dict[str, list[Any]] = {"p": [], "u": [], "v": [], "sigma": []}
    for t in case["times"]:
        values = snapshot({**parameters, "t": t}, xs, per_pulse)
        for name in rows:
            rows[name].append(values[name])
    return rows
