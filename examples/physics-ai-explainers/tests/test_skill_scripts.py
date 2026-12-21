"""Run the scripts shipped with the physics AI skills and check their reports."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[3] / "assets" / "skills"
EXPLAINERS = ["explain-fem", "explain-pinn-and-vpinn", "explain-time-integration"]
SPEC_SKILL = SKILLS / "formulate-physics-problem"
EXAMPLE_SPECS = ["example-axial-bar.json", "example-thermoelastic-bar.json"]


def run(script: Path, *args: str) -> tuple[int, dict]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=False,
    )
    return result.returncode, json.loads(result.stdout)


@pytest.mark.parametrize("skill", EXPLAINERS)
def test_symbolic_checks_pass_and_mutations_are_detected(skill: str) -> None:
    code, report = run(SKILLS / skill / "scripts" / "check_derivation.py")

    assert code == 0
    assert report["passed"] is True
    assert report["checks"] and all(check["passed"] for check in report["checks"])
    assert report["mutations"] and all(m["detected"] for m in report["mutations"])


@pytest.mark.parametrize("skill", EXPLAINERS)
def test_reference_case_passes_checks_and_contracts(skill: str) -> None:
    code, report = run(SKILLS / skill / "scripts" / "reference_case.py")

    assert code == 0
    assert report["passed"] is True
    assert all(check["passed"] for check in report["checks"])
    assert report["contracts"] and all(c["passed"] for c in report["contracts"])
    assert all(m["detected"] for m in report["mutations"])


def test_fem_reference_case_reads_parameters_from_a_spec() -> None:
    spec = SPEC_SKILL / "references" / "example-axial-bar.json"
    code, report = run(SKILLS / "explain-fem" / "scripts" / "reference_case.py", "--spec", str(spec))

    assert code == 0
    assert report["problem"]["EA"] == pytest.approx(2.1e7)
    assert report["energy_rates"][-1] == pytest.approx(1.0, abs=0.05)
    assert report["l2_rates"][-1] == pytest.approx(2.0, abs=0.05)


@pytest.mark.parametrize("name", EXAMPLE_SPECS)
def test_example_specs_are_valid(name: str) -> None:
    code, report = run(SPEC_SKILL / "scripts" / "validate_spec.py", str(SPEC_SKILL / "references" / name))

    assert code == 0
    assert report["valid"] is True


def write_spec(tmp_path: Path, spec: dict) -> Path:
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def load_example(name: str) -> dict:
    return json.loads((SPEC_SKILL / "references" / name).read_text(encoding="utf-8"))


def test_contract_on_unknown_field_is_rejected(tmp_path: Path) -> None:
    spec = copy.deepcopy(load_example("example-axial-bar.json"))
    spec["contracts"][0]["appliesTo"] = ["temperature"]

    code, report = run(SPEC_SKILL / "scripts" / "validate_spec.py", str(write_spec(tmp_path, spec)))

    assert code == 1
    assert report["valid"] is False


def test_coupled_problem_without_coupling_block_is_rejected(tmp_path: Path) -> None:
    spec = copy.deepcopy(load_example("example-thermoelastic-bar.json"))
    del spec["coupling"]

    code, report = run(SPEC_SKILL / "scripts" / "validate_spec.py", str(write_spec(tmp_path, spec)))

    assert code == 1
    assert report["valid"] is False
