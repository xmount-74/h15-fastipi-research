# H15 PIO / page-protection lockdown

Notes on memory- and IO-protection "lockdown" behavior on H15-class SoCs: how
critical mappings are made immutable after boot and what enforces it.

## Open questions

- What is locked down, and at what boot stage (iBoot vs. XNU vs. a monitor)?
- Which protection layers are involved (stage-2 / hypervisor-level protection,
  page-protection monitor, carveout/CTRR-style read-only regions)?
- How is a lockdown region described — base/size pairs, a register-programmed
  range, or a page table walked once and frozen?
- What is the intended threat model (protect page tables and entry points from
  post-boot modification)?

## Where to look

- Public XNU: page-protection / pmap lockdown code paths and the
  read-only-region setup during `arm_vm_init`.
- SoC memory-controller lockdown registers are documented only at a high level;
  cross-reference against public teardown/reverse-engineering writeups and keep
  speculative hardware detail clearly marked.

## Method

- Identify the function that finalizes the read-only region and the register or
  table write that "seals" it.
- Note the ordering relative to launching the first userspace process.

## Findings

_TODO. Separate confirmed-from-source facts from hardware inferences._
