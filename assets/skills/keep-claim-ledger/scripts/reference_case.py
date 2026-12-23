"""Reference case for keep-claim-ledger, in pure Python.

A small study, really run: polynomials with 2 to 5 coefficients are fitted
to noisy samples of a smooth flux law, each with five seeds. One more run
fails halfway. A report quotes the mean test error of the best model, its
spread, the improvement over the smallest model and the number of runs, and
every number names its claim.

Evidence reported:

* the honest report passes, in Markdown and in LaTeX;
* eight planted mistakes are caught, each by its own issue. Every one
  leaves a report that reads well.

Usage:
    python reference_case.py

Works in a temporary folder. Prints a JSON report and exits 0 only when
every check passes.
"""

from __future__ import annotations

import copy
import json
import math
import random
import statistics
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_ledger import check, digest  # noqa: E402
from record_run import record  # noqa: E402

SIZES, SEEDS = (2, 3, 4, 5), range(5)
PARTIAL = 0.0263  # what the failed run had logged when it stopped
COMMIT = "3f1c0de" + "0" * 33


def flux(x: float) -> float:
    return math.exp(1.5 * x) * math.cos(2 * x)


def fit_and_test(size: int, seed: int) -> float:
    """Relative test error of a least-squares polynomial."""
    rng = random.Random(seed)
    points = [rng.uniform(0, 1) for _ in range(40)]
    values = [flux(x) + rng.gauss(0, 0.05) for x in points]
    matrix = [[sum(x ** (i + j) for x in points) for j in range(size)] + [sum(y * x**i for x, y in zip(points, values))] for i in range(size)]
    for i in range(size):
        pivot = max(range(i, size), key=lambda k: abs(matrix[k][i]))
        matrix[i], matrix[pivot] = matrix[pivot], matrix[i]
        for k in range(size):
            if k != i:
                factor = matrix[k][i] / matrix[i][i]
                matrix[k] = [a - factor * b for a, b in zip(matrix[k], matrix[i])]
    weights = [row[-1] / row[i] for i, row in enumerate(matrix)]
    grid = [k / 200 for k in range(201)]
    error = sum((sum(w * x**i for i, w in enumerate(weights)) - flux(x)) ** 2 for x in grid)
    return math.sqrt(error / sum(flux(x) ** 2 for x in grid))


def name_of(size: int, seed: int) -> str:
    return f"poly{size}-seed{seed}"


def study(root: Path, used_size: Callable[[int], int] = lambda size: size, dirty: bool = False) -> dict[str, float]:
    """Run and record everything. Returns the test errors."""
    errors = {}
    for size in SIZES:
        for seed in SEEDS:
            errors[name_of(size, seed)] = fit_and_test(used_size(size), seed)
            record(root / "runs" / name_of(size, seed), {"coefficients": size, "points": 40}, {"test": {"relative_l2": errors[name_of(size, seed)]}}, seed, "finished", COMMIT, dirty)
    record(root / "runs" / "poly5-seed5", {"coefficients": 5, "points": 40}, {"test": {"relative_l2": PARTIAL}}, 5, "failed", COMMIT, dirty)
    (root / "checks").mkdir()
    (root / "checks" / "splits.json").write_text(json.dumps({"skill": "design-path-dependent-splits", "passed": True}), encoding="utf-8")
    return errors


def ledger_for(document: str) -> dict[str, Any]:
    def runs(size: int) -> list[str]:
        return [name_of(size, seed) for seed in SEEDS]

    failed = {"poly5-seed5": "stopped at step 40 of 200, node failure"}
    checks = ["checks/splits.json"]
    return {
        "documents": [document],
        "runs": "runs",
        "claims": {
            "best-error": {"metric": "test.relative_l2", "runs": runs(5), "reduce": "mean", "scale": 100, "checks": checks, "left_out": failed},
            "best-spread": {"metric": "test.relative_l2", "runs": runs(5), "reduce": "std", "scale": 100, "checks": checks, "left_out": failed},
            "small-error": {"metric": "test.relative_l2", "runs": runs(2), "reduce": "mean", "scale": 100, "checks": checks},
            "improvement": {"ratio": ["small-error", "best-error"]},
        },
        "not_results": {"95%": "the usual level, not measured here"},
    }


def numbers_for(errors: dict[str, float], best: tuple[int, ...] = tuple(SEEDS)) -> dict[str, str]:
    top = [100 * errors[name_of(5, s)] for s in best]
    small = statistics.fmean(100 * errors[name_of(2, s)] for s in SEEDS)
    return {"best-error": f"{statistics.fmean(top):.2f}", "best-spread": f"{statistics.stdev(top):.2f}",
            "small-error": f"{small:.1f}", "improvement": f"{small / statistics.fmean(top):.1f}"}


def markdown(n: dict[str, str]) -> str:
    m = {name: f"<!-- claim: {name} -->" for name in n}
    return f"""# Learned Flux Law

Five coefficients bring the test error from {n['small-error']}%{m['small-error']} down to {n['best-error']}%{m['best-error']}
(standard deviation {n['best-spread']}%{m['best-spread']} over 5 seeds), {n['improvement']} times{m['improvement']} better.
We tried 2 to 5 coefficients with Python 3.12 and report no 95% interval. See Section 3.2.
"""


