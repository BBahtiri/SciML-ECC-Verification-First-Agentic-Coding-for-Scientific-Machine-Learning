"""generate-solver-data backend: Terzaghi consolidation solved by MOOSE.

Same interface as the backends of generate-solver-data. ``elements`` is the
number of cells over the depth; the parameter ``t`` is the time of the
snapshot (default one consolidation time), reached with geometric steps.
Outputs pressure and downward displacement at the nodes, by depth from the
top, and the settlement u(0).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import moose_problems as mp  # noqa: E402

NAME = "moose-consolidation"
PROBLEM = "terzaghi-consolidation"
REQUIRED = mp.REQUIRED[PROBLEM]
STEPS = 60


def version() -> str:
    return mp.version()


def consolidation_time(parameters: dict[str, float]) -> float:
    alpha, Kv, M, kappa, H = (float(parameters[k]) for k in ("alpha", "Kv", "M", "kappa", "H"))
    return H * H * (Kv + alpha * alpha * M) / (kappa * M * Kv)


def solve(parameters: dict[str, float], elements: int, steps: int = STEPS, **_: Any) -> dict[str, Any]:
    end = float(parameters.get("t", consolidation_time(parameters)))
    fields = mp.run(PROBLEM, parameters, elements, mp.consolidation_times(parameters, end, steps))
    return {
        "probe_points": [[x] for x in fields["x"]],
        "p": fields["p"][-1],
        "u": fields["u"][-1],
        "settlement": fields["u"][-1][0],
        "time": fields["times"][-1],
        "cells": elements,
        "time_steps": len(fields["times"]),
    }
