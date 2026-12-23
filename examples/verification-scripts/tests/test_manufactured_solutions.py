"""Run the scripts of add-manufactured-solution-test and check their reports."""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import re
from pathlib import Path
from typing import Any

import pytest

from support import SKILLS, documented_codes, planted_and_registered, run, source_codes

SKILL = SKILLS / "add-manufactured-solution-test"
MANUFACTURE, CHECK_ORDER = SKILL / "scripts" / "manufacture.py", SKILL / "scripts" / "check_order.py"
FORMAT = SKILL / "references" / "problem-format.md"


@pytest.fixture(scope="module")
def reference() -> tuple[int, dict[str, Any]]:
    return run(SKILL / "scripts" / "reference_case.py")


@pytest.fixture
def transport() -> dict[str, Any]:
    return json.loads((SKILL / "references" / "example-transport.json").read_text(encoding="utf-8"))


def manufacture(problem: dict[str, Any], tmp_path: Path, *args: str) -> tuple[int, dict[str, Any], set[str], set[str]]:
    path = tmp_path / "problem.json"
    path.write_text(json.dumps(problem), encoding="utf-8")
    code, report = run(MANUFACTURE, str(path), *args)
    return code, report, {i["code"] for i in report.get("issues", [])}, {w["code"] for w in report.get("warnings", [])}


def order(data: dict[str, Any], tmp_path: Path) -> tuple[int, set[str], set[str]]:
    path = tmp_path / "errors.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    code, report = run(CHECK_ORDER, str(path))
    return code, {i["code"] for i in report.get("issues", [])}, {w["code"] for w in report.get("warnings", [])}


def poisson(solution: str, **changes: Any) -> dict[str, Any]:
    return {
        "domain": {"x": [0, 1], "y": [0, 1]},
        "parameters": {},
        "coefficients": {},
        "fields": {"u": solution},
        "equations": {"poisson": ["-diff(u, x, 2)", "-diff(u, y, 2)"]},
        "boundaries": {"left": {"at": {"x": 0}, "operator": "u"}, "bottom": {"at": {"y": 0}, "operator": "u"}},
        **changes,
    }


def power_law(order_: float, levels: int = 4, scale: float = 1.0) -> dict[str, Any]:
    steps = [0.1 / 2**k for k in range(levels)]
    return {"expected_order": {"u": 2}, "levels": [{"h": h, "errors": {"u": scale * h**order_}} for h in steps]}


def test_reference_case_passes_and_catches_every_mistake(reference: tuple[int, dict[str, Any]]) -> None:
    code, report = reference

    assert code == 0 and report["passed"] is True
    assert all(check["passed"] for check in report["checks"])
    assert all(mutation["detected"] for mutation in report["mutations"])


def test_every_planted_mistake_has_a_mutation_case(reference: tuple[int, dict[str, Any]]) -> None:
    planted, registered = planted_and_registered(SKILL.name, reference[1])

    assert planted == registered


def test_generated_source_matches_a_derivation_by_hand(tmp_path: Path) -> None:
    module_path = tmp_path / "mms_case.py"
    code, *_ = manufacture(poisson("sin(2*x) + x*y**3 + 1"), tmp_path, "--out", str(module_path))
    spec = importlib.util.spec_from_file_location("mms_case", module_path)
    assert code == 0 and spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    x, y = 0.3, 0.7
    assert module.exact_u(x, y) == pytest.approx(math.sin(2 * x) + x * y**3 + 1)
    assert module.exact_u_x(x, y) == pytest.approx(2 * math.cos(2 * x) + y**3)
    assert module.source_poisson(x, y) == pytest.approx(4 * math.sin(2 * x) - 6 * x * y)


def test_popular_but_weak_solution_gets_three_warnings(tmp_path: Path) -> None:
    *_, issues, warnings = manufacture(poisson("sin(pi*x)*sin(pi*y)"), tmp_path)

    assert issues == set()
    assert warnings == {"terms-proportional", "symmetric-solution", "zero-boundary-data"}


def test_term_that_vanishes_is_an_issue(tmp_path: Path, transport: dict[str, Any]) -> None:
    good, *_ = manufacture(transport, tmp_path)
    constant = copy.deepcopy(transport)
    constant["coefficients"] = {name: "1" for name in constant["coefficients"]}
    code, _, issues, _ = manufacture(constant, tmp_path)

    assert good == 0
    assert code == 1 and "term-not-exercised" in issues


@pytest.mark.parametrize("expression", ['__import__("os").getcwd()', "u.__class__", "open('x')", "lambda: 1", "sin(z)"])
def test_expressions_cannot_run_code(expression: str, tmp_path: Path) -> None:
    code, report, *_ = manufacture(poisson(expression), tmp_path)

    assert code == 2 and "error" in report


def test_order_of_a_power_law_is_recovered(tmp_path: Path) -> None:
    assert order(power_law(2.0), tmp_path) == (0, set(), set())
    assert order(power_law(1.0), tmp_path)[:2] == (1, {"order-too-low"})
    assert order(power_law(2.0, levels=2), tmp_path)[:2] == (1, {"too-few-levels"})
    assert order(power_law(3.0), tmp_path) == (0, set(), {"order-too-high"})


def test_documented_errors_file_passes(tmp_path: Path) -> None:
    block = re.search(r"```json\n(.*?)```", FORMAT.read_text(encoding="utf-8"), re.S)
    assert block

    assert order(json.loads(block.group(1)), tmp_path)[0] == 0


def test_every_code_is_documented() -> None:
    assert source_codes(MANUFACTURE) | source_codes(CHECK_ORDER) == documented_codes(FORMAT)


def test_documented_numbers_match_the_reference_case(reference: tuple[int, dict[str, Any]]) -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    first_order = {"first-order-advection", "first-order-boundary-flux", "source-from-old-step"}
    errors = [m["finest_error"] for m in reference[1]["mutations"] if m["name"] in first_order]

    assert "three such bugs leave an error of 1 to 3% on the finest grid" in text
    assert len(errors) == 3 and 0.01 < min(errors) and max(errors) < 0.03
