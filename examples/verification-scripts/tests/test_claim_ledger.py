"""Run the scripts of keep-claim-ledger and check their reports."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

from support import SKILLS, documented_codes, planted_and_registered, run, source_codes

SKILL = SKILLS / "keep-claim-ledger"
CHECKER, RECORDER, FORMAT = SKILL / "scripts" / "check_ledger.py", SKILL / "scripts" / "record_run.py", SKILL / "references" / "ledger-format.md"


@pytest.fixture(scope="module")
def reference() -> tuple[int, dict[str, Any]]:
    return run(SKILL / "scripts" / "reference_case.py")


def write(path: Path, content: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")


class Project:
    """The project that references/ledger-format.md describes."""

    def __init__(self, root: Path) -> None:
        text = FORMAT.read_text(encoding="utf-8")
        self.root = root
        self.ledger, self.record = (json.loads(block) for block in re.findall(r"```json\n(.*?)```", text, re.S))
        document = re.search(r"```markdown\n(.*?)```", text, re.S)
        assert document
        self.text = document.group(1)
        for model, errors in (("fno", (0.0179123456, 0.0182345678, 0.0178765432, 0.0300123456)), ("unet", (0.0449123456, 0.0452345678, 0.0448765432))):
            for seed, error in enumerate(errors):
                self.run(f"{model}-seed{seed}", seed, error, model=model, status="failed" if error > 0.029 and model == "fno" else "finished")
        write(root / "checks" / "splits.json", {"passed": True})
        write(root / "checks" / "speedup.json", {"passed": True, "supported": {"per-query": 2.2148}})

    def run(self, name: str, seed: int, error: float, model: str = "fno", status: str = "finished", **changes: Any) -> None:
        config = {"model": model, "modes": 16, "output_dir": f"/scratch/{name}"} | changes.pop("config", {})
        write(self.root / "runs" / name / "run.json", self.record | {"id": name, "seed": seed, "status": status, "config": config, "metrics": {"test": {"relative_l2": error}}} | changes)

    def check(self, *args: str, document: str = "report.md") -> tuple[int, set[str], set[str], dict[str, Any]]:
        write(self.root / document, self.text)
        write(self.root / "ledger.json", self.ledger | {"documents": [document]})
        code, report = run(CHECKER, str(self.root / "ledger.json"), *args)
        self.ledger = json.loads((self.root / "ledger.json").read_text(encoding="utf-8"))
        return code, {i["code"] for i in report.get("issues", [])}, {w["code"] for w in report.get("warnings", [])}, report


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project(tmp_path)


def test_reference_case_passes_and_catches_every_mistake(reference: tuple[int, dict[str, Any]]) -> None:
    code, report = reference

    assert code == 0 and report["passed"] is True and report["runs"] == 21
    assert all(check["passed"] for check in report["checks"])
    assert all(mutation["detected"] for mutation in report["mutations"])


def test_every_planted_mistake_has_a_mutation_case(reference: tuple[int, dict[str, Any]]) -> None:
    planted, registered = planted_and_registered(SKILL.name, reference[1])

    assert planted == registered


def test_documented_example_passes_and_can_be_locked(project: Project) -> None:
    assert project.check()[:3] == (0, set(), {"not-locked"})
    assert project.check("--lock")[:3] == (0, set(), set())
    assert len(project.ledger["sha256"]) == 8

    project.run("fno-seed0", 0, 0.0179123457)
    assert project.check()[1] == {"record-changed"}
    assert project.check("--lock")[1] == {"record-changed"}, "--lock must not replace a stored hash"


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("1.8%", "1.80%", set()),
        ("1.8%", "1.81%", {"value-does-not-match"}),
        ("1.8%", "**1.8%**", set()),
        ("error is 1.8%", "error fell from 4.5%<!-- claim: baseline-error --> to 1.8%", set()),
        ("error is 1.8%", "error is far below 9.9%, 1.8%", {"number-without-claim"}),
        ("claim: speedup", "claim: speed", {"unknown-claim"}),
        ("One query is 2.2 times", "One query is", {"marker-without-number"}),
        ("One query", "With 95% confidence, one query", set()),
        ("One query", "On 40 cases and a 64×64 grid in Section 3.2 (Python 3.12, version 0.3.0, arXiv 2608.21683), one query", set()),
        ("One query", "With 5-fold cross-validation, `lr = 0.5` and [this](https://doi.org/10.1038/s42256), one query", set()),
        ("One query", "The R² is 0.98. One query", {"number-without-claim"}),
        ("One query", "It needs 3x less memory. One query", {"number-without-claim"}),
        ("One query", "The loss is 2 × 10⁻³. One query", {"number-without-claim"}),
    ],
)
def test_reading_the_text(old: str, new: str, expected: set[str], project: Project) -> None:
    assert old in project.text
    project.text = project.text.replace(old, new)

    assert project.check()[1] == expected


def test_scientific_notation_and_latex(project: Project) -> None:
    project.ledger["claims"]["test-error"]["scale"] = 1
    project.ledger["claims"]["baseline-error"]["scale"] = 1
    project.text = r"""Errors: \claim{test-error}{$1.80 \times 10^{-2}$} against \claim{baseline-error}{4.5e-2}, % draft 7.7
