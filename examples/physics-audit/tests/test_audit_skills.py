"""Run the scripts shipped with the physics audit, uncertainty, solver data and method skills and check their reports."""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import random
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "assets" / "skills"
EXAMPLE = Path(__file__).resolve().parents[1]
SPECS = SKILLS / "formulate-physics-problem" / "references"
AUDIT = SKILLS / "run-physics-audit" / "scripts"
DATA = SKILLS / "generate-solver-data" / "scripts"
VERIFY = SKILLS / "verify-solver-data" / "scripts"


def run(script: Path, *args: str, cwd: Path | None = None) -> tuple[int, dict]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        timeout=300,
        check=False,
    )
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


# Physics contracts and audit


def test_contracts_catch_every_seeded_defect_that_validation_error_misses() -> None:
    code, report = run(AUDIT / "selftest.py")
    summary = report["summary"]

    assert code == 0 and report["passed"] is True
    assert summary["correct_models_passing"] == summary["contracts_on_correct_models"]
    assert summary["seeded_defects"] >= 15
    assert summary["missed_by_validation_error"] == summary["seeded_defects"]
    assert summary["caught_by_contracts"] == summary["seeded_defects"]
    assert any(case["found_only_by_search"] for case in report["broken_models"])


def test_every_seeded_defect_has_a_mutation_case() -> None:
    _, report = run(AUDIT / "selftest.py")
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in (REPO / "evals" / "cases").glob("*.json")]
    with_fixture = {c["fixture"]["defect"] for c in cases if c.get("fixture", {}).get("skill") == "run-physics-audit"}

    assert {case["case"] for case in report["broken_models"]} == with_fixture


def test_checks_schema_and_validator_agree_on_probe_kinds() -> None:
    contracts = load_module(AUDIT / "physics_contracts.py", "physics_contracts_under_test")
    validator = load_module(
        SKILLS / "formulate-physics-problem" / "scripts" / "validate_spec.py", "validate_spec_under_test"
    )
    schema = json.loads((SPECS / "problem-spec.schema.json").read_text(encoding="utf-8"))
    enum = set(schema["$defs"]["contract"]["properties"]["probe"]["properties"]["check"]["enum"])

    assert set(contracts.CHECKS) == enum == set(validator.PROBE_KINDS)
    for name, check in contracts.CHECKS.items():
        assert set(check.kinds) == set(validator.PROBE_KINDS[name]), name


@pytest.mark.parametrize(
    ("spec", "adapter", "code", "must_fail"),
    [
        ("example-axial-bar.json", "bar_exact.py", 0, set()),
        ("example-axial-bar.json", "bar_surrogate_with_bias.py", 1, {"no-load-no-displacement", "load-superposition"}),
        ("example-axial-bar.json", "bar_surrogate_drops_end_force.py", 1, {"global-equilibrium"}),
        ("example-thermoelastic-bar.json", "thermoelastic_exact.py", 0, set()),
        ("example-thermoelastic-bar.json", "thermoelastic_coupling_leak.py", 1, {"uncoupled-limit"}),
    ],
)
def test_audit_cli_on_example_adapters(spec: str, adapter: str, code: int, must_fail: set[str]) -> None:
    exit_code, report = run(
        AUDIT / "run_audit.py", "--spec", str(SPECS / spec), "--model", str(EXAMPLE / "adapters" / adapter)
    )
    failed = {c["id"] for c in report["contracts"] if c["status"] == "failed"}

    assert exit_code == code
    assert must_fail <= failed
    assert report["summary"]["error"] == 0
    if code == 0:
        assert not failed and report["summary"]["passed"] >= 3


def test_audit_cli_runs_one_contract_and_skips_reference_contracts() -> None:
    code, report = run(
        AUDIT / "run_audit.py",
        "--spec", str(SPECS / "example-axial-bar.json"),
        "--model", str(EXAMPLE / "adapters" / "bar_exact.py"),
        "--contract", "fixed-end-holds",
    )

    assert code == 0
    assert [c["id"] for c in report["contracts"]] == ["fixed-end-holds"]


