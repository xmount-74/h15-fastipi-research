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

## Findings

_TODO._
