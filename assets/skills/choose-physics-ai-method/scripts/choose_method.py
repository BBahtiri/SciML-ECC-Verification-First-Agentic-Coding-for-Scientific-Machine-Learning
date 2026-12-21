"""Rank Physics AI methods for a task with transparent rules.

Usage:
    python choose_method.py --task TASK.json

TASK.json describes the task, not the model:

    {
      "physics_known": true,        # governing equations are known and trusted
      "constitutive_known": true,   # the material law is known
      "queries": 100000,            # model evaluations needed after training
      "parameters": 3,              # scalar inputs that vary between queries
      "input_fields": false,        # inputs include whole fields (coefficients, initial states)
      "outputs": "fields",          # "scalars" or "fields"
      "geometry": "fixed",          # "fixed", "parametric" or "varying-mesh"
      "grid": "structured",         # "structured" or "unstructured"
      "data": "solver",             # "none", "sparse-measurements", "solver" or "experiments"
      "inverse": false,             # unknown parameters or fields are to be inferred from data
      "transient": false,
      "accuracy": 0.01,             # relative error target
      "regularity": "smooth"        # "smooth" or "low" (corners, cracks, point loads, rough coefficients)
    }

Every rule that fires adds or removes points and records its reason, so the
ranking can be argued with. Prints the ranked methods with reasons and the
verification skills to run for each. The rules live in
references/decision-table.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

METHODS: dict[str, dict[str, Any]] = {
    "solve-directly": {
        "label": "Solve with FEM or another trusted solver; train no surrogate",
        "skills": ["generate-solver-data", "verify-solver-data", "add-manufactured-solution-test"],
    },
    "reduced-order-model": {
        "label": "Reduced-order model (POD-Galerkin or POD with regression) on solver snapshots",
        "skills": ["generate-solver-data", "verify-solver-data", "quantify-uncertainty", "run-physics-audit"],
    },
    "regression-surrogate": {
        "label": "Regression on scalar quantities of interest (Gaussian process or small network)",
        "skills": ["generate-solver-data", "quantify-uncertainty", "run-physics-audit"],
    },
    "pinn": {
        "label": "Physics-informed neural network (strong residual)",
        "skills": ["explain-pinn-and-vpinn", "implement-pinn-loss", "add-manufactured-solution-test", "run-physics-audit"],
    },
    "vpinn": {
        "label": "Variational PINN (weak residual with test functions)",
        "skills": ["explain-pinn-and-vpinn", "implement-vpinn-weak-form", "run-physics-audit"],
    },
    "neural-operator": {
        "label": "Neural operator on grids (FNO family) or DeepONet",
        "skills": ["implement-neural-operator", "generate-solver-data", "run-physics-audit", "quantify-uncertainty"],
    },
    "mesh-graph-network": {
        "label": "Graph network or geometry-aware operator on finite element meshes",
        "skills": ["generate-solver-data", "verify-solver-data", "run-physics-audit", "quantify-uncertainty"],
    },
    "fem-ml-hybrid": {
        "label": "FEM with a learned component, such as a learned material law",
        "skills": ["verify-thermodynamic-consistency", "verify-consistent-tangent", "verify-fem-ml-deployment", "run-physics-audit"],
    },
}

DEFAULTS = {
    "physics_known": True,
    "constitutive_known": True,
    "queries": 1000,
    "parameters": 3,
    "input_fields": False,
    "outputs": "fields",
    "geometry": "fixed",
    "grid": "structured",
    "data": "solver",
    "inverse": False,
    "transient": False,
    "accuracy": 0.01,
    "regularity": "smooth",
}


def rank(task: dict[str, Any]) -> list[dict[str, Any]]:
    t = {**DEFAULTS, **task}
    unknown = sorted(set(task) - set(DEFAULTS))
    if unknown:
        raise ValueError(f"unknown task keys {unknown}")
    score = {name: 0.0 for name in METHODS}
    reasons: dict[str, list[str]] = {name: [] for name in METHODS}

    def rule(names: list[str], points: float, reason: str) -> None:
        for name in names:
            score[name] += points
            reasons[name].append(f"{'+' if points > 0 else ''}{points:g}: {reason}")

    surrogates = [n for n in METHODS if n != "solve-directly"]
    data_driven = ["reduced-order-model", "regression-surrogate", "neural-operator", "mesh-graph-network"]

    if t["queries"] < 100:
        rule(["solve-directly"], 4, "fewer than 100 queries: training data alone would cost more solves than the task")
    elif t["queries"] >= 10000:
        rule(surrogates, 2, "10,000 or more queries: a surrogate pays for its training data")
        rule(["solve-directly"], -2, "too many queries for a full solve each time")
    if t["accuracy"] < 1e-3:
        rule(["solve-directly", "reduced-order-model"], 3, "accuracy tighter than 0.1%: learned surrogates rarely reach it")
        rule(["pinn", "vpinn", "neural-operator", "mesh-graph-network"], -2, "accuracy tighter than 0.1%")
    if not t["physics_known"]:
        rule(["pinn", "vpinn", "solve-directly", "reduced-order-model"], -4, "governing equations are not known")
        rule(["regression-surrogate", "neural-operator", "mesh-graph-network"], 1, "data-driven methods need no equations")
    if t["physics_known"] and not t["constitutive_known"]:
        rule(["fem-ml-hybrid"], 5, "balance laws known but the material law is not: learn only the law, keep the solver")
    else:
        rule(["fem-ml-hybrid"], -2, "nothing in the physics is unknown that a learned component would fill")
    if t["data"] == "none":
        rule(data_driven, -3, "no data and none planned")
        if t["physics_known"]:
            rule(["pinn", "vpinn"], 2, "known equations and no data: residual-based training")
    if t["data"] == "sparse-measurements":
        rule(data_driven, -2, "sparse measurements cannot train a data-driven surrogate")
    if t["inverse"]:
        rule(["pinn", "vpinn"], 3, "inverse problem: unknowns enter the residual loss directly")
        rule(["solve-directly"], 2, "inverse problem: adjoint-based optimisation with the solver is the reference")
        rule(["neural-operator", "mesh-graph-network"], -1, "forward surrogates need an extra inversion step")
    if t["regularity"] == "smooth" and t["physics_known"]:
        rule(["pinn"], 0.5, "smooth solution: a strong residual by automatic differentiation is the simplest physics loss")
    if t["regularity"] == "low":
        rule(["vpinn", "solve-directly"], 2, "low regularity: weak forms need fewer derivatives")
        rule(["pinn"], -2, "low regularity: strong residuals need second derivatives that do not exist everywhere")
    if t["outputs"] == "scalars" and t["parameters"] <= 10 and not t["input_fields"]:
        rule(["regression-surrogate"], 3, "few scalar inputs and scalar outputs")
        rule(["neural-operator", "mesh-graph-network"], -1, "a field-to-field model is more than the task needs")
    if t["outputs"] == "fields" and t["parameters"] <= 10 and not t["input_fields"] and t["geometry"] == "fixed":
        rule(["reduced-order-model"], 3, "fixed geometry and few parameters: snapshots compress well")
    if t["input_fields"]:
        rule(["neural-operator"], 3, "inputs are whole fields: operator learning maps function to function")
        rule(["regression-surrogate", "reduced-order-model"], -2, "field inputs do not fit a handful of scalars")
    if t["geometry"] == "varying-mesh" or (t["grid"] == "unstructured" and t["geometry"] != "fixed"):
        rule(["mesh-graph-network"], 4, "geometry changes between queries on unstructured meshes")
        rule(["neural-operator"], -1, "grid-based operators need resampling onto a fixed grid")
        rule(["reduced-order-model"], -2, "snapshot bases assume one mesh")
    if t["grid"] == "structured" and t["geometry"] != "varying-mesh":
        rule(["neural-operator"], 1, "structured grid suits spectral operators")
    if t["transient"]:
        rule(["neural-operator", "mesh-graph-network"], 0.5, "autoregressive rollouts are common; audit causality and long-horizon stability")
        rule(["pinn"], -0.5, "long time windows need causal training")

    ranked = sorted(METHODS, key=lambda n: (-score[n], n))
    return [
        {"method": name, "label": METHODS[name]["label"], "score": score[name], "reasons": reasons[name],
         "verify_with": METHODS[name]["skills"]}
        for name in ranked
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rank Physics AI methods for a task")
    parser.add_argument("--task", type=Path, required=True)
    parser.add_argument("--top", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        ranking = rank(json.loads(args.task.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps({"ranking": ranking[: args.top]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
