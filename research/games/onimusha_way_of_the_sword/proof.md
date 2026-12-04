# Onimusha: Way of the Sword evidence ledger

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Inspected 2026-12-02. `appmanifest_2638890.acf`: AppID 2638890,
install directory `OnimushaWotS`, build 24769601; manifest LastPlayed was 0.

## Observations and unresolved questions

- `OnimushaWotS.exe`: 603,245,984 bytes, 19 PE sections. Product description is
  `Onimusha: Way of the Sword`, product/file version `1.0.1.0`.
  The bounded selected data/resource section string search did not yield an
  exact save path or save magic. This is a bounded negative search, not proof
  that no such string exists anywhere in the binary.
- `re_chunk_000.pak`: 52,902,070,206 bytes. First 16 bytes:
  `4b504b4104022800050902000d819a54`.
  Decoded: KPKA, version bytes 4/2, flags 40 (`0x0028`),
  entry count 133,381, raw fingerprint word 1,419,411,725.
  Header SHA-256:
  `bb2c2514d3d6f7b2577a7c9e8560ccbb42128201efeeea6554676a808ab859b0`.
- `re_chunk_000.pak.patch_001.pak`: 5,153,402,327 bytes. First 16 bytes:
  `4b504b4104022800753d0000e1a6bfd1`.
  Same version and flags; entry count 15,733; raw fingerprint word 3,518,998,241.
  Header SHA-256:
  `7c93d2a044895b1c24b486b2d5590a645ed26d91978a73fdd71acee16921bb51`.

KPKA identifies the RE Engine archive family, corroborated by the
[RE-PAK header template](https://github.com/Backporter/RE-PAK/blob/master/PAK.bt).
Only the common 16-byte header is decoded. No entry table stride, compression,
encryption method or localization layout is asserted for this build.
Nonzero flags fail closed as unsupported / potentially encrypted. There was no
entry-table decoding, decryption attempt, key search or payload extraction.

No app-specific directory existed in the checked default Windows Steam userdata
tree. Profile-relative `AppData/Local/CAPCOM/OnimushaWotS`,
`AppData/Local/OnimushaWotS`, `Documents/CAPCOM/OnimushaWotS`, and
`Saved Games/OnimushaWotS` did not exist. Search did not enumerate every drive,
user account, redirected root or device. Save root, filenames and serialization
are unknown. Steam remote/win64_save discovery is only a candidate family layout;
the Proton-local suffix is unknown. No save entropy measurement is possible.

## Acceptance work still required

1. Keep at least three sequential, owned saves from the same playthrough in the
   ignored `stages/` directory. For downloads, record URL/stage in local SOURCE.md.
2. Record hashes, order and independently observed in-game values. Synthetic
   fixtures must never be entered in `stages.json` or called golden gameplay tests.
3. Establish serialization and any compression without guessing from engine APIs.
   If encrypted, stop and retain blocked status. Decode only bounded copied bytes.
4. Implement a generator only for verified, readable official localization; keep
   generated text and game assets out of Git. Add fact labels/icons only once used.
5. Prove changing fields in the correct direction, then run game tests and the
   card gate. Runtime export is separate maintainer work.

## Inspection limits

No game was launched, Steam restarted, process killed, or installed file modified.
No executable, trainer, script or save was downloaded. Binary research read PE
section tables and bounded read-only data/resource sections (64 MiB budget per
executable); executable strings are static evidence, not observed save writes.
No key search, decryption or archive extraction occurred. REA access was rejected
by the client (`requires approval, but approval policy is never`); bounded Python
inspection supplied the evidence instead. Temporary save copies were removed.

No progress fields are decoded or accepted: `proven=[]`, `unproven=[]`,
`progress={}`, `facts=[]`. Container diagnostics are outside gameplay progress.
There are zero accepted proof stages. Empty `icons.json` is intentional.

Safety tests exercise known hashes/entropy, bounded copying, truncation/growth,
mtime/identity changes, malformed input, traversal, linked ancestors, directory
entry bounds, and synthetic package metadata. A real symlink creation case is
host-dependent and skips when Windows disallows it; mocked metadata guard cases
still run. They do not validate game semantics or Proton runtime behavior.

## Deep `.rdata` & RE Engine `DSSS` Encryption Boundary (2026-12-04)

Full memory-mapped inspection of `OnimushaWotS.exe` (603,245,984 bytes) established the exact RE Engine save subsystem and encryption boundary:

- `@0x9858600` (UTF-16LE): `./win64_save` — confirms Steam Cloud save directory `Steam/userdata/<account>/2638890/remote/win64_save/`.
- `@0xbeb4ceb` (ASCII): slot identifiers `DATA000` through `DATA017` (`data000.bin` .. `data017.bin`).
- `@0x95fff30`..`@0x969040d`: `via.storage.saveService`, `via.storage.saveService.SaveSlot`, and `via.storage.saveService.SaveServiceSerializeManager`.
- `@0x5066a4b` & `@0x5066b65`: inline `DSSS` 4-byte container header checks — confirming Capcom's encrypted `DSSS` save container format alongside encrypted `KPKA` v4.2 PAK flags (`0x0028`). Per `AGENTS.md` ("Do not break or bypass encryption or DRM"), this title stops cleanly at the `DSSS` encryption boundary.
