"""Run the scripts shipped with the multiphysics skills (Phases 3 and 4) and check their reports."""

from __future__ import annotations

import csv
import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "assets" / "skills"
EXAMPLE = Path(__file__).resolve().parents[1]
COUPLING = SKILLS / "audit-multiphysics-coupling"
AUDIT = SKILLS / "run-physics-audit" / "scripts"
MOOSE = SKILLS / "run-moose-solver" / "scripts"
VALIDATOR = SKILLS / "formulate-physics-problem" / "scripts" / "validate_spec.py"
SPECS = ("thermoelastic-bilayer", "terzaghi-consolidation", "phase-field-bar", "acoustic-elastic-bar")


def run(script: Path, *args: str, env: dict[str, str] | None = None, timeout: float = 600) -> tuple[int, dict]:
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}
    result = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True,
                            env=environment, timeout=timeout, check=False)
    assert result.stdout, result.stderr
    return result.returncode, json.loads(result.stdout)


def load_module(path: Path, name: str) -> ModuleType:
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(path.parent))
    return module


# Coupling audit


def test_four_coupled_problems_pass_and_every_coupling_defect_is_caught() -> None:
    code, report = run(COUPLING / "scripts" / "selftest.py")
    summary = report["summary"]
    assert code == 0 and report["passed"]
    assert summary["reference_contracts"] == summary["reference_contracts_passed"] == 52
    assert summary["defects"] == summary["defects_caught"] == 15
    assert summary["solver_checks"] == summary["solver_checks_ok"] == 8


def test_waves_cross_the_fluid_structure_interface_with_the_textbook_coefficients(problems: ModuleType) -> None:
    p = dict(problems.ACOUSTIC_ELASTIC)
    exact = problems.AcousticElasticBar()
    (c_s, z_s), (c_f, z_f) = exact.media(p)
    a, L, P, tp = p["a"], p["L"], p["P"], p["tp"]
    arrival = (L - a) / c_f
    transmitted = exact.snapshot({**p, "t": arrival + 0.5 * tp + 0.5 * a / c_s}, [a / 2])["sigma"][0]
    reflected = exact.snapshot({**p, "t": 1.5 * arrival + 0.5 * tp}, [(a + L) / 2])["p"][0]
    assert transmitted == pytest.approx(-2 * z_s / (z_s + z_f) * P, rel=1e-9)  # -4/3 P
    assert reflected == pytest.approx((z_s - z_f) / (z_s + z_f) * P, rel=1e-9)  # P / 3
    with pytest.raises(ValueError):
        exact.predict({"parameters": p, "points": [[0.5]], "times": [1e-3], "loads": {"P": [1.0]}})


@pytest.mark.parametrize("name", SPECS)
def test_worked_specs_validate(name: str) -> None:
    code, report = run(VALIDATOR, str(COUPLING / "references" / f"{name}.json"))
    assert code == 0 and report["valid"], report


def test_audit_cli_passes_the_exact_bilayer_and_fails_a_smeared_interface() -> None:
    spec = str(COUPLING / "references" / "thermoelastic-bilayer.json")
    code, report = run(AUDIT / "run_audit.py", "--spec", spec, "--model", str(EXAMPLE / "adapters" / "bilayer_exact.py"), "--budget", "8")
    assert code == 0 and report["passed"]
    code, report = run(AUDIT / "run_audit.py", "--spec", spec, "--model",
                       str(EXAMPLE / "adapters" / "bilayer_smeared_interface.py"), "--budget", "8")
    failed = {r["id"] for r in report["contracts"] if r["status"] == "failed"}
    assert code == 1 and {"heat-balance-layer-1", "interface-heat-flux"} <= failed


def test_a_diverging_split_fails_energy_and_convergence_but_passes_linearity() -> None:
    spec = str(COUPLING / "references" / "terzaghi-consolidation.json")
    code, report = run(AUDIT / "run_audit.py", "--spec", spec, "--model",
                       str(EXAMPLE / "adapters" / "consolidation_drained_split.py"), "--budget", "4",
                       "--contract", "energy-balance", "--contract", "grid-convergence", "--contract", "load-superposition")
    status = {r["id"]: r["status"] for r in report["contracts"]}
    assert code == 1
    assert status == {"energy-balance": "failed", "grid-convergence": "failed", "load-superposition": "passed"}


def test_non_finite_outputs_fail_instead_of_passing() -> None:
    contracts = load_module(AUDIT / "physics_contracts.py", "physics_contracts_nan")
    model = contracts.Model(predict=lambda case: {"u": [math.nan for _ in case["points"]]})
    contract = {"id": "bounded", "kind": "physical-bound", "check": {"tolerance": {"value": 1e-9, "relative": False}},
                "probe": {"check": "bounds", "args": {"field": "u", "points": [[0.5]], "lower": 0, "upper": 1}}}
    result = contracts.audit_contract(model, contract, {"L": 1.0}, {}, 0, 0)
    assert result["status"] == "failed" and math.isinf(result["worst_violation"])


