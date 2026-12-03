"""Shared setup of the calibration tools: makes scripts/compare importable."""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "compare"))

import paths  # noqa: E402,F401
import runner  # noqa: E402,F401

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def pair_stream(cfg, target: str):
    """Traces of target (runs what is missing, see runner.prepare_traces) and
    their aligned instruction pairs (fastcomparison.pairs), or None."""
    import fastcomparison

    f = runner.prepare_traces(cfg, target)
    if f is None:
        return None
    return fastcomparison.pairs(
        f.machv_trace, f.rtl_trace, f.machv_dump, f.verilator_dump, runner.VERILATOR_ADDR_OFFSET
    )