def test_validator_rejects_a_probe_that_tests_the_wrong_kind(tmp_path: Path) -> None:
    spec = json.loads((SPECS / "example-axial-bar.json").read_text(encoding="utf-8"))
    broken = copy.deepcopy(spec)
    probe_contract = next(c for c in broken["contracts"] if c.get("probe", {}).get("check") == "boundary-value")
    probe_contract["kind"] = "causality"
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(broken), encoding="utf-8")

    code, report = run(SKILLS / "formulate-physics-problem" / "scripts" / "validate_spec.py", str(path))

    assert code != 0 and report["valid"] is False
    assert any("probe" in error for error in report["errors"])


# Uncertainty


def test_uncertainty_reference_case_covers_and_detects_misuse() -> None:
    code, report = run(SKILLS / "quantify-uncertainty" / "scripts" / "reference_case.py")

    assert code == 0 and report["passed"] is True


def test_uncertainty_cli_reaches_coverage_and_flags_outside_inputs(tmp_path: Path) -> None:
    rng = random.Random(3)

    def block(n: int, low: float, high: float) -> dict:
        inputs = [[rng.uniform(low, high)] for _ in range(n)]
        targets = [x[0] ** 2 for x in inputs]
        return {"inputs": inputs, "targets": targets, "predictions": [t + rng.gauss(0, 0.05) for t in targets]}

    for name, data in {"cal": block(400, 0, 1), "test": block(400, 0, 1), "train": block(200, 0, 1)}.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    far = block(50, 2, 3)
    (tmp_path / "far.json").write_text(json.dumps(far), encoding="utf-8")
    script = SKILLS / "quantify-uncertainty" / "scripts" / "uncertainty.py"

    code, report = run(script, "--calibration", str(tmp_path / "cal.json"), "--test", str(tmp_path / "test.json"),
                       "--training", str(tmp_path / "train.json"))
    assert code == 0
    assert report["split_conformal"]["test_coverage"] >= 0.87
    assert report["outside_training_share"] < 0.05

    _, far_report = run(script, "--calibration", str(tmp_path / "cal.json"), "--test", str(tmp_path / "far.json"),
                        "--training", str(tmp_path / "train.json"))
    assert far_report["outside_training_share"] == 1.0


# Solver data


