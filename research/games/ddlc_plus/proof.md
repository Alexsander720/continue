# DDLC+ evidence ledger

Status: BLOCKED (awaiting 3+ sequential playthrough saves).

Static inspection covered the installed Windows build for Steam AppID 1388880. No game was launched,
no Steam/game/save files were written, and no encrypted data was decoded. No
real save stages were available. Facts and proven fields remain empty.

## Source identity

`$DATA` means the installed `Doki Doki Literature Club Plus_Data` directory.
SHA-256 values bind the exact inspected bytes. Entropy is Shannon entropy in
bits/byte, measured over the first min(file size, 204800) bytes. This is a format
hint, not proof that a file is encrypted or open; static loader code establishes
the encrypted language-bundle boundary.

| Source relative to $DATA | Bytes | SHA-256 | Entropy |
| --- | ---: | --- | ---: |
| Managed/DDLC.dll | 811520 | 54cdea1a874b29a0d4e29f2fc7c6dc888f806e6cdde385a022abcfae08077122 | 5.466222 |
| Managed/UnityPS.dll | 36352 | 56f2daf25b54cd6b0e0881a32fe1a100d738c97bacfd88e2523be7098dd8f7c3 | 5.707539 |
| resources.assets | 51649880 | cb9fd696566b3f217cf54342469009569102a8830ef840ac0fd8e588d0eec7bf | 6.272041 |
| StreamingAssets/AssetBundles/Windows/langen-us.cy | 396878 | 13113171b6241cad1a86f4e35d8b5ae32821e58ee5b172c42c77f0e6fc0cbd0f | 7.407157 |
| StreamingAssets/AssetBundles/Windows/Windows.cy | 5879 | 1d5297b822f2fd81390a9a1ff5f773b3fcff3edc06ca45e65d8f50d48fbfde33 | 7.163892 |
| StreamingAssets/AssetBundles/Windows/supportedlanguages.cy | 2010 | 16259acbd7f3e1be9cacb69197d6745856d31ac686aa37d40f95fa39b00907e0 | 6.147244 |

The ordinary Unity serialized file `resources.assets` identifies Unity
2019.4.20f1 and serialized-file format 21. It was hashed and its header read;
its objects/localization were not extracted. The `.cy` prefixes are opaque
rather than ordinary UnityFS headers. Their entropy is below 7.8 despite the
confirmed encrypted-stream loader; the entropy heuristic alone is insufficient.

## Tools and evidence

REA MCP was absent. The installed `rea.cmd` CLI supported static PE/CLI metadata
inspection; it did not load or execute target code. Command:

```
rea.cmd inspect-managed-members <DDLC.dll> --type RenpyParser.SaveManager --type RenpyMainBase --type RenPyParser.AssetManagement.ActiveAssetBundles --type RenpyLauncher.LauncherSaveManager --format json
```

REA Evidence ID:
`ev_3e02f4136d3ee5f0ab7d4e020cc68c093d1cc23bdf6cedfb528b87d3389abcd1`.
Provider `rea-dotnet-static` version 1, MVID
`893244d8-e247-4a11-8db3-4a52515d9411`. Full evidence is retained privately in
`cache/wave3-ddlc/managed-evidence.json` (gitignored); no tool-generated assembly source
is committed. ILSpy CLI 8.2.0.7535 decompiled the selected managed assemblies
into the same ignored cache area. Decompiled code is supporting static
evidence, not observed execution or a save-stage golden reference.

The following offsets come from REA method-body metadata for this exact
DDLC.dll. `file_offset` is the method-body header position; `il_size` is the CIL
length, not the entire header/exception-data span. Async entry methods are
compiler wrappers, so their body length does not include their state machines.

| Declaring type and method | Method token | RVA | File offset | IL bytes |
| --- | --- | ---: | ---: | ---: |
| RenpyMainBase.Save | 0x060007ec | 143376 | 135696 | 73 |
| RenpyMainBase.Load | 0x060007ee | 143536 | 135856 | 225 |
| RenpyMainBase.SavePersistent | 0x060007ef | 143792 | 136112 | 27 |
| RenpyParser.SaveManager.SlotFile | 0x06000c27 | 207844 | 200164 | 58 |
| RenpyParser.SaveManager.PersistentFile | 0x06000c29 | 207976 | 200296 | 32 |
| RenpyParser.SaveManager.SeenTextFile | 0x06000c2a | 208020 | 200340 | 32 |
| RenpyLauncher.LauncherSaveManager.LauncherFile | 0x06000971 | 177216 | 169536 | 24 |
| RenpyLauncher.LauncherSaveManager.LauncherLifecycleFile | 0x06000972 | 177252 | 169572 | 24 |
| RenPyParser.AssetManagement.ActiveAssetBundles.PerformLoadBundle | 0x06000f06 | 257584 | 249904 | 107 |
| RenPyParser.AssetManagement.ActiveAssetBundles.PerformLoadBundleAsync | 0x06000f07 | 257704 | 250024 | 117 |

## Observations and bounded conclusions

* `UnityPS.Platform.DesktopFileSystem.PersistentDataPath` returns Unity's
  `Application.persistentDataPath`; `BuildBinaryFormatter` constructs .NET
  BinaryFormatter. Installed `app.info` contains company `Team Salvato` and
  product `Doki Doki Literature Club Plus`. Windows LocalLow and Proton paths in
  README are inferred using Unity conventions; no save path was verified live.
