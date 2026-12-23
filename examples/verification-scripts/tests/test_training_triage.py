"""Run the scripts of diagnose-training-collapse and check their reports."""

from __future__ import annotations

import copy
import json
import math
import re
from pathlib import Path
from typing import Any

import pytest

from support import SKILLS, documented_codes, planted_and_registered, run, source_codes

SKILL = SKILLS / "diagnose-training-collapse"
TRIAGE, REFERENCE, FORMAT = SKILL / "scripts" / "triage.py", SKILL / "scripts" / "reference_case.py", SKILL / "references" / "measurements.md"
STEPS = list(range(0, 2001, 100))
POINTS = [(i + 0.5) / 128 for i in range(128)]


@pytest.fixture(scope="module")
def reference() -> tuple[int, dict[str, Any]]:
    return run(REFERENCE)


def waves(slow: float, fast: float) -> list[float]:
    return [slow * math.sin(2 * math.pi * x) + fast * math.sin(16 * math.pi * x) for x in POINTS]


@pytest.fixture
def healthy() -> dict[str, Any]:
    """A training that worked: nothing should be found."""
    decay = [max(math.exp(-s / 150), 1e-4) for s in STEPS]
    return {
        "equation_check": {"residual": 1e-6, "largest_term": 1.0},
        "history": {"step": STEPS, "terms": {
            "equation": {"loss": decay, "gradient_norm": [2 * v for v in decay]},
            "left": {"loss": decay, "gradient_norm": decay},
            "right": {"loss": decay, "gradient_norm": decay},
        }},
        "conditions": {"left": {"mismatch": 0.001, "scale": 1.0}, "right": {"mismatch": 0.001, "scale": 1.0}},
        "residual": {"largest_term": 1.0, "training_points": 0.01, "fresh_points": 0.011,
                     "lines": [{"axis": "time", "start": waves(1, 1), "end": waves(0.01, 0.01)}], "in_time": [0.01] * 20},
    }


def failed(data: dict[str, Any]) -> dict[str, Any]:
    """The same training with a residual as large as the terms of the equation, evenly spread."""
    data["residual"] |= {"training_points": 0.7, "fresh_points": 0.7, "in_time": [0.7] * 20}
    data["residual"]["lines"][0]["end"] = waves(0.6, 0.6)
    return data


def diagnose(data: dict[str, Any], tmp_path: Path) -> tuple[int, dict[str, Any], list[str], set[str]]:
    path = tmp_path / "measurements.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    code, report = run(TRIAGE, str(path))
    return code, report, [i["code"] for i in report.get("issues", [])], {w["code"] for w in report.get("warnings", [])}


def test_reference_case_names_every_cause(reference: tuple[int, dict[str, Any]]) -> None:
    code, report = reference

    assert code == 0 and report["passed"] is True
    assert all(check["passed"] for check in report["checks"])
    assert all(mutation["detected"] for mutation in report["mutations"])


def test_every_planted_mistake_has_a_mutation_case(reference: tuple[int, dict[str, Any]]) -> None:
    planted, registered = planted_and_registered(SKILL.name, reference[1])

    assert planted == registered


def test_documented_numbers_match_the_reference_case(reference: tuple[int, dict[str, Any]]) -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    left = next(c for c in reference[1]["checks"] if c["name"] == "gradient-norms-tell-early-only")["starved"]["left"]

    assert "seven networks fail for seven known reasons" in text and len(reference[1]["mutations"]) == 7
    assert "missed by 389% of the solution's range" in text and round(100 * left["mismatch"]) == 389
    assert "differ by a factor of 2" in text and round(left["gradient_ratio_at_end"]) == 2


def test_a_training_that_worked_has_no_finding(healthy: dict[str, Any], tmp_path: Path) -> None:
    code, report, issues, warnings = diagnose(healthy, tmp_path)

    assert (code, issues, warnings) == (0, [], set())
    assert report["next"]["cause"] is None and "audit-residual-claim" in report["next"]["change"]


def test_a_large_residual_without_a_cause_is_not_passed(healthy: dict[str, Any], tmp_path: Path) -> None:
    code, _, issues, _ = diagnose(failed(healthy), tmp_path)

    assert (code, issues) == (1, ["unexplained"])


