# Wolf Among Us Remastered evidence ledger

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.

Inspected 2026-12-02 using read-only local filesystem tools. The selected source
was the operator-supplied installed Remastered directory. No game was launched,
no Steam process was restarted, and no internet assets or executable tools were
downloaded. No saves were available at the three default candidate Telltale
roots checked. No real save was parsed. Synthetic fixtures are not save stages.

## Identity observations

The local `appmanifest_3884860.acf` identifies AppID `3884860`, name
`The Wolf Among Us Remastered`, build ID `25961017`, and matching install-folder
name. Only these manifest fields were printed; account/owner fields were not.
`Archives/_res_game.version` is 13 bytes, SHA-256
`b48efeb32fa6574eb6005d8e77abe54b7abef5bf782c79d84ae486608a9bc352`, containing
resource version `PCS.18.3.7585`.

`TheWolfAmongUsRemastered.exe`: 29,689,856 bytes, SHA-256
`e8cedcf34066760e480689d44964dc5596f5585c77a19a2627786a8163a65616`.
Observed executable file offsets (hex):

| Offset | Static observation | Limitation |
| --- | --- | --- |
| `0x13e81cb` | embedded `<build-root>/t3/engine/gameengine/gameloop.cpp` (original build prefix redacted) | source-path string, not reconstructed source |
| `0x13eec68` | `SaveGameFolderName` | configured value and call site unknown |
| `0x13b9a78` | `prefs.prop` | preferences filename, not proven gameplay progress |
| `0x13c0d1f` | `.save` inside `default.save` | not evidence of actual user-slot naming |
| `0x141c3f7` | `.langdb` inside `english.langdb` | legacy generic engine string; actual inspected resource uses `.landb` |
| `0x14880c8` | `LoadWithEncryptionKey` | presence does not prove every file encrypted |

Inference: this is a Windows Telltale T3 engine build based on the embedded
engine source path, shipped DLL/package layout and resource version. Native
control flow and save serialization were **not** recovered. No claim of runtime
execution, managed metadata inspection, architecture proof, or exact save path
is made from filenames alone. Local REA MCP was absent; the parent investigation
reported unavailable registration/native engines. The local PowerShell `rea`
launcher was also denied by execution policy. No setup or policy change was
attempted. Evidence below comes from ordinary bounded Python static inspection,
not REA Evidence records. ILSpy was not used against an unverified managed image.

## Archive observations before encryption stop

All offsets below are zero-based byte offsets. Payload offsets refer to the
unwrapped/decompressed `4ATT` payload, **not** to the compressed on-disk file.
SHA-256 values refer to complete files unless explicitly marked as member hashes.
Entropy uses the first `min(file_size, 204800)` bytes, in bits per byte.

| Archive under `Archives/` | Bytes | SHA-256 | Sample entropy |
| --- | ---: | --- | ---: |
| `Fables_pc_Boot_ar_data.ttarch2` | 45011 | `2c3f056474200dbeb31fe9a82a5c06ce77293d7b200a9ceb31a3924b5e2d6428` | 7.9866 |
| `Fables_pc_Project_ar_all.ttarch2` | 28982807 | `5a98daa84fa526a625782bd97ce2148fe7a720fd3778da6ecec4b6a6b747de88` | 4.7248 |
| `Fables_pc_Fables101_ar_data.ttarch2` | 2859880 | `f121e1d9e48df4a733f42298686f07752ec6bd8bf916ebd8663275abb7de1432` | 7.9945 |
| `Fables_pc_Engine_Lua_ar_data.ttarch2` | 244537 | `3f16e1cb8dded5635f1d1e9d14b2a0754096c6069eae66b8e29fa6b0d1c7a14b` | 7.9975 |

`ZCTT`: bytes 0..3 magic; little-endian uint32 chunk size at 4; uint32 count
at 8; count+1 uint64 absolute file offsets from 12. Boot has chunk size 65536,
count 4 and boundaries 52, 1635, 24823, 39465, 45011. Each block successfully
inflated using ordinary raw DEFLATE (`wbits=-15`) to 65536 bytes, giving a
262144-byte payload. This establishes compression, not encryption, for this
wrapper. No zstd/lz4/Oodle attempt was necessary after successful DEFLATE.

`NCTT`: magic at 0; uint64 payload length at 4; payload at 12. Project's
length is 28,982,795 bytes and equals file size minus 12. It is not encrypted
at this wrapper level.