# Explainer and surrogate skills


def test_coupling_derivation_checks_and_mutations() -> None:
    code, report = run(SKILLS / "explain-multiphysics-coupling" / "scripts" / "check_derivation.py")
    assert code == 0 and report["passed"]
    assert len(report["checks"]) == 16 and all(m["detected"] for m in report["mutations"])
    assert {"small-step-claimed-to-cure-added-mass", "added-mass-dropped"} <= {m["name"] for m in report["mutations"]}


def test_added_mass_case_shows_why_partitioned_fsi_diverges() -> None:
    code, report = run(SKILLS / "explain-multiphysics-coupling" / "scripts" / "added_mass_case.py")
    checks = {c["name"]: c for c in report["checks"]}
    assert code == 0 and report["passed"] and report["problem"]["added_mass_ratio"] == 2.0
    for factor in checks["sweep-factor-matches-theory"]["factors"].values():
        assert factor["measured"] == pytest.approx(factor["predicted"], rel=1e-12)
    small = checks["smaller-step-makes-it-worse"]
    assert abs(small["factor_dt_over_10"]) > abs(small["factor_dt"]) > 1
    assert checks["aitken-converges-for-heavy-fluid"]["sweeps"] <= 5
    assert all(m["detected"] for m in report["mutations"])


def test_coupling_reference_case_shows_split_stability() -> None:
    code, report = run(SKILLS / "explain-multiphysics-coupling" / "scripts" / "reference_case.py")
    checks = {c["name"]: c for c in report["checks"]}
    assert code == 0 and report["passed"]
    assert checks["fixed-stress-one-sweep-at-tau-5"]["max_sweeps"] <= 2
    contraction = checks["drained-split-contraction-matches-theory"]["contraction"]
    assert contraction["drained-flow-step-tau-5"]["measured"] > 1 > contraction["drained-flow-step-tau-half"]["measured"]


def test_coupled_surrogate_reference_case() -> None:
    code, report = run(SKILLS / "implement-coupled-surrogate" / "scripts" / "reference_case.py")
    assert code == 0 and report["passed"]
    assert report["loss_share"]["unscaled"]["u"] < 1e-8
    assert {m["name"] for m in report["mutations"] if m["detected"]} == {
        "unscaled-multi-field-loss", "coupling-term-in-pascals", "hard-coupling-sign-error"}


def test_mesh_graph_surrogate_reference_case() -> None:
    code, report = run(SKILLS / "implement-mesh-graph-surrogate" / "scripts" / "reference_case.py")
    assert code == 0 and report["passed"]
    assert all(m["detected"] for m in report["mutations"])


# MOOSE solver


@pytest.fixture(scope="module")
def moose() -> ModuleType:
    return load_module(MOOSE / "moose_problems.py", "moose_problems")


@pytest.fixture(scope="module")
def problems() -> ModuleType:
    return load_module(COUPLING / "scripts" / "coupled_problems.py", "coupled_problems_for_moose")


def blocks_balance(text: str) -> bool:
    depth = 0
    for line in text.splitlines():
        stripped = line.split("#", 1)[0].strip()
        if stripped == "[]":
            depth -= 1
        elif stripped.startswith("[") and stripped.endswith("]"):
            depth += 1
        if depth < 0:
            return False
    return depth == 0


def test_moose_bilayer_input_carries_every_spec_value(moose: ModuleType, problems: ModuleType) -> None:
    p = dict(problems.BILAYER)
    text = moose.write_input("thermoelastic-bilayer", p, 20)
    assert blocks_balance(text)
    for needed in ("HeatConduction", "HeatSource", "HeatConductionMaterial", "ComputeThermalExpansionEigenstrain",
                   "ComputeIsotropicElasticityTensor", "SubdomainBoundingBoxGenerator", "poissons_ratio = 0"):
        assert needed in text
    # Found against MOOSE 2026.12.14: heat on the reference mesh, T in the Jacobian.
    assert text.count("use_displaced_mesh = false  # small strain") == 1 and "temperature = T" in text
    for name in ("k1", "k2", "E1", "E2", "alpha1", "alpha2", "s"):
        assert repr(float(p[name])) in text, name
    assert text.count("type = PointValue") == 21 + 21 + 20
    with pytest.raises(ValueError):
        moose.write_input("thermoelastic-bilayer", p, 7)  # x = a would fall inside an element