def test_a_wrong_equation_comes_first(healthy: dict[str, Any], tmp_path: Path) -> None:
    data = failed(healthy)
    data["residual"]["training_points"] = 0.01
    data["equation_check"]["residual"] = 0.5

    assert diagnose(data, tmp_path)[2] == ["equation-wrong", "too-few-points"]


def test_an_unchecked_equation_is_reported(healthy: dict[str, Any], tmp_path: Path) -> None:
    del healthy["equation_check"]

    assert diagnose(healthy, tmp_path)[3] == {"not-measured"}


def test_values_that_are_not_finite(healthy: dict[str, Any], tmp_path: Path) -> None:
    healthy["history"]["terms"]["equation"]["loss"][-1] = math.nan

    assert diagnose(healthy, tmp_path)[2] == ["not-finite"]


@pytest.mark.parametrize(
    ("at_start", "soon_after", "expected"),
    [
        (100, 50, "condition-starved"),
        (100, 0.5, "unexplained"),  # recovers within a few steps, as in convection
        (0.5, 100, "unexplained"),
        (5, 5, "unexplained"),
    ],
)
def test_a_condition_is_starved_only_if_the_ratio_stays_large(at_start: float, soon_after: float, expected: str, healthy: dict[str, Any], tmp_path: Path) -> None:
    healthy["conditions"]["left"]["mismatch"] = 0.3
    history = healthy["history"]["terms"]
    ratios = [at_start] + [soon_after if s <= 500 else 2.0 for s in STEPS[1:]]
    history["left"]["gradient_norm"] = [e / r for e, r in zip(history["equation"]["gradient_norm"], ratios)]

    assert diagnose(healthy, tmp_path)[2] == [expected]


def test_the_condition_missed_most_decides(healthy: dict[str, Any], tmp_path: Path) -> None:
    healthy["conditions"] = {"left": {"mismatch": 0.05, "scale": 1.0}, "right": {"mismatch": 0.3, "scale": 1.0}}
    history = healthy["history"]["terms"]
    history["left"]["gradient_norm"] = [v / 100 for v in history["equation"]["gradient_norm"]]

    assert diagnose(healthy, tmp_path)[2] == ["unexplained"]


def test_gradient_norms_from_late_in_the_training_do_not_count(healthy: dict[str, Any], tmp_path: Path) -> None:
    healthy["conditions"]["left"]["mismatch"] = 0.3
    history = healthy["history"]
    history["step"] = [s + 500 for s in STEPS]
    history["terms"]["left"]["gradient_norm"] = [v / 100 for v in history["terms"]["equation"]["gradient_norm"]]
    _, _, issues, warnings = diagnose(healthy, tmp_path)

    assert "condition-starved" not in issues and warnings == {"start-not-logged"}


def test_residual_at_early_times(healthy: dict[str, Any], tmp_path: Path) -> None:
    data = failed(healthy)
    data["residual"]["in_time"] = [2.0, 2.0] + [0.1] * 18
    assert diagnose(data, tmp_path)[2] == ["early-times-unsolved"]

    del data["residual"]["in_time"]
    assert diagnose(data, tmp_path)[3] == {"not-measured"}


@pytest.mark.parametrize(
    ("start", "slow", "fast", "expected"),
    [
        ((1, 1), 0.02, 1.0, "high-frequencies-missing"),
        ((0.2, 1), 0.02, 1.0, "high-frequencies-missing"),  # the fast part outweighs the slow one from the start
        ((1, 0.1), 0.02, 1.0, "unexplained"),  # too weak at the start to be the reason
        ((1, 1), 0.5, 1.0, "unexplained"),
        ((1, 1), 1.0, 0.02, "unexplained"),
        ((1, 1), 0.5, 0.5, "unexplained"),
    ],
)
def test_frequencies(start: tuple[float, float], slow: float, fast: float, expected: str, healthy: dict[str, Any], tmp_path: Path) -> None:
    data = failed(healthy)
    data["residual"]["lines"][0] |= {"start": waves(*start), "end": waves(slow * start[0], fast * start[1])}

    _, report, issues, _ = diagnose(data, tmp_path)

    assert issues == [expected]
    left = report["measured"]["left_per_band"]["time"]
    assert left["1-1 cycles"] == pytest.approx(slow, rel=0.01) and left["8-15 cycles"] == pytest.approx(fast, rel=0.01)


