"""Check the MOOSE runs against the exact solutions and the coupling contracts.

For the thermo-elastic bilayer, Terzaghi consolidation, the acoustic-elastic
bar and the phase-field bar:

1. compare MOOSE with the exact solutions of audit-multiphysics-coupling
   (temperature, displacement and stress of the bilayer; pressure and
   settlement of the column at three times and near the drained limit; the
   bar's stress and the fluid's pressure at five times, against the traced
   waves and against the pure-Python finite element solver on the same grid;
   damage, stress and displacement of the phase-field bar along its whole
   load path, unloading and reloading included);
2. audit the MOOSE results on every contract of the four worked specs at the
   nominal parameters (``--budget`` adds the search), with the adapters of
   this skill.

Pointwise derivative contracts measure the piecewise-linear interpolant of the
nodal values (see audit-multiphysics-coupling, references/coupling-checks.md);
they are reported and do not decide the result.

Usage:
    python check_moose.py [--budget N] [--cells N] [--problems NAME ...] [--require]

Prints a JSON report. Exits 0 when every check passes, 1 when one fails.
Without MOOSE it reports "skipped" and exits 0, or 2 with --require.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SKILLS / "audit-multiphysics-coupling" / "scripts"))
sys.path.insert(0, str(SKILLS / "run-physics-audit" / "scripts"))

import moose_problems as mp  # noqa: E402

# Contracts on derivatives of the output that the linear interpolant of nodal
# values cannot meet: its second derivative is zero inside an element and its
# slope jumps at nodes. They are reported and do not decide the result; the
# comparison with the exact solutions covers the same physics.
INTERPOLANT_LIMITED = {
    "terzaghi-consolidation": ("base-is-sealed", "total-stress-equilibrium", "fluid-mass-balance"),
    "thermoelastic-bilayer": ("equilibrium-layer-1", "equilibrium-layer-2", "interface-heat-flux", "interface-traction"),
    # The bar's end stress is one element's value, half an element away.
    "acoustic-elastic-bar": ("free-end",),
    "phase-field-bar": (),
}
ADAPTERS = {
    "thermoelastic-bilayer": "adapter_bilayer",
    "terzaghi-consolidation": "adapter_consolidation",
    "acoustic-elastic-bar": "adapter_acoustic",
    "phase-field-bar": "adapter_phase_field",
}


def relative(approx: list[float], exact: list[float], scale: float) -> float:
    return max(abs(a - b) for a, b in zip(approx, exact)) / scale


def compare_bilayer(cp: Any, cells: int) -> dict[str, Any]:
    p = dict(cp.BILAYER)
    fields = mp.run("thermoelastic-bilayer", p, cells)
    exact = cp.ThermoelasticBilayer()
    sigma = exact.stress(p)
    t_exact = [exact.temperature(p, x) for x in fields["x"]]
    u_exact = [exact.displacement(p, x, sigma) for x in fields["x"]]
    errors = {
        "T": relative(fields["T"], t_exact, max(abs(v) for v in t_exact)),
        "u": relative(fields["u"], u_exact, max(abs(v) for v in u_exact)),
        "sigma": relative(fields["sigma"], [sigma] * len(fields["sigma"]), abs(sigma)),
    }
    limits = {"T": 1e-8, "u": 2e-3, "sigma": 2e-3}
    return {"cells": cells, "errors": errors, "limits": limits,
            "passed": all(errors[k] <= limits[k] for k in errors)}


def compare_consolidation(cp: Any, cells: int) -> dict[str, Any]:
    p = dict(cp.CONSOLIDATION)
    tc = p["H"] ** 2 / cp.consolidation_coefficient(p)
    p0 = cp.undrained_pressure(p) * p["q"]
    fields = mp.run("terzaghi-consolidation", p, cells, mp.consolidation_times(p, 3 * tc, 120))
    exact = cp.Consolidation()
    errors: dict[str, float] = {}
    for fraction in (0.05, 0.2, 1.0):
        t = fraction * tc
        p_row = mp.in_time(fields["times"], fields["p"], t)
        u_row = mp.in_time(fields["times"], fields["u"], t)
        reference = exact.snapshot({**p, "t": t}, fields["x"])
        errors[f"p at {fraction} Tc"] = relative(p_row, reference["p"], p0)
        errors[f"settlement at {fraction} Tc"] = abs(u_row[0] - reference["u"][0]) / (p["q"] * p["H"] / p["Kv"])
    # At three consolidation times the column is within 0.05 percent of drained.
    late = exact.snapshot({**p, "t": fields["times"][-1]}, fields["x"])
    errors["settlement at 3 Tc"] = abs(fields["u"][-1][0] - late["u"][0]) / (p["q"] * p["H"] / p["Kv"])
    limits = {key: (2e-2 if key.startswith("p at") else 1e-2) for key in errors}
    limits["settlement at 3 Tc"] = 1e-3
    return {"cells": cells, "consolidation_time": tc, "errors": errors, "limits": limits,
            "passed": all(errors[k] <= limits[k] for k in errors)}


def compare_acoustic(cp: Any, per_pulse: int = 80) -> dict[str, Any]:
    """Stress inside the bar and pressure along the fluid at five times, relative
    to the transmitted peak 4/3 P, against the traced waves; and the nodal
    states of every step against the pure-Python solver on the same grid."""
    import adapter_acoustic

    p = dict(cp.ACOUSTIC_ELASTIC)
    a, L = p["a"], p["L"]
    inside = [a * i / 10 for i in range(1, 10)]
    fluid = [a + (L - a) * i / 10 for i in range(11)]
    scale = 4.0 / 3.0 * p["P"]
    exact = cp.AcousticElasticBar()
    errors: dict[str, float] = {}
    for t in (1.5e-3, 2.0e-3, 2.5e-3, 3.5e-3, 5.0e-3):
        at = {**p, "t": t}
        moose = adapter_acoustic.snapshot(at, inside + fluid, per_pulse)
        reference = exact.snapshot(at, inside + fluid)
        stress = relative(moose["sigma"][: len(inside)], reference["sigma"][: len(inside)], scale)
        pressure = relative(moose["p"][len(inside):], reference["p"][len(inside):], scale)
        errors[f"waves at t={t}"] = max(stress, pressure)
    # The same discretisation in pure Python: linear elements, consistent mass,
    # Newmark's average acceleration, the same grid and step.
    grid = 40
    moose = adapter_acoustic.solution(p, grid, 0.0)
    python = cp.AcousticElasticFE(per_pulse=grid).run(p, grid, 0.0)
    ns = python["ns"]
    steps = min(len(python["times"]), len(moose["times"]))
    gap_p = max(abs(x - y) for k in range(steps) for x, y in zip(python["states"][k][ns + 1:], moose["p"][k]))
    gap_u = max(abs(x - y) for k in range(steps) for x, y in zip(python["states"][k][: ns + 1], moose["u"][k]))
    impedance = math.sqrt(mp.p_wave_modulus(p) * p["rho_s"])
    errors["pressure against the Python solver"] = gap_p / p["P"]
    errors["displacement against the Python solver"] = gap_u / (p["P"] * p["tp"] / impedance)
    limits = {key: (1e-2 if key.startswith("waves") else 1e-3) for key in errors}
    return {"elements_per_pulse": per_pulse, "python_comparison_elements_per_pulse": grid,
            "time_steps": len(moose["times"]) - 1, "errors": errors, "limits": limits,
            "passed": all(errors[k] <= limits[k] for k in errors)}


def compare_phase_field(cp: Any, elements: int = 20) -> dict[str, Any]:
    """The homogeneous bar along its load path: loading, unloading with the
    damage held, reloading past the first peak."""
    import adapter_phase_field

    p = {k: v for k, v in cp.PHASE_FIELD.items() if k != "t"}
    fields = adapter_phase_field.trajectory(p, elements)
    strains = [cp.peak_displacement(p) * cp.load_path(t) / p["L"] for t in fields["times"]]
    damage, stress = cp.exact_homogeneous(p, strains)
    peak = cp.peak_displacement(p)
    first_peak = min(range(len(fields["times"])), key=lambda k: abs(fields["times"][k] - 1.0))
    errors = {
        "damage": max(abs(x - d) for row, d in zip(fields["d"], damage) for x in row),
        "stress": max(abs(x - s) for row, s in zip(fields["sigma"], stress) for x in row) / cp.peak_stress(p),
        "displacement": max(abs(x - e * xi) for row, e in zip(fields["u"], strains) for x, xi in zip(row, fields["x"])) / peak,
        "damage held while unloading": max(abs(fields["d"][k][0] - fields["d"][first_peak][0])
                                           for k, t in enumerate(fields["times"]) if 1.0 <= t <= 1.75),
    }
    limits = {key: 1e-8 for key in errors}
    return {"elements": elements, "load_steps": len(fields["times"]) - 1, "errors": errors, "limits": limits,
            "passed": all(errors[k] <= limits[k] for k in errors)}


def audit(problem: str, budget: int) -> dict[str, Any]:
    import importlib

    from physics_contracts import Model, audit_contract, nominal_and_ranges

    adapter = importlib.import_module(ADAPTERS[problem])
    spec = json.loads((SKILLS / "audit-multiphysics-coupling" / "references" / f"{problem}.json").read_text())
    nominal, ranges = nominal_and_ranges(spec)
    model = Model(predict=adapter.predict)
    results = []
    for contract in spec["contracts"]:
        r = audit_contract(model, contract, nominal, ranges, budget, 0)
        results.append({"id": r["id"], "status": r["status"], "worst": r.get("worst_violation"),
                        "tolerance": contract["check"]["tolerance"]["value"], "reason": r.get("reason"),
                        "interpolant_limited": r["id"] in INTERPOLANT_LIMITED[problem]})
    deciding = [r for r in results if not r["interpolant_limited"]]
    return {"budget": budget, "results": results, "passed": all(r["status"] == "passed" for r in deciding)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check MOOSE against exact solutions and contracts")
    parser.add_argument("--budget", type=int, default=0)
    parser.add_argument("--cells", type=int, default=50)
    parser.add_argument("--problems", nargs="+", choices=mp.PROBLEMS, default=list(mp.PROBLEMS))
    parser.add_argument("--require", action="store_true", help="exit 2 when MOOSE is missing")
    args = parser.parse_args(argv)
    if not mp.available():
        print(json.dumps({"status": "skipped", "reason": "MOOSE not found: set MOOSE_EXECUTABLE or put moose-opt on the PATH"}))
        return 2 if args.require else 0
    import coupled_problems as cp

    comparisons = {
        "thermoelastic-bilayer": lambda: compare_bilayer(cp, args.cells),
        "terzaghi-consolidation": lambda: compare_consolidation(cp, args.cells),
        "acoustic-elastic-bar": lambda: compare_acoustic(cp),
        "phase-field-bar": lambda: compare_phase_field(cp),
    }
    report: dict[str, Any] = {"moose": mp.version(), "exact": {}, "contracts": {}}
    for problem in args.problems:
        report["exact"][problem] = comparisons[problem]()
        report["contracts"][problem] = audit(problem, args.budget)
    passed = all(v["passed"] for v in report["exact"].values()) and all(v["passed"] for v in report["contracts"].values())
    report["status"] = "passed" if passed else "failed"
    print(json.dumps(report, indent=2, default=lambda v: str(v) if isinstance(v, float) and not math.isfinite(v) else v))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
