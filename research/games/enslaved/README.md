# ENSLAVED: Odyssey to the West Premium Edition

Steam AppID `245280`. Status: BLOCKED (awaiting 3+ sequential playthrough saves).

The research reader validates the two observed Steam Cloud containers. The
card stays empty. There are zero ordered stages and zero proven gameplay
fields. Nothing in this pack is connected to the plugin.

## Discovery

On Windows and Steam Deck/Linux the repository's `steam_userdata` helper
locates `userdata/<uid>/245280/remote/` under Steam. The supplied copies
establish the filenames `MAINSAVE` and `DLC1SAVE`. The relative cloud route
comes from staging information. No independent appinfo UFS check was made.

`read()` inspects both filenames in the first directory with a supported file.
It keeps accounts separate. Pass a remote directory or either named file to
`read(path)` to inspect a specific private copy. Each file is read into memory
once, with size and identity checks. The reader allows OneDrive placeholders
and rejects symlinks, junctions, other Windows name surrogates, hardlinked
files, parent traversal and files over 4 MiB. It writes nothing.

## Scope

Diagnostics contain the checksum result, sizes and counts of names, objects
and property types. They omit values, file paths and identifiers. The decoder
supports only the observed archive layout. See [proof.md](proof.md) for
the offsets and the limits on interpreting repeated mission records.

`tables.py` stops until a readable official localization source can map
mission and checkpoint identifiers to display names. There are no icons
because there are no visible facts. Keep sequential snapshots private and
record independent observations of the active mission and checkpoint at
each stage. Collect the campaign and DLC separately.

Run `python -I tools/run_game_tests.py --root research enslaved` for synthetic
coverage. The strict cards gate is expected to fail while stages are empty.