def test_moose_consolidation_input_reproduces_the_biot_modulus(moose: ModuleType, problems: ModuleType) -> None:
    p = dict(problems.CONSOLIDATION, alpha=0.9)
    times = moose.consolidation_times(p, 100.0, 10)
    text = moose.write_input("terzaghi-consolidation", p, 10, times)
    assert blocks_balance(text) and "PorousFlowBasicTHM" in text and "TimeSequenceStepper" in text
    # Residuals scaled by the load and the drained flux, so the tolerances are reachable.
    assert f"scaling = {1 / p['q']!r}" in text
    assert f"scaling = {1 / (p['kappa'] * p['q'] / p['H'])!r}" in text
    kf = moose.fluid_bulk_modulus(p)
    bulk = 2 * p["Kv"] / 3
    biot = 1 / ((1 - p["alpha"]) * (p["alpha"] - moose.POROSITY) / bulk + moose.POROSITY / kf)
    assert biot == pytest.approx(p["M"], rel=1e-12)
    assert times[-1] == 100.0 and all(b > a for a, b in zip(times, times[1:]))
    with pytest.raises(ValueError):  # no positive fluid modulus gives this M at alpha = 0.8
        moose.fluid_bulk_modulus(dict(problems.CONSOLIDATION, alpha=0.8))


def test_moose_load_history_jumps_are_undrained(moose: ModuleType, problems: ModuleType) -> None:
    history = [(10.0, 1e5), (50.0, 1e5), (100.0, 2e5)]
    times = moose.history_times(history, [1.0, 20.0, 100.0])
    assert 10.0 * (1 - 1e-6) in times and 100.0 * (1 - 1e-6) in times and 50.0 * (1 - 1e-6) not in times
    text = moose.write_input("terzaghi-consolidation", dict(problems.CONSOLIDATION), 4, times, history)
    assert "FunctionNeumannBC" in text and "LEFT_INCLUSIVE" in text and "scale_factor" not in text
    assert "y = '0.0 -100000.0 -100000.0 -200000.0'" in text  # compressive along -z


def test_moose_csv_is_parsed_into_depth_and_downward_displacement(moose: ModuleType, tmp_path: Path) -> None:
    cells, H = 2, 1.0
    path = tmp_path / "consolidation.csv"
    header = ["time"] + [f"p_{k:04d}" for k in range(cells + 1)] + [f"w_{k:04d}" for k in range(cells + 1)]
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerow([0.0] + [0.0] * 6)
        writer.writerow([1.0, 10.0, 6.0, 0.0, 0.0, -1.0, -3.0])  # z = 0 (base) to z = H (top)
    fields = moose.parse_consolidation(moose.read_csv(path), {"H": H}, cells)
    assert fields["x"] == [0.0, 0.5, 1.0]
    assert fields["times"] == [1.0]
    assert fields["p"][0] == [0.0, 6.0, 10.0]  # drained top first
    assert fields["u"][0] == [3.0, 1.0, 0.0]  # settlement at the top, positive downward


def test_moose_acoustic_input_matches_the_python_solver_grid(moose: ModuleType, problems: ModuleType) -> None:
    p = {k: v for k, v in problems.ACOUSTIC_ELASTIC.items() if k != "t"}
    text = moose.write_input("acoustic-elastic-bar", p, 40)
    assert blocks_balance(text)
    for needed in ("AcousticInertia", "StructureAcousticInterface", "InertialForce", "NewmarkBeta", "CartesianMeshGenerator",
                   "SideSetsBetweenSubdomainsGenerator", "NodalValueSampler", "ElementValueSampler", "time_data = true"):
        assert needed in text, needed
    assert f"D = {p['rho_f']!r}" in text and f"prop_values = {1 / p['c_f'] ** 2!r}" in text
    assert f"youngs_modulus = {p['E_s']!r}" in text and f"poissons_ratio = {p['nu_s']!r}" in text
    assert "type = PointValue" not in text  # one PointValue per node made a run take minutes
    run = problems.AcousticElasticFE(per_pulse=40).run(dict(problems.ACOUSTIC_ELASTIC), 40, 0.0)
    grid = moose.acoustic_grid(p, 40)
    assert (grid["ns"], grid["nf"]) == (run["ns"], run["nf"])
    assert grid["dt"] == pytest.approx(run["times"][1], rel=1e-14) and grid["steps"] == len(run["times"]) - 1
    assert f"ix = '{run['ns']} {run['nf']}'" in text
    # The laterally confined modulus that a one-dimensional MOOSE mesh gives.
    assert moose.p_wave_modulus(p) == pytest.approx(problems.p_wave_modulus(p), rel=1e-15) == 2.25e9


