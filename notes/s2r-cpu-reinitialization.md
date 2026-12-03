# Suspend-to-RAM: CPU re-initialization path

Research notes on how XNU quiesces CPUs for suspend-to-RAM (S2R) and resumes them through the warm-reset entry path.

Target source tree: public XNU `xnu-11417` working copy. Target production kernel: iPhone 15, build 24B156, `kernelcache.release.iPhone15,4` (arm64e).

## Executive result

The software path from S2R to the first self-IPI is traced in public XNU. This establishes the software bootstrap sequence, but does **not** establish the private hardware-side mechanism that makes FastIPI available after reset.

## S2R shutdown path (public XNU)

In `osfmk/arm64/cpu.c`, `cpu_sleep()` stores the per-CPU reset handler before quiescing:
- With SPTM, `cpu_reset_handler` is set to `arm_init_cpu`.
- Without SPTM, it is set to `start_cpu_paddr`.
- The CPU is marked with `SleepState` and enters the platform quiesce path.

In `iokit/Kernel/arm/AppleARMSMP.cpp`, `PE_cpu_machine_quiesce()` performs the platform CPU-down action (secondary CPU core disable through PMGR; boot CPU platform quiesce actions), broadcasts `CPU_DOWN`, then calls `ml_arm_sleep()`.

In `osfmk/arm64/cpu.c`, `ml_arm_sleep()` coordinates secondary CPUs and platform sleep. The S2R path calls `arm64_prepare_for_sleep(true)` for CPUs that follow the normal path. Warm-reset startup is used on newer SoCs rather than a full SecureROM/iBoot boot path.

## Reset and early startup (public XNU)

In `osfmk/arm64/start.s`:
- The reset vector initially masks all architectural exception classes via `DAIFSet, #DAIFSC_ALL`.
- It locates the per-CPU `cpu_data` record.
- On `APPLEEVEREST` (H15 build condition), it invokes `SET_PIO_ONLY_REGISTERS` immediately after finding the per-CPU record.
- It loads and validates `CPU_RESET_HANDLER`, calls `set_bp_ret()` when `HAS_BP_RET` is enabled, then dispatches to the reset handler.
- The macro body `SET_PIO_ONLY_REGISTERS` is absent from the public source checkout examined, so its exact register writes and lock policy remain open.

The shared warm-start code configures the stack pointers, exception vector base, MMU/cache state and clears `TPIDR_EL1` before the C initialisation trampoline. The warm-reset path then reaches `arm_init_cpu()`.

In `osfmk/arm/arm_init.c`, `arm_init_cpu()` clears `SleepState`, restores the active thread with `machine_set_current_thread()`, calls `PE_init_cpu()`, initialises FIQ context and proceeds to `secondary_cpu_main()`.

`machine_set_current_thread()` uses the `set_thread_registers` assembly macro in `osfmk/arm64/cswitch.s`. This restores `TPIDR_EL1`, `TPIDR_EL0`, `TPIDRRO_EL0` and `CONTEXTIDR_EL1` from the active thread/CPU data.

## First self-IPI (public XNU)

The relevant call chain is:

```
processor_cpu_reinit()
  -> machine_cpu_reinit()
     -> cpu_machine_init()
        -> PE_cpu_machine_init()
           -> PE_cpu_signal(target, target)
              -> ml_cpu_signal()
                 -> ml_cpu_signal_type(IMMEDIATE)
```

Important details:
- `cpu_machine_init()` marks `StartedState` and calls the platform machine init before `ml_init_interrupt()`.
- `PE_cpu_machine_init()` sends the first self-IPI to clear the software `SIGPdisabled` state.
- For AppleARMSMP, `PE_cpu_signal()` uses `ml_cpu_signal()` when `HAS_IPI` is defined; the AIC fallback path is selected under a different compile-time condition.
- `processor_cpu_reinit()` temporarily enables architectural interrupts so the self-IPI can be received before continuing past the CPU-signal wait.
- The receiving path clears `SIGPdisabled` once the IPI is taken.

The send path writes the Apple FastIPI request register. For same-cluster targets XNU writes `S3_5_C15_C0_0`; for cross-cluster targets it writes `S3_5_C15_C0_1`. The request is followed by an ISB; the caller provides the store-ordering barrier before issuing the request.

## H15 compile-time configuration and caveats

The examined H15 headers/configuration set:
- `HAS_IPI=1`
- `HAS_CLUSTER=1`
- `HAS_RETENTION_STATE=1`
- `__ARM_GLOBAL_SLEEP_BIT__=1`
- `NO_CPU_OVRD=1`

Consequently, do not attribute CPU_OVRD IRQ/FIQ mask manipulation to this H15 configuration where guarded by `!NO_CPU_OVRD`. Deep-sleep ACC_OVRD setup remains compiled in. The H15 deep-sleep path configures ACC sleep-related fields, including `enDeepSleep`, `disL2Flush4AccSlp`, `ok2PwrDnSRM`, `ok2TrDnLnk`, `ok2PwrDnCPM`, and (with retention support) `disPioOnWfiCpu`.

The name `disPioOnWfiCpu` alone does not establish that FastIPI is disabled or enabled by this field.

The H15 build examined does not define `HAS_GIC_V3`; therefore the generic `pe_init_fiq()` implementation guarded by `HAS_GIC_V3` is empty for this configuration. Do not conflate GICv3 initialisation with H15 FastIPI setup.

## Separate mechanisms

- `set_bp_ret()` configures branch-predictor retention through CPU_CFG; it is not evidence of FastIPI initialisation.
- `fiq_context_init(TRUE)` enables the virtual timer in the implementation examined; it does not program the FastIPI request/ack registers.
- Restoring `TPIDR_EL1` and the exception stack context makes the software FIQ/exception path ready; this does not prove the underlying interrupt delivery hardware has been configured.

## Open questions

1. What does the missing `SET_PIO_ONLY_REGISTERS` macro write?
2. Which hardware/firmware step configures FastIPI delivery after reset?
3. Is any part of FastIPI enablement performed by the PIO lockdown macro, or are these independent mechanisms?
4. How does the iPhone 15 production kernel implement details omitted from the public XNU drop?

## Source locations to verify against the exact XNU release

- `osfmk/arm64/cpu.c`: `cpu_sleep()`, `ml_arm_sleep()`.
- `iokit/Kernel/arm/AppleARMSMP.cpp`: `PE_cpu_machine_quiesce()`, `PE_cpu_machine_init()`, `PE_cpu_signal()`.
- `osfmk/arm64/start.s`: reset vector and warm-start path.
- `osfmk/arm/arm_init.c`: `arm_init_cpu()`.
- `osfmk/arm64/cswitch.s`: `machine_set_current_thread()`, `set_thread_registers`.
- `osfmk/arm64/machine_routines.c`: `ml_cpu_signal_type()`, `machine_cpu_reinit()`.
- `osfmk/kern/machine.c`: `processor_cpu_reinit()`.