def sweep(tmp_path: Path, strategy: str = "random") -> Path:
    split = {"strategy": strategy, "validation": 0.15, "test": 0.15}
    if strategy == "extrapolation":
        split["parameter"] = "q"
    design = {
        "parameters": {"q": {"range": [500, 1500]}, "P": {"range": [1000, 10000]},
                       "EA": {"range": [1e6, 1e8], "scale": "log"}},
        "fixed": {"L": 2.0}, "design": "lhs", "samples": 24, "seed": 0, "split": split,
    }
    (tmp_path / "sweep.json").write_text(json.dumps(design), encoding="utf-8")
    result = subprocess.run([sys.executable, str(DATA / "design.py"), str(tmp_path / "sweep.json")],
                            capture_output=True, text=True, check=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    (tmp_path / "cases.json").write_text(result.stdout, encoding="utf-8")
    out = tmp_path / "data"
    code, report = run(DATA / "run_sweep.py", "--cases", str(tmp_path / "cases.json"), "--backend", "bar-1d",
                       "--elements", "32", "--out", str(out))
    assert code == 0 and report["cases"] == 24 and not report["failures"]
    return out


def test_sweep_writes_provenance_and_passes_dataset_checks(tmp_path: Path) -> None:
    out = sweep(tmp_path)
    provenance = json.loads((out / "provenance.json").read_text(encoding="utf-8"))
    code, report = run(VERIFY / "check_dataset.py", "--dataset", str(out))

    assert provenance["backend"]["name"] == "bar-1d"
    assert code == 0 and report["passed"] is True
    assert report["splits"]["train"] + report["splits"]["validation"] + report["splits"]["test"] == 24


def test_dataset_check_catches_edits_after_the_sweep(tmp_path: Path) -> None:
    out = sweep(tmp_path)
    lines = (out / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    case = json.loads(lines[0])
    case["outputs"]["tip_displacement"] *= 1.01
    lines[0] = json.dumps(case)
    (out / "cases.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    code, report = run(VERIFY / "check_dataset.py", "--dataset", str(out))

    assert code == 1 and report["passed"] is False


def test_declared_extrapolation_split_holds_out_the_top_of_the_range(tmp_path: Path) -> None:
    out = sweep(tmp_path, strategy="extrapolation")
    code, report = run(VERIFY / "check_dataset.py", "--dataset", str(out), "--extrapolation", "q")

    assert code == 0 and report["test_coverage"]["q"]["test_outside"] == report["splits"]["test"]


def test_bar_backend_converges_at_second_order() -> None:
    code, report = run(VERIFY / "check_convergence.py", "--backend", "bar-1d",
                       "--parameters", json.dumps({"L": 2, "EA": 2.1e7, "q": 1000, "P": 5000}),
                       "--elements", "8", "16", "32", "--quantity", "strain_energy", "--expected-order", "2")

    assert code == 0 and report["observed_order"] == pytest.approx(2.0, abs=0.05)


def test_bar_backend_agrees_with_the_exact_solution() -> None:
    bar = load_module(DATA / "backend_bar.py", "backend_bar_under_test")
    L, EA, q, P, elements = 2.0, 3.0, 1.5, 0.7, 6
    result = bar.solve({"L": L, "EA": EA, "q": q, "P": P}, elements)
    h = L / elements
    points = [i * h for i in range(elements + 1)]
    # The energy that linear elements miss: the strain varies linearly by q h / EA inside each one.
    missed = q**2 * h**2 * L / (24.0 * EA)
    truth = bar.exact({"L": L, "EA": EA, "q": q, "P": P})

    assert result["x"] == pytest.approx(points)
    assert result["u"] == pytest.approx([((q * L + P) * x - q * x**2 / 2.0) / EA for x in points])
    assert result["tip_displacement"] == pytest.approx(truth["tip_displacement"])
    assert result["reaction"] == pytest.approx(q * L + P) and truth["reaction"] == pytest.approx(q * L + P)
    assert result["strain_energy"] == pytest.approx(truth["strain_energy"] - missed)


def test_verify_reference_case_detects_every_mutation() -> None:
    code, report = run(VERIFY / "reference_case.py")

    assert code == 0 and report["passed"] is True


def test_fenicsx_backend_converges_when_dolfinx_is_installed() -> None:
    pytest.importorskip("dolfinx")
    code, report = run(VERIFY / "check_convergence.py", "--backend", "fenicsx-heat-2d",
                       "--parameters", json.dumps({"L": 1, "k": 50, "s": 1e4}),
                       "--elements", "8", "16", "32", "--quantity", "mean_temperature", "--expected-order", "2")

    assert code == 0 and report["passed"] is True


# Method choice and framework mapping


def test_method_reference_scenarios_rank_the_agreed_method_first() -> None:
    code, report = run(SKILLS / "choose-physics-ai-method" / "scripts" / "reference_case.py")

    assert code == 0 and report["passed"] is True
    assert len(report["scenarios"]) == 8


def test_every_method_maps_to_known_frameworks() -> None:
    chooser = load_module(SKILLS / "choose-physics-ai-method" / "scripts" / "choose_method.py", "choose_method_under_test")
    mapper = load_module(SKILLS / "map-to-framework" / "scripts" / "check_environment.py", "check_environment_under_test")
    data = mapper.load_map()

    assert set(chooser.METHODS) == set(data["methods"])
    for method in data["methods"]:
        report = mapper.check(method, data)
        assert report["candidates"], method
        assert all(c["mapped_version"] for c in report["candidates"])


def test_environment_check_reports_python_requirements() -> None:
    mapper = load_module(SKILLS / "map-to-framework" / "scripts" / "check_environment.py", "check_environment_reqs")

    assert mapper.python_satisfies(">=3.11,<3.15", (3, 12, 1))
    assert not mapper.python_satisfies(">=3.11,<3.15", (3, 15, 0))
    assert not mapper.python_satisfies(">=3.12", (3, 11, 9))


def test_environment_cli_rejects_unknown_methods() -> None:
    code, report = run(SKILLS / "map-to-framework" / "scripts" / "check_environment.py", "--method", "magic")

    assert code == 2 and "unknown method" in report["error"]
