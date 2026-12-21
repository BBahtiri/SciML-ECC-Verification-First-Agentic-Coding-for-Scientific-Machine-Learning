"""Reference case for verify-solver-data, in pure Python.

Builds a 40-case Latin hypercube sweep of the elastic bar with the
generate-solver-data skill (installed next to this one), solves it with the
pure-Python backend, and verifies the dataset and the mesh. Then it seeds six
dataset defects and two convergence defects, each of which must be caught.

Evidence reported:

* the clean dataset passes every check, and the strain energy converges at
  the expected second order with a fine-grid GCI below 0.01%;
* caught: a training case copied into the test set, one group split across
  sets, data edited after the sweep, cases from two meshes, a non-finite
  output, an extrapolation test that does not extrapolate, a mesh too coarse
  for the GCI limit, and a quantity that does not converge.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import copy
import json
import math
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GENERATE = HERE.parents[1] / "generate-solver-data" / "scripts"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(GENERATE))

import design  # noqa: E402
import run_sweep  # noqa: E402
from check_convergence import analyse, run_backend  # noqa: E402
from check_dataset import check  # noqa: E402

SWEEP = {
    "parameters": {"q": {"range": [500, 1500]}, "P": {"range": [2000, 8000]}, "EA": {"range": [1e7, 1e8], "scale": "log"}},
    "fixed": {"L": 2.0},
    "design": "lhs",
    "samples": 40,
    "seed": 3,
    "split": {"strategy": "random", "validation": 0.15, "test": 0.15},
}
BAR = {"L": 2.0, "EA": 2.1e7, "q": 1000.0, "P": 5000.0}


def make_dataset(root: Path, sweep: dict, elements: int = 16) -> Path:
    cases_path = root / "cases.json"
    cases_path.write_text(json.dumps({"cases": design.build(sweep)}), encoding="utf-8")
    out = root / "dataset"
    with open(root / "sweep.log", "w", encoding="utf-8") as log:
        stdout, sys.stdout = sys.stdout, log
        try:
            code = run_sweep.main(["--cases", str(cases_path), "--backend", "bar-1d", "--elements", str(elements), "--out", str(out)])
        finally:
            sys.stdout = stdout
    if code != 0:
        raise RuntimeError("the reference sweep failed")
    return out


def rewrite(dataset: Path, edit, rehash: bool = True) -> Path:
    """Copy a dataset, apply ``edit`` to its cases and, unless asked not to, refresh the hash."""
    target = dataset.parent / f"{dataset.name}-{edit.__name__}"
    target.mkdir()
    cases = [json.loads(line) for line in (dataset / "cases.jsonl").read_text(encoding="utf-8").splitlines()]
    edit(cases)
    (target / "cases.jsonl").write_text("".join(json.dumps(c) + "\n" for c in cases), encoding="utf-8")
    provenance = json.loads((dataset / "provenance.json").read_text(encoding="utf-8"))
    if rehash:
        provenance["files"]["cases.jsonl"] = run_sweep.sha256(target / "cases.jsonl")
    (target / "provenance.json").write_text(json.dumps(provenance), encoding="utf-8")
    return target


def copy_train_into_test(cases):
    train = next(c for c in cases if c["split"] == "train")
    duplicate = copy.deepcopy(train)
    duplicate.update(id="case-copy", group="case-copy", split="test")
    cases.append(duplicate)


def split_one_group(cases):
    test = next(c for c in cases if c["split"] == "test")
    test["group"] = next(c for c in cases if c["split"] == "train")["group"]


def edit_after_sweep(cases):
    cases[0]["outputs"]["tip_displacement"] *= 1.01


def mix_meshes(cases):
    cases[1]["solver"]["elements"] = 8


def non_finite_output(cases):
    cases[2]["outputs"]["strain_energy"] = math.nan


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        clean = make_dataset(root, SWEEP)
        clean_report = check(clean, 1e-6, [])
        defects = {
            "training-case-in-test-set": check(rewrite(clean, copy_train_into_test), 1e-6, []),
            "group-split-across-sets": check(rewrite(clean, split_one_group), 1e-6, []),
            "data-edited-after-sweep": check(rewrite(clean, edit_after_sweep, rehash=False), 1e-6, []),
            "mixed-meshes": check(rewrite(clean, mix_meshes), 1e-6, []),
            "non-finite-output": check(rewrite(clean, non_finite_output), 1e-6, []),
            "extrapolation-test-that-does-not-extrapolate": check(clean, 1e-6, ["P"]),
        }
        extrapolation_root = root / "extrapolation"
        extrapolation_root.mkdir()
        extrapolation = make_dataset(
            extrapolation_root,
            {**SWEEP, "split": {"strategy": "extrapolation", "parameter": "P", "validation": 0.15, "test": 0.2}},
        )
        extrapolation_report = check(extrapolation, 1e-6, ["P"])

    h, values = run_backend("bar-1d", BAR, [8, 16, 32, 64], "strain_energy")
    converged = analyse(h, values, expected=2.0, order_tolerance=0.3, gci_limit=1e-4)
    coarse_h, coarse_values = run_backend("bar-1d", BAR, [1, 2, 4], "strain_energy")
    coarse = analyse(coarse_h, coarse_values, expected=2.0, order_tolerance=0.3, gci_limit=1e-4)
    oscillating = analyse([0.4, 0.2, 0.1, 0.05], [1.00, 1.08, 1.02, 1.07], expected=2.0, order_tolerance=0.3, gci_limit=1e-4)

    checks = [
        {"name": "clean-dataset-passes", "passed": clean_report["passed"], "issues": clean_report["issues"]},
        {"name": "extrapolation-split-passes", "passed": extrapolation_report["passed"], "issues": extrapolation_report["issues"]},
        {"name": "strain-energy-order-2", "value": converged["observed_order"], "passed": converged["passed"]},
        {"name": "gci-below-0.01-percent", "value": converged["gci_fine"], "passed": converged["gci_fine"] < 1e-4},
    ]
    mutations = [
        {"name": name, "detected": not report["passed"], "issues": report["issues"][:2]}
        for name, report in defects.items()
    ]
    mutations += [
        {"name": "mesh-too-coarse", "gci": coarse["gci_fine"], "detected": not coarse["passed"]},
        {"name": "quantity-does-not-converge", "monotone": oscillating["monotone"], "detected": not oscillating["passed"]},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    report = {
        "skill": "verify-solver-data",
        "dataset": {"cases": clean_report["cases"], "splits": clean_report["splits"], "warnings": clean_report["warnings"]},
        "convergence": {"h": converged["h"], "values": converged["values"], "observed_order": converged["observed_order"],
                        "extrapolated": converged["extrapolated"], "gci_fine": converged["gci_fine"]},
        "checks": checks,
        "mutations": mutations,
        "passed": passed,
    }
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
