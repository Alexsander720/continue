# Stardew Valley evidence record

Steam AppID: `413150`. Installed managed Windows build and XNB assets.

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

## Verified serialized schema

The installed `StardewValley.SaveGame` declares these public root fields;
`getSaveEnumerator` assigns game values and calls `SaveSerializer.Serialize`:

| raw field | serialized type | decoder decision |
|---|---|---|
| `year` | Int32 | unproven raw integer |
| `dayOfMonth` | Int32 | unproven raw integer, never claimed monotonic |
| `currentSeason` | String | unproven internal identifier, never a displayed name |
| `mine_lowestLevelReached` | Int32 | unproven raw integer |
| `goldenWalnutsFound` | Int32 | unproven raw integer |
| `miniShippingBinsObtained` | Int32 | unproven raw integer |

The blueprint intentionally excludes Farmer's nested NetFields until their
serialized representation can be checked against a real save. Money, private
player/farm names, account IDs, world IDs and chat data are never returned.
No completion totals or game-visible place names are inferred. Real-save
stages available: **0**. The XML root and scalar paths are grounded in shipped
serialization code, but fixture fidelity is not a real-save round trip.

## Exact save path construction

`StardewValley.Program.GetSavesFolder` calls
`GetAppDataFolder("Saves")`. That method appends `StardewValley/Saves`
to `Environment.SpecialFolder.ApplicationData`.
`SaveGame.getSaveEnumerator` constructs a folder named
`FilterFileName(Game1.GetSaveGameName()) + "_" + uniqueIDForThisGame`, then
writes the main XML to a file of that same name. `SaveGameInfo` is the
separate serialized Farmer summary; it is not the world SaveGame XML.

- Windows expansion: `%APPDATA%/StardewValley/Saves/<save-name>_<id>/<save-name>_<id>`.
- Proton expansion: `steamapps/compatdata/413150/pfx/drive_c/users/steamuser/AppData/Roaming/StardewValley/Saves/<save-name>_<id>/<save-name>_<id>`.
- Native Linux candidate: `~/.config/StardewValley/Saves/<save-name>_<id>/<save-name>_<id>`.

The symbolic .NET path is confirmed from this Windows build; the Proton/native
Linux expansions follow OS conventions and were not observed on a live Deck or
an installed native build. Discovery uses `ddsaves._common.proton_user` and
`deck_home`, not a drive/library/account literal. An explicit file,
single save directory, or Saves root is accepted; multiple explicit farms are
rejected as ambiguous. Automatic discovery follows the shared newest policy.

## Official localization and compression

The installed string files begin with XNB v5 headers with LZX compression
flag 0x80 (often combined with the HiDef flag). They are not JSON.
Static inspection of the shipped MonoGame ContentManager, LzxDecoderStream,
LzxDecoder and DictionaryReader established the framing and serialization.
`xnb.py` independently implements bounded little-endian word bit reads,
canonical Huffman trees, LZX16 verbatim/aligned/uncompressed blocks, repeated
offsets and XNB string dictionaries. No native libraries or non-stdlib packages
are needed. Intel E8 transforms, LZ4 XNBs, custom readers, shared resources and
non-string assets are refused explicitly. Both compressed and output data are
capped at 64 MiB; individual strings are capped at 1 MiB.

The generator successfully decoded all 24 installed files in four families:
`UI`, `Locations`, `StringsFromCSFiles`, `1_6_Strings`.
All keys are family-prefixed and all values come directly from official assets.
Supported files cover **en, ru, de, es, pt-br, zh-cn**. No Ukrainian XNB variant
is present in these families; no translations or cross-language fallbacks are
invented. Tests use independently authored XNB/LZX fixtures and verify all
three block forms, repeated-offset matching, framing and hostile inputs.

Reproduce with `python games/stardew_valley/tables.py GAME_FILES`.
Each generated file records exact compressed-source SHA-256 values.

## SHA-256 provenance

