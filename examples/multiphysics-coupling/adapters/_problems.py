"""Load the reference problems of audit-multiphysics-coupling for the adapters here."""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[3] / "assets" / "skills" / "audit-multiphysics-coupling" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import coupled_problems  # noqa: E402,F401
