#!/usr/bin/env python3
"""
scan-field-stores.py — find every store to a fixed struct offset in a flat binary.

Scans an extracted kernelcache (or any flat arm64 image) for
    STR  Wt, [Xn, #OFF]     (32-bit word store, read-modify-write of a flag word)
    STRB Wt, [Xn, #OFF]     (byte store)
for a chosen OFF, regardless of base register Xn, then disassembles a small
window ending at each hit and surfaces any bit-op (orr/and/bic/eor) in that
window that touches a given bit — so a setter like `orr Wx,Wx,#4 ; str Wx,[Xn,#OFF]`
is flagged automatically.

Static analysis only: reads a file you own; runs/patches nothing.
Window disassembly needs capstone:  pip install capstone

Examples:
    # all stores to +0x4c, flag the ones whose window sets bit 2 (#4):
    python3 scan-field-stores.py kernelcache.bin --offset 0x4c --bit 2

    # restrict to the __TEXT_EXEC file range to cut false positives:
    python3 scan-field-stores.py kernelcache.bin --offset 0x4c --bit 2 \
        --start 0x1a4000 --end 0x3e00000

    # just list raw hit offsets, no disassembly:
    python3 scan-field-stores.py kernelcache.bin --offset 0x4c --no-disasm
"""
import argparse
import sys


def word_store_match(off: int):
    """STR Wt,[Xn,#off] (32-bit). Returns (match, mask) over the 32-bit insn."""
    if off % 4 != 0:
        return None
    imm12 = off // 4
    if imm12 >= (1 << 12):
        raise ValueError("offset too large for scaled imm12")
    base = (0x2E4 << 22) | (imm12 << 10)      # 0b10_111_0_01_00 = 0x2E4
    return base & 0xFFFFFFFF, 0xFFFFFC00


def byte_store_match(off: int):
    """STRB Wt,[Xn,#off] (8-bit, unscaled imm12). Returns (match, mask)."""
    imm12 = off
    if imm12 >= (1 << 12):
        raise ValueError("offset too large for imm12")
    base = (0x0E4 << 22) | (imm12 << 10)      # 0b00_111_0_01_00 = 0x0E4
    return base & 0xFFFFFFFF, 0xFFFFFC00


def add_imm_match(off: int):
    """ADD Xd, Xn, #off (64-bit, no shift). Returns (match, mask).
    Used to locate `add xD, xN, #off` sites that form the address of an
    in-struct word later hit by an LSE atomic (ldset/ldclr/...)."""
    if off >= (1 << 12):
        raise ValueError("imm12 range (no-shift add only)")
    base = (0x244 << 22) | (off << 10)       # 0b1_0_0_10001_00 = 0x244
    return base & 0xFFFFFFFF, 0xFFFFFC00


# LSE atomic read-modify-write mnemonics (capstone emits size/order suffixes).
ATOMIC_PREFIXES = (
    "ldset", "ldclr", "ldeor", "ldadd", "ldsmax", "ldsmin", "ldumax", "ldumin",
    "swp", "cas", "stset", "stclr", "steor", "stadd", "stsmax", "stsmin",
    "stumax", "stumin",
)


def decode_rn_rt(w: int):
    return (w >> 5) & 0x1F, w & 0x1F


def decode_add_rd_rn(w: int):
    return w & 0x1F, (w >> 5) & 0x1F   # Rd, Rn


def iter_hits(data: bytes, matchers, start: int, end: int):
    end = min(end, len(data) - (len(data) % 4))
    start -= start % 4
    for off in range(start, end, 4):
        w = int.from_bytes(data[off:off + 4], "little")
        for label, (match, mask) in matchers:
            if (w & mask) == match:
                rn, rt = decode_rn_rt(w)
                yield off, label, w, rn, rt
                break


