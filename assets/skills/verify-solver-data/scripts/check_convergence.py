"""Observed order of convergence, Richardson extrapolation and grid convergence index.

Usage:
    python check_convergence.py --data SERIES.json
    python check_convergence.py --backend bar-1d --parameters '{"L": 2, "EA": 2.1e7, "q": 1000, "P": 5000}' \
        --elements 8 16 32 --quantity strain_energy --expected-order 2

SERIES.json: {"quantity": "...", "h": [coarse, medium, fine], "values": [...], "expected_order": 2}
with a constant refinement ratio r = h_coarse / h_medium = h_medium / h_fine.

From three solutions f1 (fine), f2, f3 (coarse) the observed order is
p = ln((f3 - f2) / (f2 - f1)) / ln(r), the extrapolated value is
f1 + (f1 - f2) / (r^p - 1), and the fine-grid convergence index is
GCI = 1.25 |(f1 - f2) / f1| / (r^p - 1) (Roache's safety factor 1.25 for
three grids). With more than three solutions, the last three are used and
the order is reported for every triple.

``--backend`` runs the backends of the generate-solver-data skill, which
must be installed next to this one. Exits 0 when the observed order is
within --order-tolerance of the expected order and the GCI is below --gci.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Sequence

SAFETY_FACTOR = 1.25


def triple(h: Sequence[float], values: Sequence[float]) -> dict[str, float]:
    """Order, extrapolation and GCI from (coarse, medium, fine)."""
    (h3, h2, h1), (f3, f2, f1) = h, values
    r21, r32 = h2 / h1, h3 / h2
    if abs(r21 - r32) > 1e-9 * r21:
        raise ValueError("this estimate needs a constant refinement ratio")
    r = r21
    d21, d32 = f1 - f2, f2 - f3
    if d21 == 0.0 and d32 == 0.0:
        return {"order": math.inf, "extrapolated": f1, "gci": 0.0, "ratio": r, "monotone": True}
    if d21 == 0.0 or d32 / d21 <= 0.0:
        return {"order": math.nan, "extrapolated": math.nan, "gci": math.inf, "ratio": r, "monotone": False}
    order = math.log(d32 / d21) / math.log(r)
    growth = r**order - 1.0
    extrapolated = f1 + d21 / growth
    gci = SAFETY_FACTOR * abs(d21 / f1) / growth if f1 != 0.0 else math.inf
    return {"order": order, "extrapolated": extrapolated, "gci": gci, "ratio": r, "monotone": True}


def analyse(h: Sequence[float], values: Sequence[float], expected: float, order_tolerance: float, gci_limit: float) -> dict[str, Any]:
    if len(h) != len(values) or len(h) < 3:
        raise ValueError("need at least three mesh sizes with one value each")
    order = sorted(zip(h, values), key=lambda item: -item[0])
    hs, vs = [item[0] for item in order], [item[1] for item in order]
    triples = [triple(hs[i : i + 3], vs[i : i + 3]) for i in range(len(hs) - 2)]
    finest = triples[-1]
    order_ok = math.isfinite(finest["order"]) and abs(finest["order"] - expected) <= order_tolerance
    exact_ok = math.isinf(finest["order"]) and finest["gci"] == 0.0
    return {
        "h": hs,
        "values": vs,
        "triples": triples,
        "observed_order": finest["order"],
        "expected_order": expected,
        "extrapolated": finest["extrapolated"],
        "gci_fine": finest["gci"],
        "monotone": all(t["monotone"] for t in triples),
        "passed": (order_ok and finest["gci"] <= gci_limit) or exact_ok,
    }


def run_backend(name: str, parameters: dict[str, float], elements: list[int], quantity: str) -> tuple[list[float], list[float]]:
    sibling = Path(__file__).resolve().parents[2] / "generate-solver-data" / "scripts"
    sys.path.insert(0, str(sibling))
    module = {"bar-1d": "backend_bar", "fenicsx-heat-2d": "backend_fenicsx"}[name]
    backend = __import__(module)
    length = float(parameters.get("L", 1.0))
    h = [length / n for n in elements]
    values = [float(backend.solve(parameters, n)[quantity]) for n in elements]
    return h, values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mesh convergence: observed order and GCI")
    parser.add_argument("--data", type=Path)
    parser.add_argument("--backend")
    parser.add_argument("--parameters", type=json.loads)
    parser.add_argument("--elements", type=int, nargs="+")
    parser.add_argument("--quantity")
    parser.add_argument("--expected-order", type=float)
    parser.add_argument("--order-tolerance", type=float, default=0.3)
    parser.add_argument("--gci", type=float, default=0.01, help="largest acceptable fine-grid GCI")
    args = parser.parse_args(argv)
    try:
        if args.data is not None:
            series = json.loads(args.data.read_text(encoding="utf-8"))
            h, values = series["h"], series["values"]
            expected = args.expected_order if args.expected_order is not None else float(series["expected_order"])
            quantity = series.get("quantity")
        else:
            if not (args.backend and args.parameters and args.elements and args.quantity and args.expected_order):
                raise ValueError("give --data, or --backend, --parameters, --elements, --quantity and --expected-order")
            h, values = run_backend(args.backend, args.parameters, args.elements, args.quantity)
            expected, quantity = args.expected_order, args.quantity
        report = {"quantity": quantity, **analyse(h, values, expected, args.order_tolerance, args.gci)}
    except (OSError, ValueError, KeyError, ImportError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
