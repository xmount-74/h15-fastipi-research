# Fast IPI delivery

Notes on inter-processor interrupt (IPI) delivery on Apple ARM64, including the
"fast IPI" mechanism that uses a dedicated system-register interface rather than
a memory-mapped interrupt controller path.

## Background

Apple cores expose a register-based IPI mechanism (an MSR to a dedicated
system register) so a core can signal another core without a round trip through
the AIC/GIC MMIO path. This reduces IPI latency for scheduler and TLB-shootdown
traffic.

## Open questions

- Which system register is written to send a fast IPI, and how is the target
  core encoded?
- How does the receiver acknowledge (status/ack register), and how is the vector
  dispatched?
- How does XNU decide between the fast path and a fallback MMIO path?
- Interaction with deferred IPIs and with cores that are parked/offline (ties
  into `s2r-cpu-reinitialization.md`).

## Where to look

- Public XNU: `osfmk/arm64/` interrupt/IPI handling; search for the fast-IPI
  send/ack register accessors and the `cpu_signal` path.
- The Asahi Linux project's public documentation of Apple IPI registers is a
  useful cross-reference for register semantics.

## Method

- Find the IPI send routine, record the exact `msr`/`mrs` pair and bitfields.
- Trace the receive handler from the exception vector to the signal dispatch.

## Findings (iPhone 15, build 24B156, kernelcache.release.iPhone15,4)

All offsets are file offsets into the extracted kernelcache. Confirmed facts are
tied to an address; inferences are marked.

### FastIPI registers (confirmed vs. public RE)
`IPI_RR_LOCAL = S3_5_C15_C0_0`, `IPI_RR_GLOBAL = C0_1`, `IPI_SR = C1_1`
(bit 0 = pending), `IPI_CR = C3_1` (deferred timer). Matches the Apple AIC
fast-IPI block documented by the Asahi Linux `irq-apple-aic` driver; `RR` write
format: target CPU in bits [7:0], type in [29:28] (0=immediate, 2=deferred).

### The cpu_signal word: atomic master at `+0x42c`, shadow at `cpu_data+0x4c`
- The per-CPU signal bitfield lives at `base+0x42c` (`base = TPIDR_EL1`,
  `[base+0x1b8]` = `cpu_data` ptr) and is updated with **LSE atomics**:
  `ldset` raises a bit, `ldclr` consumes it. Example (0x358b2d8):
  `add x8,x21,#0x42c ; mov w9,#0x80 ; ldset w9,w8,[x8]`.
- `cpu_data+0x4c` is a **non-atomic shadow** written right after each atomic
  (`ldr w9,[x8,#0x4c]; orr w9,w9,#mask; str w9,[x8,#0x4c]`) and read by fast
  paths via `ldrb; tbz`. Old llvm-objdump renders the `ldset` as raw
  `.long 0xb8293108`.

### Signal dispatch (function at 0x34017f4)
Snapshots the pending word into w21, then for each set bit `ldclr`s it from
`+0x42c` and calls its handler. Dispatched signal bits (from the `tbnz w21,#n`
chain at ~0x3401900): 5, 6, 7, 8, 9, 10, 12, 19, 25, 26.

### Bit 2 = low-group gate bit (PARTIALLY CHARACTERIZED)
Bits [0..4] form a low group separate from the dispatched signals (bits 5-26).
Bit 2 is tested as a gate, never dispatched:
- Gate at 0x34017f4 and 0x34018a0: `ldr w,[cpu_data+0x4c]; tbz w,#2,skip`.
  Bit 2 clear ⇒ nothing to do, return/skip. Bit 2 set ⇒ extract low bits
  (`and w,w,#7`) and call the drainer at 0x34439ec, then clear low bits.
- Drainer at 0x34439ec (disassembled): masks interrupts (`msr daifset,#7`),
  clears the low 5 bits of the shadow (`and w9,w9,#~0x1f; str [cpu_data+0x4c]`),
  resets a per-CPU deadline to -1 (`str #-1,[x20,#0x148]`). Uses **no c15/IPI
  system registers** — only `tpidr_el1` and `daif`.

Two corrections to earlier guesses (do not treat bit 2 as resolved):
- The drainer is **not** a FastIPI-hardware path; it reads as a software
  deferred-AST / preemption drainer. The earlier "deferred-IPI" hypothesis is
  **not supported** by its code.
- The bit-2 **setter is unidentified**: a whole-image scan finds *no*
  plain-immediate LSE atomic (`mov #m; ldset [+0x42c]`) whose mask includes
  bit 2. Bit 2 is therefore raised with a computed mask, or only in the shadow
  via the 0x347xxxx register-form OR writers, or from the IPI-receive path
  translating `IPI_SR` (C1_1) — all untested.

### Open
- Find the bit-2 setter: (a) the 0x347xxxx register-form shadow writers — what
  feeds `w10` in `orr w8,w10,w8; str [+0x4c]`; (b) the fast-IPI receive path that
  reads `IPI_SR` = S3_5_C15_C1_1.
- Whether the +0x42c/+0x4c signal word relates to FastIPI at all beyond bits
  5-26 is unproven; the low group may be unrelated software AST state.
- Still private / unresolved: `SET_PIO_ONLY_REGISTERS` contents, `S3_5_C15_C5_0`.
