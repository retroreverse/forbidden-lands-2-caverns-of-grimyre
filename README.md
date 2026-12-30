# Caverns of Grimyre (Forbidden Lands Pt 2) (`CPTGRIM.DLL`)

Unified MajorBBS / Worldgroup source repository (DOS + NT + support utilities).

## Status Summary

| Field | Value |
|---|---|
| **Module / Game** | Caverns of Grimyre (Forbidden Lands Pt 2) |
| **DLL / Binary ID(s)** | `CPTGRIM.DLL` |
| **Version(s)** | MBBS 6.x |
| **DOS Platform** | Yes (BC++ 3.1 NE16) |
| **NT Platform** | No |
| **DOS Byte-Exact** | Whole-DLL Exact (`cmp -s` exit 0) |
| **NT Byte-Exact** | N/A |
| **Humanization** | Full (Paladine-polished) |
| **Source Unification** | DOS whole-DLL Paladine-humanized byte-exact (`dos/`, `CPTGRIM.DLL`) |
| **Support Utilities** | None |

## Build & Verification

```bash
python3 build.py                 # build & verify all targets (DOS, NT, utils)
python3 build.py --target dos    # DOS only (or BUILD_TARGET=dos)
python3 build.py --target nt     # NT only  (or BUILD_TARGET=nt)
python3 build.py --target utils  # support utilities only
```

Original per-target handoff and recovery notes are preserved in `dos/`, `nt/`, `utils/`, or `docs/`.

## Known Original Bugs & DOS/NT Divergences (For Future Light-Patch Pass)

> Kept verbatim in this repository to preserve byte-exactness (`cmp -s` exit 0). Planned for cleanup in a future light-patch branch.

- **Preserved original bugs / `(sic)` quirks:**
  - `G03.C`: /* (sic) Keep BC shared rejection block. */
  - `G03.C`: /* (sic) BC shares the earlier return. */
  - `G03.C`: /* (sic) Keep BC shared rejection block. */
  - `G03.C`: /* (sic) Keep BC shared rejection block. */
  - `G03.C`: /* (sic) BC shares the earlier return. */
  - `G03.C`: /* (sic) Keep BC shared rejection block. */
- **Documented match-only forms, quirks & divergences (from original handoff/recovery docs):**
  - *Status (wave 155, 2026-12-18):*
    - `build/linux/`: the Linux harness, logs, controls and backups (see REMAINING.md for the list).
    - `REPORT.md`: the initial inventory (historical) with one-paragraph wave notes.
  - *Build and verify:*
    - `../../src/` and the reference trees were not changed. No files outside this build directory were edited. Nothing was committed or pushed.

