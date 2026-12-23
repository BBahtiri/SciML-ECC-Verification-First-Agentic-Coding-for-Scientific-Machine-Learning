"""Run check_scheme.py on fields whose errors are known, and compare the documents with the reference case."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import pytest

from test_claim_audits import CHECKERS, SKILLS, audit, documented_example, run

NAME = "audit-scheme-dependence"
POINTS = [i / 64 for i in range(64)]
Field = list[float]


def wave(cycles: int, size: float) -> Field:
    """Different numbers of cycles have nothing in common, so shares and errors are exact."""
    return [size * math.sin(2 * math.pi * cycles * x) for x in POINTS]


def plus(*fields: Field) -> Field:
    return [sum(values) for values in zip(*fields)]


TRUTH = wave(1, 1.0)
SOLVER_ERROR = wave(2, 0.2)


def comparison(share: float, own_noise: float, **extra: Any) -> dict[str, Any]:
    """A model with a share of its solver's error of 20% and an unrelated error."""
    case = {"name": "a", "model": plus(TRUTH, [share * v for v in SOLVER_ERROR], wave(3, own_noise)),
            "own": plus(TRUTH, SOLVER_ERROR), "reference": TRUTH}
    case |= {key: extra.pop(key) for key in ("other", "reference_coarser") if key in extra}
    return {"reference_error": 0.0, "cases": [case], "refined": [{"changed": "time step", "cases": [{"name": "a", "model": case["model"]}]}]} | extra


def result(data: dict[str, Any], tmp_path: Path) -> tuple[dict[str, Any], set[str], set[str]]:
    code, report, issues = audit(NAME, data, tmp_path)
    assert code == (1 if issues else 0)
    return report, issues, {w["code"] for w in report["warnings"]}


@pytest.fixture(scope="module")
def reference() -> dict[str, Any]:
    return run(SKILLS / NAME / "scripts" / "reference_case.py")[1]


def test_documented_numbers_match_the_reference_case(reference: dict[str, Any]) -> None:
    text = (SKILLS / NAME / "SKILL.md").read_text(encoding="utf-8")
    checks = {c["name"]: c for c in reference["checks"]}
    mistakes = {m["name"]: m for m in reference["mutations"]}
    swap = checks["a-second-scheme-ranks-the-models-wrongly"]
    percent = lambda v: round(100 * v)  # noqa: E731

    copy = mistakes["tested-on-its-own-solver"]
    assert copy["error_against_own_solver"] < 1e-8 and percent(copy["error_against_reference"]) == 23
    assert "agrees with its solver to eight digits and is 23% off" in text
    assert percent(mistakes["reference-one-grid-finer"]["error_against_reference"]) == 9 and "look like one with 9%" in text
    assert round(100 * swap["trained_on_converged"]["against_reference"], 1) == 0.3 and "an error of 0.3%" in text
    assert [percent(swap[k]["against_second_scheme"]) for k in ("trained_on_upwind", "trained_on_converged")] == [6, 28]
    assert "with 23% error differs from it by 6%, the model with 0.3% error by 28%" in text


def test_the_finer_grid_of_the_training_solver_is_14_percent_off(tmp_path: Path) -> None:
    _, finer = run(SKILLS / NAME / "scripts" / "reference_case.py", "--example", "reference-one-grid-finer")
    _, exact = run(SKILLS / NAME / "scripts" / "reference_case.py", "--example", "tested-on-its-own-solver")
    for case, true in zip(finer["cases"], exact["cases"]):
        case["model"], case["own"], case["reference"] = case["reference"], case["reference"], true["reference"]
        del case["reference_coarser"]

    report, *_ = result(finer | {"reference_error": 0.0}, tmp_path)

    assert round(100 * report["measured"]["error_against_reference"]) == 14


@pytest.mark.parametrize(
    ("share", "noise", "expected"),
    [
        (0.0, 0.01, set()),
        (1.0, 0.0, {"error-understated", "learned-the-scheme"}),
        (1.0, 0.19, {"learned-the-scheme"}),  # below 1.5 times the claimed error
        (0.4, 0.01, set()),
        (0.6, 0.2, set()),  # an unrelated error dominates
        (-1.0, 0.0, set()),
    ],
)
def test_share_and_alignment(share: float, noise: float, expected: set[str], tmp_path: Path) -> None:
    report, issues, _ = result(comparison(share, noise), tmp_path)
    measured = report["measured"]

    assert issues == expected
    assert measured["share_of_solver_error_in_model"] == pytest.approx(share, abs=1e-12)
    assert measured["alignment_with_solver_error"] == pytest.approx(0.2 * share / math.hypot(0.2 * share, noise), abs=1e-12)
    assert measured["error_against_reference"] == pytest.approx(math.hypot(0.2 * share, noise))
    assert measured["error_of_own_solver"] == pytest.approx(0.2)


def test_an_offset_does_not_hide_the_error(tmp_path: Path) -> None:
    data = comparison(1.0, 0.0)
    for key in ("model", "own", "reference"):
        data["cases"][0][key] = [v + 293 for v in data["cases"][0][key]]

    assert result(data, tmp_path)[0]["measured"]["error_against_reference"] == pytest.approx(0.2)


