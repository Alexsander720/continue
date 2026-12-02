# Dead Cells evidence record

Steam AppID: `588650`. Installed Windows executable, PAK and ModTools only.

## Proof decision

Status = **BLOCKED (awaiting 3+ sequential playthrough saves)**.
No fields are proven. No facts, places, chapters or objectives are displayed.
Synthetic fixtures validate code behavior, not real progress. There are no real
sequential stages for this game, and stages.json deliberately remains empty.
No shared runtime, plugin registration or release tables have been changed.

## Read-only boundary

Only bounded in-memory copies are parsed. Source saves/assets are never written.
Existing ddsaves engine helpers reject symlinks, Windows reparse points and
parent traversal. Save snapshots are capped at 64 MiB. No game was launched,
no Steam process restarted, no process killed, and no encryption bypassed.
Generated JSON and real stages are ignored; no game content is contribution
source. Local static analysis used the already-installed ILSpy CLI; those are
ordinary local-tool observations, not REA server Evidence records.

## Additional blocker: save schema not established

The installed executable contains the literal basename `user_0.dat`
(at file offset 624113), and nearby HashLink/hxbit schema and serialization
identifiers. These string observations do not establish a field-to-byte mapping,
a compression header, a save-root directory, or a complete save format.
No real `user_0.dat` was supplied. No save entropy or successful zlib/JSON
decode can honestly be reported. No encryption conclusion follows from that
absence. Stages available: **0**.

`reader.py` therefore returns an empty `save_schema_unverified` card,
without opening owner data or treating hypothetical JSON as a real save.
Its tests verify that refusal. This is an asset-research blueprint, **not a
working progress decoder**. Completion requires a real, locally copied save,
then verified field mappings and three sequential stages from one playthrough.

## Save paths: known and unknown

Only the basename `user_0.dat` is verified from this shipped artifact.
The Windows save-root and an exact SteamOS/Proton suffix have **not** been
established. In particular, the standard prefix root
`steamapps/compatdata/588650/pfx/drive_c/users/steamuser` is not evidence
that the game actually saves under that prefix. Steam remote storage and
installation-relative paths remain hypotheses, not claims or active searches.
No unverified path is encoded in the reader. There is no automatic save search
while the schema/root is unknown; no absolute path or account is recorded.

## Grounded asset format and localization

The installed `ModTools/PAKTool.exe` reveals the PAK index format.
The observed `res.pak` is version 1 with a 238570-byte header, a
2071017280-byte data section and 7055 file entries. The index ends in
`DATA`; each file record contains a relative offset, length and checksum.
Its first 200 KiB have approximately 6.483 bits/byte entropy; readable names and
successful bounded extraction establish an unencrypted index and selected data.
The whole archive SHA-256 and each selected uncompressed member SHA-256 are
recorded below. No installed extraction executable was executed.

`pak_data.py` streams this large container through the existing guarded
regular-file opener. It caps the header and each member at 64 MiB; it does not
load the two-gigabyte archive into memory or unpack arbitrary archive paths.
It parses gettext MO revision 0 with strict bounds, UTF-8 and both endian forms.
The shipped MO tables have no usable empty-key charset metadata, so assuming
the stdlib gettext ASCII default would fail; UTF-8 is established by decoding
the actual selected tables.

`data.cdb` is uncompressed legacy-monofile JSON. Its `level`,
`item` and `difficulty` sheets have official `id`/`name`
pairs. The generator extracts those names and joins them to the official MO
translation keys, producing keys such as `level.<id>.name`. It omits
names with no translation entry and never invents a total. CDB parsing is
separately capped at 4 MiB. The actual English and non-English values are
from the game, not a guide, memory or a model translation.

| Continue locale | exact PAK member |
|---|---|
| en | `lang/main.en.mo` |
| ru | `lang/main.ru.mo` |
| de | `lang/main.de.mo` |
| es | `lang/main.es-es.mo` |
| pt-br | `lang/main.pt.mo` |
| zh-cn | `lang/main.zh.mo` |

The latter two are explicit compatibility aliases for source codes `pt`
and `zh`; their regional variants have not been proven. The executable
contains locale-conversion strings including `brazilian`, `pt-br`,
`zh-cn` and `zh-tw`, but string adjacency is not sufficient proof
of a specific MO routing branch. No Ukrainian MO member is present, even
though the executable knows that locale identifier. Extracted content covers
six source languages; regional labels remain unproven.

Reproduce with `python games/dead_cells/tables.py GAME_FILES`.
Only the generator and synthetic fixtures belong in the contribution source.

## SHA-256 provenance

| installed relative source / PAK member | SHA-256 |
|---|---|
| `deadcells.exe` | `6778a6cf685a0f5962dd880af7e7ab6dbd848b5cd32daab6a8a8a6078534a7a1` |
| `ModTools/PAKTool.exe` | `dd2701bec10fe814c7eada1ab9ed5b5d62bf339c9d910ff43ef51a372e35eef3` |
| `res.pak` | `cb8d2b8a3604f34342c432c8f0bfe934f9a8859b49fea2c96db4dbca4495a96d` |
| `lang/main.de.mo` | `4dadbadb4a9fc38eedf4edba425ac9d0cfd04c1dddcd4947ae3d94c9edcbb96e` |
| `data.cdb` | `eab97bde2ab12e22be5c09c8ee7a91d7edd15eb01a800ce345973f62bac582ba` |
| `lang/main.en.mo` | `0f5df6ef36f0c12a62b24bda43bef2e621fdf0c694b70087de27d9b933ee17a3` |
| `lang/main.es-es.mo` | `37194de7a88ab43039d54a69f6784a0c54430aa796ed9a2fa0b25679f5e6f47b` |
| `lang/main.pt.mo` | `49d991a0b39b1223a446c4b669f26fece9fdad28dda4a8112ef7afb00e3f6505` |
| `lang/main.ru.mo` | `d1ccf30fd3e2dbe210fa9529b6889873d60471f80d34e058c8405bdbe829c7af` |
| `lang/main.zh.mo` | `d9f4676c845e6f07d1857103ad346a498be8225517b830a7cd982cb8b70223f1` |


## Gate

`python tools/gate/check_cards.py dead_cells` must fail with
`dead_cells: at least two ordered save stages are required`.
The missing schema is an additional blocker that more synthetic tests cannot
remove. No progress fields are proven or displayed.