def test_a_loss_that_still_falls(healthy: dict[str, Any], tmp_path: Path) -> None:
    data = failed(healthy)
    loss = [1 / (1 + s / 100) for s in STEPS]
    for term in data["history"]["terms"].values():
        term["loss"] = loss

    assert diagnose(data, tmp_path)[2] == ["still-learning"]


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["history"]["terms"]["left"]["loss"].pop(),
        lambda d: d["history"]["terms"].pop("left"),
        lambda d: d["residual"].pop("fresh_points"),
        lambda d: d["residual"].update(largest_term=0),
        lambda d: d["residual"]["lines"][0]["end"].pop(),
        lambda d: d["residual"].update(in_time=[1.0] * 5),
        lambda d: d["history"].update(step=[0] * 20 + [2000]),
    ],
)
def test_incomplete_files_are_refused(change: Any, healthy: dict[str, Any], tmp_path: Path) -> None:
    change(healthy)
    code, report, *_ = diagnose(healthy, tmp_path)

    assert code == 2 and report["error"]


def keys(value: Any) -> set[str]:
    if not isinstance(value, dict):
        return keys(value[0]) if isinstance(value, list) and value else set()
    return set(value) | {k for v in value.values() for k in keys(v)}


def test_the_documented_file_has_the_fields_of_a_real_one(tmp_path: Path) -> None:
    _, example = run(REFERENCE, "--example", "boundary-loss-outweighed")
    text = FORMAT.read_text(encoding="utf-8")
    block = re.search(r"```jsonc\n(.*?)```", text, re.S)
    assert block
    documented = json.loads(re.sub(r",(\s*[}\]])", r"\1", block.group(1)))

    assert keys(example) - {"right"} == keys(documented) - {"in_time"}
    code, report, *_ = diagnose(copy.deepcopy(example), tmp_path)
    assert code == 1 and report["next"]["cause"] == "condition-starved"
    history = example["history"]
    for i, step in enumerate(documented["history"]["step"]):
        for name, term in documented["history"]["terms"].items():
            for key, values in term.items():
                assert values[i] == pytest.approx(history["terms"][name][key][history["step"].index(step)], rel=0.05)


def test_every_code_is_documented() -> None:
    assert source_codes(TRIAGE) == documented_codes(FORMAT)
    issues = {c for c in source_codes(TRIAGE)} - {"not-measured", "start-not-logged"}
    assert issues == set(re.findall(r"^\| `([a-z-]+)`", (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.M))


def snippet(language: str) -> dict[str, Any]:
    pytest.importorskip(language)
    block = next(b for b in re.findall(r"```python\n(.*?)```", FORMAT.read_text(encoding="utf-8"), re.S) if f"import {language}" in b)
    names: dict[str, Any] = {}
    exec(block, names)
    return names


def test_pytorch_logging() -> None:
    code = snippet("torch")
    import torch

    model = torch.nn.Linear(2, 1)
    x = torch.tensor([[1.0, 2.0]])
    norms = code["gradient_norms"]({"one": model(x).sum(), "ten": 10 * model(x).sum(), "bias only": 3 * model.bias.sum()}, model)
    assert norms == pytest.approx({"one": math.sqrt(6), "ten": 10 * math.sqrt(6), "bias only": 3.0})

    def slope(points: Any) -> Any:
        return torch.autograd.grad((points[:, :1] ** 2).sum(), points, create_graph=True)[0][:, :1]

    values = code["along_line"](slope, torch.tensor([0.0, 0.5]), torch.tensor([4.0, 0.5]), count=4)
    assert values == pytest.approx([1.0, 3.0, 5.0, 7.0])


def test_jax_logging() -> None:
    code = snippet("jax")
    import jax.numpy as jnp

    params = {"weight": jnp.array([1.0, 2.0]), "bias": jnp.array(0.5)}
    x = jnp.array([1.0, 2.0])
    norms = code["gradient_norms"]({"one": lambda p: p["weight"] @ x + p["bias"], "ten": lambda p: 10 * (p["weight"] @ x + p["bias"])}, params)
    assert norms == pytest.approx({"one": math.sqrt(6), "ten": 10 * math.sqrt(6)}, rel=1e-5)

    values = code["along_line"](lambda points: 2 * points[:, :1], jnp.array([0.0, 0.5]), jnp.array([4.0, 0.5]), count=4)
    assert values == pytest.approx([1.0, 3.0, 5.0, 7.0])
