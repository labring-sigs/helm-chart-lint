#!/usr/bin/env python3
from __future__ import annotations

import runpy
import sys
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = SKILL_DIR.parents[1]
CHECKER = PROJECT_ROOT / "scripts" / "check-helm-charts.py"

if not CHECKER.is_file():
    print(f"checker not found: {CHECKER}", file=sys.stderr)
    raise SystemExit(2)

sys.argv[0] = str(CHECKER)
runpy.run_path(str(CHECKER), run_name="__main__")