* `SaveManager.SlotFile` builds `save_<slot>.sav`, except -1 becomes
  `save_lifecycle.sav`. `MaxSaveSlot` is 54; its delete loop uses indices 0..53.
  Screenshot names are separate and are not save progress.
* `RenpyMainBase.Save` writes a GZip stream containing serialized version 1,
  script execution context, resources, audio, images, screens, history, and black
  bar state. `Load` reverses the same order. These calls establish GZip plus
  NRBF, not Python pickle. No real compressed save was available for entropy
  measurement, offsets, or byte-for-byte schema confirmation.
* `SavePersistent` writes version 1 followed by the execution context's
  `persistent` DataValue object. `RenpyExecutionContext.SavePersistent` serializes
  that object; `LoadPersistent` restores it and reads `persistent.playername`.
  Player names are never displayed.
* `RenpyExecutionContext.Save` serializes fork state, local scopes, execution
  variables, and callstack. Persistent/audio variables are excluded from the
  execution-variable sequence. A future semantic reader must parse typed NRBF
  records with bounds and references; a raw string/counter scan is insufficient.
* `LauncherMain.SaveLauncher` writes version 3, application count and per-app
  state, unlock-system state, jukebox state, and wallpaper bundle/name/language.
  Launcher lifecycle writes version 1 plus current application ID. None is
  decoded into progress by this contribution.
* Official localization class `Lines` stores `linesdict`: label plus parallel
  int-key/string-value lists, with DataVersion 1. The runtime loads language
  assets from `StreamingAssets/AssetBundles/Windows/lang*.cy`. The bundle loader
  uses `XorFileStream` before `AssetBundle.LoadFromStream` (and async variant).
  This is the stopping boundary mandated by AGENTS.md. No XOR/decryption routine,
  transformed bundle, localization table, or name fallback was implemented.
* A recursive filename inventory of the selected installed directory found no
  `SaveData.cy`, `firstrun`, bare `persistent`, or `.sav` files. The inspected
  save-manager code names `.sav` files instead. This bounded absence does not
  establish that every platform/version uses the same layout.

## Verification on one staged snapshot

The original header-only reader accepted both nonempty files as raw NRBF
and classified the empty text file as unsupported. Neither nonempty sample
had a GZip wrapper. The updated reader walks each sequence through EOF.

| File | Stored and expanded bytes | Entropy (bits/byte) | NRBF messages |
| --- | ---: | ---: | ---: |
| save_launcher.sav | 75985 | 5.360616 | 27 |
| save_persistent.sav | 5779 | 5.183052 | 2 |
| save_text.sav | 0 | n/a | 0 |

Each nonempty file begins with a 54-byte boxed System.Int32 version.
Message boundaries below were checked by consuming the records, including
MessageEnd. They are observations for these copies, not fixed lookup offsets.

### Launcher

* Version 3 and a boxed application count of 13 precede 13 distinct
  `RenpyLauncher.LauncherAppId` enum messages. Each enum uses an Int32
  `value__` member. The application count describes the layout, not progress.
* App 6 is followed at offset 1074 by a seven-bit length-prefixed UTF-8 JSON
  object with an `Entries` list. App 10 has a similar `Mails` list at 56920
  and eight zero bytes after the JSON. Their meaning is unknown. These
  sections interrupt the NRBF sequence. App 7 carries an Int64 and a
  string, and apps 8 and 12 each carry an Int64.
* At 65971 a boxed Int32 precedes a dictionary message at 66025 keyed by
  UInt32 with `UnlockSystem+UnlockProgress` values. Its class metadata
  describes `Completed` (Boolean), `CompletionTime` (Int64), `Progress`
  (Boolean array) and `LastProgress` (Single). The reader checks metadata
  without exposing individual unlocks or calculating a total.
* Two boxed Int32 messages, a UInt32 array and three string messages
  follow from offset 75777 to EOF. The reader makes no semantic assignment
  to these values.

### Persistent and text

Version 1 is followed at offset 54 by a `SimpleExpressionEngine.DataValue`
root with `type` (DataType) and `value` (a dictionary keyed by String with
DataValue values). Nested metadata includes strings, Single values and
arrays. The walker handles reuse of class metadata, forward references and
arrays without constructing .NET objects. No keys or player values are
returned. The zero-byte text file has no inspectable structure. Direct
inspection labels it empty and directory selection skips it.

## Limits and proof status

Only the observed raw version layouts receive schema diagnostics. Unsupported
record types, malformed lengths, dangling references, duplicate object IDs
and trailing bytes in those layouts fail closed. The walker caps recursion
at 32, strings at 1 MiB, array lengths at 65536 and the combined record and
field budget at 100000. It checks framing and selected metadata without
validating every object relationship or JSON member. Other header hints,
including GZip slots, are not proof of valid graphs. Stored and expanded
data are limited to 64 MiB and 128 GZip members.

The synthetic tests include mixed launcher records, variable-length JSON,
persistent metadata, empty text, corruption, bounds and link checks.
Run `python -I tools/run_game_tests.py --root research ddlc_plus`.
The cards gate rejects the empty stage list. One set of sibling files
provides zero ordered stages and zero proven gameplay fields. Official
localization remains blocked at the encrypted bundle boundary.
