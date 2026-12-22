"""generate-solver-data backend: the acoustic-elastic bar solved by MOOSE.

Same interface as the backends of generate-solver-data. ``elements`` is the
number of elements per pulse length in each medium (the distance c tp its
wave covers during the pulse); the parameter ``t`` is the time of the
snapshot (default 2 ms). Outputs the bar's displacement, velocity and nodal
stress at its nodes, the fluid pressure at its nodes, and two scalars over
the whole run: the largest compression at the middle of the bar (the
transmitted pulse) and the largest pressure halfway along the fluid after the
incoming pulse has passed (the reflected pulse).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adapter_acoustic as adapter  # noqa: E402
import moose_problems as mp  # noqa: E402

NAME = "moose-acoustic"
PROBLEM = "acoustic-elastic-bar"
REQUIRED = mp.REQUIRED[PROBLEM]
DEFAULT_TIME = 2.0e-3


def version() -> str:
    return mp.version()


def solve(parameters: dict[str, float], elements: int, **_: Any) -> dict[str, Any]:
    t = float(parameters.get("t", DEFAULT_TIME))
    fields = adapter.solution(parameters, elements, t)
    a, L, c_f = float(parameters["a"]), float(parameters["L"]), float(parameters["c_f"])
    middle, halfway = a / 2, (a + L) / 2
    # The incoming pulse has passed the fluid's midpoint once t > (L - halfway) / c_f + tp.
    passed = (L - halfway) / c_f + float(parameters["tp"])
    compression, reflected = 0.0, 0.0
    for k, time in enumerate(fields["times"]):
        compression = max(compression, -mp.interpolate(fields["x_solid"], fields["sigma_nodes"][k], middle))
        if time > passed:
            reflected = max(reflected, mp.interpolate(fields["x_fluid"], fields["p"][k], halfway))
    xs = fields["x_solid"] + fields["x_fluid"]
    at = adapter.snapshot({**parameters, "t": t}, xs, elements)
    solid = len(fields["x_solid"])
    return {
        "probe_points": [[x] for x in xs],
        "u": at["u"][:solid],
        "v": at["v"][:solid],
        "sigma": at["sigma"][:solid],
        "p": at["p"][solid:],
        "transmitted_peak_compression": compression,
        "reflected_peak_pressure": reflected,
        "time": t,
        "elements_per_pulse": elements,
        "time_steps": len(fields["times"]) - 1,
    }