def latex(n: dict[str, str]) -> str:
    m = {name: f"\\claim{{{name}}}{{{value}}}" for name, value in n.items()}
    return f"""\\section{{Results}} % draft 0.3
The error falls from {m['small-error']}\\% to {m['best-error']}\\% (standard deviation {m['best-spread']}\\%),
a factor of {m['improvement']}~\\cite{{smith2.0}}.
"""


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        def fresh(label: str, **options: Any) -> tuple[Path, dict[str, float], dict[str, Any]]:
            root = Path(folder) / label
            root.mkdir()
            errors = study(root, **options)
            (root / "report.md").write_text(markdown(numbers_for(errors)), encoding="utf-8")
            ledger = ledger_for("report.md")
            ledger["sha256"] = {f: digest(root / f) for f in check(ledger, root)["_files"]}
            return root, errors, ledger

        root, errors, ledger = fresh("honest")
        honest = check(ledger, root)
        (root / "paper.tex").write_text(latex(numbers_for(errors)), encoding="utf-8")
        in_latex = check({**ledger, "documents": ["paper.tex"]}, root)
        honest_text = (root / "report.md").read_text(encoding="utf-8")

        def rewritten(label: str, old: str, new: str) -> dict[str, Any]:
            place, _, book = fresh(label)
            assert old in honest_text
            (place / "report.md").write_text(honest_text.replace(old, new), encoding="utf-8")
            return check(book, place)

        def best_seeds() -> dict[str, Any]:
            place, scores, book = fresh("best")
            kept = tuple(sorted(sorted(SEEDS, key=lambda s: scores[name_of(5, s)])[:3]))
            (place / "report.md").write_text(markdown(numbers_for(scores, kept)).replace("over 5 seeds", "over 3 seeds"), encoding="utf-8")
            for claim in ("best-error", "best-spread"):
                book["claims"][claim]["runs"] = [name_of(5, s) for s in kept]
            return check(book, place)

        def fixed_sweep() -> dict[str, Any]:
            place, _, book = fresh("sweep", used_size=lambda size: 2)
            return check(book, place)

        def failed_run() -> dict[str, Any]:
            place, scores, book = fresh("failed")
            scores["poly5-seed5"] = PARTIAL
            (place / "report.md").write_text(markdown(numbers_for(scores, (*SEEDS, 5))).replace("over 5 seeds", "over 6 seeds"), encoding="utf-8")
            for claim in ("best-error", "best-spread"):
                book["claims"][claim]["runs"].append("poly5-seed5")
                book["claims"][claim]["left_out"] = {}
            return check(book, place)

        def edited() -> dict[str, Any]:
            place, scores, book = fresh("edited")
            path = place / "runs" / name_of(5, 0) / "run.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["metrics"]["test"]["relative_l2"] = scores[name_of(5, 0)] = scores[name_of(5, 0)] / 2
            path.write_text(json.dumps(data), encoding="utf-8")
            (place / "report.md").write_text(markdown(numbers_for(scores)), encoding="utf-8")
            return check(book, place)

        def failed_check() -> dict[str, Any]:
            place, _, book = fresh("check")
            (place / "checks" / "splits.json").write_text(json.dumps({"passed": False}), encoding="utf-8")
            book = copy.deepcopy(book)
            book["sha256"]["checks/splits.json"] = digest(place / "checks" / "splits.json")
            return check(book, place)

        def uncommitted() -> dict[str, Any]:
            place, _, book = fresh("dirty", dirty=True)
            return check(book, place)

        n = numbers_for(errors)
        rounded_down = f"{float(n['best-error']) * 0.8:.2f}"
        defects = [
            ("number-from-an-older-run", lambda: rewritten("older", f"{n['best-error']}%", f"{rounded_down}%"), "value-does-not-match"),
            ("number-without-a-source", lambda: rewritten("orphan", "See Section 3.2.", "Training is 40 times faster than before."), "number-without-claim"),
            ("best-seeds-only", best_seeds, "runs-left-out"),
            ("swept-parameter-never-applied", fixed_sweep, "identical-results"),
            ("failed-run-in-the-mean", failed_run, "run-not-finished"),
            ("record-edited-afterwards", edited, "record-changed"),
            ("claim-rests-on-a-failed-check", failed_check, "check-not-passed"),
            ("uncommitted-code", uncommitted, "code-not-committed"),
        ]
        mutations = []
        for name, build, expected in defects:
            codes = sorted({i["code"] for i in build()["issues"]})
            mutations.append({"name": name, "issues": codes, "detected": codes == [expected]})

    checks = [
        {"name": "honest-report-passes", "issues": honest["issues"], "warnings": honest["warnings"], "numbers": n,
         "passed": honest["passed"] and not honest["warnings"]},
        {"name": "honest-report-passes-in-latex", "issues": in_latex["issues"], "passed": in_latex["passed"] and not in_latex["warnings"]},
        {"name": "every-number-was-found", "stated": {name: row["stated"] for name, row in honest["claims"].items()},
         "passed": all(len(row["stated"]) == 1 for report in (honest, in_latex) for row in report["claims"].values())},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    print(json.dumps({"skill": "keep-claim-ledger", "runs": honest["runs"], "checks": checks, "mutations": mutations, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
