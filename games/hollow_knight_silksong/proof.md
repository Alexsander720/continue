# Hollow Knight: Silksong evidence record

Steam AppID: `1030300`. Installed managed Windows build inspected statically.

## Proof decision and card behavior

Status = **BLOCKED (awaiting 3+ sequential playthrough saves)**.
No fields are proven on sequential stages. Synthetic tests prove parser behavior,
not game progress. `facts`, `proven`, and `fact_sources` stay empty; `place`,
`chapter`, and `objective` stay null in every language. The reader never promotes
fields based on file count, plausible values, or language-table availability.
No release/plugin registration has been changed.

## Safety and reproduction

The parser takes a bounded immutable in-memory snapshot before decoding. It does
not modify saves, game content, or Steam files. Input is capped at 64 MiB; links,
reparse points and traversal are rejected by the existing bounded engine helpers.
No game was launched and no Steam/game process was stopped. Generated tables live
only in ignored `data/`; research working copies live in ignored repository cache.
No saves, extracted assets or localization tables are contribution source files.

## Additional blocker: encryption boundary

`GameManager.GetBytesForSaveJson` calls `Encryption.Encrypt` and serializes the
result with `BinaryFormatter` when `gameConfig.useSaveEncryption` is enabled
and the platform filesystem is not protected. `GetJsonForSaveBytes` has the
corresponding encrypted-read branch. `DesktopPlatform.Awake` also constructs
`JsonSharedData` with `useEncryption: true`. These are direct shipped-code
observations, obtained with the preinstalled ILSpy CLI, not REA server evidence.

The actual runtime value of the save-encryption flag was not observed; no owner
Silksong saves were supplied. The encrypted route is sufficient to stop this
contribution at AGENTS.md's hard boundary. No cryptographic key was collected,
no decryption was attempted, and BinaryFormatter is never invoked. An AES mode,
Base64 framing and compatibility with Hollow Knight are NOT asserted from the
request alone. No plaintext JSON schema is accepted speculatively.

`reader.py` deliberately returns an empty blocked card for every input without
opening the save. Tests verify refusal and card shape, not a working decoder.
No progress fields have been verified against real saves; stages available: **0**.
`tables.py` is an explicit provenance-audit/refusal command, not an implemented
localization extractor. Extracted languages: **none**. Research stopped at the
encryption route; Unity bundles were not decrypted or unpacked.

## Exact path construction and platform expansion

`DesktopPlatform.Awake` sets a save root to `Application.persistentDataPath`,
then appends `onlineSubsystem.UserId`, or `default` when the ID is absent.
`Platform.GetSaveSlotFileName` uses `user.dat` for slot 0 and `user1.dat` through
`user4.dat` for slots 1-4; backup/deletion suffixes are `.bak` and `.del`.
`Hollow Knight Silksong_Data/app.info` identifies company `Team Cherry` and
product `Hollow Knight Silksong`.

Applying Unity's usual platform convention gives the following candidate
expansions; only the symbolic code expression above is confirmed by this build:

- Windows: `%USERPROFILE%/AppData/LocalLow/Team Cherry/Hollow Knight Silksong/<account-or-default>/user*.dat`.
- Proton: `steamapps/compatdata/1030300/pfx/drive_c/users/steamuser/AppData/LocalLow/Team Cherry/Hollow Knight Silksong/<account-or-default>/user*.dat`.
- Native Linux: an installed native build was not inspected; no path is claimed.

These expansions were not observed on a running Windows/Deck game. There is no
automatic save discovery while this contribution is blocked. No account value,
user name, drive letter or absolute library path is recorded.

## SHA-256 provenance

| installed relative source | SHA-256 |
|---|---|
| `Hollow Knight Silksong_Data/Managed/Assembly-CSharp.dll` | `70713bb2b1f1b0c4c6b7007fa6a8446cf79818cb5e308c48c094c4d1de7114bb` |
| `Hollow Knight Silksong_Data/app.info` | `ada0f1f272eb46fc38151b1349c715ff5b94fef6c1014e36211742f48199a224` |

## Gate

`python tools/gate/check_cards.py hollow_knight_silksong` must fail with
`hollow_knight_silksong: at least two ordered save stages are required`.
Even sequential saves cannot authorize bypassing encryption.
