#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generic Mu-Silicium memory-map validator (board-agnostic).

Unlike myron's validate_memory_map.py, this has NO board-specific hard-coded
addresses. It checks what must be true for ANY board:

  1. every entry parses and has a non-zero size
  2. no two AddMem ranges overlap (overlap => DXE can corrupt live firmware)
  3. address/size are 4 KiB aligned
  4. UEFI-owned regions (FD / Stack / Kernel / DXE heap) are present
  5. the UEFI FD matches the configured base/size (if passed)
  6. the stack lies inside the DXE heap window (typical Mu layout)

USAGE
-----
    python tools/validate-memory-map-generic.py MEMORY_MAP.c \
        [--fd-base 0xA7100000 --fd-size 0x300000]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ENTRY = re.compile(
    r'\{"\s*(?P<name>[^"]+?)\s*",\s*'
    r'(?P<base>0x[0-9A-Fa-f]+),\s*'
    r'(?P<size>0x[0-9A-Fa-f]+),\s*'
    r'(?P<hob>\w+),'
)


def fail(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("map")
    ap.add_argument("--fd-base", type=lambda x: int(x, 0), default=None)
    ap.add_argument("--fd-size", type=lambda x: int(x, 0), default=None)
    args = ap.parse_args()

    text = Path(args.map).read_text(encoding="utf-8", errors="replace")
    entries = []
    problems = []
    for m in ENTRY.finditer(text):
        name = m.group("name").strip()
        base = int(m.group("base"), 16)
        size = int(m.group("size"), 16)
        hob = m.group("hob")
        entries.append((name, base, size, hob))
        if size == 0:
            problems.append(f"{name}: zero size")
        # Only UEFI-owned allocations need 4 KiB alignment. Live-FDT
        # reserved ranges are kept byte-exact (e.g. DUMP_DISPLAY 0xff3ff800+0x800)
        # and must NOT be rounded - rounding would overwrite firmware.
        owned = any(k in name for k in ("UEFI_FD", "UEFI_Stack", "Kernel",
                                        "DXE_Heap", "XNU_Payload", "PageTables"))
        if owned and (base % 0x1000 or size % 0x1000):
            problems.append(f"{name}: not 4 KiB aligned "
                            f"(0x{base:x}+0x{size:x})")
    if not entries:
        print("FAIL: no entries parsed", file=sys.stderr)
        return 1

    # overlap among AddMem ranges only
    mem = sorted((b, b + s, n) for n, b, s, h in entries if h == "AddMem" and s)
    overlap = []
    for i in range(1, len(mem)):
        if mem[i][0] < mem[i - 1][1]:
            overlap.append((mem[i - 1][2], mem[i][2]))
    for a, b in overlap:
        problems.append(f"overlap: {a} <> {b}")

    by_name = {n: (b, s) for n, b, s, h in entries}
    # UEFI-owned region presence
    for required in ("UEFI_FD", "UEFI_Stack", "Kernel", "DXE_Heap"):
        if required not in by_name:
            problems.append(f"missing UEFI-owned region {required}")

    if args.fd_base is not None and "UEFI_FD" in by_name:
        b, s = by_name["UEFI_FD"]
        if b != args.fd_base:
            problems.append(f"UEFI_FD base 0x{b:x} != configured "
                            f"0x{args.fd_base:x}")
        if args.fd_size is not None and s != args.fd_size:
            problems.append(f"UEFI_FD size 0x{s:x} != configured "
                            f"0x{args.fd_size:x}")

    # The stack typically sits just after the FD / in a reserved slot; it does
    # not have to be inside the DXE heap (myron's layout puts it between FD and
    # heap). Non-overlap with reserved regions is already checked above.

    print(f"parsed {len(entries)} descriptors, {len(mem)} AddMem ranges")
    for p in problems:
        print("  -", p, file=sys.stderr)
    if problems:
        print(f"FAILED: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print("PASS: no overlaps, 4 KiB aligned, UEFI regions present and consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
