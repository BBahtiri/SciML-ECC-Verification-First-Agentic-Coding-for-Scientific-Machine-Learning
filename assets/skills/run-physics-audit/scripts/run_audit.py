"""Run the physics contracts of a problem spec on a model, without a reference.

Usage:
    python run_audit.py --spec SPEC.json --model ADAPTER.py [--budget 32] [--seed 0] [--contract ID ...]

The adapter is a Python file that defines ``predict(case)`` for field models,
``respond(path)`` for material models, and optionally ``residual(case)``; see
``references/adapter.md``. Every contract with a ``probe`` is run at the
nominal parameters and then searched over the parameter ranges of the spec for
the inputs that violate it most. Contracts without a probe are reported as
skipped, with the reason.

Prints a JSON report. Exits 0 when no contract fails or errors and at least
one ran, 1 otherwise, and 2 on usage errors.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parent))

from physics_contracts import Model, audit_spec  # noqa: E402


def load_adapter(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("physics_audit_adapter", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load adapter {path}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.resolve().parent))
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run physics contracts on a model")
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True, help="adapter file defining predict and/or respond")
    parser.add_argument("--budget", type=int, default=32, help="model evaluations per contract for the search")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--contract", action="append", help="run only these contract ids")
    args = parser.parse_args(argv)

    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        adapter = load_adapter(args.model)
    except (OSError, ValueError, ImportError, SyntaxError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    model = Model(
        predict=getattr(adapter, "predict", None),
        respond=getattr(adapter, "respond", None),
        residual=getattr(adapter, "residual", None),
    )
    if model.predict is None and model.respond is None:
        print(json.dumps({"error": "the adapter defines neither predict(case) nor respond(path)"}))
        return 2

    report = audit_spec(model, spec, budget=args.budget, seed=args.seed, only=args.contract)
    report["model"] = str(args.model)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
