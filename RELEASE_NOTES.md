# Caverns of Grimyre (Forbidden Lands Pt 2) — Worldgroup 3.x NT Port (`CPTGRIM.DLL`)

Drop-in Worldgroup 3.x NT (Win32 PE32) port of **The Forbidden Lands: The Vale of Grimyre** (`CPTGRIM.DLL`), built directly from the byte-exact MajorBBS 6.x DOS reconstruction (`byte-exact-3.1`) while preserving 100% byte-exact DOS compilation (`cmp -s` exit 0).

## Changelog

- **Worldgroup 3.x NT Win32 PE32 Port (`nt/`):**
  - Added Borland C++ 5.0 (`BCC32` + `TLINK32`) cross-platform `nt/build.py` and native Windows `nt/BUILD.BAT`, wired into top-level `build.py --target nt`.
  - Added `nt/CPTGRIM.DEF` exporting `_init__grim @1` and `nt/wg3_compat.c` forwarding `init__grim()` to `INIT__GRIM()` and wrapping DOS Btrieve calls (`opnbtv`, `setbtv`, `rstbtv`, `insbtv`, `updbtv`, `delbtv`, `clsbtv`, `qrybtv`, `getbtv`, `obtbtv`) to the Worldgroup 3.x NT DFA API with NULL-safe scratch buffers.
  - Preserved exact on-disk and table struct layouts under `#ifdef GCWINNT` (`#pragma pack(push, 1)` + 16-bit `grim_i16`/`grim_u16` fields in `dos/GRIMYRE.H`), enforced at compile time (`sizeof(struct player) == 420`, `sizeof(struct room) == 100`, `sizeof(struct item) == 30`, `sizeof(struct monster) == 28`).
  - Guarded DOS-specific SDK global redeclarations and `MK_FP`/`FP_SEG`/`FP_OFF` far-pointer expressions under `#ifdef GCWINNT` / `#ifndef GCWINNT` so NT imports all host globals (`usrnum`, `usrptr`, `usaptr`, `nterms`, `margc`, `margv`, `margn`, `bturno`, etc.) cleanly via `WGSEXP`/`GSBLEXP` DLL imports, and dynamically scales channel arrays to `nterms` (256-line safe).
  - Compiled `CPTGTXT.MCV` and `CPTGRMS.MCV` cleanly from the original `.MSG` catalogs using `WGSMSX.EXE`.
  - Verified DOS target (`python3 build.py --target dos`) still builds whole-DLL byte-exact (`cmp -s` exit 0) against the reference `CPTGRIM.DLL`.

## Installation (Worldgroup 3.x NT)

1. Extract all files from this archive into your Worldgroup 3.x NT server directory (e.g., `C:\WGSERV\`).
2. Add `CPTGRIM` via the Worldgroup Module Configuration (`CPTGRIM.MDF`).
3. Restart Worldgroup Server.

## Built-vs-Copied Asset Manifest

| File | Origin | Notes |
|---|---|---|
| `CPTGRIM.DLL` | **Built from source** | Worldgroup 3.x NT Win32 PE32 DLL compiled with Borland C++ 5.0 (`BCC32` + `TLINK32`), exporting `_init__grim` |
| `CPTGTXT.MCV` | **Built from source** | Compiled from `CPTGTXT.MSG` using `WGSMSX.EXE` |
| `CPTGRMS.MCV` | **Built from source** | Compiled from `CPTGRMS.MSG` using `WGSMSX.EXE` |
| `CPTGTXT.MSG` | Copied (original) | Original game text message catalog source |
| `CPTGRMS.MSG` | Copied (original) | Original room descriptions message catalog source |
| `CPTGRIM.MDF` | Copied (original) | Module Definition File |
| `CPTGRIM.RMS` | Copied (original) | World room map data |
| `CPTGPLYR.DAT` | Copied (original) | Initial Btrieve player database (420-byte records) |
| `CPTGRIM.DOC` | Copied (original) | Online user manual |
| `RELEASE_NOTES.md` | **Built (authored)** | Release notes and asset manifest |
