#!/usr/bin/env python3
"""
kernel-analysis.py — lightweight static disassembly helper.

A small Capstone-based utility for targeted disassembly of an arm64(e) Mach-O
kernelcache during reverse-engineering research. This does *static* analysis
only: it reads a binary from disk and prints disassembly. It does not run,
patch, or load any code.

Only use this on firmware/binaries from a device you own or are authorized to
analyze. Do not commit firmware images to the repository.

Dependencies:
    pip install capstone
    # Optional, for nicer Mach-O parsing:
    pip install macholib

Examples:
    # Disassemble 0x200 bytes at a file offset
    python3 kernel-analysis.py kernelcache.bin --offset 0x1000 --count 0x200

    # Disassemble around a virtual address (needs --vmbase for the segment)
    python3 kernel-analysis.py kernelcache.bin --vaddr 0xfffffff007004000 \
        --vmbase 0xfffffff007004000 --count 0x80

    # Scan for panic strings to anchor your analysis
    python3 kernel-analysis.py kernelcache.bin --strings panic
"""

import argparse
import re
import sys


def read_file(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def do_disasm(data: bytes, offset: int, count: int, base_addr: int) -> None:
    try:
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
    except ImportError:
        sys.exit("capstone is required: pip install capstone")

    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    md.detail = False
    chunk = data[offset:offset + count]
    for insn in md.disasm(chunk, base_addr):
        print(f"0x{insn.address:x}:\t{insn.mnemonic}\t{insn.op_str}")


def do_strings(data: bytes, pattern: str, min_len: int = 4) -> None:
    rx = re.compile(rb"[\x20-\x7e]{%d,}" % min_len)
    needle = pattern.encode() if pattern else None
    for m in rx.finditer(data):
        s = m.group()
        if needle is None or needle in s:
            print(f"0x{m.start():x}: {s.decode('ascii', 'replace')}")


def parse_int(value: str) -> int:
    return int(value, 0)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("binary", help="path to the (extracted) kernelcache/Mach-O")
    p.add_argument("--offset", type=parse_int, default=0,
                   help="file offset to start disassembly (default 0)")
    p.add_argument("--count", type=parse_int, default=0x100,
                   help="number of bytes to process (default 0x100)")
    p.add_argument("--vaddr", type=parse_int,
                   help="virtual address to label the first instruction with")
    p.add_argument("--vmbase", type=parse_int,
                   help="virtual base address mapping to --offset (for vaddr math)")
    p.add_argument("--strings", metavar="SUBSTR", nargs="?", const="",
                   help="print ASCII strings (optionally filtered by substring) "
                        "instead of disassembling")
    args = p.parse_args(argv)

    data = read_file(args.binary)

    if args.strings is not None:
        do_strings(data, args.strings)
        return 0

    # Resolve the label address for the first instruction.
    if args.vaddr is not None and args.vmbase is not None:
        args.offset = args.vaddr - args.vmbase
        base_addr = args.vaddr
    elif args.vaddr is not None:
        base_addr = args.vaddr
    else:
        base_addr = args.offset

    if args.offset < 0 or args.offset >= len(data):
        sys.exit(f"offset 0x{args.offset:x} out of range (file is 0x{len(data):x} bytes)")

    do_disasm(data, args.offset, args.count, base_addr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
