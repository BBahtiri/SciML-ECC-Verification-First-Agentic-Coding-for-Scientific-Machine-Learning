"""Reference scenarios for choose-physics-ai-method.

Eight tasks whose best method is not in doubt among practitioners. The
rules must put that method first, and each scenario states why.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every scenario ranks as expected.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from choose_method import rank  # noqa: E402

SCENARIOS = [
    ("a few design checks of a bracket", {"queries": 20}, "solve-directly"),
    ("many-query design of a plate with three parameters, fields wanted",
     {"queries": 100000, "parameters": 3, "outputs": "fields", "geometry": "fixed"}, "reduced-order-model"),
    ("calibration loop on two scalar outputs of a heat sink",
     {"queries": 50000, "parameters": 4, "outputs": "scalars"}, "regression-surrogate"),
    ("permeability field to pressure field on a grid, for uncertainty propagation",
     {"queries": 100000, "parameters": 0, "input_fields": True, "grid": "structured"}, "neural-operator"),
    ("crash parts of different shapes on their own meshes",
     {"queries": 10000, "geometry": "varying-mesh", "grid": "unstructured", "transient": True}, "mesh-graph-network"),
    ("identify a diffusivity from sparse sensor readings",
     {"queries": 1000, "inverse": True, "data": "sparse-measurements"}, "pinn"),
    ("unknown hardening law, stress-strain tests available, structural solver in place",
     {"constitutive_known": False, "data": "experiments", "queries": 1000}, "fem-ml-hybrid"),
    ("no data, known equation, point load and re-entrant corner",
     {"queries": 1000, "data": "none", "regularity": "low"}, "vpinn"),
]


def main() -> int:
    results = []
    for description, task, expected in SCENARIOS:
        ranking = rank(task)
        results.append({
            "scenario": description,
            "expected": expected,
            "chosen": ranking[0]["method"],
            "runner_up": ranking[1]["method"],
            "reasons": ranking[0]["reasons"],
            "passed": ranking[0]["method"] == expected and ranking[0]["score"] > ranking[1]["score"],
        })
    passed = all(r["passed"] for r in results)
    print(json.dumps({"skill": "choose-physics-ai-method", "scenarios": results, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
