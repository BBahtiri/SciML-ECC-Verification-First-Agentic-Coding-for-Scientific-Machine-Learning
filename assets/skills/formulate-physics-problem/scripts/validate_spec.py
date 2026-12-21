"""Validate a physics problem specification and its physics contracts.

Usage:
    python validate_spec.py SPEC.json
    python validate_spec.py --contract CONTRACT.json

The schema check uses ``references/problem-spec.schema.json``. Semantic checks
then catch mistakes a schema cannot express, such as a contract that names a
field the problem does not define, or a coupled problem with no coupling block.

Prints a JSON report and exits 0 when valid, 1 when invalid, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCHEMA_PATH = (
    Path(__file__).resolve().parent.parent / "references" / "problem-spec.schema.json"
)

# Which contract kinds each executable probe check can test. Kept in step with
# CHECKS in run-physics-audit/scripts/physics_contracts.py.
PROBE_KINDS = {
    "boundary-value": {"boundary-condition"},
    "residual-1d": {"governing-equation"},
    "flux-balance-1d": {"conservation", "governing-equation"},
    "superposition": {"superposition"},
    "zero-input": {"zero-input"},
    "mirror-symmetry": {"symmetry"},
    "frame-invariance": {"frame-invariance"},
    "causality": {"causality"},
    "cyclic-dissipation": {"thermodynamic-admissibility"},
    "bounds": {"physical-bound"},
    "unit-scaling": {"unit-consistency"},
    "uncoupled-limit": {"coupling-consistency"},
    "resolution-convergence": {"resolution-convergence"},
    "adapter-residual": {"governing-equation", "conservation"},
    "limit-value": {"coupling-consistency", "physical-bound"},
    "interface-continuity": {"coupling-consistency", "boundary-condition"},
    "energy-balance": {"conservation", "thermodynamic-admissibility"},
}

COUPLED_FAMILIES = {
    "thermo-mechanics",
    "poro-mechanics",
    "phase-field-fracture",
    "fluid-structure-interaction",
    "electro-mechanics",
    "chemo-mechanics",
}


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def schema_errors(instance: Any, schema: dict[str, Any]) -> list[str]:
    try:
        from jsonschema import Draft202012Validator
    except ImportError as error:  # pragma: no cover - exercised only without jsonschema
        raise SystemExit(
            json.dumps(
                {
                    "valid": False,
                    "errors": ["jsonschema is not installed: pip install jsonschema"],
                }
            )
        ) from error
    validator = Draft202012Validator(schema)
    return [
        f"{'/'.join(str(part) for part in error.absolute_path) or '<root>'}: {error.message}"
        for error in sorted(validator.iter_errors(instance), key=lambda e: list(e.path))
    ]


def semantic_errors(spec: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    field_names = {field["name"] for field in spec.get("fields", [])}

    ids: list[str] = []
    for key in ("governingEquations", "boundaryConditions", "initialConditions", "contracts"):
        ids.extend(item["id"] for item in spec.get(key, []))
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    errors.extend(f"duplicate id: {item}" for item in duplicates)

    for contract in spec.get("contracts", []):
        for name in contract.get("appliesTo", []):
            if name not in field_names:
                errors.append(
                    f"contract {contract['id']} applies to unknown field {name}"
                )

    parameter_names = {parameter["name"] for parameter in spec.get("parameters", [])}
    for contract in spec.get("contracts", []):
        probe = contract.get("probe")
        if probe is None:
            continue
        if contract["kind"] not in PROBE_KINDS.get(probe["check"], set()):
            errors.append(
                f"contract {contract['id']}: probe check {probe['check']} does not test {contract['kind']}"
            )
        named = [probe["args"].get("field")] + list(probe["args"].get("fields") or [])
        for field in named:
            if field is not None and field not in field_names:
                errors.append(f"contract {contract['id']}: probe names unknown field {field}")
        for name in probe.get("fix", {}):
            if name not in parameter_names:
                errors.append(f"contract {contract['id']}: probe fixes unknown parameter {name}")
        for name in probe.get("vary", []):
            if name not in parameter_names:
                errors.append(f"contract {contract['id']}: probe varies unknown parameter {name}")
        if contract.get("requiresReference"):
            errors.append(
                f"contract {contract['id']}: a probe runs without a reference, so requiresReference must be false"
            )

    for condition in spec.get("initialConditions", []):
        if condition["field"] not in field_names:
            errors.append(
                f"initial condition {condition['id']} names unknown field {condition['field']}"
            )

    kind = spec.get("time", {}).get("kind")
    initial = spec.get("initialConditions", [])
    if kind == "transient" and not initial:
        errors.append("a transient problem needs at least one initial condition")
    if kind == "steady" and initial:
        errors.append("a steady problem must not define initial conditions")
    if kind == "transient" and not {"start", "end"} <= spec.get("time", {}).keys():
        errors.append("a transient problem needs time.start and time.end")

    coupled = COUPLED_FAMILIES.intersection(spec.get("physics", []))
    coupling = spec.get("coupling")
    if coupled and coupling is None:
        errors.append(
            f"coupled physics {sorted(coupled)} needs a coupling block"
        )
    if coupling is not None:
        for name in coupling.get("fields", []):
            if name not in field_names:
                errors.append(f"coupling names unknown field {name}")

    contracts = spec.get("contracts", [])
    if contracts and all(contract.get("requiresReference") for contract in contracts):
        errors.append(
            "at least one contract must be checkable without a reference solution"
        )

    return errors


def validate_spec(spec: Any) -> list[str]:
    errors = schema_errors(spec, load_schema())
    if errors:
        return errors
    return semantic_errors(spec)


def validate_contract(contract: Any) -> list[str]:
    schema = load_schema()
    contract_schema = {"$defs": schema["$defs"], "$ref": "#/$defs/contract"}
    contract_schema["$schema"] = schema["$schema"]
    return schema_errors(contract, contract_schema)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path)
    parser.add_argument(
        "--contract",
        action="store_true",
        help="validate a single physics contract instead of a full spec",
    )
    args = parser.parse_args(argv)

    try:
        instance = json.loads(args.path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"valid": False, "errors": [f"cannot read {args.path}: {error}"]}))
        return 2

    errors = validate_contract(instance) if args.contract else validate_spec(instance)
    print(json.dumps({"valid": not errors, "errors": errors}, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
