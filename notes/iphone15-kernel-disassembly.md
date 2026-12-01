# iPhone 15 kernel disassembly — workflow

How to go from a kernelcache (extracted from a device/IPSW you own) to annotated
disassembly for the topics in this repo.

## Inputs

- A decrypted/extracted kernelcache for the target build. Obtain only from
  firmware for a device you own. Do not commit firmware to this repo.
- The matching public XNU source release for symbol/structure cross-reference.

## Steps

1. **Identify the container.** Kernelcaches are Mach-O (often fileset/kmod
   bundles). Confirm the arch (`arm64e`) and whether it is a fileset.
2. **Split the fileset** (if applicable) so the base kernel and kexts can be
   analyzed separately.
3. **Load into a disassembler.** Any of: a full RE suite (Ghidra/IDA/Binary
   Ninja) or the lightweight `scripts/kernel-analysis.py` (Capstone) for
   targeted linear/function disassembly.
4. **Recover symbols** where possible (`__TEXT_EXEC`, stubs, string xrefs,
   panic-string anchors).
5. **Cross-reference** findings against public XNU source; cite file+symbol in
   the relevant `notes/*.md`.

## arm64e notes

- Expect pointer authentication (PAC) on function pointers and return addresses;
  signed pointers won't be literal addresses.
- Account for chained-fixup / rebase when computing targets.

## Output

- Save annotated disassembly fragments under `disassembly/` (keep large raw
  dumps out of git; see `disassembly/README.md`).
