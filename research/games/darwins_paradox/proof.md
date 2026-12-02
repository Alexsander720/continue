# Darwin's Paradox evidence ledger

Status: **BLOCKED (awaiting 3+ sequential playthrough saves)**.
Inspected 2026-12-02. `appmanifest_2989180.acf`: AppID 2989180,
install directory `Darwin's Paradox`, build 22944013; manifest LastPlayed was 0.

## Observations

- Native executable: `DarwinParadox/Binaries/Win64/DarwinParadox-Win64-Shipping.exe`,
  149,442,560 bytes. Unreal/project and save API strings are listed in README.
  They do not establish actual save filenames, root selection or serialization.
- No save root existed under the checked profile-relative candidates:
  `AppData/Local/DarwinParadox/Saved`, `Saved Games/DarwinParadox`,
  `Documents/My Games/DarwinParadox`. No app-specific directory existed in the
  checked default Windows Steam userdata tree. Other accounts/devices/redirected
  roots were not exhaustively searched. Exact save format is unknown.
- Package `DarwinParadox/Content/Paks/DarwinParadox-Windows.pak`:
  933,569,322 bytes; footer at 933,569,101; magic `0x5a6f12e1`, version 11;
  index offset 932,928,406, size 182,642; encrypted-index byte 0; method `Oodle`.
  Footer SHA-256:
  `7301c548c1a1162b3acd4f6c0ed972532c13b718c970315f1b340f98feba3fcc`.
- `DarwinParadox-Windows.utoc`: 5,614,979 bytes; 144-byte header, TOC v6;
  directory index size 952,246, flags `0x09`, encryption bit clear.
  Header SHA-256:
  `a1fecb87e61f8d3721a62d8e2c12d6e14010eae3eb2b294734353431801e8adb`.
- `global.utoc`: 671 bytes, TOC v6, flags 0, directory index size 0.
  Header SHA-256:
  `9aad43b988225d56f84b10925fc3a021e556eeacbc779646e9cd6f4d133d378d`.

Archive headers do not reveal the save container. Only fixed metadata was read;
Oodle payload support and official localization layout remain unresolved.
The flags interpretation follows [Epic's EIoContainerFlags definition](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Core/EIoContainerFlags).
This is not a claim of archive payload integrity or complete readability.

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
