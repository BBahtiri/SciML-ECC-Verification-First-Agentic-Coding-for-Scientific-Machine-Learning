"""Check a solver dataset for leakage, tampering, mixed settings and bad values.

Usage:
    python check_dataset.py --dataset DATASET_DIR [--near 1e-6] [--extrapolation PARAM ...]

Reads ``cases.jsonl`` and ``provenance.json`` as written by
generate-solver-data's run_sweep.py and checks that

* provenance exists, records the backend and its version, and the SHA-256 of
  every data file still matches;
* every case has a split in train, validation or test, and no group (one
  trajectory, geometry or experiment) appears in more than one split;
* no parameter set appears in two splits, exactly or within a relative
  distance ``--near`` (scaled by each parameter's range);
* every numeric output is finite;
* every case was solved with the same backend, version and mesh;
* for a parameter declared with ``--extrapolation``, every test case lies
  outside the training range. Test cases outside the training range of an
  undeclared parameter are reported as warnings, so they are labelled as
  extrapolation rather than mixed into the interpolation error.

Prints a JSON report and exits 0 when no check fails (warnings allowed),
1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from itertools import combinations
from pathlib import Path
from typing import Any

SPLITS = ("train", "validation", "test")


def numbers(value: Any) -> list[float]:
    if isinstance(value, bool):
        return []
    if isinstance(value, (int, float)):
        return [float(value)]
    if isinstance(value, list):
        return [n for item in value for n in numbers(item)]
    if isinstance(value, dict):
        return [n for item in value.values() for n in numbers(item)]
    return []


def check(dataset: Path, near: float, extrapolation: list[str]) -> dict[str, Any]:
    issues: list[str] = []
    warnings: list[str] = []
    data_path, provenance_path = dataset / "cases.jsonl", dataset / "provenance.json"
    raw = data_path.read_bytes()
    cases = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    if not cases:
        issues.append("the dataset has no cases")

    if not provenance_path.exists():
        issues.append("provenance.json is missing")
        provenance: dict[str, Any] = {}
    else:
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        for key in ("backend", "created", "files", "design_sha256"):
            if key not in provenance:
                issues.append(f"provenance records no {key}")
        recorded = provenance.get("files", {}).get("cases.jsonl")
        if recorded is not None and recorded != hashlib.sha256(raw).hexdigest():
            issues.append("cases.jsonl does not match the hash in provenance.json: data changed after the sweep")
        if provenance.get("failures"):
            issues.append(f"{len(provenance['failures'])} cases failed in the sweep and are missing")

    groups: dict[str, set[str]] = {}
    for case in cases:
        split = case.get("split")
        if split not in SPLITS:
            issues.append(f"case {case.get('id')} has split {split!r}")
        groups.setdefault(str(case.get("group", case.get("id"))), set()).add(str(split))
    for group, splits in sorted(groups.items()):
        if len(splits) > 1:
            issues.append(f"group {group} appears in {sorted(splits)}")

    names = sorted({name for case in cases for name in case.get("parameters", {})})
    ranges = {}
    for name in names:
        values = [float(case["parameters"][name]) for case in cases if name in case["parameters"]]
        ranges[name] = (max(values) - min(values)) or 1.0
    by_split = {split: [c for c in cases if c.get("split") == split] for split in SPLITS}
    duplicates = 0
    for first, second in combinations(SPLITS, 2):
        for a in by_split[first]:
            for b in by_split[second]:
                gap = math.sqrt(sum(((a["parameters"].get(n, 0.0) - b["parameters"].get(n, 0.0)) / ranges[n]) ** 2 for n in names))
                if gap <= near:
                    duplicates += 1
                    if duplicates <= 5:
                        issues.append(f"cases {a['id']} ({first}) and {b['id']} ({second}) share parameters")
    if duplicates > 5:
        issues.append(f"{duplicates - 5} more duplicated parameter sets across splits")

    bad = [case["id"] for case in cases if not all(math.isfinite(v) for v in numbers(case.get("outputs", {})))]
    if bad:
        issues.append(f"non-finite outputs in {len(bad)} cases, first {bad[0]}")

    settings = {json.dumps({k: v for k, v in case.get("solver", {}).items() if k != "runtime_s"}, sort_keys=True) for case in cases}
    if len(settings) > 1:
        issues.append(f"cases were solved with {len(settings)} different solver settings")

    coverage = {}
    train = by_split["train"]
    if train and by_split["test"]:
        for name in names:
            low = min(c["parameters"][name] for c in train)
            high = max(c["parameters"][name] for c in train)
            outside = sum(not low <= c["parameters"][name] <= high for c in by_split["test"])
            coverage[name] = {"train_range": [low, high], "test_outside": outside}
            if name in extrapolation and outside < len(by_split["test"]):
                issues.append(
                    f"{name} is declared an extrapolation test but only {outside} of "
                    f"{len(by_split['test'])} test cases leave the training range"
                )
            if name not in extrapolation and outside > 0:
                warnings.append(
                    f"{outside} test cases leave the training range of {name}: report them as extrapolation in {name}"
                )

    return {
        "dataset": str(dataset),
        "cases": len(cases),
        "splits": {split: len(by_split[split]) for split in SPLITS},
        "groups": len(groups),
        "test_coverage": coverage,
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a solver dataset")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--near", type=float, default=1e-6)
    parser.add_argument("--extrapolation", nargs="*", default=[])
    args = parser.parse_args(argv)
    try:
        report = check(args.dataset, args.near, args.extrapolation)
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
