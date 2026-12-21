"""run-physics-audit adapter: the thermo-elastic bilayer solved by MOOSE.

    python .sciml-ecc/skills/run-physics-audit/scripts/run_audit.py \
        --spec .sciml-ecc/skills/audit-multiphysics-coupling/references/thermoelastic-bilayer.json \
        --model .sciml-ecc/skills/run-moose-solver/scripts/adapter_bilayer.py

One MOOSE run per parameter set (cached), CELLS cells (env SCIML_MOOSE_CELLS,
default 50, a multiple of L / a), values between nodes by linear
interpolation. ``resolution`` in a case sets the number of cells.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import moose_problems as mp  # noqa: E402

PROBLEM = "thermoelastic-bilayer"
CELLS = int(os.environ.get("SCIML_MOOSE_CELLS", "50"))
CACHE: dict[tuple, dict[str, Any]] = {}


def fields(parameters: dict[str, float], cells: int) -> dict[str, Any]:
    key = (cells, *sorted((k, float(v)) for k, v in parameters.items()))
    if key not in CACHE:
        CACHE[key] = mp.run(PROBLEM, parameters, cells)
    return CACHE[key]


def predict(case: dict[str, Any]) -> dict[str, list[float]]:
    cells = int(case.get("resolution", CELLS))
    solution = fields(case["parameters"], cells)
    xs = [point[0] for point in case["points"]]
    return {
        "T": [mp.interpolate(solution["x"], solution["T"], x) for x in xs],
        "u": [mp.interpolate(solution["x"], solution["u"], x) for x in xs],
        "sigma": [mp.interpolate(solution["x_centres"], solution["sigma"], x) for x in xs],
    }
