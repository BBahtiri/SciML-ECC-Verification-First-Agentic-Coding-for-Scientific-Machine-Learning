"""Run the scripts of verify-solver-run and check their reports."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from support import SKILLS, documented_codes, planted_and_registered, run, source_codes

SKILL = SKILLS / "verify-solver-run"
CHECKER, FORMAT = SKILL / "scripts" / "check_run.py", SKILL / "references" / "run-format.md"


@pytest.fixture(scope="module")
def reference() -> tuple[int, dict[str, Any]]:
    return run(SKILL / "scripts" / "reference_case.py")


@pytest.fixture
def plate() -> dict[str, Any]:
    block = re.search(r"```json\n(.*?)```", FORMAT.read_text(encoding="utf-8"), re.S)
    assert block
    return json.loads(block.group(1))


def gate(data: dict[str, Any], tmp_path: Path, log: str | None = None) -> tuple[int, dict[str, Any], set[str], set[str]]:
    path, args = tmp_path / "run.json", []
    path.write_text(json.dumps(data), encoding="utf-8")
    if log is not None:
        (tmp_path / "solver.log").write_text(log, encoding="utf-8")
        args = ["--log", str(tmp_path / "solver.log")]
    code, report = run(CHECKER, str(path), *args)
    return code, report, {i["code"] for i in report.get("issues", [])}, {w["code"] for w in report.get("warnings", [])}


def study(values: list[float], sizes: tuple[float, ...] = (0.1, 0.05, 0.025), tolerance: float = 0.01) -> dict[str, Any]:
    return {"tolerance": tolerance, "levels": [{"size": s, "values": {"peak temperature rise": v}} for s, v in zip(sizes, values)]}


def test_reference_case_passes_and_catches_every_mistake(reference: tuple[int, dict[str, Any]]) -> None:
    code, report = reference

    assert code == 0 and report["passed"] is True
    assert all(check["passed"] for check in report["checks"])
    assert all(mutation["detected"] and mutation["exit_code"] == 0 for mutation in report["mutations"])


def test_every_planted_mistake_has_a_mutation_case(reference: tuple[int, dict[str, Any]]) -> None:
    planted, registered = planted_and_registered(SKILL.name, reference[1])

    assert planted == registered


def test_documented_numbers_match_the_reference_case(reference: tuple[int, dict[str, Any]]) -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    errors = [abs(m["error"]) for m in reference[1]["mutations"]]
    pair = next(c for c in reference[1]["checks"] if c["name"] == "two-levels-can-agree-and-be-wrong")

    assert "seven broken runs" in text and len(errors) == 7
    assert "off by 4 to 30%" in text and (round(100 * min(errors)), round(100 * max(errors))) == (4, 30)
    assert "agree to 0.1% and are both 3% wrong" in text
    assert (round(100 * pair["difference"], 1), round(100 * pair["error"])) == (0.1, 3)


def test_documented_example_passes(plate: dict[str, Any], tmp_path: Path) -> None:
    code, report, issues, warnings = gate(plate, tmp_path)

    assert (code, issues, warnings) == (0, set(), set())
    # Second order: 1.25 * |53.7 - 53.82| / 53.82
    estimate = report["refinement"]["mesh: peak temperature rise"]
    assert estimate["observed_order"] == pytest.approx(2.0)
    assert estimate["estimated_error"] == pytest.approx(1.25 * 0.12 / 53.82)
    assert "agrees with: series solution" in report["supported_statement"]


@pytest.mark.parametrize("name", ["completion", "inputs", "solves", "steady", "balances", "refinement", "bounds", "reference"])
def test_a_gate_without_data_fails(name: str, plate: dict[str, Any], tmp_path: Path) -> None:
    del plate[name]

    assert gate(plate, tmp_path)[2] == {"gate-missing"}


def test_waiving_the_reference_weakens_the_statement(plate: dict[str, Any], tmp_path: Path) -> None:
    del plate["reference"]
    plate["waived"] = {"reference": "no measurement exists for this geometry"}
    code, report, *_ = gate(plate, tmp_path)
    assert code == 0 and "not compared with anything outside the solver" in report["supported_statement"]

    plate["waived"] = {"reference": "n/a"}
    assert gate(plate, tmp_path)[0] == 2
    plate["waived"] = {"completion": "the run always completes"}
    assert gate(plate, tmp_path)[0] == 2


def test_transient_answers_need_a_time_step_study(plate: dict[str, Any], tmp_path: Path) -> None:
    plate["answer"] = "transient"
    plate["completion"] = {"exit_code": 0, "end_time": 10, "reached_time": 10}
    assert gate(plate, tmp_path)[2] == {"gate-missing"}

    plate["refinement"]["time step"] = study([53.1, 53.4, 53.7 - 0.15 + 0.15], sizes=(4, 2, 1)) | {"order": 1}
    assert gate(plate, tmp_path)[2] == {"not-converging"}
    plate["refinement"]["time step"] = study([52.5, 53.3, 53.7], sizes=(4, 2, 1)) | {"order": 1}
    assert gate(plate, tmp_path)[2] == set()


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([51.9, 53.34, 53.7], set()),
        ([30.0, 48.0, 53.7], {"not-refined-enough"}),
        ([50.0, 55.0, 53.7], {"not-converging"}),
        ([52.0, 52.5, 53.7], {"not-converging"}),
        ([53.7, 53.7, 53.7], set()),
        ([51.9, 53.34, 53.5], {"refinement-of-another-run"}),
        ([53.34, 53.7], {"too-few-levels"}),
    ],
)
def test_refinement(values: list[float], expected: set[str], plate: dict[str, Any], tmp_path: Path) -> None:
    plate["refinement"]["mesh"] = study(values)

    assert gate(plate, tmp_path)[2] == expected


def test_a_high_observed_order_is_not_trusted(plate: dict[str, Any], tmp_path: Path) -> None:
    plate["refinement"]["mesh"] = study([45.7, 53.2, 53.7])  # differences shrink 15 times, order 3.9

    report = gate(plate, tmp_path)[1]["refinement"]["mesh: peak temperature rise"]

    assert report["observed_order"] == pytest.approx(3.907, abs=0.001)
    assert report["estimated_error"] == pytest.approx(1.25 * (0.5 / 3) / (53.7 + 0.5 / 3))


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"completion": {"exit_code": 139}}, "run-did-not-finish"),
        ({"completion": {"exit_code": 0, "end_time": 10, "reached_time": 6}}, "run-did-not-finish"),
        ({"inputs": {"requested": {"conductivity": 1.5}, "used": {"conductivity": 0.5}}}, "input-not-used"),
        ({"inputs": {"requested": {"conductivity": 1.5}, "used": {}}}, "input-not-echoed"),
        ({"solves": {"tolerance": 1e-8, "steps": [{"at": 1, "residual": 1e-9}, {"at": 2, "residual": 1e-3}]}}, "solve-not-converged"),
        ({"solves": {"tolerance": 1e-8, "steps": [{"at": 1, "residual": float("nan")}]}}, "solve-not-converged"),
        ({"steady": {"peak temperature rise": {"tolerance": 0.001, "history": [5 * k for k in range(12)]}}}, "still-changing"),
        ({"balances": {"mass": {"in": 1.0, "out": 0.9, "tolerance": 0.01}}}, "balance-not-closed"),
        ({"bounds": {"temperature": {"lowest": -300.0, "highest": 80.0, "allowed": [-273.15, 400.0]}}}, "out-of-bounds"),
        ({"reference": {"peak temperature rise": {"value": 60.0, "tolerance": 0.01, "source": "measurement"}}}, "misses-reference"),
    ],
)
def test_each_gate_can_fail(change: dict[str, Any], expected: str, plate: dict[str, Any], tmp_path: Path) -> None:
    code, _, issues, _ = gate(plate | change, tmp_path)

    assert code == 1 and issues == {expected}


def test_results_that_are_not_numbers(plate: dict[str, Any], tmp_path: Path) -> None:
    plate["results"]["peak temperature rise"] = float("nan")

    assert "not-finite" in gate(plate, tmp_path)[2]


def test_loose_tolerances_are_pointed_out(plate: dict[str, Any], tmp_path: Path) -> None:
    plate["reference"]["peak temperature rise"]["tolerance"] = 0.2

    assert gate(plate, tmp_path)[2:] == (set(), {"loose-tolerance"})


def test_the_log_is_read(plate: dict[str, Any], tmp_path: Path) -> None:
    clean = "Reading nanotube.inp\nTime 1.0 converged in 4 iterations\nFinancial year 2026\nEnd"
    assert gate(plate, tmp_path, log=clean)[2:] == (set(), set())
    assert gate(plate, tmp_path, log="Time 2\nSolve Did NOT Converge!\nTime 1.5 converged")[2:] == (set(), {"log-complains"})
    for line in ("--> FOAM FATAL ERROR: (openfoam-2412)", "max(U) = nan", "residual -nan", "Floating point exception (core dumped)"):
        assert gate(plate, tmp_path, log=f"Time 1\n{line}\nEnd")[2] == {"log-shows-failure"}, line


def test_every_code_is_documented() -> None:
    assert source_codes(CHECKER) == documented_codes(FORMAT)