def selftest():
    """Validate the matchers against hand-encoded instructions."""
    cases = [
        # (encoding, should_match_word, should_match_byte, note)
        (0xB9004D09, True,  False, "str  w9, [x8, #0x4c]"),
        (0xB9004C00, True,  False, "str  w0, [x0, #0x4c]"),
        (0xB9004FFF, True,  False, "str  w31,[x31,#0x4c]"),
        (0x39013109, False, True,  "strb w9, [x8, #0x4c]"),
        (0x39013000, False, True,  "strb w0, [x0, #0x4c]"),
        (0xB9005109, False, False, "str  w9, [x8, #0x50] (wrong off)"),
        (0xB9404D09, False, False, "ldr  w9, [x8, #0x4c] (load, not store)"),
        (0xF9002509, False, False, "str  x9, [x8, #0x48] (64-bit)"),
    ]
    wm = word_store_match(0x4C)
    bm = byte_store_match(0x4C)
    ok = True
    for enc, want_w, want_b, note in cases:
        got_w = (enc & wm[1]) == wm[0]
        got_b = (enc & bm[1]) == bm[0]
        status = "ok" if (got_w == want_w and got_b == want_b) else "FAIL"
        if status == "FAIL":
            ok = False
        print(f"  [{status}] 0x{enc:08X}  word={got_w!s:5} byte={got_b!s:5}  {note}")
    print(f"word matcher: match=0x{wm[0]:08X} mask=0x{wm[1]:08X}")
    print(f"byte matcher: match=0x{bm[0]:08X} mask=0x{bm[1]:08X}")
    print("SELFTEST", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


BITOPS = ("orr", "and", "bic", "eor", "orn", "eon", "ands", "bics")


def disasm_window(data, hit_off, rn, rt, want_bit, nwin, base_off):
    """Disassemble nwin insns ending at hit_off.
    Returns (lines, flagged, base_loaded) where base_loaded is True iff the
    store's base reg x{rn} was loaded from [*, #base_off] within the window."""
    try:
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
    except ImportError:
        return None, [], False
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    begin = max(0, hit_off - (nwin - 1) * 4)
    chunk = data[begin:hit_off + 4]
    rt_names = {f"w{rt}", f"x{rt}"}
    base_name = f"x{rn}"
    lines, flagged = [], []
    base_loaded = False
    bitmask = (1 << want_bit) if want_bit is not None else None
    for insn in md.disasm(chunk, begin):
        mark = "  <== store" if insn.address == hit_off else ""
        text = f"0x{insn.address:x}:\t{insn.mnemonic}\t{insn.op_str}{mark}"
        lines.append(text)
        ops = insn.op_str.replace(",", " ").replace("[", " ").replace("]", " ").split()
        dst = ops[0] if ops else ""
        imm = None
        for tok in ops:
            if tok.startswith("#"):
                try:
                    imm = int(tok[1:], 0)
                except ValueError:
                    imm = None
        if (base_off is not None and insn.mnemonic == "ldr"
                and dst == base_name and imm == base_off):
            base_loaded = True
        if insn.mnemonic in BITOPS and bitmask is not None:
            touches = (imm is not None and (imm & bitmask)) or (dst in rt_names)
            if touches:
                flagged.append(text)
    return lines, flagged, base_loaded


def parse_sysreg(spec: str):
    """'s3_5_c15_c0_0' -> (op0, op1, crn, crm, op2)."""
    p = spec.lower().split("_")
    if len(p) != 5:
        raise ValueError("sysreg spec: s<op0>_<op1>_c<CRn>_c<CRm>_<op2>")
    op0 = int(p[0].lstrip("s"))
    op1 = int(p[1])
    crn = int(p[2].lstrip("c"))
    crm = int(p[3].lstrip("c"))
    op2 = int(p[4])
    return op0, op1, crn, crm, op2


def sysreg_matchers(spec: str):
    """Return [(label, match, mask)] for MRS (read) and MSR (write) of spec.
    Encoding: 1101010100 L op0[2] op1[3] CRn[4] CRm[4] op2[3] Rt[5]."""
    op0, op1, crn, crm, op2 = parse_sysreg(spec)
    common = (0x354 << 22) | (op0 << 19) | (op1 << 16) | (crn << 12) \
        | (crm << 8) | (op2 << 5)
    mrs = (common | (1 << 21)) & 0xFFFFFFFF      # L=1, read into Rt
    msr = common & 0xFFFFFFFF                     # L=0, write from Rt
    return [("MRS", mrs, 0xFFFFFFE0), ("MSR", msr, 0xFFFFFFE0)]


def scan_sysreg(data, spec, nwin, start, end):
    try:
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
    except ImportError:
        print("    (install capstone: pip install capstone)")
        return
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    matchers = sysreg_matchers(spec)
    end = min(end, len(data) - (len(data) % 4))
    start -= start % 4
    total = 0
    for off in range(start, end, 4):
        w = int.from_bytes(data[off:off + 4], "little")
        for label, match, mask in matchers:
            if (w & mask) == match:
                total += 1
                print(f"\n# 0x{off:08x}  {label} {spec}  (Rt=x{w & 0x1F})")
                begin = max(0, off - (nwin // 2) * 4)
                chunk = data[begin:off + (nwin // 2) * 4 + 4]
                for insn in md.disasm(chunk, begin):
                    mark = "  <==" if insn.address == off else ""
                    print(f"    0x{insn.address:x}:\t{insn.mnemonic}\t"
                          f"{insn.op_str}{mark}")
                break
    print(f"\n==== {total} access(es) to {spec} ====")


def scan_add_sites(data, off, want_bit, nwin, start, end):
    """Find `add xD, xN, #off` sites and show a forward window so the LSE
    atomic on that address (and the mov/orr that loads its mask reg) are
    visible. Flags atomics touching the computed pointer and any mask with
    the target bit set."""
    try:
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
    except ImportError:
        print("    (install capstone: pip install capstone)")
        return
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    match, mask = add_imm_match(off)
    bitmask = (1 << want_bit) if want_bit is not None else None
    end = min(end, len(data) - (len(data) % 4))
    start -= start % 4
    total, flagged_sites = 0, []
    for site in range(start, end, 4):
        w = int.from_bytes(data[site:site + 4], "little")
        if (w & mask) != match:
            continue
        total += 1
        rd, rn = decode_add_rd_rn(w)
        ptr = f"x{rd}"
        print(f"\n# 0x{site:08x}  add x{rd}, x{rn}, #0x{off:x}")
        begin = max(0, site - 8)
        chunk = data[begin:site + nwin * 4]
        hits = []
        regimm = {}   # reg name -> last immediate loaded by mov/movz
        for insn in md.disasm(chunk, begin):
            mark = "  <== add" if insn.address == site else ""
            print(f"    0x{insn.address:x}:\t{insn.mnemonic}\t{insn.op_str}{mark}")
            ops = insn.op_str.replace(",", " ").replace("[", " ") \
                .replace("]", " ").split()
            if insn.mnemonic in ("mov", "movz") and len(ops) >= 2 \
                    and ops[1].startswith("#"):
                try:
                    regimm[ops[0]] = int(ops[1][1:], 0)
                except ValueError:
                    pass
            # LSE atomic whose address register is our computed pointer xRd.
            if insn.mnemonic.startswith(ATOMIC_PREFIXES) and ptr in ops:
                mask_reg = ops[0]                      # Ws = value OR'd/clr'd
                mval = regimm.get(mask_reg)
                touches = (bitmask is None) or (mval is not None
                                                and (mval & bitmask))
                if touches:
                    kind = ("set" if insn.mnemonic.startswith("ldset")
                            else "clr" if insn.mnemonic.startswith("ldclr")
                            else insn.mnemonic)
                    mtxt = f"#0x{mval:x}" if mval is not None else "<reg>"
                    hits.append((insn.address, insn.mnemonic, kind, mtxt))
        if hits:
            flagged_sites.append((site, hits))
    print(f"\n==== {total} `add #0x{off:x}` site(s) ====")
    if want_bit is not None:
        print(f"sites whose atomic mask touches bit {want_bit} "
              f"(set = ldset/raise, clr = ldclr/consume):")
        if not flagged_sites:
            print("  none — mask may be computed (not a plain mov); widen --window")
        for site, hits in flagged_sites:
            for addr, mn, kind, mtxt in hits:
                print(f"  0x{addr:08x}  {kind.upper():3}  {mn} mask={mtxt}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("binary", nargs="?", help="flat kernelcache / arm64 image")
    p.add_argument("--offset", type=lambda s: int(s, 0), default=0x4C,
                   help="struct field offset to find stores to (default 0x4c)")
    p.add_argument("--bit", type=int, default=2,
                   help="bit to flag in surrounding bit-ops (default 2); -1 = none")
    p.add_argument("--window", type=int, default=12,
                   help="instructions of context before each store (default 12)")
    p.add_argument("--base-off", type=lambda s: int(s, 0), default=None,
                   help="keep only stores whose base reg was loaded from "
                        "[*, #this] in-window (e.g. 0x1b8 for cpu_data)")
    p.add_argument("--all", action="store_true",
                   help="with --base-off, still print the non-matching hits")
    p.add_argument("--start", type=lambda s: int(s, 0), default=0)
    p.add_argument("--end", type=lambda s: int(s, 0), default=1 << 62)
    p.add_argument("--word-only", action="store_true", help="skip STRB")
    p.add_argument("--add-off", type=lambda s: int(s, 0), default=None,
                   help="instead of store scan: find `add xD,xN,#this` sites "
                        "and show the LSE atomic + mask that follow (e.g. 0x42c)")
    p.add_argument("--sysreg", default=None,
                   help="instead of store scan: find MRS/MSR of this system "
                        "register and show a window (e.g. s3_5_c15_c0_0)")
    p.add_argument("--no-disasm", action="store_true")
    p.add_argument("--selftest", action="store_true")
    args = p.parse_args(argv)

    if args.selftest:
        return selftest()
    if not args.binary:
        p.error("binary is required (or use --selftest)")

    with open(args.binary, "rb") as f:
        data = f.read()

    if args.sysreg is not None:
        scan_sysreg(data, args.sysreg, args.window, args.start, args.end)
        return 0

    if args.add_off is not None:
        want_bit = None if args.bit < 0 else args.bit
        scan_add_sites(data, args.add_off, want_bit, args.window,
                       args.start, args.end)
        return 0

    matchers = [("STR ", word_store_match(args.offset))]
    if not args.word_only:
        bm = byte_store_match(args.offset)
        matchers.append(("STRB", bm))

    want_bit = None if args.bit < 0 else args.bit
    total, shown, candidates = 0, 0, []
    for off, label, w, rn, rt in iter_hits(data, matchers, args.start, args.end):
        total += 1
        if args.no_disasm:
            print(f"# 0x{off:08x}  {label} w{rt}, [x{rn}, #0x{args.offset:x}]"
                  f"   (insn=0x{w:08x})")
            continue
        lines, flagged, base_loaded = disasm_window(
            data, off, rn, rt, want_bit, args.window, args.base_off)
        if lines is None:
            print("    (install capstone for window disassembly)")
            continue
        # With --base-off, hide hits that aren't confirmed cpu_data stores.
        if args.base_off is not None and not base_loaded and not args.all:
            continue
        shown += 1
        tag = "  [base<-#0x%x]" % args.base_off if (args.base_off is not None
                                                    and base_loaded) else ""
        print(f"\n# 0x{off:08x}  {label} w{rt}, [x{rn}, #0x{args.offset:x}]"
              f"   (insn=0x{w:08x}){tag}")
        for ln in lines:
            print("    " + ln)
        if flagged:
            candidates.append((off, flagged))

    if args.base_off is not None and not args.no_disasm:
        print(f"\n==== {total} store(s) to +0x{args.offset:x}; "
              f"{shown} with base loaded from #0x{args.base_off:x} ====")
    else:
        print(f"\n==== {total} store(s) to +0x{args.offset:x} ====")
    if want_bit is not None and not args.no_disasm:
        print(f"candidate bit-{want_bit} setters/clearers "
              f"(bit-op on #{hex(1 << want_bit)} or on the stored reg in window):")
        if not candidates:
            print("  none flagged — widen --window, or the RMW spans a call/branch")
        for off, fl in candidates:
            print(f"  0x{off:08x}:")
            for ln in fl:
                print(f"      {ln.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
