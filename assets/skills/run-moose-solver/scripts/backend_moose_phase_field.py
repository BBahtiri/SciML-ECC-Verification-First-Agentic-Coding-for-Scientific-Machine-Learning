"""generate-solver-data backend: the AT2 phase-field bar solved by MOOSE.

Same interface as the backends of generate-solver-data. ``elements`` is the
number of elements; the parameter ``t`` (pseudo-time 0 to 2, default 2) is the
time of the snapshot along the spec's load path. Outputs the nodal
displacement and damage, the element stresses, the damage at the middle of
the bar at the first peak (t = 1) and the largest stress along the path.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adapter_phase_field as adapter  # noqa: E402
import moose_problems as mp  # noqa: E402

NAME = "moose-phase-field"
PROBLEM = "phase-field-bar"
REQUIRED = mp.REQUIRED[PROBLEM]


def version() -> str:
    return mp.version()


def solve(parameters: dict[str, float], elements: int, **_: Any) -> dict[str, Any]:
    t = float(parameters.get("t", 2.0))
    fields = adapter.trajectory(parameters, elements)
    nodes = fields["x"]
    at = adapter.snapshot({**parameters, "t": t}, nodes, elements)
    middle = float(parameters["L"]) / 2
    first_peak = adapter.snapshot({**parameters, "t": 1.0}, [middle], elements)
    return {
        "probe_points": [[x] for x in nodes],
        "u": at["u"],
        "d": at["d"],
        "sigma": adapter.snapshot({**parameters, "t": t}, fields["x_centres"], elements)["sigma"],
        "damage_at_first_peak": first_peak["d"][0],
        "max_stress": max(max(row) for row in fields["sigma"]),
        "time": t,
        "elements": elements,
        "load_steps": len(fields["times"]) - 1,
    }
