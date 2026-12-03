"""Instruction names of a program: PC -> (encoding, name), from its objdump.

The names are riscv-opcodes names (``vle32_v``, ``vmv1r_v``, ``c_addi``), the
same as Mach-V's InsnIds and the instruction names in the CorePerfDSL model.
They are decoded from the encoding with Mach-V's ``instr_dict.json``, so they
don't depend on objdump's (pseudo-)mnemonics.
"""

import functools
import json
import pathlib
import re

import paths

_DUMP_LINE = re.compile(r"^\s*([0-9a-f]+):\s+([0-9a-f]{4}|[0-9a-f]{8})\s+(\S+)")


@functools.cache
def _table() -> tuple[list, list]:
    """(32-bit, 16-bit) lists of (mask, match, name), most specific mask first."""
    with open(paths.INSTR_DICT, encoding="utf-8") as f:
        d = json.load(f)
    wide, compressed = [], []
    for name, e in d.items():
        entry = (int(e["mask"], 16), int(e["match"], 16), name)
        (compressed if len(e["encoding"]) == 16 else wide).append(entry)
    for lst in (wide, compressed):
        lst.sort(key=lambda x: -bin(x[0]).count("1"))
    return wide, compressed


@functools.cache
def name_of(encoding: int) -> str | None:
    wide, compressed = _table()
    for mask, match, name in compressed if encoding & 3 != 3 else wide:
        if encoding & mask == match:
            return name
    return None


def read_program(dump_file: pathlib.Path) -> dict[int, tuple[int, str]]:
    """PC -> (encoding, name) of every instruction in an objdump."""
    prog = {}
    with open(dump_file, encoding="utf-8") as f:
        for line in f:
            m = _DUMP_LINE.match(line)
            if m:
                enc = int(m.group(2), 16)
                prog[int(m.group(1), 16)] = (enc, name_of(enc) or m.group(3).replace(".", "_"))
    return prog
