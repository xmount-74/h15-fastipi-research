# Fast IPI delivery

Research notes on Apple's register-based FastIPI interface and XNU's software IPI path. Binary observations below refer to the iPhone 15 production kernel build 24B156, architecture arm64e. File offsets are offsets into the extracted `kernelcache.release.iPhone15,4`; raw firmware is not included in this repo.

## Public XNU: send path

In the examined XNU source, `ml_cpu_signal_type()` selects the local request register for a same-cluster target and the global request register for a cross-cluster target:

- Same cluster: `S3_5_C15_C0_0`.
- Cross cluster: `S3_5_C15_C0_1`.
- The request write is followed by an ISB. The caller performs a DSB (`ishst`) before issuing the request.
- Immediate, retract, deferred and nowake request types are encoded in bits [29:28]; immediate = 0, retract = 1, deferred = 2, nowake = 3.
- The target CPU ID is in the low byte. For cross-cluster requests the target cluster ID is also packed starting at bit 16.

`PE_cpu_signal()` uses the `ml_cpu_signal()` path on the H15 configuration examined because `HAS_IPI=1`; the AIC send fallback is conditional on a different build configuration.

## Public XNU: receive path

The FIQ receive path checks `S3_5_C15_C1_1` for `ARM64_IPISR_IPI_PENDING` (bit 0), acknowledges by writing the pending bit back and executes an ISB before dispatching the CPU signal handler. The GIC IAR/EOIR path in this source is guarded for the Apple virtual platform; do not assume this proves H15 uses a GICv3 receive path.

The H15 configuration examined does not define `HAS_GIC_V3` in the checked headers. Consequently the generic `pe_init_fiq()` body guarded by that macro is not the H15 FastIPI initialisation mechanism.

## First self-IPI after CPU restart

The public XNU path is:

```
processor_cpu_reinit()
  -> machine_cpu_reinit()
     -> cpu_machine_init()
        -> PE_cpu_machine_init()
           -> PE_cpu_signal(target, target)
              -> ml_cpu_signal(IMMEDIATE)
```

`PE_cpu_machine_init()` sends the first self-IPI to clear the software `SIGPdisabled` state. `processor_cpu_reinit()` temporarily enables architectural exceptions so the self-IPI can be received before proceeding past the signal wait. The receive path clears the software-disabled state once the IPI is taken.

In `cpu_machine_init()`, this platform machine-init call precedes `ml_init_interrupt()`; the deferred IPI timer setup in the latter is therefore not a prerequisite for the first immediate self-IPI.

This traces the software path, not the undocumented hardware state that guarantees the interrupt request can be delivered after reset.

## iPhone 15 production-kernel observations

### Request, status and deferred timer registers

The binary observations are consistent with the XNU register names above: `S3_5_C15_C0_0` / `C0_1` request, `S3_5_C15_C1_1` pending status and `S3_5_C15_C3_1` deferred timer. Cross-check register semantics against independent public documentation (for example, Asahi Linux's Apple AIC driver) before assigning undocumented bit meanings.

### A second per-CPU signal-like word

Disassembly shows an atomic word at `TPIDR_EL1+0x42c`. For example, the sequence around file offset `0x358b2d8` computes the address, sets mask `0x80` with an LSE atomic operation, and updates a corresponding non-atomic shadow at `cpu_data+0x4c`.

A dispatch routine at file offset `0x34017f4` snapshots pending bits and uses LSE clear operations before invoking handlers. The observed dispatch chain includes bits 5, 6, 7, 8, 9, 10, 12, 19, 25 and 26.

### The low-bit gate at cpu_data+0x4c (unresolved semantics)

Several paths test bit 2 of the word at `cpu_data+0x4c`. If set, a drainer extracts the low bits, masks architectural interrupts, clears low bits in the shadow word, and resets a per-CPU deadline field. The inspected drainer does not access the FastIPI request/status system registers.

The following details are observed, but their higher-level meaning remains open:

- Bit 2 is used as a gate into the low-bit drainer; it is not among the dispatched handler bits listed above.
- The drainer clears the low five bits of the shadow word.
- The exact setter of bit 2 has not been identified.
- Exception/critical-section exit paths inspect the same word, may call a helper that clears selected low bits, and restore or unmask DAIF according to saved exception state. This connects the word to interrupt/critical-section gating, but does not establish a FastIPI-specific role.
- A helper checks bit 2 and waits for it to clear before executing `DAIFClr #7` in one path. The bit therefore participates in an exception-unmasking gate.

Do not call bit 2 a FastIPI enable bit. Its connection to FastIPI is not established. The earlier idea that it represented deferred-IPI work was not supported by the drainer disassembly.

### Other per-CPU word bits

Several routines set bit 7 in a word addressed as `[cpu_data+0x4c]`, including the sequence around file offset `0x358d870` and the candidate around `0x358b2f0`. The latter disassembly also shows an atomic bit-7 update at `TPIDR_EL1+0x42c` followed by a shadow-word OR of `0x80`.

A separate path sets bit 0 in the same shadow word around file offset `0x358f4dc`. Neither bit-7 nor bit-0 operations establish who sets bit 2.

Caution: the public XNU `cpu_data_t` layout inspected in the local source has a 32-bit `cpu_pending_ast` at `+0x48` and an 8-byte cache-dispatch pointer aligned after it; this places `+0x4c` in padding in that public layout. Do not assign the production kernel's `+0x4c` field a public XNU name without proving the private build's actual layout.

## Open questions

1. Identify all writers of bit 2, including computed masks, byte stores, unscaled stores and atomic operations.
2. Determine whether the low-bit word is related to FastIPI or is instead a separate software interrupt/critical-section mechanism.
3. Identify the exact H15 PIO lockdown setup and whether it affects FastIPI delivery.
4. Confirm every binary file-offset / VA translation in a reproducible disassembly note before relying on addresses.