def test_moose_phase_field_input_and_sub_stepped_histories(moose: ModuleType, problems: ModuleType) -> None:
    p = {k: v for k, v in problems.PHASE_FIELD.items() if k != "t"}
    text = moose.write_input("phase-field-bar", p, 20)
    assert blocks_balance(text)
    for needed in ("ComputeLinearElasticPFFractureStress", "strain_spectral", "use_current_history_variable = true",
                   "AllenCahn", "ACInterface", "PhaseFieldFractureMechanicsOffDiag", "solve_type = PJFNK",
                   "num_steps = 800", f"C_ijkl = '0 {p['E'] / 2!r}'"):
        assert needed in text, needed
    peak = problems.peak_displacement(p)
    assert f"symbol_values = '{peak!r}'" in text
    # One history entry per 0.025 of the load path: each is cut into steps of at most 0.005 peak.
    history = [(0.025 * k, peak * problems.load_path(0.025 * k)) for k in range(81)]
    markers, ubars = moose.load_steps(peak, history)
    assert markers[0] == 1 and all(b > a for a, b in zip(markers, markers[1:]))
    steps = [0] + markers
    changes = [abs(b - a) / (b_step - a_step) for (a, b), (a_step, b_step)
               in zip(zip([0.0] + ubars, ubars), zip(steps, steps[1:]))]
    assert max(changes) <= 2 * moose.PF_STEP * peak * (1 + 1e-9)
    text = moose.write_input("phase-field-bar", p, 20, load_history=history)
    assert "PiecewiseLinear" in text and f"num_steps = {markers[-1]}" in text
    assert moose.load_steps(0.0, [(0.0, 0.0), (1.0, 0.0)])[0] == [1, 2]  # no load, one step each


def test_moose_samplers_are_parsed_per_time(moose: ModuleType, tmp_path: Path) -> None:
    def write(name: str, header: list[str], rows: list[list[float]]) -> None:
        with open(tmp_path / name, "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)

    for name in ("bar", "bar_stress"):
        write(f"phase_field_{name}_time.csv", ["time", "timestep"], [[0, 0], [1, 1], [2, 2], [3, 3]])
    for k in range(4):
        write(f"phase_field_bar_{k:04d}.csv", ["c", "disp_x", "id", "x", "y", "z"],
              [[0.1 * k, 0.0, 0, 0.0, 0, 0], [0.1 * k, 0.5 * k, 1, 1.0, 0, 0]])
        write(f"phase_field_bar_stress_{k:04d}.csv", ["id", "stress_xx", "x", "y", "z"], [[0, 10.0 * k, 0.5, 0, 0]])
    # Two history entries reached at MOOSE steps 1 and 3 (the second cut into two sub-steps).
    peak = 0.5 / (2 * moose.PF_STEP)
    fields = moose.parse_phase_field(tmp_path, "phase_field", peak, [(0.4, 0.5), (0.8, 1.5)])
    assert fields["times"] == [0.4, 0.8] and fields["x"] == [0.0, 1.0]
    assert fields["d"] == [[0.1, 0.1], [0.30000000000000004, 0.30000000000000004]]
    assert fields["sigma"] == [[10.0], [30.0]]
    (tmp_path / "phase_field_bar_0003.csv").unlink()
    with pytest.raises(RuntimeError):
        moose.read_samples(tmp_path, "phase_field", "bar")


def test_moose_backends_are_registered_for_data_generation() -> None:
    sweep = load_module(SKILLS / "generate-solver-data" / "scripts" / "run_sweep.py", "run_sweep_for_moose")
    for name in ("moose-bilayer", "moose-consolidation", "moose-acoustic", "moose-phase-field"):
        backend = sweep.load_backend(name)
        assert backend.NAME == name and backend.REQUIRED


def test_moose_check_skips_cleanly_without_moose(moose: ModuleType) -> None:
    if moose.available():
        pytest.skip("MOOSE is installed: the end-to-end test runs instead")
    env = {"MOOSE_EXECUTABLE": "", "PATH": os.environ.get("PATH", "")}
    code, report = run(MOOSE / "check_moose.py", env=env)
    assert code == 0 and report["status"] == "skipped"
    code, _ = run(MOOSE / "check_moose.py", "--require", env=env)
    assert code == 2


def test_moose_matches_exact_solutions_and_passes_the_contracts(moose: ModuleType) -> None:
    if not moose.available():
        pytest.skip("MOOSE not installed: set MOOSE_EXECUTABLE or put moose-opt on the PATH")
    code, report = run(MOOSE / "check_moose.py", "--require", timeout=3600)  # about twelve minutes
    assert code == 0 and report["status"] == "passed", json.dumps(report, indent=2)
