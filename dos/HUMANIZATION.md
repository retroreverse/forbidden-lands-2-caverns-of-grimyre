# Rebuild-safe source presentation

Edit `GRIMYRE.H`, `gen/names.py` and the generator passes. The generated C files are disposable.
Run `python3 verify_humanized.py --clean` after changing presentation or control flow.

Names describe observed use rather than claiming to recover the author's spelling. Literal
storage has readable `text_*` names; duplicate literals keep distinct objects and numeric
suffixes. The final symbol manifest is explicit so names remain stable across regeneration.
Borland accepts only 31 significant identifier characters. The source audit rejects both long
names and collisions in that prefix; Python's ordinary full-name uniqueness check misses them.

Rename C tokens, never quoted text. The token-aware pass preserves strings, escaped character
literals and comments. Regression tests cover those cases, and the final DLL comparison covers
every linked byte, including constants, relocation records and literal storage.

Keep the original pragma order, memory model, packing, far-pointer declarations, object order,
and per-object segments. Keep the otherwise redundant local compiler barriers. These choices
control Borland's instruction selection and relocation layout (sic). Do not merge duplicate
literal objects. The command `?` still names the byte inside the floating constant in D14 (sic).

Function comments retain the original segment and offset. Header member comments use `+0xNN`
offsets. Unread fields remain `unused_*`; no `unk_0xNN` fields remain. Arithmetic and registration
behavior are unchanged; no activation tables or values are reproduced in these notes.

The source audit checks all generated translation units and the shared header, rather than
sampling a few names. It checks every function's address comment, every field's offset, every
remaining jump's explanation, placeholder families and prohibited machine-code escapes. The
clean verification command deletes C, objects, DLL and map before building, then requires both
whole-file identity and the exact successful 320-function comparison report. `fdiff.py` alone
prints differences without returning failure, so the wrapper treats its report as an assertion.