| installed relative source | SHA-256 |
|---|---|
| `Stardew Valley.dll` | `7f1e5b8e58d2758b78570ba771bbeb03d33522f62188bf6c32edf0cf626deaee` |
| `MonoGame.Framework.dll` | `92e5423a5d002b399de4369e483577007274c5634745f5414fd508981b7494de` |
| `Content/Strings/UI.de-DE.xnb` | `2d373eab69b1a602085d26c1d7c9d6bbe62c177dbce97550168c5bbac5d7b53b` |
| `Content/Strings/Locations.de-DE.xnb` | `acbf39ac194c518d541a43b800b4547a570ce44027d6d9a6fc3ac670fe8893de` |
| `Content/Strings/StringsFromCSFiles.de-DE.xnb` | `ae0f9f05a3d78087d4deb79cc8389ea43e124f3a72bde7dbad9366cd309941ad` |
| `Content/Strings/1_6_Strings.de-DE.xnb` | `4dc21fcb010399874e22244fbefba8ab32e6bbb9c73d55773445580084feeeaa` |
| `Content/Strings/UI.xnb` | `91bc0f13b73e737e8f1d41efa20e80b97c374a5f60829489e2d07bde1153dbb8` |
| `Content/Strings/Locations.xnb` | `7972423f99e3821c95092a2b2f322eccfa5679332f1516f6e47bcdd0de0f68c6` |
| `Content/Strings/StringsFromCSFiles.xnb` | `94086e31dffa2b1f4c8e9a2045a5eeae6a7d810730d6ed44c1d30bd09e1df1b0` |
| `Content/Strings/1_6_Strings.xnb` | `2e6a120ffb682dd538fdced82ada9c268b3feaf399edbdbe6a63a3f696ce09d2` |
| `Content/Strings/UI.es-ES.xnb` | `f6ea928e454013b7d673b7d8962ef3eb5fdf123c92182704ecc66944c1bc567b` |
| `Content/Strings/Locations.es-ES.xnb` | `12ad3c1877b7f0a519447972d8a399c24f82f790d8685aaa4bf53414a82ec5cd` |
| `Content/Strings/StringsFromCSFiles.es-ES.xnb` | `ef58980684b77822417711688cd0c275838b5a6f6e9be48f5f058ed33fc17a2e` |
| `Content/Strings/1_6_Strings.es-ES.xnb` | `d5d1472336e171f9d64035e0d5940eba67658ce94bd2dbdaf3b3d83ace632bd5` |
| `Content/Strings/UI.pt-BR.xnb` | `d2f64753799d1fedb6a462eea5aa55326b20abc06e812526f9fec9139e72efdd` |
| `Content/Strings/Locations.pt-BR.xnb` | `71833b2ebf6de030e3c166f2dd6b6cc4847d76d1b1831b9d836598b7543d0afa` |
| `Content/Strings/StringsFromCSFiles.pt-BR.xnb` | `88cd126ca1087a21d041dc88456e61634ae403ceab67645bd5de74980a9b3b25` |
| `Content/Strings/1_6_Strings.pt-BR.xnb` | `ba092d983937f86132c985626340a1bdab483d897e19c7ff951d83312343abd4` |
| `Content/Strings/UI.ru-RU.xnb` | `1aa54b4820a698cffb0e54a533bff9ceb7e3379aa85869fe9c00f497fe48986a` |
| `Content/Strings/Locations.ru-RU.xnb` | `96f16d2a8d97d629f9e66fb4fec75e76aa1afa380b8fc79a5d433e10754e0c3b` |
| `Content/Strings/StringsFromCSFiles.ru-RU.xnb` | `37aecdad722ea8f2e98630c686bda3535c787b0350691e9c1da663c74a321ee4` |
| `Content/Strings/1_6_Strings.ru-RU.xnb` | `5bef6d34c6de895d4bd9d7427ddf14bcf44dbfcc17471e7b5e0a0489b94cb913` |
| `Content/Strings/UI.zh-CN.xnb` | `d3511ce7965b19565f363775d43b526c1017818c1a730d7b576e4c0413f70a62` |
| `Content/Strings/Locations.zh-CN.xnb` | `3743d7cf5444a02f5f18754f28f87a2695e58f054304f990ea9646a8f2997707` |
| `Content/Strings/StringsFromCSFiles.zh-CN.xnb` | `3c156bd8103baf641c35e7e147841eaf275d5baa293203bafbd91a8107f5d612` |
| `Content/Strings/1_6_Strings.zh-CN.xnb` | `f05a80841d4dc0d31431f558d9507cd12d41f9831105cf3af0556a047299bed0` |


## Gate

`python tools/gate/check_cards.py stardew_valley` must fail with
`stardew_valley: at least two ordered save stages are required`.
Do not add synthetic fixtures as proof stages or wire this into the runtime.
