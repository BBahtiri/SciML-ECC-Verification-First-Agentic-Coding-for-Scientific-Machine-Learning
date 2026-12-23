"""Run the scripts of design-path-dependent-splits and check their reports."""

from __future__ import annotations

import copy
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from support import SKILLS, documented_codes, planted_and_registered, run, source_codes

SKILL = SKILLS / "design-path-dependent-splits"
CHECKER, FORMAT = SKILL / "scripts" / "check_splits.py", SKILL / "references" / "splits-format.md"


@pytest.fixture(scope="module")
def reference() -> tuple[int, dict[str, Any]]:
    return run(SKILL / "scripts" / "reference_case.py")


@pytest.fixture
def example() -> dict[str, Any]:
    block = re.search(r"```json\n(.*?)```", FORMAT.read_text(encoding="utf-8"), re.S)
    assert block
    return json.loads(block.group(1))


def audit(data: dict[str, Any], tmp_path: Path, *args: str) -> tuple[int, dict[str, Any], set[str], set[str]]:
    path = tmp_path / "splits.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    code, report = run(CHECKER, str(path), *args)
    return code, report, {i["code"] for i in report.get("issues", [])}, {w["code"] for w in report.get("warnings", [])}


def waves(frequencies: list[float], splits: list[str], steps: int = 60) -> list[dict[str, Any]]:
    """One group per frequency; the input is a sine wave and the frequency."""
    return [{"id": f"{g}-{k}", "group": f"g{g}", "time": 0.5 * k, "split": split, "input": [math.sin(f * 0.5 * k), f]}
            for g, (f, split) in enumerate(zip(frequencies, splits)) for k in range(steps)]


def forecast(gap: int, period: float = 24.0) -> dict[str, Any]:
    """Two sine waves cut in time; the autocorrelation falls below 1/e after about a fifth of a period."""
    samples = []
    for group, phase in (("a", 0.0), ("b", 1.0)):
        for k in range(120):
            split = "train" if k < 72 else "validation" if 72 + gap <= k < 84 + gap else "test" if k >= 84 + 2 * gap else None
            if split:
                samples.append({"id": f"{group}{k}", "group": group, "time": k, "split": split, "input": [math.sin(2 * math.pi * k / period + phase)]})
    return {"strategy": "by-time", "samples": samples}


def test_reference_case_passes_and_catches_every_mistake(reference: tuple[int, dict[str, Any]]) -> None:
    code, report = reference

    assert code == 0 and report["passed"] is True
    assert all(check["passed"] for check in report["checks"])
    assert all(mutation["detected"] for mutation in report["mutations"])


def test_every_planted_mistake_has_a_mutation_case(reference: tuple[int, dict[str, Any]]) -> None:
    planted, registered = planted_and_registered(SKILL.name, reference[1])

    assert planted == registered


def test_documented_numbers_match_the_reference_case(reference: tuple[int, dict[str, Any]]) -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    scores = next(c for c in reference[1]["checks"] if c["name"] == "random-snapshots-flatter-the-surrogate")

    assert "0.78 on random snapshots and 0.55 on specimens" in text
    assert scores["random_snapshots"]["r2"] == pytest.approx(0.78, abs=0.005)
    assert scores["unseen_specimens"]["r2"] == pytest.approx(0.55, abs=0.005)
    assert "one fold of six specimens scores 0.35 and another 0.70" in text
    assert scores["unseen_specimens"]["worst_fold"] == pytest.approx(0.35, abs=0.005)
    assert scores["unseen_specimens"]["best_fold"] == pytest.approx(0.70, abs=0.005)


def test_false_alarms_and_misses_on_twelve_data_sets(monkeypatch: pytest.MonkeyPatch) -> None:
    """The error rates that references/splits-format.md states."""
    monkeypatch.syspath_prepend(str(SKILL / "scripts"))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    import check_splits
    import reference_case

    found: dict[str, list[set[str]]] = {"honest": [], "0.002": [], "0.02": []}
    for seed in range(12):
        rng, noise = random.Random(1000 + seed), random.Random(seed)
        order = list(range(30))
        noise.shuffle(order)
        split = {i: "test" if k < 6 else "validation" if k < 10 else "train" for k, i in enumerate(order)}
        specimens = {i: [{**s, "split": split[i]} for s in reference_case.specimen(i, rng)] for i in range(30)}
        samples = [s for part in specimens.values() for s in part]
        original = specimens[order[-1]]
        for name in found:
            extra = [] if name == "honest" else [
                {**s, "id": f"copy {s['id']}", "group": "copy", "split": "test", "input": [v * (1 + noise.gauss(0, float(name))) for v in s["input"]]}
                for s in original]
            report = check_splits.check({"strategy": "by-group", "samples": samples + extra})
            found[name].append({m["code"] for m in report["issues"] + report["warnings"]} - {"scaler-not-given"})

    assert found["honest"] == [set()] * 12
    assert found["0.002"] == [{"near-duplicates"}] * 12
    assert found["0.02"] == [{"close-to-training"}] * 12


