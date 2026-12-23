"""Run check_fine_tuning.py on made-up studies, and compare the documents with the reference case."""

from __future__ import annotations

import copy
import itertools
import math
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from test_claim_audits import SKILLS, audit, documented_example, run

NAME = "audit-fine-tuning"
sys.path.insert(0, str(SKILLS / NAME / "scripts"))

from check_fine_tuning import chance  # noqa: E402

NAMES = ("ring", "rod", "hot rod")


def runs(*errors: float, **cases: float) -> list[dict[str, float]]:
    """One run per error, the same for all cases unless a case has its own factor."""
    return [{name: e * cases.get(name.replace(" ", "_"), 1.0) for name in NAMES} for e in errors]


def study(**changes: Any) -> dict[str, Any]:
    """Fine-tuning is 4 times better than each other model, and walls and high conductivity are new."""
    covers = {"equation": "heat", "boundary": ["periodic"], "field": "temperature", "time_step": 1, "horizon": 5, "cells": 32, "conductivity": {"min": 0.1, "max": 0.4}}
    budget = {"samples": 6, "steps": 100, "settings_tried": 2}
    data = {
        "dataset": "rods",
        "pretraining": {"datasets": ["rings"], "covers": covers},
        "target": covers | {"boundary": ["periodic", "wall"], "conductivity": {"min": 0.1, "max": 0.6}},
        "cases": [{"name": "ring", "boundary": "periodic", "conductivity": 0.1}, {"name": "rod", "boundary": "wall", "conductivity": 0.3},
                  {"name": "hot rod", "boundary": "wall", "conductivity": 0.6}],
        "models": {"fine_tuned": {**budget, "runs": runs(0.01, 0.011, 0.012)}, "from_scratch": {**budget, "runs": runs(0.04, 0.044, 0.05)},
                   "small": {**budget, "runs": runs(0.045, 0.044, 0.041)}, "persistence": {"runs": runs(0.3)}},
    }
    return copy.deepcopy(data) | changes


def result(data: dict[str, Any], tmp_path: Path) -> tuple[dict[str, Any], set[str]]:
    code, report, issues = audit(NAME, data, tmp_path)
    assert code == (1 if issues else 0), report
    return report, issues


@pytest.fixture(scope="module")
def reference() -> dict[str, Any]:
    return run(SKILLS / NAME / "scripts" / "reference_case.py")[1]


def test_documented_numbers_match_the_reference_case(reference: dict[str, Any]) -> None:
    text = (SKILLS / NAME / "SKILL.md").read_text(encoding="utf-8")
    checks = {c["name"]: c for c in reference["checks"]}
    hidden, steps = checks["the-average-hides-the-rods"], checks["the-gain-is-gone-with-equal-steps"]

    assert f"average error of {hidden['average']['fine_tuned']:.2%}, and a small model has {hidden['average']['small']:.1%}" in text
    assert f"{hidden['rods']['fine_tuned']:.1%} against {hidden['rods']['its_error']:.1%}" in text
    assert hidden["rods"]["cases"] == 2 and "On the two test cases with walls" in text
    assert f"look {steps['scratch_stopped_early']:.0f} times better. With equal steps, {steps['equal_steps']:.1f} times are left" in text


def test_a_good_study_passes(tmp_path: Path) -> None:
    report, issues = result(study(), tmp_path)

    assert issues == set()
    assert report["outside_pretraining"] == ["boundary wall", "conductivity up to 0.6"]
    assert report["times_better_than"] == pytest.approx({"from_scratch": 4.0, "small": 4.0, "persistence": 0.3 / 0.011})
    assert report["chance"] == pytest.approx({"from_scratch": 0.05, "small": 0.05})
    assert "4.0 times better than the same network" in report["supported_statement"]
    assert report["supported_statement"].endswith("outside the pretraining data for boundary wall; conductivity up to 0.6.")


def test_a_plan_needs_no_models(tmp_path: Path) -> None:
    data = study(stage="plan")
    del data["models"]
    report, issues = result(data, tmp_path)
    assert issues == set() and report["outside_pretraining"] == ["boundary wall", "conductivity up to 0.6"]
    assert report["supported_statement"].startswith("The plan can start.")

    data["cases"].pop()
    report, issues = result(data, tmp_path)
    assert issues == {"target-not-tested"} and "conductivity up to 0.6 (not in the pretraining data either)" in report["issues"][0]["message"]


