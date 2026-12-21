"""Self-test for audit-multiphysics-coupling: the coupling contracts work.

The self-test checks four things, with the physics_contracts library of the
sibling run-physics-audit skill:

1. Gate: each of the four coupled reference problems (thermo-elastic
   bilayer, Terzaghi consolidation, phase-field bar, acoustic-elastic bar)
   passes every contract of its spec, with the search for violating inputs.
2. Defects: each broken model in ``BROKEN`` fails the contracts listed for
   it. Every defect is a coupling defect (a smeared interface, a sign error
   in the coupling term, a leak from one field into another, the wrong
   storage law, damage that heals, a fluid that sees a rigid wall, the
   wrong wave speed, a dissipative time step).
3. Solvers: the finite difference consolidation solver and the finite
   element phase-field and fluid-structure solvers match the exact
   solutions, and a drained split converges for a coupling strength below
   one and diverges above it.
4. Solver audit: the monolithic solvers pass the contracts a discrete
   solver can be audited on, and the unstable drained split fails them.

Usage:
    python selftest.py [--budget N]

Prints a JSON report and exits 0 only when every expectation holds. Runs in
about a minute on one CPU core; the finite element fluid-structure solver is
searched with SOLVER_BUDGET samples per contract, since each sample is a run.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "run-physics-audit" / "scripts"))

import coupled_problems as cp  # noqa: E402
from physics_contracts import Model, audit_contract, nominal_and_ranges  # noqa: E402

REFERENCES = HERE.parent / "references"
BUDGET = 32
SOLVER_BUDGET = 4

# (defect id, problem, broken model, contracts it must fail)
BROKEN: list[tuple[str, str, str, tuple[str, ...]]] = [
    ("smeared-interface", "thermoelastic-bilayer", "SmearedInterface", ("heat-balance-layer-1", "interface-heat-flux")),
    ("thermal-strain-sign", "thermoelastic-bilayer", "ThermalStrainSign", ("equilibrium-layer-1", "interface-traction")),
    ("mechanics-leaks-into-heat", "thermoelastic-bilayer", "MechanicsLeak", ("temperature-ignores-stiffness",)),
    ("interface-slip", "thermoelastic-bilayer", "InterfaceSlip", ("interface-displacement",)),
    ("incompressible-constituents", "terzaghi-consolidation", "IncompressibleConstituents", ("fluid-mass-balance", "undrained-response", "energy-balance")),
    ("double-drainage", "terzaghi-consolidation", "DoubleDrainage", ("base-is-sealed", "undrained-response")),
    ("biot-sign-error", "terzaghi-consolidation", "BiotSignError", ("total-stress-equilibrium", "fluid-mass-balance")),
    ("damage-heals", "phase-field-bar", "DamageHealing", ("damage-bounded-and-irreversible",)),
    ("damage-in-compression", "phase-field-bar", "DamageInCompression", ("no-damage-in-compression",)),
    ("undegraded-stress", "phase-field-bar", "UndegradedStress", ("strength-bound",)),
    ("rigid-wall-fluid", "acoustic-elastic-bar", "RigidWallFluid", ("interface-kinematics", "transmitted-stress", "reflected-pressure")),
    ("traction-sign-error", "acoustic-elastic-bar", "TractionSignError", ("interface-traction", "energy-balance")),
    ("density-in-kinematics", "acoustic-elastic-bar", "DensityInKinematics", ("interface-kinematics", "transmitted-stress")),
    ("young-modulus-waves", "acoustic-elastic-bar", "YoungModulusWaves", ("transmitted-stress", "energy-balance")),
    ("backward-euler-damping", "acoustic-elastic-bar", "BackwardEulerFE", ("transmitted-stress", "energy-balance")),
]

# Pointwise derivative contracts differentiate the solver's piecewise-linear
# interpolant, so they measure the interpolant, not the solver. The solver is
# checked against the exact series instead (section 3), and a solver's own
# discrete residual goes through the adapter-residual check.
INTERPOLANT_LIMITED = {
    "base-is-sealed": "one-sided p_x over the last cell of a linear interpolant is first order",
    "total-stress-equilibrium": "the probe points sit on cell nodes, where p_x of the interpolant jumps",
    "fluid-mass-balance": "p_xx of a piecewise-linear interpolant is zero inside every cell",
}
FSI_INTERPOLANT_LIMITED = {
    "free-end": "linear elements give one stress per element; at x = 0 the solver returns the first element's, not the traction-free end",
}


def load_spec(problem: str) -> dict[str, Any]:
    return json.loads((REFERENCES / f"{problem}.json").read_text())


def audit(model_object: Any, spec: dict[str, Any], budget: int, only: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
    nominal, ranges = nominal_and_ranges(spec)
    model = Model(predict=model_object.predict)
    results = []
    for contract in spec["contracts"]:
        if only is None or contract["id"] in only:
            results.append(audit_contract(model, contract, nominal, ranges, budget, 0))
    return results


def brief(result: dict[str, Any]) -> dict[str, Any]:
    out = {"id": result["id"], "status": result["status"]}
    if "worst_violation" in result:
        out["worst"] = result["worst_violation"]
    if "reason" in result:
        out["reason"] = result["reason"]
    return out


def relative_error(a: list[float], b: list[float], scale: float) -> float:
    return max(abs(x - y) for x, y in zip(a, b)) / scale


def consolidation_errors(scheme: str, strength: float) -> dict[str, float]:
    """Largest pressure error over the depth, relative to p0, at three times."""
    params = dict(cp.CONSOLIDATION)
    params["M"] = strength * params["Kv"] / params["alpha"] ** 2
    xs = [params["H"] * i / 20 for i in range(21)]
    tc = params["H"] ** 2 / cp.consolidation_coefficient(params)
    p0 = cp.undrained_pressure(params) * params["q"]
    errors = {}
    for fraction in (0.05, 0.2, 1.0):
        case = {**params, "t": fraction * tc}
        approx = cp.ConsolidationFD(cells=100, steps=200, scheme=scheme).snapshot(case, xs)["p"]
        exact = cp.Consolidation().snapshot(case, xs)["p"]
        value = relative_error(approx, exact, p0)
        errors[f"t={fraction}Tc"] = value if math.isfinite(value) else math.inf
    return errors


def phase_field_error() -> float:
    """Largest damage error of the FE solver along the whole path, against the homogeneous solution."""
    params = dict(cp.PHASE_FIELD)
    solver = cp.PhaseFieldBar()
    times, us, ds = solver.trajectory(params)
    strains = [u[-1] / params["L"] for u in us]
    exact, _ = cp.exact_homogeneous(params, strains)
    return max(abs(d_exact - value) for d_exact, d in zip(exact, ds) for value in d)


def fsi_errors(per_pulse: int = 40) -> dict[str, float]:
    """Largest stress and pressure errors of the FE solver, relative to the transmitted peak, at five times.

    Stress inside the bar only: at its ends the solver returns one element's
    stress, half an element away, which is first order in the element size.
    """
    params = dict(cp.ACOUSTIC_ELASTIC)
    a, L = params["a"], params["L"]
    inside = [a * i / 10 for i in range(1, 10)]
    fluid = [a + (L - a) * i / 10 for i in range(11)]
    scale = 4.0 / 3.0 * params["P"]
    solver, exact = cp.AcousticElasticFE(per_pulse=per_pulse), cp.AcousticElasticBar()
    errors = {}
    for t in (1.5e-3, 2.0e-3, 2.5e-3, 3.5e-3, 5.0e-3):
        at = {**params, "t": t}
        stress = relative_error(solver.snapshot(at, inside)["sigma"], exact.snapshot(at, inside)["sigma"], scale)
        pressure = relative_error(solver.snapshot(at, fluid)["p"], exact.snapshot(at, fluid)["p"], scale)
        errors[f"t={t}"] = max(stress, pressure)
    return errors


def solver_budget(model_object: Any, budget: int) -> int:
    return min(budget, SOLVER_BUDGET) if isinstance(model_object, cp.AcousticElasticFE) else budget


def expect(report: list[dict[str, Any]], name: str, ok: bool, detail: Any) -> None:
    report.append({"check": name, "ok": bool(ok), "detail": detail})


def run(budget: int = BUDGET) -> dict[str, Any]:
    gate: dict[str, Any] = {}
    for problem, entry in cp.PROBLEMS.items():
        results = audit(entry["reference"](), load_spec(problem), budget)
        gate[problem] = {
            "contracts": len(results),
            "passed": sum(r["status"] == "passed" for r in results),
            "not_passed": [brief(r) for r in results if r["status"] != "passed"],
        }

    defects = []
    for defect, problem, model_name, targets in BROKEN:
        broken = getattr(cp, model_name)()
        results = audit(broken, load_spec(problem), solver_budget(broken, budget), targets)
        missed = [r["id"] for r in results if r["status"] != "failed"]
        defects.append({"defect": defect, "problem": problem, "targets": list(targets),
                        "caught": not missed and len(results) == len(targets),
                        "results": [brief(r) for r in results]})

    checks: list[dict[str, Any]] = []
    monolithic = consolidation_errors("monolithic", 5.0)
    expect(checks, "fd-monolithic-matches-series", max(monolithic.values()) < 5e-3, monolithic)
    weak = consolidation_errors("drained-split", 0.9)
    expect(checks, "drained-split-converges-below-one", max(weak.values()) < 5e-3, weak)
    strong = consolidation_errors("drained-split", 1.1)
    expect(checks, "drained-split-diverges-above-one", min(strong.values()) > 1.0, strong)
    damage = phase_field_error()
    expect(checks, "phase-field-matches-homogeneous", damage < 1e-6, damage)
    waves = fsi_errors(80)
    expect(checks, "fe-fluid-structure-matches-waves", max(waves.values()) < 1e-2, waves)

    spec = load_spec("terzaghi-consolidation")
    auditable = tuple(c["id"] for c in spec["contracts"] if c["id"] not in INTERPOLANT_LIMITED)
    fd = audit(cp.ConsolidationFD(), spec, budget, auditable)
    expect(checks, "fd-monolithic-passes-solver-contracts", all(r["status"] == "passed" for r in fd),
           [brief(r) for r in fd if r["status"] != "passed"])
    split = audit(cp.ConsolidationFD(scheme="drained-split"), spec, budget, ("energy-balance", "grid-convergence"))
    expect(checks, "drained-split-fails-energy-and-convergence", all(r["status"] == "failed" for r in split),
           [brief(r) for r in split])
    spec = load_spec("acoustic-elastic-bar")
    auditable = tuple(c["id"] for c in spec["contracts"] if c["id"] not in FSI_INTERPOLANT_LIMITED)
    fe = audit(cp.AcousticElasticFE(), spec, solver_budget(cp.AcousticElasticFE(), budget), auditable)
    expect(checks, "fe-fluid-structure-passes-solver-contracts", all(r["status"] == "passed" for r in fe),
           [brief(r) for r in fe if r["status"] != "passed"])

    passed = (all(not g["not_passed"] for g in gate.values())
              and all(d["caught"] for d in defects) and all(c["ok"] for c in checks))
    return {
        "budget": budget,
        "gate": gate,
        "defects": defects,
        "solver_checks": checks,
        "interpolant_limited": {"terzaghi-consolidation": INTERPOLANT_LIMITED, "acoustic-elastic-bar": FSI_INTERPOLANT_LIMITED},
        "summary": {
            "reference_contracts": sum(g["contracts"] for g in gate.values()),
            "reference_contracts_passed": sum(g["passed"] for g in gate.values()),
            "defects": len(defects),
            "defects_caught": sum(d["caught"] for d in defects),
            "solver_checks": len(checks),
            "solver_checks_ok": sum(c["ok"] for c in checks),
        },
        "passed": passed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--budget", type=int, default=BUDGET, help="parameter samples per contract")
    args = parser.parse_args(argv)
    report = run(args.budget)
    print(json.dumps(report, indent=2, default=_json_default))
    return 0 if report["passed"] else 1


def _json_default(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    raise TypeError(type(value).__name__)


if __name__ == "__main__":
    raise SystemExit(main())
