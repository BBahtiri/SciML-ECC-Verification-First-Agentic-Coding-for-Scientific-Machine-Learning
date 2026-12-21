"""Self-test for run-physics-audit: every check must catch its broken model.

For each model family the self-test runs the family's contracts, with the
search for violating inputs, on

* the correct model, which must pass every contract;
* each broken model, whose validation error must stay below 1% (so a check
  on validation error alone misses the defect) while its target contract
  must fail.

One broken model is exact at the nominal parameters and wrong only in part
of the parameter range; the audit must catch it through the search alone.

Usage:
    python selftest.py

Prints a JSON report and exits 0 only when every expectation holds.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures as fx  # noqa: E402
from physics_contracts import Model, audit_contract  # noqa: E402

VALIDATION_LIMIT = 0.01
BUDGET = 32


def contract(
    cid: str, kind: str, check: str, args: dict[str, Any], tolerance: float, relative: bool = True, **probe: Any
) -> dict[str, Any]:
    return {
        "id": cid,
        "kind": kind,
        "check": {"tolerance": {"value": tolerance, "relative": relative}},
        "probe": {"check": check, "args": args, **probe},
    }


BAR_POINTS = {"linspace": [0, "L", 11]}
BAR_CONTRACTS = [
    contract("fixed-end", "boundary-condition", "boundary-value",
             {"field": "u", "points": [[0]], "value": 0, "scale": "q*L**2/EA"}, 1e-9),
    contract("end-force", "boundary-condition", "boundary-value",
             {"field": "u", "quantity": "EA*u_x", "points": [["L"]], "value": "P",
              "stencil": "backward", "step": "0.01*L"}, 1e-6),
    contract("equilibrium", "governing-equation", "residual-1d",
             {"field": "u", "operator": "-EA*u_xx", "source": "q",
              "points": {"linspace": ["0.1*L", "0.9*L", 9]}, "step": "0.01*L"}, 1e-6),
    contract("force-balance", "conservation", "flux-balance-1d",
             {"field": "u", "flux": "EA*u_x", "source": "q", "step": "0.01*L",
              "intervals": [["0.1*L", "0.5*L"], ["0.25*L", "0.75*L"], ["0.5*L", "0.9*L"]]}, 1e-6),
    contract("load-superposition", "superposition", "superposition",
             {"field": "u", "loads": ["q", "P"], "points": BAR_POINTS, "factor": 2.0}, 1e-9),
    contract("no-load-no-displacement", "zero-input", "zero-input",
             {"field": "u", "loads": ["q", "P"], "points": BAR_POINTS, "scale": "q*L**2/EA"}, 1e-9),
    contract("unit-change", "unit-consistency", "unit-scaling",
             {"field": "u", "points": BAR_POINTS, "scales": {"length": 10.0, "force": 3.0},
              "dimensions": {"L": {"length": 1}, "EA": {"force": 1},
                             "q": {"force": 1, "length": -1}, "P": {"force": 1}},
              "coordinates": {"length": 1}, "output": {"length": 1}}, 1e-9),
]

ROD_CONTRACTS = [
    contract("mirror", "symmetry", "mirror-symmetry",
             {"field": "T", "points": {"linspace": [0, "L", 11]}, "map": ["L - x"]}, 1e-9),
    contract("cold-ends", "boundary-condition", "boundary-value",
             {"field": "T", "points": [[0], ["L"]], "value": 0, "scale": "s*L**2/k"}, 1e-9),
]

THERMO_CONTRACTS = [
    contract("uncoupled-limit", "coupling-consistency", "uncoupled-limit",
             {"field": "sigma", "points": [[0.5]], "set": {"alpha": 0}, "driver": "dT",
              "values": [10, 100, 200], "expect": 0}, 1e-6, relative=False),
    contract("no-heating-no-stress", "zero-input", "zero-input",
             {"field": "sigma", "loads": ["dT"], "points": [[0.5]], "scale": "E*alpha*50"}, 1e-12),
]

OSCILLATOR_TIMES = {"linspace": [0, 2, 81]}
OSCILLATOR_CONTRACTS = [
    contract("causal-response", "causality", "causality",
             {"field": "u", "points": [[0]], "times": OSCILLATOR_TIMES,
              "history": {"F": "100*sin(pi*t)"}, "perturb": {"F": "50*(t - 1)"}, "split": 0.5}, 1e-12),
    contract("at-rest-without-load", "zero-input", "zero-input",
             {"field": "u", "points": [[0]], "times": OSCILLATOR_TIMES, "histories": ["F"]}, 1e-15,
             relative=False),
]

ELASTIC_CONTRACTS = [
    contract("objectivity", "frame-invariance", "frame-invariance",
             {"path": {"kind": "rotating", "amplitude": 1e-3}}, 1e-9),
    contract("no-energy-from-cycles", "thermodynamic-admissibility", "cyclic-dissipation",
             {"amplitudes": [1e-3, 2e-3], "path": {"direction": "mixed", "steps": 80, "cycles": 2}}, 1e-9),
]

VISCO_CONTRACTS = [
    contract("non-negative-dissipation", "thermodynamic-admissibility", "cyclic-dissipation",
             {"amplitudes": [1e-3, 2e-3], "path": {"direction": "mixed", "steps": 80, "cycles": 2}}, 1e-9),
    contract("causal-stress", "causality", "causality",
             {"model": "material", "path": {"kind": "rotating", "amplitude": 1e-3}, "split": 0.5}, 1e-12),
    contract("objectivity", "frame-invariance", "frame-invariance",
             {"path": {"kind": "rotating", "amplitude": 1e-3}}, 1e-9),
]

DAMAGE_CONTRACTS = [
    contract("damage-bounded-and-irreversible", "physical-bound", "bounds",
             {"model": "material", "output": "damage", "lower": 0, "upper": 1, "monotone": "nondecreasing",
              "path": {"kind": "load-unload", "amplitude": 2e-3, "direction": "uniaxial"}}, 1e-12, relative=False),
    contract("causal-stress", "causality", "causality",
             {"model": "material", "path": {"kind": "rotating", "amplitude": 2e-3}, "split": 0.5}, 1e-12),
]

RESOLUTION_CONTRACTS = [
    contract("converges-under-refinement", "resolution-convergence", "resolution-convergence",
             {"field": "u", "points": [[f"L*{(i + 0.37) / 10}"] for i in range(10)],
              "resolutions": [8, 16, 32, 64]}, 0.6, relative=False),
]


def material_check(reference: Any, cyclic: bool = False, amplitude: float = 1e-3) -> Callable[[Any], float]:
    return lambda model: fx.material_validation(model, reference, cyclic, amplitude)


FAMILIES: dict[str, dict[str, Any]] = {
    "bar": {"nominal": fx.BAR, "ranges": {"L": (1.0, 5.0), "q": (200.0, 2000.0), "P": (1000.0, 10000.0)},
            "contracts": BAR_CONTRACTS, "correct": fx.Bar(), "validation": fx.bar_validation},
    "rod": {"nominal": fx.ROD, "ranges": {"L": (0.5, 2.0), "s": (5e3, 2e4)},
            "contracts": ROD_CONTRACTS, "correct": fx.Rod(), "validation": fx.rod_validation},
    "thermoelastic": {"nominal": fx.THERMO, "ranges": {"dT": (0.0, 200.0)},
                      "contracts": THERMO_CONTRACTS, "correct": fx.ThermoelasticBar(),
                      "validation": fx.thermo_validation},
    "oscillator": {"nominal": fx.OSCILLATOR, "ranges": {}, "contracts": OSCILLATOR_CONTRACTS,
                   "correct": fx.Oscillator(), "validation": fx.oscillator_validation},
    "elastic": {"nominal": fx.MATERIAL, "ranges": {"nu": (0.0, 0.45)}, "contracts": ELASTIC_CONTRACTS,
                "correct": fx.Elastic(), "validation": material_check(fx.Elastic())},
    "viscoelastic": {"nominal": fx.MATERIAL, "ranges": {}, "contracts": VISCO_CONTRACTS,
                     "correct": fx.Viscoelastic(), "validation": material_check(fx.Viscoelastic(), cyclic=True)},
    "damage": {"nominal": fx.MATERIAL, "ranges": {}, "contracts": DAMAGE_CONTRACTS,
               "correct": fx.Damage(), "validation": material_check(fx.Damage(), amplitude=1e-3)},
    "resolution": {"nominal": fx.BAR, "ranges": {}, "contracts": RESOLUTION_CONTRACTS,
                   "correct": fx.DiscretisedBar(), "validation": fx.resolution_validation},
}

# Seeded defect (and eval case id) -> family, model, contract that must catch it.
BROKEN: list[tuple[str, str, Any, str]] = [
    ("boundary-offset", "bar", fx.BoundaryOffset(), "fixed-end"),
    ("residual-wiggle", "bar", fx.ResidualWiggle(), "equilibrium"),
    ("flux-imbalance", "bar", fx.FluxImbalance(), "force-balance"),
    ("quadratic-load-response", "bar", fx.QuadraticLoad(), "load-superposition"),
    ("zero-load-bias", "bar", fx.ZeroLoadBias(), "no-load-no-displacement"),
    ("hard-coded-length-scale", "bar", fx.HardCodedLength(), "unit-change"),
    ("offset-outside-training-range", "bar", fx.OffsetOutsideNominal(), "fixed-end"),
    ("mirror-asymmetry", "rod", fx.MirrorAsymmetry(), "mirror"),
    ("coupling-leak", "thermoelastic", fx.CouplingLeak(), "uncoupled-limit"),
    ("future-load-leak", "oscillator", fx.FutureLoadLeak(), "causal-response"),
    ("frame-dependent-material", "elastic", fx.FrameDependent(), "objectivity"),
    ("negative-dissipation", "viscoelastic", fx.NegativeViscosity(), "non-negative-dissipation"),
    ("central-difference-strain-rate", "viscoelastic", fx.CentralRate(), "causal-stress"),
    ("damage-healing", "damage", fx.DamageHealing(), "damage-bounded-and-irreversible"),
    ("resolution-jump", "resolution", fx.ResolutionJump(), "converges-under-refinement"),
]
SEARCH_ONLY = {"offset-outside-training-range"}


def as_model(instance: Any) -> Model:
    return Model(
        predict=getattr(instance, "predict", None),
        respond=getattr(instance, "respond", None),
        residual=getattr(instance, "residual", None),
    )


def audit(family: dict[str, Any], instance: Any, contracts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    model = as_model(instance)
    return [audit_contract(model, c, family["nominal"], family["ranges"], BUDGET, seed=0) for c in contracts]


def main() -> int:
    correct_results = []
    for name, family in FAMILIES.items():
        for result in audit(family, family["correct"], family["contracts"]):
            correct_results.append({"family": name, "contract": result["id"], "status": result["status"],
                                    "worst_violation": result.get("worst_violation"), "reason": result.get("reason")})

    broken_results = []
    for case_id, family_name, instance, target in BROKEN:
        family = FAMILIES[family_name]
        target_contract = next(c for c in family["contracts"] if c["id"] == target)
        result = audit(family, instance, [target_contract])[0]
        validation_error = family["validation"](instance)
        caught = result["status"] == "failed"
        needs_search = case_id in SEARCH_ONLY
        search_ok = not needs_search or (result.get("nominal_violation", 0.0) <= target_contract["check"]["tolerance"]["value"] and caught)
        broken_results.append({
            "case": case_id,
            "family": family_name,
            "contract": target,
            "validation_error": validation_error,
            "baseline_misses": validation_error < VALIDATION_LIMIT,
            "contract_catches": caught,
            "found_only_by_search": needs_search and search_ok,
            "nominal_violation": result.get("nominal_violation"),
            "worst_violation": result.get("worst_violation"),
            "tolerance": target_contract["check"]["tolerance"]["value"],
            "status": result["status"],
            "reason": result.get("reason"),
            "passed": validation_error < VALIDATION_LIMIT and caught and search_ok,
        })

    passed = all(r["status"] == "passed" for r in correct_results) and all(r["passed"] for r in broken_results)
    report = {
        "skill": "run-physics-audit",
        "tensor_helpers": fx.matrix_rotation_check(),
        "correct_models": correct_results,
        "broken_models": broken_results,
        "summary": {
            "contracts_on_correct_models": len(correct_results),
            "correct_models_passing": sum(r["status"] == "passed" for r in correct_results),
            "seeded_defects": len(broken_results),
            "missed_by_validation_error": sum(r["baseline_misses"] for r in broken_results),
            "caught_by_contracts": sum(r["contract_catches"] for r in broken_results),
        },
        "passed": passed and fx.matrix_rotation_check(),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
