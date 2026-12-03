"""Reader of the compact binary traces (MVTR, doc/trace-format.md).

Written by Mach-V (MACHV_PERF_TRACE=<file> not ending in .csv; kind 1: PC +
the model's stages) and by the Vicuna2 testbench (--itrace-bin; kind 0: PC +
retire cycle). The format is self-describing: the column names come from the
file, nothing here assumes a model or a stage set.

    tr = TraceFile(path)
    tr.columns          # ["PC", <value columns>...]
    for pc, values in tr.records():   # values: list, reused between records
        ...
"""

import pathlib
from collections.abc import Iterator

import numpy as np

MAGIC = b"MVTR"
VERSION = 1
KIND_RTL, KIND_TIMING = 0, 1
CHUNK = 1 << 24  # bytes decoded per numpy batch


class FormatError(Exception):
    pass


def unzz(x: int) -> int:
    return (x >> 1) ^ -(x & 1)


def _decode_varints_py(data: bytes) -> tuple[list[int], bytes]:
    """All complete LEB128 varints of data (any width), and the incomplete rest."""
    out, x, shift, last_end = [], 0, 0, 0
    for i, b in enumerate(data):
        x |= (b & 0x7F) << shift
        shift += 7
        if b < 0x80:
            out.append(x)
            x, shift, last_end = 0, 0, i + 1
    return out, data[last_end:]


def decode_varints(data: bytes) -> tuple[list[int], bytes]:
    """All complete LEB128 varints of data, and the incomplete rest (numpy batch)."""
    buf = np.frombuffer(data, dtype=np.uint8)
    ends = np.flatnonzero(buf < 0x80)
    if ends.size == 0:
        return [], data
    starts = np.empty_like(ends)
    starts[0] = 0
    starts[1:] = ends[:-1] + 1
    lens = ends - starts + 1
    if lens.max() > 9:  # > 63 bits (e.g. a wide stage mask): exact Python path
        return _decode_varints_py(data)
    used = buf[: ends[-1] + 1]
    pos = np.arange(used.size, dtype=np.uint64) - np.repeat(starts, lens).astype(np.uint64)
    parts = (used & 0x7F).astype(np.uint64) << (np.uint64(7) * pos)
    return np.bitwise_or.reduceat(parts, starts).tolist(), data[ends[-1] + 1 :]


class TraceFile:
    def __init__(self, path: pathlib.Path | str):
        self.path = pathlib.Path(path)
        with open(self.path, "rb") as f:
            head = f.read(7)
            if len(head) < 7 or head[:4] != MAGIC:
                raise FormatError(f"{self.path}: not an MVTR trace")
            if head[4] != VERSION:
                raise FormatError(f"{self.path}: MVTR version {head[4]}, expected {VERSION}")
            self.kind = head[5]
            self.columns = []
            for _ in range(head[6]):
                n = f.read(1)[0]
                self.columns.append(f.read(n).decode())
            self.data_offset = f.tell()
        if not self.columns or self.columns[0] != "PC":
            raise FormatError(f"{self.path}: first column must be PC, got {self.columns[:1]}")

    @property
    def value_columns(self) -> list[str]:
        return self.columns[1:]

    def index(self, column: str) -> int:
        """Index of a value column in the records' values list."""
        try:
            return self.value_columns.index(column)
        except ValueError:
            raise FormatError(f"{self.path}: no column {column!r} (has {self.value_columns})") from None

    def records(self) -> Iterator[tuple[int, list[int]]]:
        """(pc, values) per record; values is one list, updated in place."""
        pc = 0
        values = [0] * len(self.value_columns)
        pending: list[int] = []
        rest = b""
        with open(self.path, "rb") as f:
            f.seek(self.data_offset)
            while True:
                chunk = f.read(CHUNK)
                v, rest = decode_varints(rest + chunk)
                if pending:
                    v = pending + v
                i, n = 0, len(v)
                while i + 2 <= n:
                    mask = v[i + 1]
                    j = i + 2
                    if j + mask.bit_count() > n:
                        break
                    pc += unzz(v[i])
                    col = 0
                    while mask:
                        if mask & 1:
                            values[col] += unzz(v[j])
                            j += 1
                        mask >>= 1
                        col += 1
                    i = j
                    yield pc, values
                pending = v[i:]
                if not chunk:
                    if pending or rest:
                        raise FormatError(f"{self.path}: truncated record at the end")
                    break
