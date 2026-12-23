"""Test the scripts that find out which mistakes a test suite would notice."""

from __future__ import annotations

import ast
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

from support import REPO, SKILLS, documented_codes, planted_and_registered, run, source_codes

SKILL = SKILLS / "audit-test-suite"
SCRIPTS = SKILL / "scripts"
CHECK = SCRIPTS / "check_tests.py"
FORMAT = SKILL / "references" / "plan-format.md"
sys.path.insert(0, str(SCRIPTS))

from mutants import MEANING, make  # noqa: E402

SOURCE = '''def flux(u, nu, dx):
    return nu * (u[1] - u[0]) / dx
'''
PROBE = "import json, sys\nfrom code import *\nprint(json.dumps({'flux': flux([1.0, 3.0], 0.5, 0.2)}))\n"
STRICT = "from code import flux\nassert abs(flux([1.0, 3.0], 0.5, 0.2) - 5.0) < 1e-12\n"
LOOSE = "from code import flux\nassert flux([1.0, 3.0], 0.5, 0.2) > 0\n"


def codes(report: dict[str, Any], kind: str = "issues") -> set[str]:
    return {entry["code"] for entry in report[kind]}


def audit(folder: Path, tests: str, *args: str, source: str = SOURCE, probe: str | None = PROBE, **plan: Any) -> tuple[int, dict[str, Any]]:
    """Write a small project and run the checker on it."""
    source_file = folder / "physics.py"
    source_file.write_text(source, encoding="utf-8")
    (folder / "check.py").write_text(tests.replace("from code", "from physics"), encoding="utf-8")
    plan = {"targets": [{"file": "physics.py"}], "tests": ["python", "check.py"], **plan}
    if probe is not None:
        (folder / "probe.py").write_text(probe.replace("from code", "from physics"), encoding="utf-8")
        plan["probe"] = ["python", "probe.py"]
    (folder / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    result = run(CHECK, str(folder / "plan.json"), *args)
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before  # the project itself is never touched
    return result


@pytest.fixture(scope="module")
def reference() -> dict[str, Any]:
    code, report = run(SCRIPTS / "reference_case.py")
    assert code == 0, report
    return report


# The reference case


def test_reference_case_passes_and_every_weakness_is_registered(reference: dict[str, Any]) -> None:
    planted, registered = planted_and_registered("audit-test-suite", reference)
    assert reference["passed"] and all(m["detected"] for m in reference["mutations"])
    assert planted == registered and len(planted) == 7


def test_numbers_in_the_documents_match_the_reference_case(reference: dict[str, Any]) -> None:
    skill, form = (" ".join(p.read_text(encoding="utf-8").split()) for p in (SKILL / "SKILL.md", FORMAT))
    checks = {c["name"]: c for c in reference["checks"]}
    noticed = {m["name"]: m["noticed"] for m in reference["mutations"]}
    good = checks["a-good-suite-notices-every-change-that-matters"]
    tighter = checks["a-tighter-tolerance-finds-more"]["noticed"]

    assert good["noticed"] == "75 of 77" and noticed["only-checks-that-it-runs"] == "2 of 77"
    assert "notices 2 of 77 wrong versions" in skill and "both flow directions notices 75" in skill
    assert good["largest_unnoticed"] < 0.01 and "the last two change the results by less than 1%" in skill
    assert (tighter["0.4"], tighter["0.1"]) == (40, 57) and "notices 40 of the 77 wrong versions, with 10% it notices 57" in skill
    listed = ["only-checks-that-it-runs", "constant-state-only", "expected-value-from-the-code", "tolerance-of-ten-percent", "one-flow-direction"]
    assert [noticed[name] for name in listed] == [f"{n} of 77" for n in (2, 22, 36, 70, 73)]
    assert "the suites notice 2 (only looks whether it runs), 22 (constant state), 36 (expected values from the code itself), 70 (error below 10%), 73 (one flow direction) and 75" in form
    assert round(checks["ten-percent-hide-the-wrong-upwind-side"]["effect"], 2) == 0.31 and "changes the results by 31%" in form
    assert round(checks["an-old-boundary-value-is-too-small-to-notice"]["effect"], 3) == 0.006 and "The effect is 0.6%" in form


def test_written_reference_project_can_be_audited_by_hand(tmp_path: Path) -> None:
    code, plans = run(SCRIPTS / "reference_case.py", "--write", str(tmp_path / "case"))
    assert code == 0 and len(plans) == 11
    code, report = run(CHECK, str(tmp_path / "case" / "plan-good.json"))
    assert code == 0 and (report["noticed"], report["unnoticed"], report["no_effect"], report["crashed"]) == (75, 2, 1, 6)
    assert report["changes_tried"] == 84 and "84 changes in a solver of 34 lines, of which 6 crash and 1 has no effect" in FORMAT.read_text(encoding="utf-8")
    assert len((tmp_path / "case" / "solver.py").read_text(encoding="utf-8").splitlines()) == 34


@pytest.mark.parametrize(
    ("example", "file", "probe", "changes"),
    [
        ("constitutive-modeling", "constitutive", "[stress(0.1, 0.2, 3.0, 4.0), dissipation(0.3, 2.0)]", 10),
        ("vpinn-weak-form", "weak_form", "[integrate(lambda x: x * x, [0.1, 0.2], [0.3, 0.4])] + [poisson_weak_residual(i / 7) for i in range(8)]", 30),
    ],
)
def test_own_examples_notice_every_change(tmp_path: Path, example: str, file: str, probe: str, changes: int) -> None:
    root = tmp_path / example
    shutil.copytree(REPO / "examples" / example, root, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    (root / "probe.py").write_text(f"import json\nfrom {file} import *\nprint(json.dumps({probe}))\n", encoding="utf-8")
    plan = {"targets": [{"file": f"src/{file}.py"}], "tests": ["python", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], "probe": ["python", "probe.py"]}
    (root / "plan.json").write_text(json.dumps(plan), encoding="utf-8")

    code, report = run(CHECK, str(root / "plan.json"))

    assert code == 0 and report["noticed"] == report["changes_tried"] == changes, report


# What the changes look like


@pytest.mark.parametrize(
    ("kind", "source", "expected"),
    [
        ("sign", "y = a - b", {"a - b -> a + b"}),
        ("sign", "y = -a", {"-a -> a"}),
        ("sign", "y -= a", {"y -= a -> y += a"}),
        ("term", "y = a + b - c", {"a + b - c -> a + b", "a + b -> a", "a + b -> b"}),
        ("term", "y = a - b", {"a - b -> a", "a - b -> -b"}),
        ("term", "y += a", {"y += a -> pass"}),
        ("factor", "y = a * b / c", {"a * b / c -> a * b", "a * b -> a", "a * b -> b"}),
        ("factor", "y = a * a", {"a * a -> a"}),
        ("power", "y = dx**2", {"dx ** 2 -> dx ** 1"}),
        ("power", "y = dx**-2", {"dx ** (-2) -> dx ** (-1)"}),
        ("power", "y = dx**1", set()),
        ("neighbour", "y = u[i + 1]", {"i + 1 -> i"}),
        ("neighbour", "y = u[-1, j]", {"-1 -> -2"}),
        ("neighbour", "y = u[0]", {"0 -> 1"}),
        ("neighbour", "y = u[2 * i]", set()),
        ("neighbour", "y = u[i + j]", set()),
        ("neighbour", "y = u.shape[0]", set()),
        ("neighbour", "y = np.roll(u, 1)", {"np.roll(u, 1) -> np.roll(u, -1)"}),
        ("steps", "for k in range(n):\n    f(k)", {"range(n) -> range(n - 1)"}),
        ("steps", "y = [f(i) for i in range(1, n, 2)]", {"range(1, n, 2) -> range(1, n - 1, 2)"}),
        ("boundary", "u[0] = left", {"u[0] = left -> pass", "u[0] = left -> u[0] = u[1]"}),
        ("boundary", "u[-1] = u[-2] + g", {"u[-1] = u[-2] + g -> pass", "u[-1] = u[-2] + g -> u[-1] = 0.0"}),
        ("boundary", "u[:, 0] = left", {"u[:, 0] = left -> pass", "u[:, 0] = left -> u[:, 0] = u[:, 1]"}),
        ("boundary", "u[0, j] = left", set()),
        ("boundary", "u[0, -1] = left", set()),
        ("boundary", "kind = 'Dirichlet'", {"'Dirichlet' -> 'Neumann'"}),
        ("time-level", "def f(u, u_new):\n    return u", {"u -> u_new"}),
        ("time-level", "def f(u):\n    return u", set()),
        ("function", "y = np.sin(x)", {"np.sin(x) -> np.cos(x)"}),
        ("function", "y = r.mean()", {"r.mean() -> r.sum()"}),
        ("function", "y = sum(r)", set()),
        ("branch", "y = a if c > 0 else b", {"c > 0 -> c < 0"}),
        ("transpose", "y = B.T @ s", {"B.T -> B"}),
        ("gradient", "y = w.detach() * r", {"w.detach() -> w"}),
        ("gradient", "y = jax.lax.stop_gradient(w)", {"jax.lax.stop_gradient(w) -> w"}),
        ("constant", "y = 0.5 * a", {"0.5 -> 0.55"}),
    ],
)
def test_each_kind_of_change(kind: str, source: str, expected: set[str]) -> None:
    found = [m for m in make(source, "f.py") if m.kind == kind]
    assert sorted(f"{m.before} -> {m.after}" for m in found) == sorted(expected)
    for m in found:
        ast.parse(m.text)
        assert ast.dump(ast.parse(m.text)) != ast.dump(ast.parse(source))


def test_code_without_physics_is_left_alone() -> None:
    source = '"""a - b"""\nimport math\nassert a - b\nwhile a > b:\n    pass\nprint(a - b)\nraise ValueError(a - b)\nif __name__ == "__main__":\n    x = a - b\n'
    assert make(source, "f.py") == []


def test_changes_are_different_named_once_and_stay_in_their_function() -> None:
    source = "class Solver:\n    def step(self, a, b):\n        return a - b + (a - b)\n\n    def other(self, a):\n        return 2.0 * a\n"
    found = make(source, "f.py")
    assert len({m.text for m in found}) == len({m.id for m in found}) == len(found)
    assert "f.py:Solver.step:sign:a - b -> a + b #2" in {m.id for m in found}
    assert {m.id.split(":")[1] for m in make(source, "f.py", ["Solver.step"])} == {"Solver.step"}
    assert len(make(source, "f.py", ["Solver"])) == len(found)
    assert make(source, "f.py", ["step"]) == make(source, "f.py", ["Solver.st"]) == []


def test_only_the_change_differs_from_the_file() -> None:
    source = "# Wärme\nq = k * dT  # Fluß\nname = 'é'\n"
    found = {m.after: m.text for m in make(source, "f.py")}
    assert found["k"] == "# Wärme\nq = (k)  # Fluß\nname = 'é'\n"


# The verdict


def test_strict_tests_pass_and_loose_tests_do_not(tmp_path: Path) -> None:
    code, report = audit(tmp_path, STRICT)
    assert code == 0 and report["passed"] and not report["warnings"]
    assert report["supported_statement"] == f"The tests notice {report['noticed']} of {report['noticed']} wrong versions of the code that still run."

    code, report = audit(tmp_path, LOOSE)
    effects = [e["effect"] for e in report["silent"]]
    assert code == 1 and codes(report) == {"silent-error"}
    assert effects == sorted(effects, reverse=True) and effects[0] == pytest.approx(1.0)
    assert report["by_function"] == {"physics.py:flux": f"{report['noticed']} of {report['noticed'] + len(effects)} noticed"}
    assert report["supported_statement"].startswith("None")


def test_small_and_missing_effects_are_warnings(tmp_path: Path) -> None:
    source = "def flux(u, nu, dx):\n    unused = u[0] + 1\n    return nu * (u[1] - u[0]) / dx + 0.001\n"
    tests = "from code import flux\nassert abs(flux([1.0, 3.0], 0.5, 0.2) - 5.0) < 0.01\n"
    code, report = audit(tmp_path, tests, source=source)
    assert code == 0 and codes(report, "warnings") == {"small-change-unnoticed", "no-effect-on-the-probe"}
    assert {e["line"] for e in report["small"]} == {3} and {e["line"] for e in report["idle"]} == {2}
    assert "less than 0.01" in report["supported_statement"]

    code, report = audit(tmp_path, tests, source=source, matters=1e-5)
    assert code == 1 and codes(report) == {"silent-error"}


def test_accepted_changes_count_no_longer_and_stale_ones_are_named(tmp_path: Path) -> None:
    _, report = audit(tmp_path, LOOSE)
    accepted = [{"id": e["id"], "reason": "the sign is all that matters here"} for e in report["silent"]]
    code, report = audit(tmp_path, LOOSE, accepted=accepted)
    assert code == 0 and len(report["accepted"]) == len(accepted) and report["silent"] == []

    code, report = audit(tmp_path, STRICT, accepted=accepted[:1] + [{"id": "gone", "reason": "old"}])
    assert code == 0 and codes(report, "warnings") == {"accepted-but-not-needed"} and "gone" in report["warnings"][0]["message"]


def test_a_change_that_crashes_does_not_count(tmp_path: Path) -> None:
    source = "def flux(u, nu, dx):\n    return (u[1] - u[0]) / (dx - 0.1) * nu\n"
    probe = "import json\nfrom code import flux\nprint(json.dumps(flux([1.0, 3.0], 0.5, 0.11)))\n"
    _, report = audit(tmp_path, "from code import flux\nassert flux([1.0, 3.0], 0.5, 0.2) == 10.0\n", source=source, probe=probe)
    assert report["crashed"] == 1  # 0.1 becomes 0.11 and the division fails
    assert report["noticed"] + report["unnoticed"] + report["crashed"] == report["changes_tried"]
    assert report["by_function"]["physics.py:flux"].endswith(f"of {report['changes_tried'] - 1} noticed")


def test_a_field_is_measured_by_how_much_it_varies(tmp_path: Path) -> None:
    source = "def flux(a):\n    return [293.0 + a * x for x in (0, 1, 2)]\n"
    probe = "import json\nfrom code import flux\nprint(json.dumps({'T': flux(1.0)}))\n"
    _, report = audit(tmp_path, "from code import flux\nassert len(flux(1.0)) == 3\n", source=source, probe=probe)
    effect = {e["after"]: e["effect"] for e in report["silent"]}
    assert effect["293.0 - a * x"] == pytest.approx((4 + 16) ** 0.5 / 2**0.5)
    assert effect["293.0"] == pytest.approx(5**0.5 / 2**0.5)


def test_a_field_with_another_length_counts_as_changed(tmp_path: Path) -> None:
    source = "def flux(n):\n    return [1.0 for _ in range(n)]\n"
    probe = "import json\nfrom code import flux\nprint(json.dumps(flux(4)))\n"
    code, report = audit(tmp_path, "from code import flux\nassert flux(4)[0] == 1.0\n", source=source, probe=probe)
    assert code == 1 and [e["effect"] for e in report["silent"]] == ["another shape"]


def test_without_a_probe_every_unnoticed_change_counts(tmp_path: Path) -> None:
    code, report = audit(tmp_path, LOOSE, probe=None)
    assert code == 1 and codes(report) == {"silent-error"} and codes(report, "warnings") == {"no-probe"}


def test_tests_that_never_end_have_noticed_the_change(tmp_path: Path) -> None:
    source = "def flux(n):\n    return n - 1\n"
    tests = "from code import flux\nn = 5\nwhile n > 0:\n    n = flux(n)\n"
    probe = "from code import flux\nprint(flux(5))\n"
    code, report = audit(tmp_path, tests, source=source, probe=probe, timeout=3)
    assert code == 1 and report["noticed"] == 2  # n + 1 and n never reach zero
    assert [e["after"] for e in report["silent"]] == ["-1"]


# Plans that cannot be judged


def test_failing_tests_are_reported_with_their_last_line(tmp_path: Path) -> None:
    code, report = audit(tmp_path, "import sys\nsys.exit('no module named mesh')\n")
    assert code == 1 and codes(report) == {"tests-fail-unchanged"} and "no module named mesh" in report["issues"][0]["message"]
    assert "noticed" not in report


def test_slow_tests_are_reported(tmp_path: Path) -> None:
    code, report = audit(tmp_path, "import time\ntime.sleep(20)\n", timeout=0.5)
    assert code == 1 and codes(report) == {"tests-fail-unchanged"} and "more than 0.5 seconds" in report["issues"][0]["message"]


def test_flaky_tests_are_reported(tmp_path: Path) -> None:
    flaky = "import pathlib, sys\nmark = pathlib.Path('mark')\nold = mark.exists()\nmark.touch()\nsys.exit(old)\n"
    code, report = audit(tmp_path, flaky)
    assert code == 1 and codes(report) == {"tests-are-flaky"}


def test_probe_with_random_numbers_is_reported(tmp_path: Path) -> None:
    code, report = audit(tmp_path, STRICT, probe="import random\nfrom code import flux\nprint(flux([1.0, 3.0], 0.5, 0.2) + random.random())\n")
    assert code == 1 and codes(report) == {"probe-not-repeatable"} and "noticed" not in report


def test_unused_files_are_reported_and_the_others_are_still_judged(tmp_path: Path) -> None:
    (tmp_path / "forgotten.py").write_text("def g(a, b):\n    return a - b\n", encoding="utf-8")
    code, report = audit(tmp_path, STRICT, targets=[{"file": "physics.py"}, {"file": "forgotten.py"}])
    assert code == 1 and codes(report) == {"tests-do-not-use-the-file"} and "forgotten.py" in report["issues"][0]["message"]
    assert report["noticed"] > 0 and list(report["by_function"]) == ["physics.py:flux"] and report["no_effect"] == 0

    code, report = audit(tmp_path, STRICT, probe="print(1.0)\n")
    assert code == 1 and codes(report) == {"probe-does-not-use-the-file"}


def test_own_changes_work_in_any_language(tmp_path: Path) -> None:
    (tmp_path / "material.txt").write_text("viscosity = 0.5\n", encoding="utf-8")
    source = "def flux(u, nu, dx):\n    return float(open('material.txt').read().split('=')[1]) * (u[1] - u[0]) / dx\n"
    own = [{"name": "wrong unit", "file": "material.txt", "replace": "0.5", "with": "500"}]
    code, report = audit(tmp_path, STRICT, source=source, own=own, targets=[])
    assert code == 0 and report["noticed"] == 1 and report["by_function"] == {"material.txt:own changes": "1 of 1 noticed"}

    code, report = audit(tmp_path, LOOSE, source=source, own=own, targets=[])
    assert code == 1 and report["silent"][0]["id"] == "wrong unit" and report["silent"][0]["line"] == 1


@pytest.mark.parametrize(("replace", "with_"), [("nu * nu", "nu"), ("u[", "v["), ("nu * (", "nu * (")])
def test_own_changes_have_to_fit_exactly_once(tmp_path: Path, replace: str, with_: str) -> None:
    code, report = audit(tmp_path, STRICT, own=[{"name": "mine", "file": "physics.py", "replace": replace, "with": with_}])
    assert code == 1 and codes(report) == {"own-change-not-applied"} and "mine" in report["issues"][0]["message"]


# Options and usage


def test_sample_is_repeatable_and_said_so(tmp_path: Path) -> None:
    own = [{"name": "mine", "file": "physics.py", "replace": "nu * (", "with": "2 * nu * ("}]
    _, all_of_them = audit(tmp_path, LOOSE, own=own)
    (code, first), (_, second) = (audit(tmp_path, LOOSE, "--sample", "3", own=own) for _ in range(2))
    assert code == 1 and first["silent"] == second["silent"] and "mine" in {e["id"] for e in first["silent"]}
    assert first["changes_tried"] == 4 and first["changes_possible"] == all_of_them["changes_tried"]
    _, report = audit(tmp_path, STRICT, "--sample", "3", own=own)
    assert "a random sample of 4 out of" in report["supported_statement"]


def test_jobs_do_not_change_the_verdict(tmp_path: Path) -> None:
    (_, one), (_, four) = (audit(tmp_path, LOOSE, "--jobs", n) for n in ("1", "4"))
    assert one | {"seconds_per_test_run": 0} == four | {"seconds_per_test_run": 0}


def test_list_prints_the_changes_without_running_anything(tmp_path: Path) -> None:
    code, listed = audit(tmp_path, "raise SystemExit(1)\n", "--list")
    assert code == 0 and {m["kind"] for m in listed} == {"sign", "term", "factor", "neighbour"}
    code, same = run(SCRIPTS / "mutants.py", str(tmp_path / "physics.py"), "--functions", "flux")
    assert code == 0 and [m["id"] for m in same] == [m["id"] for m in listed]


def test_left_out_files_are_not_copied(tmp_path: Path) -> None:
    (tmp_path / "large.h5").write_text("data", encoding="utf-8")
    look = STRICT + "import os\nassert not os.path.exists('large.h5')\n"
    assert audit(tmp_path, look, leave_out=["*.h5"])[0] == 0
    assert codes(audit(tmp_path, look)[1]) == {"tests-fail-unchanged"}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"targets": []}, "nothing to change"),
        ({"targets": [{"file": "missing.py"}]}, "missing.py"),
        ({"own": [{"name": "x"}]}, "missing field"),
        ({"accepted": [{"id": "x"}]}, "missing field 'reason'"),
    ],
)
def test_unusable_plans_are_usage_errors(tmp_path: Path, change: dict[str, Any], message: str) -> None:
    code, report = audit(tmp_path, STRICT, **change)
    assert code == 2 and message in report["error"]