# Coverage


@pytest.mark.parametrize(
    ("conductivity", "outside", "tested"),
    [
        ({"min": 0.1, "max": 0.6}, [], True),
        ({"min": 0.2, "max": 0.6}, ["conductivity down to 0.1"], True),
        (0.3, ["conductivity up to 0.6", "conductivity down to 0.1"], True),
        (None, ["conductivity up to 0.6", "conductivity down to 0.1"], True),
        ([], ["conductivity up to 0.6", "conductivity down to 0.1"], True),
    ],
)
def test_ranges(conductivity: Any, outside: list[str], tested: bool, tmp_path: Path) -> None:
    data = study()
    data["pretraining"]["covers"]["conductivity"] = conductivity
    report, issues = result(data, tmp_path)

    assert issues == set() and report["outside_pretraining"] == ["boundary wall", *outside]


@pytest.mark.parametrize(("highest", "lowest", "expected"), [(0.56, 0.14, set()), (0.54, 0.1, {"target-not-tested"}), (0.6, 0.16, {"target-not-tested"})])
def test_both_ends_of_a_range_need_a_case(highest: float, lowest: float, expected: set[str], tmp_path: Path) -> None:
    data = study()
    data["cases"][0]["conductivity"], data["cases"][2]["conductivity"] = lowest, highest

    assert result(data, tmp_path)[1] == expected


def test_a_name_that_pretraining_covers_needs_a_case_too(tmp_path: Path) -> None:
    data = study()
    data["target"]["boundary"].append("periodic in x")
    data["pretraining"]["covers"]["boundary"].append("periodic in x")
    report, issues = result(data, tmp_path)

    assert issues == {"target-not-tested"} and report["issues"][0]["message"] == "no test case for boundary periodic in x"


def test_coverage_that_is_not_stated(tmp_path: Path) -> None:
    data = study()
    del data["pretraining"]["covers"]["field"]
    report, issues = result(data, tmp_path)

    assert issues == {"coverage-not-stated"} and "field" in report["issues"][0]["message"]


def test_a_model_without_named_pretraining_datasets(tmp_path: Path) -> None:
    data = study()
    data["pretraining"]["datasets"] = []

    assert result(data, tmp_path)[1] == {"coverage-not-stated"}


def test_a_steady_problem_has_no_time_step(tmp_path: Path) -> None:
    data = study()
    for key in ("time_step", "horizon"):
        del data["target"][key]
    assert audit(NAME, data, tmp_path)[0] == 2
    assert result(data | {"steady": True}, tmp_path)[1] == set()


# Test data that the model has seen


def test_seen_cases_are_left_out(tmp_path: Path) -> None:
    data = study()
    data["cases"].append({"name": "known", "boundary": "wall", "conductivity": 0.3, "dataset": " Rings"})
    for model in data["models"].values():
        for errors in model["runs"]:
            errors["known"] = 1e-6
    report, issues = result(data, tmp_path)

    assert issues == {"test-data-in-pretraining"} and "1 of 4 cases" in report["issues"][0]["message"]
    assert report["error"]["fine_tuned"] == pytest.approx(0.011)


def test_nothing_is_compared_when_all_cases_were_seen(tmp_path: Path) -> None:
    report, issues = result(study(dataset="rings"), tmp_path)

    assert issues == {"test-data-in-pretraining", "target-not-tested"} and "error" not in report


# Baselines


@pytest.mark.parametrize("name", ["from_scratch", "small", "persistence"])
def test_every_baseline_is_needed(name: str, tmp_path: Path) -> None:
    data = study()
    del data["models"][name]

    assert result(data, tmp_path)[1] == {"baseline-missing"}


@pytest.mark.parametrize("name", ["from_scratch", "small"])
@pytest.mark.parametrize("key", ["samples", "steps", "settings_tried"])
def test_a_baseline_may_get_more_but_not_less(name: str, key: str, tmp_path: Path) -> None:
    data = study()
    data["models"][name][key] += 1
    assert result(data, tmp_path)[1] == set()
    data["models"][name][key] -= 2
    assert result(data, tmp_path)[1] == {"baseline-had-less-budget"}


