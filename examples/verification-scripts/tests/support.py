"""Helpers shared by the tests of the verification scripts."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
SKILLS = REPO / "assets" / "skills"


def run(script: Path, *args: str) -> tuple[int, dict[str, Any]]:
    result = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        timeout=300,
        check=False,
    )
    assert result.stdout, result.stderr
    return result.returncode, json.loads(result.stdout)


def planted_and_registered(skill: str, report: dict[str, Any]) -> tuple[set[str], set[str]]:
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in (REPO / "evals" / "cases").glob("*.json")]
    registered = {c["fixture"]["defect"] for c in cases if c.get("fixture", {}).get("skill") == skill}
    return {m["name"] for m in report["mutations"]}, registered


def source_codes(script: Path) -> set[str]:
    return set(re.findall(r'(?:\b(?:issue|warn)\(|"code": )"([a-z0-9-]+)"', script.read_text(encoding="utf-8")))


def documented_codes(path: Path) -> set[str]:
    return set(re.findall(r"^\| `([a-z0-9-]+)`\s*\| (?:issue|warning)", path.read_text(encoding="utf-8"), re.M))
