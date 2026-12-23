"""Run the scripts shipped with the claim audit skills and check their reports."""

from __future__ import annotations

import copy
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "assets" / "skills"
CHECKERS = {
    "audit-speedup-claim": ("check_speedup.py", "claim-format.md"),
    "audit-residual-claim": ("check_residual.py", "candidate-format.md"),
    "audit-rollout-stability": ("check_rollout.py", "rollout-format.md"),
    "audit-scheme-dependence": ("check_scheme.py", "comparison-format.md"),
    "audit-fine-tuning": ("check_fine_tuning.py", "study-format.md"),
}


def run(script: Path, *args: str) -> tuple[int, dict[str, Any]]:
    result = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        timeout=300,
        check=False,
    )
    assert result.stdout, result.stderr
    return result.returncode, json.loads(result.stdout)


def audit(skill: str, data: dict[str, Any], tmp_path: Path) -> tuple[int, dict[str, Any], set[str]]:
    path = tmp_path / "input.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    code, report = run(SKILLS / skill / "scripts" / CHECKERS[skill][0], str(path))
    return code, report, {i["code"] for i in report.get("issues", [])}


def documented_example(skill: str) -> dict[str, Any]:
    text = (SKILLS / skill / "references" / CHECKERS[skill][1]).read_text(encoding="utf-8")
    block = re.search(r"```json\n(.*?)```", text, re.S)
    assert block
    return json.loads(block.group(1))


# Reference cases


@pytest.fixture(scope="module", params=sorted(CHECKERS))
def reference(request: pytest.FixtureRequest) -> tuple[str, int, dict[str, Any]]:
    return (request.param, *run(SKILLS / request.param / "scripts" / "reference_case.py"))


def test_reference_case_passes_and_catches_every_mistake(reference: tuple[str, int, dict[str, Any]]) -> None:
    _, code, report = reference

    assert code == 0 and report["passed"] is True
    assert all(check["passed"] for check in report["checks"])
    assert all(mutation["detected"] for mutation in report["mutations"])


def test_every_planted_mistake_has_a_mutation_case(reference: tuple[str, int, dict[str, Any]]) -> None:
    skill, _, report = reference
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in (REPO / "evals" / "cases").glob("*.json")]
    with_fixture = {c["fixture"]["defect"] for c in cases if c.get("fixture", {}).get("skill") == skill}

    assert {m["name"] for m in report["mutations"]} == with_fixture


def test_documented_numbers_match_the_reference_cases() -> None:
    _, speed = run(SKILLS / "audit-speedup-claim" / "scripts" / "reference_case.py")
    _, residual = run(SKILLS / "audit-residual-claim" / "scripts" / "reference_case.py")
    _, rollout = run(SKILLS / "audit-rollout-stability" / "scripts" / "reference_case.py")
    errors = [c["error_rms"] for c in residual["candidates"].values()]
    stable = {m["name"]: m["stable_steps"] for m in rollout["mutations"]}

    assert round(speed["headline_speedup"]) == 827
    assert speed["supported"]["per-query"] == pytest.approx(2.2, abs=0.05)
    assert speed["break_even_queries"] == 93
    assert round(max(errors) / min(errors)) == 12
    assert len(residual["inverted_pairs"]) == 3
    # Rounding errors seed the blow-up, so the exact step may shift slightly.
    assert stable["trained-on-smooth-states-only"] == pytest.approx(176, abs=8)


# Speedup claims


def speedup_claim() -> dict[str, Any]:
    """A solver with error 1 / t against a surrogate that needs 0.01 s for an error of 0.1."""
    timing = lambda t: [t, t, t]  # noqa: E731
    return {
        "claim": {"speedup": 1000, "scope": "per-query"},
        "problem": {"space_dimension": 1, "transient": True, "smooth": True},
        "error_metric": "relative L2 error",
        "queries": 10,
        "surrogate": {"name": "S", "hardware": "cpu", "runs": [{"error": 0.1, "seconds": timing(0.01)}],
                      "data_seconds": 50, "training_seconds": 49.9, "tuning_seconds": 0},
        "baselines": [{"name": "B", "hardware": "cpu", "justification": "test",
                       "runs": [{"error": 1 / t, "seconds": timing(t)} for t in (4.0, 8.0, 16.0)]}],
    }


def test_speedup_is_interpolated_at_the_surrogate_error(tmp_path: Path) -> None:
    code, report, _ = audit("audit-speedup-claim", speedup_claim(), tmp_path)

    assert code == 0
    assert report["supported"]["per-query"] == pytest.approx(1000)
    assert report["break_even_queries"] == 10
    assert report["supported"]["amortised"] == pytest.approx(10 * 10 / (99.9 + 0.1))
    assert report["time_to_accuracy_exponent"]["observed"] == pytest.approx(1.0)