@pytest.mark.parametrize(("worst", "expected"), [(0.29, set()), (0.3, {"worse-than-persistence"})])
def test_every_run_has_to_beat_persistence(worst: float, expected: set[str], tmp_path: Path) -> None:
    data = study()
    data["models"]["fine_tuned"]["runs"] = runs(0.01, 0.0101, 0.0102, 0.0103, 0.0104, worst)
    for name in ("from_scratch", "small"):
        data["models"][name]["runs"] = runs(0.04, 0.041, 0.042, 0.043, 0.044, 0.045)

    assert result(data, tmp_path)[1] == expected


@pytest.mark.parametrize(("name", "code"), [("from_scratch", "no-gain-from-pretraining"), ("small", "small-model-as-good")])
@pytest.mark.parametrize(
    ("errors", "expected"),
    [
        ((0.0121, 0.013, 0.014), None),
        ((0.0119, 0.013, 0.014), "overlap"),
        ((0.005, 0.0111, 0.0112), "overlap"),  # better in the median, but one run of the other model is the best of all
        ((0.009, 0.0099, 0.02), "error"),
        ((0.02, 0.021), "3 of each"),
        ((0.002, 0.0021), "error"),
    ],
)
def test_the_runs_decide(name: str, code: str, errors: tuple[float, ...], expected: str | None, tmp_path: Path) -> None:
    data = study()
    data["models"][name]["runs"] = runs(*errors)
    report, issues = result(data, tmp_path)
    messages = {i["code"]: i["message"] for i in report["issues"]}

    if expected is None:
        assert issues == set()
    elif expected == "3 of each":
        assert issues == {"too-few-runs"} and expected in messages["too-few-runs"]
    else:
        assert issues - {"gap-not-bridged"} == {code} and expected in messages[code]


def test_the_same_run_twice_is_no_repetition(tmp_path: Path) -> None:
    data = study()
    data["models"]["from_scratch"]["runs"] = runs(0.04, 0.05, 0.04)

    assert result(data, tmp_path)[1] == {"repeated-run"}


@pytest.mark.parametrize(("ours", "theirs"), list(itertools.product((1, 2, 3, 4), (1, 3, 5))))
def test_chance_counts_all_orders_of_the_runs(ours: int, theirs: int) -> None:
    places = range(ours + theirs)
    lost = lambda mine: sum(a > b for a in mine for b in places if b not in mine)  # noqa: E731
    everything = [lost(mine) for mine in itertools.combinations(places, ours)]

    for mine in itertools.combinations(places, ours):
        expected = sum(other <= lost(mine) for other in everything) / len(everything)
        assert chance([float(v) for v in mine], [float(v) for v in places if v not in mine]) == pytest.approx(expected)


def test_a_tie_counts_against_the_fine_tuned_model() -> None:
    assert chance([1.0, 1.0, 1.0], [1.0, 1.0, 1.0]) == 1.0


# Where the average misleads


@pytest.mark.parametrize(("rods", "expected"), [(3.0, set()), (4.5, {"gap-not-bridged"})])
def test_a_good_average_can_hide_the_new_part(rods: float, expected: set[str], tmp_path: Path) -> None:
    data = study()
    data["models"]["fine_tuned"]["runs"] = runs(0.01, 0.011, 0.012, ring=0.01, rod=rods, hot_rod=rods)
    report, issues = result(data, tmp_path)

    assert issues == expected and report["times_better_than"]["small"] > 4
    assert report["gaps"]["boundary wall"] == {"cases": 2, "fine_tuned": pytest.approx(0.011 * rods), "best_baseline": "the same network trained from scratch", "its_error": pytest.approx(0.044)}
    assert report["gaps"]["conductivity up to 0.6"]["cases"] == 1