\claim{improvement}{2.5} and \claim{speedup}{2.2} times, see \cite{lee2.0} and Table~2.1. Level 95\%."""
    assert project.check(document="paper.tex")[1] == set()

    project.text = project.text.replace("1.80", "1.70").replace("Level", "Another 12.5 and level")
    assert project.check(document="paper.tex")[1] == {"value-does-not-match", "number-without-claim"}


def test_runs_with_the_same_configuration_are_missed(project: Project) -> None:
    project.run("fno-seed4", 4, 0.0181111111)
    _, issues, _, report = project.check()
    assert issues == {"runs-left-out"} and "fno-seed4" in report["issues"][0]["message"]

    project.run("fno-seed4", 4, 0.0181111111, config={"modes": 32})
    assert project.check()[1] == set()


def test_a_failed_run_must_be_named(project: Project) -> None:
    project.ledger["claims"]["test-error"]["left_out"] = {}

    _, issues, _, report = project.check()

    assert issues == {"runs-left-out"} and "fno-seed3" in report["issues"][0]["message"]


def test_a_setting_without_effect(project: Project) -> None:
    project.run("fno-wide", 0, 0.0179123456, config={"modes": 32})
    _, issues, _, report = project.check()
    assert issues == {"identical-results"} and "differ in modes" in report["issues"][0]["message"]

    project.ledger["not_config"].append("modes")
    assert "identical-results" not in project.check()[1]


def test_a_seed_without_effect(project: Project) -> None:
    project.run("fno-seed1", 1, 0.0179123456)

    _, issues, _, report = project.check()

    assert "identical-results" in issues
    assert any("differ in seed" in i["message"] for i in report["issues"])


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"status": "failed"}, "run-not-finished"),
        ({"dirty": True}, "code-not-committed"),
        ({"commit": None}, "code-not-committed"),
        ({"metrics": {}}, "metric-missing"),
    ],
)
def test_runs_that_cannot_count(change: dict[str, Any], expected: str, project: Project) -> None:
    project.run("fno-seed1", 1, 0.0182345678, **change)

    assert project.check()[1] == {expected}


def test_checks_behind_a_claim(project: Project) -> None:
    write(project.root / "checks" / "speedup.json", {"passed": False, "supported": {"per-query": 2.2148}})
    assert project.check()[1] == {"check-not-passed"}

    (project.root / "checks" / "speedup.json").unlink()
    assert project.check()[1] == {"check-missing"}

    write(project.root / "checks" / "speedup.json", {"passed": True, "supported": {"per-query": 2.2148}})
    project.ledger["claims"]["test-error"]["checks"] = []
    assert project.check()[1] == {"claim-without-check"}


def test_missing_run_and_unused_claim(project: Project) -> None:
    project.ledger["claims"]["test-error"]["runs"].append("fno-seed9")
    assert "run-missing" in project.check()[1]

    project.ledger["claims"]["test-error"]["runs"].pop()
    project.ledger["claims"]["spare"] = {"file": "checks/speedup.json", "field": "supported.per-query"}
    assert project.check()[1:3] == (set(), {"claim-not-used", "not-locked"})


def test_one_run_and_mixed_commits_are_warnings(project: Project) -> None:
    project.run("fno-seed1", 1, 0.0182345678, commit="0000000")
    assert project.check()[1:3] == (set(), {"mixed-code", "not-locked"})

    project.ledger["claims"]["single"] = {"metric": "test.relative_l2", "runs": ["fno-wide"], "scale": 100, "checks": ["checks/splits.json"]}
    project.run("fno-wide", 0, 0.0123456789, config={"modes": 32})
    project.text += "A wider model reaches 1.2%<!-- claim: single -->.\n"
    assert "single-run" in project.check()[2]


@pytest.mark.parametrize("change", [{"runs": "nowhere"}, {"claims": {"a": {}}}, {"not_results": {"95%": ""}}])
def test_bad_ledgers_are_usage_errors(change: dict[str, Any], project: Project) -> None:
    project.ledger |= change

    code, *_, report = project.check()

    assert code == 2 and "error" in report


def test_recording_a_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(tmp_path / "config.json", {"modes": 16})
    write(tmp_path / "metrics.json", {"error": 0.5})
    write(tmp_path / "code.py", "x = 1\n")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    for command in (["init", "-q"], ["add", "code.py"], ["commit", "-q", "-m", "first"]):
        subprocess.run([*git, *command], cwd=tmp_path, check=True, capture_output=True)
    monkeypatch.chdir(tmp_path)
    args = ("--config", "config.json", "--metrics", "metrics.json", "--seed", "3")

    assert run(RECORDER, "runs/a", *args)[0] == 0
    first = json.loads((tmp_path / "runs/a/run.json").read_text(encoding="utf-8"))
    assert (first["id"], first["seed"], first["status"], first["dirty"]) == ("a", 3, "finished", False)
    assert re.fullmatch(r"[0-9a-f]{40}", first["commit"])
    assert run(RECORDER, "runs/a", *args)[0] == 2, "a record must not be overwritten"

    write(tmp_path / "code.py", "x = 2\n")
    assert run(RECORDER, "runs/b", *args, "--status", "failed")[0] == 0
    second = json.loads((tmp_path / "runs/b/run.json").read_text(encoding="utf-8"))
    assert second["dirty"] is True and second["status"] == "failed"


def test_every_code_is_documented() -> None:
    assert source_codes(CHECKER) == documented_codes(FORMAT)