def test_files_outside_the_project_are_never_changed(tmp_path: Path) -> None:
    outside = tmp_path / "library.py"
    outside.write_text(SOURCE, encoding="utf-8")
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "link.py").symlink_to(outside)
    for file in (str(outside), "link.py"):
        code, report = audit(folder, STRICT, targets=[{"file": file}])
        assert code == 2 and "outside the project" in report["error"]
        assert outside.read_text(encoding="utf-8") == SOURCE


def test_a_missing_field_or_file_is_a_usage_error(tmp_path: Path) -> None:
    (tmp_path / "plan.json").write_text('{"targets": []}', encoding="utf-8")
    assert run(CHECK, str(tmp_path / "plan.json")) == (2, {"error": "missing field 'tests'"})
    assert run(CHECK, str(tmp_path / "other.json"))[0] == 2
    assert run(SCRIPTS / "mutants.py", str(tmp_path / "other.py"))[0] == 2


def test_a_probe_without_numbers_is_a_usage_error(tmp_path: Path) -> None:
    for text in ("print('done')", "print('NaN')", "print('{}')", ""):
        code, report = audit(tmp_path, STRICT, probe="from code import flux\n" + text + "\n")
        assert code == 2 and "finite numbers" in report["error"]


# The documents


def test_every_code_and_kind_is_documented() -> None:
    text = FORMAT.read_text(encoding="utf-8")
    assert documented_codes(FORMAT) == source_codes(CHECK)
    table = text.split("## Changes in Python Code")[1].split("## Issues and Warnings")[0]
    assert set(re.findall(r"^\| `([a-z-]+)`", table, re.M)) == set(MEANING)
