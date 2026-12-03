# iPhone 15 kernel disassembly — workflow and observations

Target analysed: iPhone 15, identifier `iPhone15,4`, restore build 24B156, kernelcache `kernelcache.release.iPhone15,4`, architecture arm64e.

The IPSW and extracted kernelcache are local research inputs only. Do not add those binary files to this repository.

## Extraction and Mach-O layout

The kernelcache was extracted from the local IPSW using `ipsw extract --kernel`. The resulting file is a Mach-O 64-bit arm64e image. The production image has no useful normal symbol table for this investigation (`nm` reports no symbols).

Relevant segment mapping observed with `otool -l`:

| Segment | VM address | File offset | File size |
|---|---:|---:|---:|
| `__TEXT_EXEC` | `0xfffffff0081f4000` | `0x11f0000` | `0x2a7c000` |
| `__TEXT_BOOT_EXEC` | `0xfffffff00ac70000` | `0x3c6c000` | `0x8000` |
| `__DATA` | `0xfffffff00aec0000` | `0x3ebc000` | `0x264000` |

For addresses within `__TEXT_EXEC`, the file-offset conversion used in the notes is:

```
VA = 0xfffffff0081f4000 + (file_offset - 0x11f0000)
file_offset = 0x11f0000 + (VA - 0xfffffff0081f4000)
```

Always verify the segment and mapping for the address being analysed; do not apply the `__TEXT_EXEC` formula to boot-exec or data segments.

## Boot-executable segment

The Mach-O entry PC is `0xfffffff00ac70000`, the base of `__TEXT_BOOT_EXEC`. The boot segment has no ordinary section table entry; extracting its bytes and wrapping them in a temporary Mach-O object allowed LLVM's ARM64 disassembler to decode it.

Early in the general startup path (boot-segment VA `0xfffffff00ac70034`) the binary:
- clears `TPIDR_EL0`, `TPIDR_EL1` and `TPIDRRO_EL0`;
- reads `S3_5_C15_C5_0`;
- applies mask `0xff0fffff` (clears bits [23:20]);
- writes `S3_5_C15_C5_0` back.

The operation occurs before the cold/warm path split in the general boot path. Its meaning remains unknown. Do not label it a FastIPI enable or disable.

## Selected function observations

The following are observations from targeted static disassembly, not symbol names recovered from the stripped production binary:

- The boot path contains implementation-defined register accesses in the `S3_4_C15_C...` range for CPU-local setup. Do not confuse these with the FastIPI `S3_5_C15_C0_x` request registers or `S3_5_C15_C1_1` status.
- A helper at file offset `0x3c117cc` (VA `0xfffffff00ac157cc`) compares a 32-bit field at per-entry offset +8 across entries with a stride of 136 bytes and tests an indexed bit in a global bitmap. Its exact data-structure type and semantic purpose remain unidentified. A similarity to public cluster power-state logic is a hypothesis, not a confirmed symbol identification.
- The bitmap inspected by that helper is reached at VA `0xfffffff00afe2b38` (within `__DATA`; file offset `0x3fdeb38`). Related routines set and clear indexed bits in this bitmap. Its public XNU symbol identity has not been proved.
- A state-transition path invokes callbacks, iterates CPU entries and performs per-CPU transitions. Until symbols/structures are matched conclusively, describe these as observed control/data flow rather than named XNU routines.
- A separate helper reached at file offset `0x358f188` (VA `0xfffffff00a593188`) inspects DAIF, a per-thread nesting counter at `TPIDR_EL1+0x1c0`, and bit 2 of a byte read from the current CPU data pointer plus `0x4c`. Depending on saved exception state and the nesting count, it waits for that gate bit to clear before using `DAIFClr #7`, or restores the fully-masked A/I/F state with `DAIFSet #7`. This ties the bit to an exception-unmasking gate in the observed path, not specifically to FastIPI.
- Several code paths set other bits in a word addressed as `cpu_data+0x4c` (notably bit 7 and bit 0). The writer found around `0x358b2f0` sets bit 7, not bit 2. Continue to distinguish the word's different bits and their different writers.

## Disassembly workflow used

1. Extract kernelcache from the local IPSW with `ipsw extract --kernel`.
2. Inspect Mach-O layout using `otool -l`.
3. Extract a specific segment/function window with `dd` using the correct file offset.
4. Wrap raw bytes into a temporary object:

```sh
printf '.section __TEXT,__text,regular,pure_instructions\n.globl _raw\n_raw:\n.incbin "/absolute/path/to/window.bin"\n' \
  | xcrun clang -target arm64-apple-macos11 -c -x assembler -o window.o -
```

5. Disassemble with:

```sh
xcrun llvm-objdump --macho --disassemble --arch-name=arm64e window.o
```

LLVM may print object-relative offsets for wrapped data. Add the extraction base / segment mapping yourself; do not assume `--adjust-vma` or `--start-address` behaves as expected for the temporary Mach-O object.

## Reproducibility and limitations

- Record the extraction file offset, segment, object-relative offset and calculated kernel VA for each important instruction.
- Production symbols are stripped; PAC-authenticated indirect calls complicate call-target recovery.
- A 32-bit store at `+0x4c`, a byte store at `+0x4c`, or an address using that displacement does not prove it accesses `cpu_data`; trace the base register in each function.
- The public XNU `cpu_data_t` layout inspected in the source checkout places `cpu_pending_ast` at `+0x48` and aligns the cache-dispatch pointer after it. Thus do not assume production-kernel `cpu_data+0x4c` maps to a named public field without proving the private build layout.
- A previous broad word-load/store scan was initially too permissive: it matched any instruction with base register x19 and did not constrain the immediate. Future scans should decode the full displacement and base register, then trace the register value to the relevant `cpu_data` pointer.
- Wrapped Mach-O objects may not preserve original VMAs; maintain a separate extraction-base calculation and validate branch targets against the kernel segment map.
- No firmware binary, IPSW, decrypted kernelcache or large raw disassembly dump should be committed to Git.

## Current unresolved work

- Identify the exact bit-2 setter for the per-CPU low-bit gate.
- Understand whether the `+0x42c` atomic word and `cpu_data+0x4c` shadow are FastIPI-related, or instead part of a separate software signal mechanism.
- Recover the H15 `SET_PIO_ONLY_REGISTERS` implementation.
- Identify `S3_5_C15_C5_0` and the early bitfield write.