`4ATT` payload: magic at 0; uint32 filename-table size at 4; uint32 file count
at 8; 28-byte entries at 12: `<QQIIHH>` (name hash, relative data offset, size,
zero reserved field, name page, name offset). Names start after all entries;
name address = names start + 65536*page + name offset. Data starts after the
filename table, and each member's relative offset is added there. Hash semantics
were not validated against an independent hash algorithm.

| Source payload | Count | Names start | Name-table bytes | Data start |
| --- | ---: | ---: | ---: | ---: |
| Boot | 57 | 1608 | 65536 | 67144 |
| Project | 651 | 18240 | 65536 | 83776 |
| Menu | 563 | 15776 | 65536 | 81312 |
| Fables101 | 1792 | 50188 | 65536 | 115724 |

The Menu archive unwrapped to 5,636,096 bytes; Fables101 to 11,862,016 bytes.
These byte counts include archive padding and are not gameplay totals.

## Encryption boundary and localization limitation

The same bounded inspection identified these members before stopping. No
member contents are committed. A member hash hashes exactly the stated size.

| Source | Member | Directory record | Payload offset | Size | Member SHA-256 |
| --- | --- | ---: | ---: | ---: | --- |
| Project | `SaveBundles.lua` | 40 | 18859173 | 7405 | `18e815ca58cc9e909fce1d12f0632565c631b9d47967adf8f8950f809e354be1` |
| Project | `SaveLoad.lua` | 17708 | 18866578 | 57949 | `b2aad0b6ba9b4a85deac272e4ac4b339d3495de6876aa2433440e3a4f055e07d` |
| Boot | `boot.lua` | 180 | 77740 | 933 | `7c142cb10115ac52e7a859c81330d1ab39dc2650cea9e26507ac4e61651f8593` |
| Menu | `chapters_english.landb` | 6396 | 169769 | 16729 | `d9d5eb5f2f90e8a03a2aa535f57accc1c4595bb3f5a7ab477eae23471d535be2` |

Lua member prefixes are hex `1b 4c 45 6e` (ESC L E n), followed by opaque bytes,
rather than readable Lua or ordinary Lua bytecode's ESC L u a. These are treated
as encrypted scripts and research stopped under AGENTS.md. The precise cipher,
key, and serialization internals remain unknown and were not pursued. No
entropy-only conclusion or executable decryption is used.

The chapter language member begins `6VSM`. Clear chapter strings were visible,
but printable runs were not converted into names: record IDs, active versus
unused entries, localization selection and save-to-chapter mapping are unknown.
The generator therefore fails closed and produces no empty success table or
fabricated translation. Access to a clear, lawful source and a verified schema
is required before implementing name extraction. The generic engine string
`english.langdb` must not be used to infer the actual `.landb` record layout.

## Proof status and next evidence

- Zero real sequential saves; `stages.json` intentionally has no stages.
- Zero proven or decoded save fields; the card's progress/facts/proven/unproven
  and fact_sources remain empty. Byte diagnostics are outside gameplay progress.
- No exact Windows, redirected Documents, Steam Cloud or Proton save location
  is verified. The implemented discovery roots are bounded hypotheses only.
- Need at least three ordered snapshots from the same playthrough with UI notes
  and independently verified meanings, plus clear game-derived names and IDs.
- If saves are encrypted, stop and keep BLOCKED; do not add decryption.
- No invented episode total, chapter total, counter, progress percentage or icon.

Safety tests use artificial bytes, mock helper roots and temporary paths. They
cannot promote any gameplay field. Junction/reparse rejection is tested with
simulated stat metadata; no Steam Deck runtime or actual game execution was
performed. Copy checks compare opened identity, size and modification time
before and after a bounded copy, but do not claim a transaction against an
actively running game.

## Validation results

`python tools/run_game_tests.py wolf_among_us` exited 0:

```
Ran 55 tests in 0.273s

OK
```

`python tools/gate/check_cards.py wolf_among_us` exited 1, intentionally:

```
FAIL wolf_among_us: at least two ordered save stages are required
Cards gate: FAILED (1 failures)
```

The gate output requests its minimum of two stages; this research blueprint
requires three or more sequential user-owned stages before promotion.
`python tools/scan_private.py --root games/wolf_among_us` exited 0 with
`Private scan: 0 findings`. `python tools/check_links.py --root
games/wolf_among_us` exited 0 with `OK: 1 local links across 2 Markdown/HTML
files`. Direct `python games/wolf_among_us/tables.py --help` exited 0 without
PYTHONPATH or external packages. Generator failure/no-output is tested using an
artificial archive, not by resuming inspection of the encrypted game data.

