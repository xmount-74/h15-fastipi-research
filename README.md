# h15-fastipi-research

Security-research notes and tooling for studying the XNU kernel on Apple
H15-class silicon (iPhone 15 family). This is a **documentation and analysis**
project: reverse-engineering notes, references to the public XNU source, and
helper scripts for static disassembly of a kernelcache obtained from hardware
the researcher owns.

## Scope

- Static analysis and note-taking only.
- Based on publicly released Apple XNU source and on binaries extracted from
  devices the researcher legally owns.
- No exploit code, no distribution of Apple firmware, no bypasses intended for
  unauthorized use.

## Layout

```
.
├── README.md
├── notes/                         # Research notes, one topic per file
│   ├── s2r-cpu-reinitialization.md # Suspend-to-RAM CPU bring-up path
│   ├── h15-pio-lockdown.md         # Page/IO protection lockdown behavior
│   ├── fastipi-delivery.md         # Fast inter-processor interrupt delivery
│   └── iphone15-kernel-disassembly.md
├── scripts/
│   └── kernel-analysis.py          # Capstone-based disassembly helper
├── disassembly/                    # Generated/annotated disassembly (gitignored outputs)
│   └── README.md
└── references/
    └── xnu-source-references.md    # Pointers into the public XNU tree
```

## Legal / ethical note

Only analyze firmware and devices you own or are explicitly authorized to test.
Do not redistribute copyrighted Apple firmware images. Report any security
findings through Apple's coordinated disclosure process
(<https://security.apple.com>).

## Status

Scaffold. See `notes/` for open questions and `scripts/kernel-analysis.py` for
the disassembly helper.
