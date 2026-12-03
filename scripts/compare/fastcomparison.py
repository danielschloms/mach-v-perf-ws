"""Per-instruction comparison of a Mach-V timing trace against an RTL retire trace.

Inputs (compact binary traces, tracefmt.py / doc/trace-format.md):
  * Mach-V timing trace (kind 1): PC and the model's stage times per executed
    instruction (MACHV_PERF_TRACE=<file>),
  * RTL retire trace (kind 0): PC and retire cycle per retired instruction
    (testbench --itrace-bin),
  * the objdumps of both ELFs: match labels, symbols, encodings and names.

Only the region between the labels address_match_start and address_match_end
is compared. Per instruction, the Mach-V delta is the difference of the cycle
stage (Vicuna2: EX_stg) to the previous instruction, and the RTL delta the
difference of the retire cycle. pairs() yields the aligned instructions;
compare_fast() sums them up (CPI on both sides, ASD = sum |dE - dV|, vector
statistics) and writes only the differing instructions to the diff file.
"""

import bisect
import pathlib
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from decode import read_program
from tracefmt import KIND_RTL, KIND_TIMING, TraceFile
from util import blue, error, green, red, success, warn
from vector_stats import VectorStats

START_LABEL = "address_match_start"
END_LABEL = "address_match_end"
CYCLE_STAGE = "EX_stg"
RTL_CYCLE = "cycle"


class ParseException(Exception):
    def __str__(self):
        return "ParseException" + (f": {self.args[0]}" if self.args else "")


@dataclass
class CmpResult:
    cpi_machv: float
    cpi_verilator: float
    sum_diff: int
    n_instrs: int
    vstats: VectorStats = field(default_factory=VectorStats)
    n_desync: int = 0  # instruction pairs that differ (function + offset)

    @property
    def cpi_error_pct(self) -> float:
        return (self.cpi_machv / self.cpi_verilator - 1) * 100

    @property
    def adi(self) -> float:
        return self.sum_diff / self.n_instrs

    def printout(self, name: str) -> None:
        # NOTE: scripts/calib/*.py parse "CPI Mach-V <x> | CPI RTL <y> | CPI Error <z>% | ASD <n>".
        abs_err = abs(self.cpi_error_pct)
        col_err = red if abs_err >= 5.0 else blue if abs_err >= 2.5 else green
        col_adi = red if self.adi >= 0.25 else blue if self.adi >= 0.1 else green
        success(
            name,
            f"CPI Mach-V {self.cpi_machv:.4f} | CPI RTL {self.cpi_verilator:.4f} | "
            f"CPI Error {col_err(f'{self.cpi_error_pct:.4f}')}% | ASD {self.sum_diff} | "
            f"ADI {col_adi(f'{self.adi:.4f}')}",
        )
        for line in self.vstats.lines(self.n_instrs, self.sum_diff):
            print(line)


# --------------------------------------------------------------------------
# Objdumps
# --------------------------------------------------------------------------
ADDR_MASK = 0x7FFFFFFF  # the Vicuna2 testbench ignores bit 31: code runs at both aliases


class SymbolMap:
    """PC -> (function, offset), from the symbol lines of an objdump.

    The Mach-V and RTL binaries are linked separately (different runtimes), so
    the same instruction has different absolute PCs and immediates; its
    position relative to its function is the same on both sides."""

    def __init__(self, dump_file: pathlib.Path, offset: int = 0):
        syms = []
        with open(dump_file, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"([0-9a-f]+) <([^>]+)>:", line)
                if m:
                    syms.append((int(m.group(1), 16) & ADDR_MASK, m.group(2)))
        syms.sort()
        self.addrs = [a for a, _ in syms]
        self.names = [n for _, n in syms]
        self.offset = offset

    def locate(self, pc: int) -> tuple[str, int]:
        pc = (pc - self.offset) & ADDR_MASK
        i = bisect.bisect_right(self.addrs, pc) - 1
        return (self.names[i], pc - self.addrs[i]) if i >= 0 else ("?", pc)


def read_label_addresses(dump_file: pathlib.Path) -> tuple[int, int]:
    """(start, end) addresses of the match labels in an objdump; 0 if missing."""
    start = end = 0
    with open(dump_file, encoding="utf-8") as f:
        for line in f:
            if f"<{START_LABEL}>:" in line:
                start = int(line.split(" ")[0], 16)
            elif f"<{END_LABEL}>:" in line:
                end = int(line.split(" ")[0], 16)
    if not start or not end:
        raise ParseException(f"{START_LABEL}/{END_LABEL} not found in {dump_file}")
    return start, end


# --------------------------------------------------------------------------
# Aligned instruction pairs
# --------------------------------------------------------------------------
@dataclass
class Pair:
    """One instruction of the match region on both sides."""

    pc: int  # Mach-V PC
    name: str  # riscv-opcodes name (decode.py)
    enc: int  # Mach-V encoding
    pc_v: int  # RTL PC (as in the RTL trace)
    enc_v: int  # RTL encoding (objdump)
    d_m: int  # Mach-V cycles since the previous instruction (cycle stage)
    d_v: int  # RTL cycles since the previous retire
    same: bool  # same function + offset on both sides
    stages: list[int]  # Mach-V stage times (TraceFile.value_columns); reused, copy to keep


@dataclass
class PairStream:
    """Iterator over the aligned pairs, plus what the summary needs afterwards."""

    machv: TraceFile
    rtl: TraceFile
    start_m: int = 0  # Mach-V cycle-stage time at the start label
    start_v: int = 0  # RTL retire cycle at the start label
    end_m: int = 0  # last Mach-V cycle-stage time inside the region
    end_v: int = 0
    reached_end_m: bool = False
    reached_end_v: bool = False
    pairs: Iterator[Pair] | None = None

    def __iter__(self) -> Iterator[Pair]:
        return self.pairs