def test_an_honest_claim_about_the_solver_passes(tmp_path: Path) -> None:
    data = comparison(1.0, 0.01, claim="solver", own_solver="upwind, 64 cells", refined=[])
    report, issues, warnings = result(data, tmp_path)
    assert issues == set() and warnings == set()
    assert report["supported_statement"] == "The model reproduces upwind, 64 cells to 1.00%. That solver is itself off by 20.00%."

    assert result(data | {"claimed_error": 0.005}, tmp_path)[1] == {"error-understated"}
    # Nothing is said about other time steps, so a model that needs its own is fine.
    worse = [{"changed": "time step", "cases": [{"name": "a", "model": wave(3, 1.0)}]}]
    assert result(data | {"refined": worse}, tmp_path)[1] == set()


def test_a_claim_about_the_solver_needs_a_reference_that_can_judge_the_solver(tmp_path: Path) -> None:
    data = comparison(0.0, 0.1, claim="solver", claimed_error=0.3, reference_coarser=plus(TRUTH, wave(5, 0.05)))
    assert result(data, tmp_path)[1] == set()
    assert result(data | {"claim": "equation"}, tmp_path)[1] == {"reference-not-converged"}


@pytest.mark.parametrize(("claimed", "expected"), [(0.03, set()), (0.01, {"error-understated"})])
def test_claimed_error(claimed: float, expected: set[str], tmp_path: Path) -> None:
    assert result(comparison(0.0, 0.03, claimed_error=claimed), tmp_path)[1] == expected


@pytest.mark.parametrize(
    ("gap", "order", "expected"),
    [(0.02, 1, {"reference-not-converged"}), (0.02, 2, set()), (0.01, 1, set())],
)
def test_the_reference_has_to_be_better_than_the_model(gap: float, order: int, expected: set[str], tmp_path: Path) -> None:
    data = comparison(0.0, 0.04, reference_coarser=plus(TRUTH, wave(5, gap)), reference_order=order)
    report, issues, _ = result(data, tmp_path)

    assert issues == expected
    assert report["measured"]["error_of_reference"] == pytest.approx(gap / (2**order - 1))


def test_an_unchecked_reference_is_an_issue(tmp_path: Path) -> None:
    data = comparison(0.0, 0.01)
    del data["reference_error"]

    assert result(data, tmp_path)[1] == {"reference-not-checked"}


@pytest.mark.parametrize(
    ("noise", "other", "issues", "warnings"),
    [
        (0.01, wave(2, 0.18), {"schemes-too-similar"}, {"second-scheme-is-wrong"}),
        (0.01, wave(2, 0.05), set(), {"second-scheme-is-wrong"}),  # alike, but much more accurate than the first
        (0.01, plus(wave(2, 0.18), wave(4, 0.3)), set(), {"second-scheme-is-wrong"}),  # mostly wrong in another way
        (0.01, wave(4, 0.2), set(), {"second-scheme-is-wrong"}),
        (0.15, wave(4, 0.2), set(), set()),  # the model is as wrong as the scheme
        (0.01, wave(4, 0.005), set(), set()),
    ],
)
def test_second_scheme(noise: float, other: Field, issues: set[str], warnings: set[str], tmp_path: Path) -> None:
    assert result(comparison(0.0, noise, other=plus(TRUTH, other)), tmp_path)[1:] == (issues, warnings)


@pytest.mark.parametrize(("after", "expected"), [(0.02, set()), (0.04, {"resolution-baked-in"}), (math.nan, {"resolution-baked-in"})])
def test_refinement(after: float, expected: set[str], tmp_path: Path) -> None:
    data = comparison(0.0, 0.01, refined=[{"changed": "grid", "cases": [{"name": "a", "model": plus(TRUTH, wave(3, after))}]}])

    assert result(data, tmp_path)[1] == expected


def test_a_missing_refinement_limits_the_statement(tmp_path: Path) -> None:
    report, issues, warnings = result(comparison(0.0, 0.01, refined=[]), tmp_path)

    assert issues == set() and warnings == {"not-refined"}
    assert report["supported_statement"].endswith("at the time step and grid it was trained with.")


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["cases"][0].pop("own"),
        lambda d: d["cases"][0]["model"].pop(),
        lambda d: d["cases"][0].update(reference=[1.0] * 64),
        lambda d: d["cases"][0]["model"].__setitem__(0, math.inf),
        lambda d: d["refined"][0]["cases"][0].update(name="b"),
        lambda d: d.update(claim="both"),
        lambda d: d["cases"].append({**d["cases"][0], "name": "b", "other": [0.0] * 64}),
    ],
)
def test_unusable_files_exit_with_2(change: Any, tmp_path: Path) -> None:
    data = comparison(0.0, 0.01)
    change(data)
    code, report, _ = audit(NAME, data, tmp_path)

    assert code == 2 and report["error"]


def test_documented_example(tmp_path: Path) -> None:
    report, issues, warnings = result(documented_example(NAME), tmp_path)

    assert issues == set() and warnings == set()
    text = (SKILLS / NAME / "references" / CHECKERS[NAME][1]).read_text(encoding="utf-8")
    warned = set(re.findall(r"^\| `([a-z-]+)`\s*\| warning", text, re.M))
    assert warned == {"second-scheme-is-wrong", "not-refined"}
    assert json.dumps(report)
