"""run-physics-audit adapter: Terzaghi consolidation solved by MOOSE.

    python .sciml-ecc/skills/run-physics-audit/scripts/run_audit.py \
        --spec .sciml-ecc/skills/audit-multiphysics-coupling/references/terzaghi-consolidation.json \
        --model .sciml-ecc/skills/run-moose-solver/scripts/adapter_consolidation.py

Snapshots (the parameter ``t``) come from one cached run per parameter set to
three consolidation times, or to ``t`` if later, with STEPS geometric steps,
linear in time between steps. The run's time grid depends only on the
parameters and that end time, never on earlier calls, so runs at different
resolutions share their time error and a grid study sees the spatial error
alone. MOOSE's PorousFlow time derivatives are backward Euler, first order in
the step, and the energy-balance contract needs about 300 steps to close its
budget to 0.5 percent, hence the default of 400 (env SCIML_MOOSE_STEPS).

Cases with ``times`` run their own history, with the load ``q`` held from
t = 0 or the history in ``loads["q"]``. CELLS cells over the depth (env
SCIML_MOOSE_CELLS, default 50); ``resolution`` in a case sets the number of
cells.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import moose_problems as mp  # noqa: E402

PROBLEM = "terzaghi-consolidation"
CELLS = int(os.environ.get("SCIML_MOOSE_CELLS", "50"))
STEPS = int(os.environ.get("SCIML_MOOSE_STEPS", "400"))
CACHE: dict[tuple, dict[str, Any]] = {}


def consolidation_time(p: dict[str, float]) -> float:
    alpha, Kv, M, kappa, H = (float(p[k]) for k in ("alpha", "Kv", "M", "kappa", "H"))
    return H * H * (Kv + alpha * alpha * M) / (kappa * M * Kv)


def at(solution: dict[str, Any], xs: list[float], t: float) -> tuple[list[float], list[float]]:
    p_row = mp.in_time(solution["times"], solution["p"], t)
    u_row = mp.in_time(solution["times"], solution["u"], t)
    return ([mp.interpolate(solution["x"], p_row, x) for x in xs],
            [mp.interpolate(solution["x"], u_row, x) for x in xs])


def snapshot(p: dict[str, float], xs: list[float], cells: int) -> dict[str, list[float]]:
    t = float(p["t"])
    if t <= 0:
        return {"p": [0.0] * len(xs), "u": [0.0] * len(xs)}
    base = {k: float(v) for k, v in p.items() if k != "t"}
    end = max(t, 3 * consolidation_time(base))
    key = (cells, end, *sorted(base.items()))
    if key not in CACHE:
        CACHE[key] = mp.run(PROBLEM, base, cells, mp.consolidation_times(base, end, STEPS))
    pressures, displacements = at(CACHE[key], xs, t)
    return {"p": pressures, "u": displacements}


def history(p: dict[str, float], xs: list[float], times: list[float], loads: dict[str, list[float]], cells: int) -> dict[str, list[Any]]:
    base = {k: float(v) for k, v in p.items() if k != "t"}
    steps = mp.consolidation_times(base, max(times), STEPS)
    if "q" in loads:
        load_history = list(zip(times, loads["q"]))
        solution = mp.run(PROBLEM, base, cells, mp.history_times(load_history, steps), load_history=load_history)
    else:
        solution = mp.run(PROBLEM, base, cells, sorted(set(steps) | {t for t in times if t > 0}))
    rows_p, rows_u = [], []
    for t in times:
        pressures, displacements = at(solution, xs, t)
        rows_p.append(pressures)
        rows_u.append(displacements)
    return {"p": rows_p, "u": rows_u}


def predict(case: dict[str, Any]) -> dict[str, list[Any]]:
    cells = int(case.get("resolution", CELLS))
    xs = [point[0] for point in case["points"]]
    if "times" in case:
        return history(case["parameters"], xs, case["times"], case.get("loads", {}), cells)
    return snapshot(case["parameters"], xs, cells)
