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

### Bit 2 = deferred-group pending-summary bit (RESOLVED)
Bits [0,1,2] are a separate low group; **bit 2 is a pending summary, not a
dispatchable signal.** Gate logic at 0x34017f4 (entry) and 0x34018a0:
- `ldr w,[cpu_data+0x4c] ; tbz w,#2,skip` — bit 2 clear ⇒ nothing pending, return.
- bit 2 set ⇒ extract low 3 bits (`and w,w,#7`), dispatch via handler at
  **0x34439ec**, then clear the low 3 bits (`and w,w,#~7`, or bit 2 alone `#~4`).

Consequence: there is **no dedicated bit-2 writer**. Bit 2 is raised by the
deferred-signal poster (an `ldset` on `+0x42c` whose mask includes bit 2) and
cleared when the group is drained. This corrects the earlier "find the bit-2
setter" premise.

### Open
- Identify handler 0x34439ec to name the low group. *Hypothesis (unconfirmed):*
  deferred-IPI delivery, tied to `IPI_CR_EL1` (S3_5_C15_C3_1).
- Enumerate posters with `scripts/scan-field-stores.py --add-off 0x42c --bit 2`.
- Still private / unresolved: `SET_PIO_ONLY_REGISTERS` contents and
  `S3_5_C15_C5_0`'s purpose.
