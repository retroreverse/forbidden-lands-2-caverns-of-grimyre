# CPTGRIM.DLL whole-DLL build: handoff

Status 2026-12-22: the C sources build to a byte-identical `CPTGRIM.DLL`, and the placeholder
names and types are gone.

## Build and verify

    python3 build.py                                      # generate, compile, link (about 10 s)
    cmp -s CPTGRIM.DLL ../linux/original/CPTGRIM.DLL      # exit 0
    python3 compare.py                                    # per segment, exit 0
    python3 fdiff.py                                      # per function

| check (clean build, old objects and generated C deleted first) | result |
|---|---|
| `cmp -s` | exit 0 |
| size | 355,994 bytes |
| SHA-256 | `436b1963fa3b8a451d2bd4f8706c2399ddb765fe5759df4cc56c892e36f46a2b` |
| `fdiff.py` | 0 of 320 functions differ |
| linker errors / unresolved symbols | 0 / 0 |
| inline `asm`, `__emit__` | 0 |
| raw hex runs (3 or more `0xNN,`) | 0 |
| post-link patching | none: `RUN.BAT` runs only `bcc`, `implib` and `tlink` |

## Where to edit

`G*.C` and `D*.C` are **generated** from `../../src/partNN.c` (read only) on every build. Hand edits
to them are lost. Change these instead:

| file | what it holds |
|---|---|
| `GRIMYRE.H` | hand-written records: item, monster, player, room, spell, command, gtab, rtab, attacker; the evidence for each field is in its comment |
| `gen/names.py` | names and types of globals, BSS, functions, locals and parameters |
| `gen/records.py` | rewrites the shards' anonymous record accesses to `GRIMYRE.H` members; stops with an error rather than guess |
| `gen/ctype.py` | the C type and expression parser `records.py` uses |
| `gen/wholedll.py`, `gen/datafmt.py`, `prepare.py` | generator, changed to use the above |

## Earlier record-naming pass, before and after

Counted in the active `G*.C` and `D*.C`, comments and string contents left out.

| | before | after |
|---|---:|---:|
| `unk_*` / `bss_*` / `pad_*` / `unknown*` identifiers | 138 | 0 |
| `opaque` / `prefix` / `tail` / `spare` / `field` members | 100 | 0 |
| record accesses by index (`words[n]`, `bytes[n]`) | 2,618 | 0 |
| record accesses by offset-named member (`u0056`, `w12`, ...) | 1,269 | 0 |
| offset macros and pointer-cast record accesses | 836 | 0 |
| per-shard casts (`name__pNN`) | 7,305 | 0 |
| per-shard typedefs | 1,920 | 0 |
| variables and tables named by offset | 114 | 12 |
| functions named by offset (`sub_S_oooo`) | 313 | 73 |
| lines in `G*.C` | 16,448 | 13,522 |

The counts are pattern matches, so treat the "before" column as close rather than exact.

BSS arrays now have their real shape, for example `item_text_buf[4][40]`, `monster_text_buf[4][40]`,
`unused_text_buf[7][40]` (was 280 untyped bytes), `room_line[80]` and `char (far *term_scratch)[30]`.

## Paladine-blended presentation pass (2026-12-22)

All remaining function, data and literal placeholders now have durable names in `gen/names.py`.
Names describe use, not recovered author spellings. Duplicate literal storage stays separate.
`gen/style.py` structures the four bank handlers without moving their blocks; three shared
jumps per handler remain with `(sic)` explanations. `GRIMYRE.H` uses explicit `+0xNN` offsets.
Every generated function has a short purpose comment ending with its original address.

Counted in active generated `G*.C`, `D*.C` and `GRIMYRE.H`, excluding comments and literals:

| identifiers / statements | before occurrences (unique) | after occurrences (unique) |
|---|---:|---:|
| `sub_*` | 310 (73) | 0 (0) |
| `dNN_*` | 4,681 (1,158) | 0 (0) |
| `s_*` / `g_*` / `loc_*` / `arg1` / `arg2` | 0 | 0 |
| `unk_0xNN` | 0 | 0 |
| `goto` | 40 | 12 |
| function purpose/address comments | 0 | 320 |

The 1,158 data names comprise 1,146 literal objects and twelve arithmetic constants.
Unread fields retain their documented `unused_*` names; no unread storage was assigned an
invented type. Function and data types, arithmetic, field layout and all pragmas stay intact.

The control-flow review tested five individual shared-return sites across all four banks.
The print-and-return site and successful-withdrawal return matched. Direct returns for invalid
deposits, invalid withdrawals and unknown commands did not match. Keeping block order while
introducing `if` scopes removed another sixteen jumps; a deposit `else` removed four more.
The analogous withdrawal `else` changed every bank's bytes and grew each routine by two bytes,
so the shared handled-return jump remains. The two other jumps share the registration-rejection
block at its original location (sic).

Removed `backup-hexdata/` after a recursive script-reference search returned zero references:
26 files (23 generated C units, `build.py`, `prepare.py`, `gen/wholedll.py`). The full inventory
is in `pruned-files.json`. No other pre-existing backup files were found. Temporary migration
and experiment scripts were removed after their results were recorded here.

Use `python3 verify_humanized.py --clean` for the complete gate and
`python3 -m unittest test_humanized.py` for the source-contract regressions. The previous process
could miss compiler identifier truncation and accidental literal substitution: uniqueness was
checked only on full Python strings, and replacement was not C-token aware. The new gate checks
all names at Borland's 31-character boundary, protects quoted bytes, audits every generated unit
and member offset, and asserts the complete function-comparison report as well as whole-file
identity. See `HUMANIZATION.md` for the enduring presentation and compiler traps.

Clean rebuild: generated C/OBJ/DLL/MAP deleted first, then `python3 build.py` via the verifier.
Build exit 0; `cmp -s` exit 0; SHA-256
`436b1963fa3b8a451d2bd4f8706c2399ddb765fe5759df4cc56c892e36f46a2b`;
`fdiff.py`: 0 of 320 functions differ. Four source-contract regression tests pass.
No post-link modification is involved.

## Notes

- Names come from the Forbidden Lands `LANDS.H` where the field does the same job, otherwise from the
  DLL's command, spell and item tables, its messages and the code. They are not the author's
  original names, which are not in the DLL.
- The first command word, `"?"`, points at the last byte of the constant 0.01 at 14:0D34. The
  compiler merged the two; `D14.C` depends on it.
- `../../src/` and the reference trees were not changed. No files outside this build directory were edited. Nothing was committed or pushed.
