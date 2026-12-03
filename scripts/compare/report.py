"""Markdown report of a runner.py run: one table row per target, plus totals.

Written to paths.OUT_DIR (<repo>/out, gitignored) as <suite>_<YYYYmmdd-HHMMSS>.md.
"""

import datetime
import pathlib
import subprocess

import paths
from fastcomparison import CmpResult
from vector_stats import UNIT_ORDER


def _git_rev(repo: pathlib.Path) -> str:
    """Short HEAD, with "-dirty" when tracked files differ."""
    try:
        rev = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no", "--ignore-submodules=dirty"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "?"
    return rev + ("-dirty" if dirty else "")


def _row(target: str, r: CmpResult | None) -> str:
    if r is None:
        return f"| {target} | FAILED | | | | | | | |"
    vec_pct = 100 * r.vstats.count / r.n_instrs if r.n_instrs else 0.0
    status = f"DESYNC ({r.n_desync})" if r.n_desync else ("exact" if r.sum_diff == 0 else "")
    return (
        f"| {target} | {r.cpi_machv:.4f} | {r.cpi_verilator:.4f} | {r.cpi_error_pct:+.3f} | "
        f"{r.sum_diff} | {r.adi:.4f} | {r.n_instrs} | {vec_pct:.1f} | {status} |"
    )


def _unit_table(results: dict[str, CmpResult | None]) -> list[str]:
    """Vector ASD per unit and target (only targets with a vector ASD)."""
    rows = []
    units = [u for u in UNIT_ORDER if any(r and r.vstats.units.get(u) for r in results.values())]
    for target, r in results.items():
        if r is None or not r.vstats.asd:
            continue
        cells = []
        for u in units:
            s = r.vstats.units.get(u)
            cells.append(f"{s.asd}" + (f" ({s.masked} m)" if s and s.masked else "") if s else "")
        rows.append(f"| {target} | " + " | ".join(cells) + " |")
    if not rows:
        return []
    return [
        "",
        "## Vector ASD per unit",
        "",
        "Only targets with a vector ASD; `(n m)`: n masked instructions of the unit.",
        "",
        "| Target | " + " | ".join(units) + " |",
        "|---|" + "---:|" * len(units),
        *rows,
    ]


def write_report(
    suite: str, results: dict[str, CmpResult | None], machv: pathlib.Path, machv_args: tuple[str, ...]
) -> pathlib.Path:
    now = datetime.datetime.now()
    paths.OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = paths.OUT_DIR / f"{suite}_{now:%Y%m%d-%H%M%S}.md"

    ok = {t: r for t, r in results.items() if r is not None}
    total_asd = sum(r.sum_diff for r in ok.values())
    total_n = sum(r.n_instrs for r in ok.values())
    n_exact = sum(1 for r in ok.values() if r.sum_diff == 0)
    failed = [t for t, r in results.items() if r is None]

    lines = [
        f"# Mach-V vs RTL: {suite}",
        "",
        f"- Date: {now:%Y-%m-%d %H:%M:%S}",
        f"- Mach-V: `{machv.relative_to(paths.ROOT) if machv.is_relative_to(paths.ROOT) else machv}`"
        + (f" `{' '.join(machv_args)}`" if machv_args else "")
        + f", mach-v {_git_rev(paths.MACHV_DIR)}",
        f"- RTL: `{paths.VERILATOR_MODEL.relative_to(paths.ROOT)}` ({paths.SCALAR_CORE} + Vicuna2, "
        f"zvl{paths.VLEN}b, lane {paths.VLANE}), workspace {_git_rev(paths.ROOT)}",
        f"- Targets: {len(results)}, exact: {n_exact}, failed: {len(failed)}"
        + (f" ({', '.join(failed)})" if failed else ""),
        f"- Total ASD: {total_asd} over {total_n} instructions"
        + (f" (ADI {total_asd / total_n:.4f})" if total_n else ""),
        "",
        "CPI error = CPI Mach-V / CPI RTL − 1. ASD = Σ |dMach-V − dRTL| per instruction, "
        "ADI = ASD per instruction. Vec % = share of vector instructions.",
        "",
        "| Target | CPI Mach-V | CPI RTL | CPI err % | ASD | ADI | Instrs | Vec % | Status |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
        *(_row(t, r) for t, r in results.items()),
        *_unit_table(results),
        "",
    ]
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
