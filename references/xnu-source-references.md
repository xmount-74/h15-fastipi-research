# XNU source references

Pointers into the publicly released XNU source, organized by the topics in this
repo. Apple publishes XNU source per release; match the release to the build you
are analyzing.

## Getting the source

- Apple Open Source: <https://opensource.apple.com/> (XNU tarballs per OS
  release) and the mirror at <https://github.com/apple-oss-distributions/xnu>.
- Always use the release closest to your target build; low-level ARM code moves
  between versions.

## By topic

### S2R / CPU re-initialization
- `osfmk/arm64/start.s` — secondary CPU entry, early register setup.
- `osfmk/arm64/cpu.c` — `cpu_start`, `cpu_machine_init`, idle/wake.
- `osfmk/arm/machine_routines.c` — platform idle/wake hooks.
- `pexpert/` — platform-expert bring-up glue.

### Page / IO protection lockdown
- `osfmk/arm/pmap/` and `osfmk/arm64/` pmap code — read-only region setup.
- `arm_vm_init` and the sealing of kernel text / page tables.
- Search for CTRR / read-only-region and lockdown finalization.

### Fast IPI
- `osfmk/arm64/` — `cpu_signal`, IPI send/ack system-register accessors.
- Exception-vector dispatch into the IPI handler.

## External cross-references (register semantics)
- Asahi Linux documentation and source for Apple ARM register behavior
  (IPIs, timers, interrupt controller): <https://asahilinux.org/>.
- Public reverse-engineering writeups — cite specific posts when used and treat
  undocumented hardware detail as inferred until confirmed.

## Citation convention

When a note relies on source, cite it as `path/file.ext:symbol` plus the XNU
release tag, so a reader can reproduce the lookup.
