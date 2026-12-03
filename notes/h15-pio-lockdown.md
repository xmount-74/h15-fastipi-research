# H15 PIO lockdown

This note separates what is visible in the public XNU source from what remains unknown about H15's private early-startup implementation.

## Confirmed in public XNU

### Early reset-vector call site

In `osfmk/arm64/start.s`, under the H15/APPLEEVEREST build condition, the reset path invokes:

```asm
SET_PIO_ONLY_REGISTERS x21, x2, x3, x4, x5, x6
```

The call is made immediately after the reset code locates the per-CPU `cpu_data` record, before the reset-handler dispatch and before normal C initialisation. In this path `x21` holds the physical address of the current CPU's `cpu_data` record; the other registers include the physical CPU ID, CPU-array end address and scratch registers.

The macro definition is not present in the public XNU source checkout examined. A whole-tree and parent-workspace search found only the call site, not its body. The included `arm64/tunables/tunables.s` file referenced by startup is also absent from that source drop.

### Per-CPU PIO address fields

Under `APPLEEVEREST`, `cpu_data_internal.h` contains:
- `cpu_reg_paddr`
- `acc_reg_paddr`
- `cpm_reg_paddr`

`ml_processor_register()` populates these from parsed platform topology: the CPU implementation-register physical address, and the cluster ACC and CPM implementation-register physical addresses. The offsets are exported by `osfmk/arm64/genassym.c` for assembly use.

The AppleARMSMP boot sequence registers all processors before booting the secondary CPUs, so the address fields are populated before secondaries are released through the normal startup path.

### Late PIO configuration is deliberately skipped on H15

In `machine_routines_apple.c`, the H15 path sets `apply_late_pio_regs = 0` on non-cold boot, with a comment that PIO locks are applied early on H15 CPUs. This corroborates the early-startup call site, but does not disclose the macro body.

The public `ml_map_cpu_pio()` operation maps CPU, ACC and CPM implementation-register ranges when the topology supplies nonzero physical addresses. Mapping is not itself proof of a PIO lockdown write or a permission change.

## iPhone 15 production kernel: early implementation-defined register write

The extracted iPhone 15 build 24B156 contains an early boot instruction sequence that reads `S3_5_C15_C5_0`, clears bits [23:20] using mask `0xff0fffff`, and writes the value back.

This is an observed implementation-defined system-register operation. Its meaning is **not identified**. It is not one of the FastIPI request/status/deferred-timer registers used in the XNU path (`C0_0`, `C0_1`, `C1_1`, `C3_1`). Do not infer that it enables or disables FastIPI from encoding proximity or timing alone.

It is tempting to equate this early sequence with the missing `SET_PIO_ONLY_REGISTERS` macro because of its position in startup, but the mapping is not proved. Treat that connection as a hypothesis, not a finding.

## Important distinctions

- `set_bp_ret()` is separate: it configures CPU branch-predictor retention through CPU_CFG and is not evidence of PIO lockdown or FastIPI setup.
- `ml_map_cpu_pio()` maps implementation-register ranges; it does not itself establish the lockdown policy.
- `disPioOnWfiCpu` is an ACC sleep override field. Its name/comment does not prove it is a FastIPI control.

## Open questions

1. Recover the missing macro/build include or another authoritative implementation of `SET_PIO_ONLY_REGISTERS`.
2. Identify the architectural/SoC meaning of `S3_5_C15_C5_0` and the significance of clearing bits [23:20].
3. Determine whether this early write is the macro expansion or a separate boot-stub sequence.
4. Establish whether the PIO lockdown protects FastIPI control registers, CPU/ACC/CPM register windows, or some other resources.
