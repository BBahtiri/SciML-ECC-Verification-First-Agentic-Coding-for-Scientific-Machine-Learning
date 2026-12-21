"""Check which frameworks for a Physics AI method are installed here.

Usage:
    python check_environment.py --method neural-operator
    python check_environment.py --all

Reads references/frameworks.json, looks up each candidate framework with
importlib.metadata (nothing is imported), compares the installed version
with the version the map was checked against, and checks the running Python
against the framework's requirement. Prints JSON. Exit code 0 when at least
one candidate for the method is installed and usable, 1 when none is, 2 on
bad input.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

MAP = Path(__file__).resolve().parent.parent / "references" / "frameworks.json"


def load_map(path: Path = MAP) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    for method, entries in data["methods"].items():
        for entry in entries:
            if entry["framework"] not in data["frameworks"]:
                raise ValueError(f"method {method} names unknown framework {entry['framework']}")
    return data


def release(version: str) -> tuple[int, ...]:
    parts = []
    for piece in version.split("."):
        match = re.match(r"\d+", piece)
        if not match:
            break
        parts.append(int(match.group()))
    return tuple(parts)


def python_satisfies(requirement: str | None, current: tuple[int, ...]) -> bool:
    if not requirement:
        return True
    for clause in requirement.split(","):
        match = re.fullmatch(r"\s*(>=|<=|<|>|==)\s*([\d.]+)\s*", clause)
        if not match:
            raise ValueError(f"cannot read Python requirement {requirement!r}")
        op, bound = match.group(1), release(match.group(2))
        here = current[: len(bound)]
        ok = {
            ">=": here >= bound,
            ">": here > bound,
            "<=": here <= bound,
            "<": here < bound,
            "==": here == bound,
        }[op]
        if not ok:
            return False
    return True


def installed_version(distribution: str, module: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        pass
    if importlib.util.find_spec(module) is not None:
        return "unknown"
    return None


def check_framework(name: str, spec: dict[str, Any], python: tuple[int, ...]) -> dict[str, Any]:
    found = installed_version(spec["distribution"], spec["import"])
    report: dict[str, Any] = {
        "framework": name,
        "import": spec["import"],
        "mapped_version": spec["version"],
        "installed": found,
        "python_ok": python_satisfies(spec.get("python"), python),
        "install": spec["install"],
        "docs": spec["docs"],
        "notes": [],
    }
    if found and found != "unknown":
        have, mapped = release(found), release(spec["version"])
        if have[:1] != mapped[:1] or (have[0] == 0 and have[:2] != mapped[:2]):
            report["notes"].append(
                f"installed {found} differs from mapped {spec['version']} in a breaking position; check the changelog before using the entry points below"
            )
        elif have < mapped:
            report["notes"].append(f"installed {found} is older than mapped {spec['version']}")
    if not report["python_ok"]:
        report["notes"].append(f"requires Python {spec['python']}")
    if spec.get("handover"):
        report["handover"] = spec["handover"]
    report["usable"] = bool(found) and report["python_ok"]
    return report


def check(method: str | None, data: dict[str, Any], python: tuple[int, ...] | None = None) -> dict[str, Any]:
    python = python or sys.version_info[:3]
    if method is None:
        names = list(data["frameworks"])
        entries = {name: None for name in names}
    else:
        if method not in data["methods"]:
            raise ValueError(f"unknown method {method}; known: {', '.join(data['methods'])}")
        entries = {entry["framework"]: entry for entry in data["methods"][method]}
    candidates = []
    for name, entry in entries.items():
        report = check_framework(name, data["frameworks"][name], python)
        if entry:
            report["entry"] = entry["entry"]
            report["note"] = entry["note"]
        candidates.append(report)
    return {
        "method": method,
        "map_checked": data["checkedAt"],
        "python": ".".join(str(p) for p in python),
        "candidates": candidates,
        "usable": [c["framework"] for c in candidates if c["usable"]],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check installed frameworks for a Physics AI method")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--method")
    group.add_argument("--all", action="store_true")
    parser.add_argument("--map", type=Path, default=MAP)
    args = parser.parse_args(argv)
    try:
        report = check(None if args.all else args.method, load_map(args.map))
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["usable"] else 1


if __name__ == "__main__":
    sys.exit(main())
