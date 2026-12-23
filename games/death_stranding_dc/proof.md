# DEATH STRANDING DIRECTOR'S CUT evidence record

Status: proven and exported to the public runtime (`plugin/py_modules/ddsaves/death_stranding_dc.py`).
Steam AppID `1850570`. No real save files or account IDs are committed to the repository.

## Five acceptance gates

1. **Format:** passed. Every `checkpoint.dat` begins with a 24-byte header consisting of three 8-byte NUL-terminated ASCII decimal lengths (`metadata_size`, `png_size`, `payload_size`) such that `24 + metadata_size + png_size + payload_size == file_size`. Bytes `24 .. 24 + metadata_size` hold a plaintext UTF-8 URL-encoded `[Slot]` INI block (`Title`, `SubTitle`, `Detail`, `ModificationTime`), immediately followed by a PNG thumbnail (`\x89PNG\r\n\x1a\n`). No encryption or DRM is touched or bypassed; the trailing encrypted payload is never decrypted and no Steam/account identifier is read.
2. **Semantics:** passed. Verified independently from raw `[Slot]` fields across 25 sequential checkpoints from one playthrough (6 canonical stages recorded below):
   - `Title` contains the localized order status prefix (`Выполняемый заказ:` / `Заказ выполнен:`), order number (`No. N`), quoted order title, and elapsed playtime (`- HH:MM:SS`).
   - `SubTitle` and slot directory prefix identify the slot type (`quicksave*` → checkpoint, `autosave*` → autosave, `manualsave*` → manual save).
   - `Detail` stores three newline-separated lines: line 0 = main story goal, line 1 = immediate task, line 2 = facility/region location (`place`).
   - `ModificationTime` stores Gregorian epoch microseconds since `0001-01-01T00:00:00Z` (verified against file `mtime` within 14 s across all 25 checkpoints).
3. **Progression:** passed across 6 ordered checkpoints spanning Orders 2 → 5, 0:55:48 → 10:29:56 playtime, all three slot types (`checkpoint`, `manual`, `autosave`), both order states (`active`, `completed`), and location transition (`Столичный узел` → `Пункт к западу от Столичного узла`). The kind of save is read but not shown. Numeric fields (`order_id`, `playtime_seconds`, `modification_time_ticks`) are strictly nondecreasing and every proven field changes.
4. **Source text:** passed. Order title, location (`place`), and objective come verbatim from the game engine's own `[Slot]` header in the player's save language (strictly opt-in via `"verbatim_save_text": "ds_dc_slot"` in `stages.json`, reading only parsed `[Slot]` `Title`/`SubTitle`/`Detail` values); fact labels and normalized status/slot terms use Continue?'s authored 7-language tables (`_labels.json` and `death_stranding_dc.json`). Note: order-status prefix matching (`active` / `completed`) is proven directly on Russian save stages (`Выполняемый заказ:` / `Заказ выполнен:`); non-RU status prefix tokens in `death_stranding_dc.json` are provisional until verified on non-RU saves. The header has no episode number, so the card does not name one; the line under the place is the title of the delivery. The first orders are saved without a task: then `objective` is `None` and stands in `unproven`.
5. **Runtime safety:** passed. Pure Python stdlib, strictly read-only, bounded read (`MAX_BYTES = 16 MiB`, `MAX_META_BYTES = 64 KiB`, `MAX_DIR_ENTRIES = 256`, depth `<= 2`), rejects symlinks/junctions/Name Surrogates while allowing Windows OneDrive cloud placeholders (`is_unsafe_path`), fails closed on NUL paths and malformed headers/INI without leaking filesystem paths.

## Independent golden values (6 chronological stages)

| Stage | Slot | Order ID | Status | Save Type | Playtime | Location (`Detail[2]`) | `ModificationTime` ticks |
|---|---|---:|---|---|---|---|---:|
| `stage_01` | `quicksave5` | 2 | `active` | `checkpoint` | `0:55:48` (3348 s) | Столичный узел | `63784665572000000` |
| `stage_02` | `manualsave0` | 3 | `active` | `manual` | `3:53:23` (14003 s) | Столичный узел | `63784946763000000` |
| `stage_03` | `quicksave9` | 3 | `completed` | `checkpoint` | `4:40:36` (16836 s) | Столичный узел | `63784949667000000` |
| `stage_04` | `autosave2` | 3 | `completed` | `autosave` | `6:31:54` (23514 s) | Столичный узел | `63784957600000000` |
| `stage_05` | `quicksave12` | 4 | `completed` | `checkpoint` | `10:17:59` (37079 s) | Пункт к западу от Столичного узла | `63784971165000000` |
| `stage_06` | `quicksave14` | 5 | `active` | `checkpoint` | `10:29:56` (37796 s) | Пункт к западу от Столичного узла | `63790724771000000` |

## Save SHA-256 provenance

Local playthrough saves remain gitignored under `games/death_stranding_dc/stages/`:

| Local relative file | SHA-256 |
|---|---|
| `stages/stage_01/quicksave5/checkpoint.dat` | `c1655300969219d42b801640284657859b9bc6268267182b3ab65ff559b25bcf` |
| `stages/stage_02/manualsave0/checkpoint.dat` | `85d596bcc1e2170d2957220508f1b884565e67daad43e8be5891a7e5ebbd0897` |
| `stages/stage_03/quicksave9/checkpoint.dat` | `0ca72712f64a8c30519994130ac2230b6d40bf964f96742cc1f2abc19478fcff` |
| `stages/stage_04/autosave2/checkpoint.dat` | `25fec7180cdc25be34a9bca0fd84fa4acdceb49b85cdf2a21696ef6d7baf2ad0` |
| `stages/stage_05/quicksave12/checkpoint.dat` | `c8aea53887bfeb179b4953612de5381adb324e5fd69ad0fd1b1c5b5cfd37a6a6` |
| `stages/stage_06/quicksave14/checkpoint.dat` | `f156fcad68b244d965b9ac8854aacc04640767462f9bc38d70c71f3eacf5dc15` |
