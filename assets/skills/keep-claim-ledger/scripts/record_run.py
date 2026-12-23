"""Write the record of one run, which a claim can point to later.

Usage:
    python record_run.py RUN_DIR --config CONFIG.json --metrics METRICS.json --seed 0
                         [--status finished|failed]

Writes RUN_DIR/run.json with the resolved configuration, the seed, the
metrics, the git commit, whether tracked files differed from that commit,
and the time. An existing record is never overwritten. Call it at the end of
the run, also when the run failed.

Exits 0 when the record was written, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import datetime
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any


def git(*args: str) -> str | None:
    try:
        result = subprocess.run(["git", *args], capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def record(directory: Path, config: dict[str, Any], metrics: dict[str, Any], seed: int | None, status: str, commit: str | None, dirty: bool) -> Path:
    if not isinstance(config, dict) or not isinstance(metrics, dict):
        raise ValueError("config and metrics must be JSON objects")
    path = directory / "run.json"
    if path.exists():
        raise ValueError(f"{path} exists; a record is never overwritten")
    directory.mkdir(parents=True, exist_ok=True)
    content = {
        "id": directory.name,
        "status": status,
        "config": config,
        "seed": seed,
        "commit": commit,
        "dirty": dirty,
        "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "platform": f"Python {platform.python_version()}, {platform.system()} {platform.machine()}",
        "metrics": metrics,
    }
    path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the record of one run")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--status", choices=("finished", "failed"), default="finished")
    args = parser.parse_args(argv)
    try:
        config, metrics = (json.loads(p.read_text(encoding="utf-8")) for p in (args.config, args.metrics))
        dirty = git("status", "--porcelain", "--untracked-files=no")
        path = record(args.directory, config, metrics, args.seed, args.status, git("rev-parse", "HEAD"), dirty is None or dirty != "")
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps({"written": str(path)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