def test_solver_never_run_accurately_enough_supports_no_speedup(tmp_path: Path) -> None:
    claim = speedup_claim()
    claim["surrogate"]["runs"][0]["error"] = 0.01
    code, report, issues = audit("audit-speedup-claim", claim, tmp_path)

    assert code == 1 and "accuracy-not-matched" in issues
    assert report["supported"]["per-query"] is None


def test_a_faster_second_baseline_decides(tmp_path: Path) -> None:
    claim = speedup_claim()
    faster = copy.deepcopy(claim["baselines"][0])
    faster["name"] = "C"
    for entry in faster["runs"]:
        entry["seconds"] = [t / 10 for t in entry["seconds"]]
    claim["baselines"].append(faster)
    code, report, issues = audit("audit-speedup-claim", claim, tmp_path)

    assert code == 1 and issues == {"claim-too-high"}
    assert report["deciding_baseline"] == "C"
    assert report["supported"]["per-query"] == pytest.approx(100)


def test_runtime_share_gate_and_fallback_limit_the_whole_run(tmp_path: Path) -> None:
    claim = speedup_claim()
    claim["claim"] = {"speedup": 1.5, "scope": "end-to-end"}
    claim["host"] = {"total_seconds": 200, "replaced_seconds": 100, "calls": 1000, "gate_seconds": 10, "fallback_fraction": 0.3}
    code, report, issues = audit("audit-speedup-claim", claim, tmp_path)

    # 100 s untouched + 10 s surrogate + 30 s fallback + 10 s gate
    assert code == 1 and issues == {"claim-too-high"}
    assert report["host"]["limit"] == pytest.approx(2.0)
    assert report["supported"]["end-to-end"] == pytest.approx(200 / 150)
    assert report["host"]["break_even_fallback_fraction"] == pytest.approx(0.8)


def test_unusable_claim_files_exit_with_2(tmp_path: Path) -> None:
    claim = speedup_claim()
    claim["surrogate"]["runs"][0]["seconds"] = 0
    assert audit("audit-speedup-claim", claim, tmp_path)[0] == 2
    claim = speedup_claim()
    del claim["problem"]
    code, report, _ = audit("audit-speedup-claim", claim, tmp_path)
    assert code == 2 and "problem" in report["error"]


# Residual claims


def candidates() -> dict[str, Any]:
    def one(name: str, residual: float, boundary: float, error: float) -> dict[str, Any]:
        return {"name": name, "equation": {"values": [residual, -residual]}, "conditions": {"boundary": {"values": [boundary]}},
                "error": {"source": "manufactured", "values": [error, error]}}

    return {"condition_tolerances": {"boundary": 0.01},
            "candidates": [one("low residual", 1e-4, 0.0, 0.2), one("low error", 1e-2, 0.0, 0.02)], "selected": "low error"}


def test_error_ranks_and_residual_does_not(tmp_path: Path) -> None:
    data = candidates()
    code, report, _ = audit("audit-residual-claim", data, tmp_path)
    assert code == 0
    assert report["ranking"] == ["low error", "low residual"]
    assert report["inverted_pairs"] == [["low residual", "low error"]]

    data["selected"] = "low residual"
    code, _, issues = audit("audit-residual-claim", data, tmp_path)
    assert code == 1 and issues == {"wrong-candidate-selected"}


def test_a_violated_condition_rules_out_the_most_accurate_candidate(tmp_path: Path) -> None:
    data = candidates()
    data["candidates"][1]["conditions"]["boundary"]["values"] = [0.5]
    code, report, issues = audit("audit-residual-claim", data, tmp_path)

    assert code == 1 and "condition-violated" in issues
    assert report["ranking"] == ["low residual"]


def test_a_single_candidate_counts_as_selected(tmp_path: Path) -> None:
    data = candidates()
    del data["selected"], data["candidates"][1]
    data["candidates"][0]["conditions"]["boundary"]["values"] = [0.5]
    _, _, issues = audit("audit-residual-claim", data, tmp_path)

    assert issues == {"condition-violated"}


def test_a_coarse_reference_cannot_judge(tmp_path: Path) -> None:
    data = candidates()
    for candidate in data["candidates"]:
        candidate["error"].update(source="reference-solver", reference_error=0.01)
    _, report, issues = audit("audit-residual-claim", data, tmp_path)

    assert issues == {"reference-too-coarse"}
    assert sum("low error" in i["message"] for i in report["issues"]) == 1


# Rollouts