@pytest.mark.parametrize(
    ("covered", "part", "bad", "expected"),
    [
        ({"min": 0.1, "max": 0.4}, "conductivity up to 0.6", "hot_rod", 1),
        ({"min": 0.1, "max": 0.3}, "conductivity up to 0.6", "hot_rod", 1),  # the rod lies on the edge and is covered
        ({"min": 0.3, "max": 0.6}, "conductivity down to 0.1", "ring", 1),
        ({"min": 0.4, "max": 0.6}, "conductivity down to 0.1", "ring", 2),
    ],
)
def test_each_end_of_a_range_is_judged_on_the_cases_beyond_the_pretraining(covered: dict[str, float], part: str, bad: str, expected: int, tmp_path: Path) -> None:
    data = study()
    data["pretraining"]["covers"] |= {"conductivity": covered, "boundary": ["periodic", "wall"]}
    data["models"]["fine_tuned"]["runs"] = runs(0.003, 0.0031, 0.0032, **{bad: 30.0})
    report, issues = result(data, tmp_path)

    assert list(report["gaps"]) == [part] and report["gaps"][part]["cases"] == expected
    assert issues == ({"gap-not-bridged"} if expected == 1 else set())


def test_a_part_with_all_cases_is_not_judged_twice(tmp_path: Path) -> None:
    data = study()
    data["target"]["boundary"] = "wall"
    data["cases"][0]["boundary"] = "wall"
    data["models"]["small"]["runs"] = runs(0.002, 0.003, 0.004)
    report, issues = result(data, tmp_path)

    assert issues == {"small-model-as-good", "gap-not-bridged"} and list(report["gaps"]) == ["conductivity up to 0.6"]


def test_persistence_can_be_the_best_model_in_the_new_part(tmp_path: Path) -> None:
    data = study()
    data["models"]["persistence"]["runs"] = runs(0.3, hot_rod=0.03)
    report, issues = result(data, tmp_path)

    assert issues == {"gap-not-bridged"} and report["gaps"]["conductivity up to 0.6"]["best_baseline"] == "persistence"


def test_the_error_is_a_geometric_mean_and_a_median(tmp_path: Path) -> None:
    data = study()
    data["models"]["fine_tuned"]["runs"] = [{"ring": 1e-4, "rod": 1e-2, "hot rod": 1e-3}, *runs(1e-5, 0.0099)]

    assert result(data, tmp_path)[0]["error"]["fine_tuned"] == pytest.approx(1e-3)


def test_exact_and_diverged_runs_are_possible(tmp_path: Path) -> None:
    data = study()
    data["models"]["from_scratch"]["runs"] = runs(math.inf, 0.04, 0.05)
    data["models"]["fine_tuned"]["runs"] = runs(0.0, 0.01, 0.011)
    report, issues = result(data, tmp_path)

    assert issues == set() and report["error"]["from_scratch"] == pytest.approx(0.05)


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(stage="draft"),
        lambda d: d["target"].pop("boundary"),
        lambda d: d["target"].update(field=None),
        lambda d: d["target"].update(cells=[32, 64]),
        lambda d: d["target"].update(conductivity={"min": 0.6, "max": 0.1}),
        lambda d: d["pretraining"].pop("datasets"),
        lambda d: d.pop("dataset"),
        lambda d: d["cases"][0].pop("boundary"),
        lambda d: d["cases"][0].update(boundary="open"),
        lambda d: d["cases"][0].update(conductivity=0.7),
        lambda d: d["cases"][0].update(name="rod"),
        lambda d: d.update(cases=[]),
        lambda d: d["models"].pop("fine_tuned"),
        lambda d: d["models"]["small"].pop("steps"),
        lambda d: d["models"]["small"].update(runs=[]),
        lambda d: d["models"]["small"]["runs"][0].pop("ring"),
        lambda d: d["models"]["small"]["runs"][0].update(ring=-0.1),
        lambda d: d["models"]["small"]["runs"][0].update(ring=math.nan),
    ],
)
def test_unusable_files_exit_with_2(change: Any, tmp_path: Path) -> None:
    data = study()
    change(data)
    code, report, _ = audit(NAME, data, tmp_path)

    assert code == 2 and report["error"]


def test_documented_example(tmp_path: Path) -> None:
    report, issues = result(documented_example(NAME), tmp_path)

    assert issues == set() and report["outside_pretraining"] == ["boundary wall", "reynolds up to 2000"]
    text = (SKILLS / NAME / "references" / "study-format.md").read_text(encoding="utf-8")
    source = (SKILLS / NAME / "scripts" / "check_fine_tuning.py").read_text(encoding="utf-8")
    documented = set(re.findall(r"^\| `([a-z-]+)`", text.split("## Issues")[1], re.M))
    assert documented == set(re.findall(r'"([a-z]+(?:-[a-z]+)+)"', source))
