#!/usr/bin/env python3
"""Source-checkout entry point for the packaged SourceLore preflight guard.

The release ZIP ships the canonical implementation at
``sourcelore/scripts/intake_preflight.py``. Keep this thin wrapper so a clean
SourceLore checkout and an installed Skill use the same bytes.
"""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "skill" / "sourcelore" / "scripts" / "intake_preflight.py"),
        run_name="__main__",
    )
