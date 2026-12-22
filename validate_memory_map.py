#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check the pudding memory map against Mu-Silicium's MemoryPeim.

Checks:

  1. every entry parses and has a non-zero size
  2. no mappings or reservations overlap
  3. each MMU descriptor has 4 KiB aligned address and size
  4. UEFI-owned regions (FD / Stack / Kernel / DXE heap) are present
  5. the UEFI FD matches the configured base/size (if passed)
  6. both GIC windows match the pudding DT and use device attributes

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
    r'\{\s*"(?P<name>[^"]+)",\s*'
    r'(?P<base>0x[0-9A-Fa-f]+),\s*'
    r'(?P<size>0x[0-9A-Fa-f]+),\s*'
    r'(?P<hob>\w+),\s*(?P<type>\w+),\s*\w+,\s*\w+,\s*(?P<attr>\w+)'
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
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    for m in ENTRY.finditer(text):
        name = m.group("name").strip()
        if name != m.group('name') or any(n == name for n, *_ in entries):
            problems.append(f'{name}: padded or duplicate region name')
        base = int(m.group("base"), 16)
        size = int(m.group("size"), 16)
        hob = m.group("hob")
        entries.append((name, base, size, hob))
        if size == 0:
            problems.append(f"{name}: zero size")
        if hob == 'HobOnlyNoCacheSetting':
            if m['type'] != 'MEM_RES' or name != 'DUMP_DISPLAY':
                problems.append(f'{name}: unexpected HOB-only region')
        elif base % 0x1000 or size % 0x1000:
            problems.append(f"{name}: not 4 KiB aligned "
                            f"(0x{base:x}+0x{size:x})")
        if name in ('GICD', 'GICR') and (hob, m['type'], m['attr']) != ('AddDev', 'MMAP_IO', 'NS_DEVICE'):
            problems.append(f'{name}: expected device MMIO')
    if len(entries) != len(re.findall(r'\{\s*"', text)) or len(entries) >= 128:
        problems.append('unparsed entries or no room for MMU terminator')
    if not entries:
        print("FAIL: no entries parsed", file=sys.stderr)
        return 1

    mem = sorted((b, b + s, n) for n, b, s, h in entries if s)
    overlap = []
    for i in range(1, len(mem)):
        if mem[i][0] < mem[i - 1][1]:
            overlap.append((mem[i - 1][2], mem[i][2]))
    for a, b in overlap:
        problems.append(f"overlap: {a} <> {b}")

    by_name = {n: (b, s) for n, b, s, h in entries}
    for name, expected in {'GICD': (0x17000000, 0x10000), 'GICR': (0x17080000, 0x200000),
                           'DUMP_DISPLAY': (0xff3ff800, 0x800), 'Display Reserved': (0xfc800000, 0x2b00000)}.items():
        if by_name.get(name) != expected:
            problems.append(f'{name}: missing or wrong range')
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

    print(f"parsed {len(entries)} descriptors, {sum(h != 'HobOnlyNoCacheSetting' for *_, h in entries)} MMU mappings")
    for p in problems:
        print("  -", p, file=sys.stderr)
    if problems:
        print(f"FAILED: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print("PASS: no overlaps, 4 KiB aligned, UEFI regions present and consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