def pairs(
    machv_trace: pathlib.Path,
    rtl_trace: pathlib.Path,
    machv_dump: pathlib.Path,
    rtl_dump: pathlib.Path,
    rtl_addr_offset: int = 0,
    cycle_stage: str = CYCLE_STAGE,
) -> PairStream:
    """Aligned instruction pairs between the match labels (lazy)."""
    m_tr, v_tr = TraceFile(machv_trace), TraceFile(rtl_trace)
    if m_tr.kind != KIND_TIMING or v_tr.kind != KIND_RTL:
        raise ParseException(f"trace kinds {m_tr.kind}/{v_tr.kind}, expected {KIND_TIMING}/{KIND_RTL}")
    cyc_m, cyc_v = m_tr.index(cycle_stage), v_tr.index(RTL_CYCLE)
    m_start, m_end = read_label_addresses(machv_dump)
    v_start, v_end = (a + rtl_addr_offset for a in read_label_addresses(rtl_dump))
    prog_m, prog_v = read_program(machv_dump), read_program(rtl_dump)
    sym_m, sym_v = SymbolMap(machv_dump), SymbolMap(rtl_dump, rtl_addr_offset)
    stream = PairStream(m_tr, v_tr)

    def gen() -> Iterator[Pair]:
        it_m, it_v = m_tr.records(), v_tr.records()
        for pc, vals in it_m:
            if pc == m_start:
                prev_m = stream.start_m = stream.end_m = vals[cyc_m]
                break
        else:
            raise ParseException("no Mach-V start address")
        for pc, vals in it_v:
            if pc == v_start:
                prev_v = stream.start_v = stream.end_v = vals[cyc_v]
                break
        else:
            raise ParseException("no RTL start address")
        for (pc_m, vm), (pc_v, vv) in zip(it_m, it_v):
            if pc_m == m_end or pc_v == v_end:
                stream.reached_end_m, stream.reached_end_v = pc_m == m_end, pc_v == v_end
                return
            enc, name = prog_m.get(pc_m, (0, "?"))
            enc_v = prog_v.get((pc_v - rtl_addr_offset) & ADDR_MASK, (0, "?"))[0]
            d_m, d_v = vm[cyc_m] - prev_m, vv[cyc_v] - prev_v
            prev_m = stream.end_m = vm[cyc_m]
            prev_v = stream.end_v = vv[cyc_v]
            same = sym_m.locate(pc_m) == sym_v.locate(pc_v)
            yield Pair(pc_m, name, enc, pc_v, enc_v, d_m, d_v, same, vm)

    stream.pairs = gen()
    return stream


def pair_line(p: Pair) -> str:
    """Text line of a pair in the diff file (stage times: scripts/calib/stages.py)."""
    return (
        f"{p.pc:08x} | {p.name:10} | {p.enc:08x} | {p.enc_v:08x} | "
        f"dE: {p.d_m:4} | dV: {p.d_v:4} | diff: {p.d_m - p.d_v:4}"
    )


# --------------------------------------------------------------------------
# Summary
# --------------------------------------------------------------------------
def compare_fast(
    machv_dump_file: pathlib.Path,
    verilator_dump_file: pathlib.Path,
    machv_trace_file: pathlib.Path,
    verilator_trace_file: pathlib.Path,
    diff_file: pathlib.Path,
    verilator_addr_offset: int = 0,
    cycle_stage: str = CYCLE_STAGE,
) -> tuple[CmpResult | None, bool]:
    """cycle_stage: the stage whose time is the retire time (Vicuna2: EX_stg)."""
    fname = "compare_fast"
    stream = pairs(
        machv_trace_file, verilator_trace_file, machv_dump_file, verilator_dump_file,
        verilator_addr_offset, cycle_stage,
    )
    n_instrs = sum_diff = n_desync = 0
    first_desync = None
    vstats = VectorStats()
    with open(diff_file, "w", encoding="utf-8") as out:
        for p in stream:
            n_instrs += 1
            # Different instructions (function + offset) = different instruction
            # streams: the per-instruction deltas from here on compare different
            # instructions (functional mismatch). Encodings may legitimately
            # differ (separately linked ELFs: data addresses in immediates).
            if not p.same:
                n_desync += 1
                if first_desync is None:
                    first_desync = (n_instrs, p.pc, p.enc, p.pc_v, p.enc_v)
            diff = p.d_m - p.d_v
            sum_diff += abs(diff)
            vstats.add(p.name, p.enc, abs(diff))
            if diff:
                out.write(pair_line(p) + "\n")

    if not stream.reached_end_m:
        warn(fname, "Did not reach end on Mach-V")
    if not stream.reached_end_v:
        warn(fname, "Did not reach end on Verilator")
    if first_desync is not None:
        n, pc_m, enc_m, pc_v, enc_v = first_desync
        warn(
            fname,
            f"DESYNC: Mach-V and RTL execute different instructions from instruction {n} "
            f"(Mach-V {pc_m:08x}: {enc_m:08x}, RTL {pc_v:08x}: {enc_v:08x}); "
            f"{n_desync} of {n_instrs} pairs differ, ASD/CPI are unreliable",
        )
    if n_instrs == 0:
        error(fname, "No instructions between start and end address")
        return None, False
    cpi_m = (stream.end_m - stream.start_m) / n_instrs
    cpi_v = (stream.end_v - stream.start_v) / n_instrs
    return CmpResult(cpi_m, cpi_v, sum_diff, n_instrs, vstats, n_desync), True
