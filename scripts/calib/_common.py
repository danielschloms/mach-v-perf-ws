"""Shared setup of the calibration tools: makes scripts/compare importable."""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "compare"))

import paths  # noqa: E402,F401
import runner  # noqa: E402,F401

ANSI = re.compile(r"\x1b\[[0-9;]*m")
