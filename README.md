# h15-fastipi-research

Research notes and tooling for studying XNU CPU restart and FastIPI behavior on Apple H15-class silicon, using public XNU source and static analysis of an iPhone 15 production kernelcache.

This is a **documentation and static-analysis project**. It does not distribute Apple firmware or provide code to modify or execute kernel payloads.

## Current research status

The XNU software path from suspend-to-RAM (S2R) through CPU reinitialization and the first self-IPI is substantially traced. The main unresolved work is the private hardware-side setup: the H15 early PIO lockdown macro and the meaning of one early implementation-defined system-register write.

The production-kernel investigation has also found a per-CPU low-bit gate word and its readers/clearers. Its relationship to FastIPI is not established; the low bits must not be described as FastIPI enable bits without further evidence.

See:
- [S2R CPU reinitialization](notes/s2r-cpu-reinitialization.md)
- [H15 PIO lockdown](notes/h15-pio-lockdown.md)
- [FastIPI delivery](notes/fastipi-delivery.md)
- [iPhone 15 kernel disassembly workflow and observations](notes/iphone15-kernel-disassembly.md)

## Layout

```
.
├── README.md
├── notes/
│   ├── s2r-cpu-reinitialization.md
│   ├── h15-pio-lockdown.md
│   ├── fastipi-delivery.md
│   └── iphone15-kernel-disassembly.md
├── scripts/
│   └── kernel-analysis.py
├── disassembly/
│   └── README.md
└── references/
    └── xnu-source-references.md
```

## Reproduction and data handling

Use the scripts and instructions in this repository with a kernelcache that you obtained from a device and firmware you are authorized to analyze. Do not commit IPSW, IM4P, kernelcache, decrypted firmware, or other copyrighted Apple binary artifacts. Keep large raw disassembly outputs local; publish only small, annotated excerpts needed to support a specific observation.

## Legal and responsible research

Analyze only devices and firmware you own or are explicitly authorized to test. This repository is research documentation, not an exploit or a security bypass. Report potential security vulnerabilities through Apple's coordinated disclosure process: https://security.apple.com.

## Evidence conventions

- **Confirmed (XNU source):** directly visible in the cited public source path and symbol.
- **Confirmed (binary):** directly visible at a stated file offset / virtual address in the specified production kernel.
- **Inference:** a plausible interpretation that is not proven by available source or binary evidence.
- **Open:** not yet identified or not present in the public source release.

Always record the target build, architecture, file-offset-to-VA mapping, and the exact instruction sequence for binary-derived claims. Do not infer the meaning of implementation-defined registers from encoding proximity alone.