def test_documented_example_passes_and_its_hash_is_stable(example: dict[str, Any], tmp_path: Path) -> None:
    code, report, issues, warnings = audit(example, tmp_path)
    assert (code, issues, warnings) == (0, set(), set())

    example["samples"].reverse()
    assert audit(example, tmp_path, "--expect-hash", report["membership_sha256"])[0] == 0
    example["samples"][0]["split"] = "validation"
    assert "membership-changed" in audit(example, tmp_path, "--expect-hash", report["membership_sha256"])[2]


def test_group_in_two_splits(example: dict[str, Any], tmp_path: Path) -> None:
    example["samples"][1]["split"] = "test"

    code, _, issues, _ = audit(example, tmp_path)

    assert code == 1 and "group-crosses-splits" in issues


def test_scaler_is_traced_to_the_data_it_came_from(example: dict[str, Any], tmp_path: Path) -> None:
    example["samples"][-1]["input"] = [0.008, 45.0]
    assert audit(example, tmp_path)[2] == set()

    example["scaler"]["width"] = [0.008, 40.0]
    assert audit(example, tmp_path)[2] == {"scaler-fitted-on-test-data"}
    example["scaler"]["width"] = [0.005, 40.0]
    assert audit(example, tmp_path)[2] == {"scaler-unexplained"}
    del example["scaler"]
    assert audit(example, tmp_path)[2:] == (set(), {"scaler-not-given"})


def test_standard_scaler_uses_the_population_deviation(example: dict[str, Any], tmp_path: Path) -> None:
    example["scaler"] = {"kind": "standard", "offset": [0.0015, 40.0], "width": [math.sqrt(2.75e-6), 20.0]}

    assert audit(example, tmp_path)[0] == 0


def test_windows_of_one_trajectory(tmp_path: Path) -> None:
    samples = waves([0.31, 0.47, 0.73, 1.03], ["train", "train", "train", "test"])
    data = {"strategy": "by-group", "samples": samples}
    assert audit(data, tmp_path)[2] == set()

    windows = copy.deepcopy(data)
    for s in windows["samples"]:
        if s["group"] == "g2" and s["time"] >= 15:
            s.update(group="g2 later", split="test")
    assert audit(windows, tmp_path)[2] == {"continues-training-group"}

    overlapping = copy.deepcopy(data)
    overlapping["samples"] += [{**s, "id": f"w{s['id']}", "group": "g1 window", "split": "test"} for s in samples if s["group"] == "g1" and 10 <= s["time"] < 20]
    assert "continues-training-group" in audit(overlapping, tmp_path)[2]


def test_gap_is_measured_against_the_memory_of_the_data(tmp_path: Path) -> None:
    assert audit(forecast(gap=8), tmp_path)[2] == set()
    assert audit(forecast(gap=1), tmp_path)[2] == {"gap-too-short"}
    assert audit(forecast(gap=1) | {"gap": 1.5}, tmp_path)[2] == set()
    assert audit(forecast(gap=8) | {"gap": 20}, tmp_path)[2] == {"gap-too-short"}


def test_time_order_is_checked(tmp_path: Path) -> None:
    data = forecast(gap=8)
    swap = {"train": "test", "test": "train", "validation": "validation"}
    for s in data["samples"]:
        s["split"] = swap[s["split"]]

    assert "times-interleaved" in audit(data, tmp_path)[2]


def test_warnings_for_what_could_not_be_tested(tmp_path: Path) -> None:
    one_group = {"strategy": "by-group", "samples": waves([0.3, 0.9], ["train", "test"])}
    assert audit(one_group, tmp_path)[3] == {"near-duplicates-not-tested", "no-validation-set", "scaler-not-given"}

    constant = forecast(gap=8)
    for s in constant["samples"]:
        s["input"] = [1.0]
    assert "gap-not-tested" in audit(constant, tmp_path)[3]


def test_repeated_id(example: dict[str, Any], tmp_path: Path) -> None:
    example["samples"][1]["id"] = "a0"

    assert audit(example, tmp_path)[2] == {"duplicate-id"}


@pytest.mark.parametrize("change", [{"strategy": "random"}, {"samples": []}, {"samples": [{"id": "a"}]}])
def test_bad_input_is_a_usage_error(change: dict[str, Any], example: dict[str, Any], tmp_path: Path) -> None:
    code, report, *_ = audit(example | change, tmp_path)

    assert code == 2 and "error" in report


def test_every_code_is_documented() -> None:
    assert source_codes(CHECKER) == documented_codes(FORMAT)
