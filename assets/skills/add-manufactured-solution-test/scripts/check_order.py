"""Observed order of convergence from errors against a known solution.

Usage:
    python check_order.py ERRORS.json [--tolerance 0.2]

ERRORS.json: {"expected_order": {"u": 2},
              "levels": [{"h": 0.1, "errors": {"u": 1.2e-2}}, {"h": 0.05, ...}, ...]}

``h`` is whatever was refined: the mesh size, the time step, or both together
when the time step follows the mesh. Each error is one norm of one field
against the exact solution; list several norms as several entries. Between
two levels the order is ln(e1 / e2) / ln(h1 / h2). The finest pair decides.

This needs the exact solution. When there is none, use check_convergence.py
of verify-solver-data, which works from a quantity on three meshes.

Prints a JSON report whose issues each carry a code. Exits 0 when there are
no issues, 1 otherwise, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

MIN_LEVELS = 3
ROUND_OFF = 1e-12  # errors this small, relative to the exact field, are rounding


def check(data: dict[str, Any], tolerance: float = 0.2) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    levels = sorted(data["levels"], key=lambda level: -float(level["h"]))
    sizes = [float(level["h"]) for level in levels]
    if any(not math.isfinite(h) or h <= 0 for h in sizes) or len(set(sizes)) != len(sizes):
        raise ValueError("every level needs its own positive h")
    if len(levels) < MIN_LEVELS:
        issues.append({"code": "too-few-levels", "message": f"{len(levels)} levels; use at least {MIN_LEVELS}"})
    rows = {}
    for name, expected in data["expected_order"].items():
        errors = [float(level["errors"][name]) for level in levels]
        if any(math.isnan(e) or e < 0 for e in errors):
            raise ValueError(f"errors of {name} must be zero or positive")
        orders = [math.log(a / b) / math.log(p / q) if a > 0 and b > 0 and math.isfinite(a) and math.isfinite(b) else None
                  for a, b, p, q in zip(errors, errors[1:], sizes, sizes[1:])]
        observed = orders[-1] if orders else None
        rows[name] = {"h": sizes, "errors": errors, "orders": orders, "observed_order": observed, "expected_order": expected}
        if errors[-1] <= ROUND_OFF:
            warnings.append({"code": "at-round-off", "message": f"{name}: the finest error is rounding, so its order means nothing; use coarser levels or a field the scheme cannot represent exactly"})
            if len(errors) >= 2 and max(errors) <= ROUND_OFF:
                issues.append({"code": "no-order-measurable", "message": f"{name}: every level is exact"})
        elif observed is None:
            issues.append({"code": "no-order-measurable", "message": f"{name}: the errors give no order"})
        elif observed < float(expected) - tolerance:
            what = "does not converge" if observed < tolerance else f"converges at order {observed:.2f}"
            issues.append({"code": "order-too-low", "message": f"{name} {what}, expected {float(expected):g}"})
        elif observed > float(expected) + 2 * tolerance:
            warnings.append({"code": "order-too-high", "message": f"{name} converges at order {observed:.2f}, expected {float(expected):g}: not yet asymptotic, or a leading error term vanishes for this field"})
    return {"fields": rows, "issues": issues, "warnings": warnings, "passed": not issues}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Observed order of convergence against a known solution")
    parser.add_argument("errors", type=Path)
    parser.add_argument("--tolerance", type=float, default=0.2)
    args = parser.parse_args(argv)
    try:
        report = check(json.loads(args.errors.read_text(encoding="utf-8")), args.tolerance)
    except KeyError as error:
        print(json.dumps({"error": f"missing field {error}"}))
        return 2
    except (OSError, ValueError, TypeError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
