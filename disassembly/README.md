# disassembly/

Working area for annotated disassembly fragments produced during analysis.

## Guidelines

- **Do not commit firmware.** No kernelcaches, IPSWs, or decrypted images here.
  Those are copyrighted and large; keep them outside the repo.
- Commit only **small, annotated excerpts** that illustrate a specific finding,
  and pair each excerpt with a reference in the relevant `notes/*.md`.
- Name files by topic + build, e.g. `fastipi-send.<build>.txt`.
- Large raw dumps should be gitignored; keep the repo to notes and short,
  cited snippets.

## Suggested `.gitignore` additions

```
*.bin
*.kc
*.ipsw
*.im4p
disassembly/raw/
```
