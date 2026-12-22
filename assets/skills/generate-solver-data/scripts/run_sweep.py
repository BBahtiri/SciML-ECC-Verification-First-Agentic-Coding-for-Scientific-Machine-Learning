"""Run a sampling design through a solver backend and write a dataset with provenance.

Usage:
    python run_sweep.py --cases cases.json --backend bar-1d --elements 32 --out DATASET_DIR
    python run_sweep.py --cases cases.json --backend fenicsx-heat-2d --elements 32 --out DATASET_DIR
    python run_sweep.py --cases cases.json --backend moose-consolidation --elements 50 --out DATASET_DIR

``cases.json`` comes from design.py. The dataset directory receives

* ``cases.jsonl``: one line per case with its id, split, group, parameters,
  solver outputs and solver metadata (backend, version, elements, runtime);
* ``provenance.json``: the command, the backend and its version, Python and
  platform, the git commit of the working directory when there is one, a
  hash of the design, and a SHA-256 hash of every data file.

Backends: ``bar-1d`` (pure Python, always available) and ``fenicsx-heat-2d``
(needs dolfinx). Exits 0 when every case solved, 1 when any case failed, and
2 on usage errors.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
# The MOOSE backends live in the run-moose-solver skill.
sys.path.append(str(Path(__file__).resolve().parents[2] / "run-moose-solver" / "scripts"))

BACKENDS = {
    "bar-1d": "backend_bar",
    "fenicsx-heat-2d": "backend_fenicsx",
    "moose-acoustic": "backend_moose_acoustic",
    "moose-bilayer": "backend_moose_bilayer",
    "moose-consolidation": "backend_moose_consolidation",
    "moose-phase-field": "backend_moose_phase_field",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_commit() -> str | None:
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() or None if result.returncode == 0 else None


def load_backend(name: str) -> Any:
    if name not in BACKENDS:
        raise ValueError(f"unknown backend {name!r}; choose from {sorted(BACKENDS)}")
    return __import__(BACKENDS[name])


def backend_version(backend: Any) -> str:
    version = getattr(backend, "VERSION", None)
    return version if version is not None else backend.version()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a solver sweep and record provenance")
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--backend", required=True)
    parser.add_argument("--elements", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mms", action="store_true", help="manufactured-solution mode, where the backend has one")
    args = parser.parse_args(argv)
    try:
        backend = load_backend(args.backend)
        cases = json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
        version = backend_version(backend)
    except (OSError, ValueError, KeyError, ImportError) as error:
        print(json.dumps({"error": str(error)}))
        return 2

    args.out.mkdir(parents=True, exist_ok=True)
    lines, failures = [], []
    for case in cases:
        started = time.perf_counter()
        try:
            options = {"mms": True} if args.mms else {}
            outputs = backend.solve(case["parameters"], args.elements, **options)
        except Exception as error:  # noqa: BLE001 - record the failure and keep sweeping
            failures.append({"id": case["id"], "error": f"{type(error).__name__}: {error}"})
            continue
        lines.append(
            {
                **case,
                "outputs": outputs,
                "solver": {
                    "backend": backend.NAME,
                    "version": version,
                    "elements": args.elements,
                    "mms": args.mms,
                    "runtime_s": round(time.perf_counter() - started, 6),
                },
            }
        )
    data_path = args.out / "cases.jsonl"
    data_path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    provenance = {
        "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "command": [Path(sys.argv[0]).name, *(argv if argv is not None else sys.argv[1:])],
        "backend": {"name": backend.NAME, "version": version, "elements": args.elements, "mms": args.mms},
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "git_commit": git_commit(),
        "design_sha256": sha256(args.cases),
        "files": {"cases.jsonl": sha256(data_path)},
        "cases": len(lines),
        "failures": failures,
    }
    (args.out / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"dataset": str(args.out), "cases": len(lines), "failures": failures}, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