def wave_rollouts(change) -> dict[str, Any]:
    """A travelling wave around a mean of 300; ``change(step, state)`` turns it into the prediction."""
    trajectories = []
    for phase in (0.0, 0.4, 0.9):
        reference = [[300 + math.sin(2 * math.pi * (i / 16 - n / 20) + phase) for i in range(16)] for n in range(41)]
        trajectories.append({"name": f"phase {phase}", "reference": reference, "prediction": [change(n, s) for n, s in enumerate(reference)]})
    return {"training_horizon": 4, "error_limit": 0.1, "periodic": True,
            "invariants": [{"name": "heat", "kind": "conserved", "tolerance": 1e-3}], "trajectories": trajectories}


def test_an_exact_rollout_passes(tmp_path: Path) -> None:
    code, report, _ = audit("audit-rollout-stability", wave_rollouts(lambda n, s: s), tmp_path)

    assert code == 0 and report["stable_steps"] == 40


def test_a_large_mean_does_not_hide_the_error(tmp_path: Path) -> None:
    data = wave_rollouts(lambda n, s: [300 + (v - 300) * (1 - 0.01 * n) for v in s])
    code, report, issues = audit("audit-rollout-stability", data, tmp_path)

    # The error is 0.4 / 300 = 0.1% of the field, but 40% of its fluctuations.
    assert code == 1 and "error-above-limit" in issues
    assert report["trajectories"][0]["final_error"] == pytest.approx(0.4, rel=0.01)


def test_non_finite_states_count_as_a_blow_up(tmp_path: Path) -> None:
    data = wave_rollouts(lambda n, s: s if n < 25 else [math.nan] * len(s))
    code, report, issues = audit("audit-rollout-stability", data, tmp_path)

    assert code == 1 and "unstable" in issues
    assert report["stable_steps"] == 24


def test_small_scale_noise_shows_in_the_spectrum(tmp_path: Path) -> None:
    data = wave_rollouts(lambda n, s: [v + (0.02 if n else 0.0) * (-1) ** i for i, v in enumerate(s)])
    code, report, issues = audit("audit-rollout-stability", data, tmp_path)

    assert code == 1 and issues == {"spectrum-pile-up"}
    assert report["trajectories"][0]["spectrum"]["octaves_from_wavenumber"][-1] == 8


def test_predictability_limits_the_pointwise_error_only(tmp_path: Path) -> None:
    def decorrelated(n: int, s: list[float]) -> list[float]:
        return s if n <= 20 else s[n - 20 :] + s[: n - 20]

    data = wave_rollouts(decorrelated)
    assert "error-above-limit" in audit("audit-rollout-stability", data, tmp_path)[2]
    data["predictability_steps"] = 20
    assert audit("audit-rollout-stability", data, tmp_path)[0] == 0


def test_exponential_growth_is_projected_beyond_the_rollout(tmp_path: Path) -> None:
    data = wave_rollouts(lambda n, s: [300 + (v - 300) * (1 + (1e-5 * 1.2**n if n else 0.0)) for v in s])
    code, report, _ = audit("audit-rollout-stability", data, tmp_path)
    growth = report["trajectories"][0]["growth"]

    assert code == 0 and any(w["code"] == "error-grows-exponentially" for w in report["warnings"])
    assert growth["factor_per_step"] == pytest.approx(1.2, abs=0.01)
    assert growth["projected_step_at_limit"] == pytest.approx(math.log(1e4) / math.log(1.2), abs=1)


# Documentation


def test_documented_examples_behave_as_described(tmp_path: Path) -> None:
    code, report, issues = audit("audit-speedup-claim", documented_example("audit-speedup-claim"), tmp_path)
    assert code == 1 and issues == {"claim-too-high"}
    assert report["supported"]["per-query"] == pytest.approx(6.2, abs=0.05)
    assert any(w["code"] == "not-paid-back" for w in report["warnings"])

    assert audit("audit-residual-claim", documented_example("audit-residual-claim"), tmp_path)[0] == 0
    # The states in the rollout example are cut short, and the checker says so.
    code, report, _ = audit("audit-rollout-stability", documented_example("audit-rollout-stability"), tmp_path)
    assert code == 2 and "line_length" in report["error"]


@pytest.mark.parametrize("skill", sorted(CHECKERS))
def test_every_issue_code_is_documented(skill: str) -> None:
    script, document = CHECKERS[skill]
    source = (SKILLS / skill / "scripts" / script).read_text(encoding="utf-8")
    codes = set(re.findall(r'issue\("([a-z-]+)"', source)) | ({"horizon-too-short"} if "rollout" in skill else set())
    text = (SKILLS / skill / "references" / document).read_text(encoding="utf-8")

    assert codes and not {code for code in codes if f"`{code}`" not in text}
