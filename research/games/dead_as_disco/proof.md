# Dead as Disco evidence ledger

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Inspected 2026-12-02. `appmanifest_3404260.acf`: AppID 3404260,
install directory `Dead as Disco`, build 26577163; manifest LastPlayed was 0.
LastPlayed is not treated as evidence that no save exists.

## Observations

- Native executable: `Pagoda/Binaries/Win64/PagodaSteam-Win64-Shipping.exe`,
  193,650,248 bytes. Static strings identify Unreal, Pagoda and save APIs;
  product version is `++brainjar+release-CL-35298`. Save classes include
  `UInfiniteDiscoArenaSaveGame`; no fields are inferred from that name.
- One file was observed at
  `%LOCALAPPDATA%/Pagoda/Saved/SaveGames/PagodaBrainCloudSave.sav`.
  Only a temporary copy was parsed: 2,075 bytes; magic `GVAS`, little-endian
  version word 3; SHA-256
  `5ff04d0f50d61bce74101bb61c07e79e613cc4519d7afb5ee0409c63a99efb52`;
  entropy 7.1112093659747835 bits/byte over all 2,075 bytes.
  This is an opaque GVAS container observation, not proof of progress or identity
  fields. Neither compression nor encryption is established by that entropy.
  No body properties or private identifiers were extracted or tracked.
- Profile-relative `Saved Games/Pagoda` and `Documents/My Games/Pagoda` did not
  exist. The checked default Steam userdata app directory contained only cloud
  metadata, not a second save. No independent playthrough stages were found.
- `Pagoda/Content/Paks/Pagoda-Windows.pak`: 203,074,414 bytes;
  footer at 203,074,193; magic `0x5a6f12e1`, version 12;
  index offset 202,722,141, size 83,938; encrypted-index byte 0; method `Oodle`.
  Footer SHA-256:
  `66ef739a5eaf62771410a6d81024c9a9ed57e18741ad5c8cb2c751a33801e13f`.
- `Pagoda-Windows.utoc`: 6,273,440 bytes; 144-byte header, TOC v8;
  directory index size 1,238,362, flags `0x09`, encryption bit clear.
  Header SHA-256:
  `37abb506b4ca3d775f9c4d1eb2fdd39ea228b7e35d86e0239526d73ad2d96550`.
- `global.utoc`: 854 bytes, TOC v8, flags 0, directory index size 0.
  Header SHA-256:
  `7c2a452d8f034137056f68de59929ab2e7717cdd5f981448a52d351a3f37260f`.

The flags interpretation follows [Epic's EIoContainerFlags definition](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/EIoContainerFlags).
No pak/IoStore payload was extracted. The generator remains blocked pending a
verified readable localization layout; the save body remains unparsed.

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

## BrainCloud GVAS Class Verification (2026-12-04)

Inspection of the GVAS v3 header and property table in `PagodaBrainCloudSave.sav` confirmed its class is `/Script/BCClientPlugin.BrainCloudSave`, containing only two `StrProperty` session UUIDs (`ProfileId` and `anonymousId`) terminated by `None` — zero offline song/arena progression counters are stored in that file.
