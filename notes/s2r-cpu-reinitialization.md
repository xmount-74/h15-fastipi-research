# Suspend-to-RAM: CPU re-initialization path

Research notes on how secondary CPUs are torn down on suspend-to-RAM (S2R) and
brought back during resume, as seen in the XNU ARM bring-up code.

## Open questions

- What state is saved before entering the low-power/retention state, and what is
  re-derived on wake?
- Which registers (system registers, exception vectors, MMU/TTBR, thread pointer)
  are re-programmed by the per-CPU reset handler vs. restored from a saved context?
- Where is the boundary between PMGR/firmware-owned bring-up and XNU-owned
  bring-up?

## Where to look (public source)

- `osfmk/arm64/start.s` — low-level CPU entry / secondary-core start path.
- `osfmk/arm/cpu.c`, `osfmk/arm64/cpu.c` — `cpu_start`, `cpu_machine_init`.
- `osfmk/arm/machine_routines.c` — idle/wake hooks.
- Look for the sleep token / resume vector handshake with iBoot.

## Method

1. Locate the reset/entry symbol in the kernelcache (see
   `scripts/kernel-analysis.py`).
2. Cross-reference against the matching public XNU source for the closest
   release.
3. Record the register writes performed before the first `ret`/branch into C.

## Findings

_TODO — fill in as analysis progresses. Keep claims tied to a specific address
and source reference; mark anything inferred as inferred._
