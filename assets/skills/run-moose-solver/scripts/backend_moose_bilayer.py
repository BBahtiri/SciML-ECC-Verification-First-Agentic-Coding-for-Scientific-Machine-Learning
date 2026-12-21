"""generate-solver-data backend: the thermo-elastic bilayer solved by MOOSE.

Same interface as the backends of generate-solver-data (NAME, REQUIRED,
version(), solve(parameters, elements)). ``elements`` is the number of
cells; x = a must fall on a node. Outputs the nodal temperature and
displacement, the cell stresses, and the largest temperature and |stress|.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import moose_problems as mp  # noqa: E402

NAME = "moose-bilayer"
PROBLEM = "thermoelastic-bilayer"
REQUIRED = mp.REQUIRED[PROBLEM]


def version() -> str:
    return mp.version()


def solve(parameters: dict[str, float], elements: int, **_: Any) -> dict[str, Any]:
    fields = mp.run(PROBLEM, parameters, elements)
    return {
        "probe_points": [[x] for x in fields["x"]],
        "T": fields["T"],
        "u": fields["u"],
        "sigma": fields["sigma"],
        "max_temperature": max(fields["T"]),
        "max_abs_stress": max(abs(v) for v in fields["sigma"]),
        "cells": elements,
    }
