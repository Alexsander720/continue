# Security architecture

This document describes the shipped code and its trust boundaries. Save readers
consume local files as data. They do not upload saves, modify saves, launch games,
restart Steam, or control game processes. Notes, sample archives and application
updates have separate write paths; they are not part of save parsing.

## Save reader pipeline

[`deck_saves.py`](../plugin/py_modules/deck_saves.py) dispatches an AppID to a
reader through [`reader_sandbox.py`](../plugin/py_modules/reader_sandbox.py).
The package ships 39 reader modules covering 38 games and 39 editions.
Alternate editions do not increase the game count. Registry entries whose module
is not in the package are removed when the backend starts.

On SteamOS/Linux, when bubblewrap and a system Python are available, each card
read runs in a short-lived child with these bubblewrap options:

```text
bwrap --unshare-all --die-with-parent --new-session --clearenv ...
```

`--unshare-all` includes a separate network namespace: the reader has no host
network access. The command mounts `/usr` and the plugin Python modules read-only,
adds `/proc`, `/dev` and a temporary `/tmp`, and uses read-only binds for the
reader's declared save locations and supporting game data. Bind candidates
include the game's Proton user directories, Steam userdata, install directory,
declared native save directories, and `libraryfolders.vdf`. These may be broader
than a single save file. For a game added to Steam by hand they are the player's folder
in that copy's own Proton or Wine prefix and the copy's own folder instead.
[`shortcut_places.py`](../plugin/py_modules/shortcut_places.py) finds both through
`shortcuts.vdf` and the settings of Heroic and Lutris, which are only read; the paths stay
in the backend. The child's environment is cleared and rebuilt; Python
runs with `-I -B`.

The parent applies a **10-second subprocess timeout**. The
[`runner`](../plugin/py_modules/reader_sandbox_runner.py) attempts to set
`RLIMIT_AS` to **512 MiB** before importing the reader. This limits virtual
address space, not just resident memory. Failure to set that limit is caught;
the runner does not fail closed. It limits the serialized card to 2 MiB. The
parent validates card fields, caps strings and collection sizes, and drops
unknown fields before using sandbox output.

A reader may also name the screenshot that a game keeps next to its save (Fran Bow
and Cyberpunk 2077 do). The name is not trusted:
[`save_picture.py`](../plugin/py_modules/save_picture.py) accepts only a regular
JPEG, PNG or WebP file from the folder of that save, recognised by its first bytes,
at most 8 MiB, not reached through a link and written within five minutes of the
save. It is copied to `media/<appid>_save.*` in Continue?'s own data folder; the
game's folder is not written to, and the copy is removed when the save has no
picture any more.

**Fallback matters:** Windows runs readers in-process. Linux also falls back to
in-process reading if bubblewrap/system Python is missing or bubblewrap cannot
start (for example, user namespaces are disabled). `reader_sandbox.status()`
reports the reason and fallback count. In-process readers have the backend's OS
permissions; the bubblewrap network isolation, timeout, memory limit and output
validation are not enforced there. Reader code performs no network requests,
but that convention is not an OS security boundary in fallback mode.

[`ddsaves/_common.py`](../plugin/py_modules/ddsaves/_common.py) rejects symlinks
on the selected path **and every ancestor**, and rejects Windows junctions when
the Python runtime provides `Path.is_junction()`. `read_bytes`, `read_text`,
`read_prefix` and `newest` enforce a **64 MiB per-file cap**. Whole-file reads are
bounded even if the file grows after its initial size check. Readers parse
in-memory bytes; they do not write a temporary copy into a save directory.
Error cards can retain the requested source path and timestamp without reading
the payload. Path checks are not a general defense against a local process
concurrently replacing ancestors between checking and opening a file.

Some games pack or encrypt their saves with a key that lies in the save or in the
game's own files. The decoders are plain Python without packages or other
programs: [`_aes.py`](../plugin/py_modules/ddsaves/_aes.py) checks block sizes and
padding, [`_lz4.py`](../plugin/py_modules/ddsaves/_lz4.py) checks the unpacked size
and every back-reference, and the MessagePack reader stops at 1,000,000 items and
100 levels. [`cult_of_the_lamb.py`](../plugin/py_modules/ddsaves/cult_of_the_lamb.py)
also has tighter caps: 64 KiB for the metadata, 16 MiB for a world and 64 MiB
unpacked. A value of the wrong kind gives an empty card. Decoded content is never
executed or unpickled. The security tests use synthetic bytes; they do not acquire
game data or bypass game protection.

## Offline Steam facts

[`steam_local_facts.py`](../plugin/py_modules/steam_local_facts.py) reads local
`localconfig.vdf` for last-played timestamps and playtime, and scans screenshot
directory entries. It does not contact Steam's API, request credentials or write
Steam files. It refuses VDF files larger than **16 MiB** before reading them,
skips directly symlinked files, and catches malformed VDF/parser errors,
including excessive nesting. Screenshot enumeration is capped at 500 entries
per directory. The recursive VDF parser has no independent depth budget;
exception handling is not a memory or CPU sandbox.

Account-scoped Steam data follows the signed-in account.
[`steam_account.py`](../plugin/py_modules/steam_account.py) takes it from Steam's
`config/loginusers.vdf` (on Windows also from the running client's registry
entry) and uses account numbers only as folder names to read or to skip: hours,
achievements, screenshots, recordings, button layouts, saves in a folder of
another known account, and the save request archive. Saves in shared game folders
follow the game's own account handling. If Steam does not say who is signed in,
the newest local data may be used, as with a single account; ambiguous account-scoped
sources may instead be omitted. The snapshots behind the "last time" line are kept
per account under a 12-character digest, never under the account number.

SteamID/account directory names and OS usernames are not included in the facts
sent to the UI by `Plugin.get_universal_facts()` in
[`plugin/main.py`](../plugin/main.py). That RPC constructs a result containing
only timestamps, playtime, formatted text and a screenshot-present boolean.
The internal `get_facts()` helper **does return an absolute `screenshot_path`**
when a screenshot exists; that path can contain account identity and must remain
local. It is not safe to log or export that internal dictionary wholesale.
The helper's direct symlink checks do not provide the save readers' full
ancestor/junction guard. Do not treat Steam discovery as a filesystem sandbox.

## Resume notes

[`resume_notes.py`](../plugin/py_modules/resume_notes.py) accepts a numeric AppID
as a JSON key, not a filesystem path. Traversal strings are rejected. Notes are
capped at **240 characters** after stripping NUL, DEL and C0 control characters
other than tab, newline and carriage return. HTML-looking input remains text;
sanitization is not an HTML sanitizer.

Writes use a unique temporary file in the same directory, flush and `fsync`,
then `os.replace` the notes JSON. Failed replacement preserves the previous
file and removes the temporary file. An instance lock serializes its operations;
it is not a cross-process lock. Atomic replacement does not promise durability
against every power-loss scenario.

The note component in [`plugin/dist/index.js`](../plugin/dist/index.js) passes
notes as React text children and textarea values. It does not render raw HTML
or use `dangerouslySetInnerHTML` for notes. Consequently a stored `<script>`
string is displayed as text. This boundary depends on retaining text rendering
in future frontend changes.

## Save request bundles

[`save_request_bundle.py`](../plugin/py_modules/save_request_bundle.py) creates
a local ZIP only on request; it does not upload it. It accepts ASCII numeric
AppIDs in the Steam range, rejects linked/reparse ancestors and nonregular
sources, and reads source files without modifying them. Sources are checked
again after opening, with file identity, length and modification-time checks;
`O_NOFOLLOW` is used where available.

The combined payload is capped at **32 MiB and 200 files**. Enumeration is
bounded to 10,000 entries with a depth limit of 20; an oversized request fails
instead of silently truncating the sample. The finished ZIP is also limited to
32 MiB. Output must be outside the source directories and is created
exclusively, so an existing archive is not overwritten.

Archive members use numbered source/file names. `MANIFEST.json` contains these
anonymous names, sizes and SHA-256 hashes, not source paths or original
filenames. The game-name field redacts known profile/account names, home/library
paths and long numeric identities. Tests inject synthetic usernames and
SteamIDs into filenames and game metadata and check the manifest, member names
and returned summary.

**Save contents are unmodified.** Identity inside a save remains inside the ZIP;
manifest redaction is not save-content anonymization. Game-name redaction is
heuristic and cannot identify arbitrary personal text. Inspect the archive
before sharing it. No automatic upload or guarantee of anonymous save bytes is
provided.

## PC self-updates

[`pc/self_update.py`](../pc/self_update.py) is a separate, explicit network and
application-write path. Download URLs and redirects require HTTPS on port 443
or the default port. Allowed asset hosts are `github.com` (only paths beginning
`/Alexsander720/continue/`), `objects.githubusercontent.com` and
`release-assets.githubusercontent.com`. Userinfo,
fragments, traversal components, backslashes and ambiguous encoded paths are
rejected. Release discovery alone may use the exact
`https://api.github.com/repos/Alexsander720/continue/releases/latest` endpoint.
Other GitHub/CDN hosts are not implicitly trusted.

Every update, including an offline ZIP, requires a strictly parsed SHA-256
checksum. A named checksum must name that exact ZIP. The digest is verified
**before archive inspection or extraction**, and again after extraction before
the prepared installation is selected. Downloads use TLS verification, size
limits and timeouts. A checksum fetched alongside a release detects corruption
or mismatched assets; it is not an independent publisher signature and does not
protect against a compromised release account serving both assets.

Archive validation is shared with [`pc/public_update.py`](../pc/public_update.py).
It rejects zip-slip paths, Windows aliases and alternate streams, links,
duplicate members, excessive sizes, missing required files and invalid release
markers. Extraction goes to a fresh staging directory. Existing user data is
preserved, the installation is renamed to `.prev`, and the prepared directory
is swapped in. A failed swap restores the old directory. `VerifiedUpdater`
journals the operation and checks the restarted service; failed readiness
triggers recovery to the previous installation. `.prev` supports explicit
rollback after a successful update. Recovery still requires filesystem access
and successful renames; it cannot guarantee repair after hardware failure.

## Opt-in list of community definitions (`community_catalog.py`)

The setting **Games added by the community** is off by default. While it is on, Continue? downloads
one file, `community_readers/catalog-v1.json` from this repository, over HTTPS from
`raw.githubusercontent.com`: right after switching it on, then once a week, and when
"Check now" is pressed. The request carries no appid, game list, Steam identity or save
data; GitHub sees the network address and the name `Continue`, as with any download.
Redirects are refused, TLS certificates are checked, and the file is limited to 4 MiB
and 5,000 games.

The list is data, not code. Every entry goes through the same rules as a definition
made by hand: fixed root folders, relative paths only, no links, read-only access,
bounded regular expressions. An entry that breaks a rule is skipped, and an entry for a
game with a built-in reader is never used. A definition can therefore show a wrong
value, but it can neither run anything nor write or send anything. The list is reviewed
through pull requests in this repository.

A failed check keeps the previous copy. Switching the setting off deletes the copy, and
the community cards disappear with it. Files that you put into `community_readers`
yourself are not touched.

## How to verify / audit yourself

Run from the repository root with the project's Python/test dependencies:

```sh
python tools/scan_private.py
python tools/check_links.py
python -m pytest --basetemp .security-tmp -o cache_dir=.security-cache -q tests/pc/test_v020_security_hardening.py tests/pc/test_v017_reader_hardening.py
python tools/local_ci.py
```

`scan_private.py` reports known private-data patterns without printing matched
secrets. `check_links.py` checks repository-local links without network access.
`local_ci.py` runs the broader offline checks and builds release archives; it
does not publish a release. Remove `.security-tmp` and `.security-cache` after
the test run. On Windows, file symlink tests can be skipped when the host does
not permit symlink creation; directory tests use junctions as a fallback.

The adversarial suite covers every shipped reader with a reproducible malformed/random
corpus, source preservation checks, link probes and isolated Python audit hooks
for writes/network activity. It also exercises VDF limits, UI identity omission,
notes, sample metadata and updater rejection paths. A passing finite corpus
does not establish that all possible inputs are safe.

On the actual SteamOS/Linux installation, inspect sandbox availability:

```sh
PYTHONPATH=plugin/py_modules python3 -c "import reader_sandbox; print(reader_sandbox.status())"
python -m pytest -q tests/test_reader_sandbox.py
```

The status probe reports discovery and recorded startup failures; it is not
itself a successful sandbox launch. Platform-dependent integration tests and an
actual card read are needed to check that installation. Windows test results
do not establish Linux namespace or resource-limit enforcement.

## Optional TEKKEN 8 / Wavu requests

The Wavu integration is disabled by default and requires explicit boolean consent
and the user's valid Tekken ID before any request. It sends that ID only to
`https://wank.wavu.wiki`, which also sees the network IP address. Redirects are
rejected, reads and decompression are bounded, and requests run sequentially with
a 30-minute cache and failure backoff. No Steam identity or save content is sent.
Clearing the ID or disabling consent prevents new requests and suppresses the card.
An already sent request may complete. The local ID and parsed cache are excluded
from tester report settings; raw responses and player handles are never retained.
All four packaged icons are original authored silhouettes.
[Setup, cache removal and limitations](tekken-wavu.md).

## Opt-in local Wi-Fi LAN sync (`lan_sync.py`)

Local LAN profile sync is off until the user explicitly starts a temporary
one-time share session (180 s TTL, private/loopback/link-local IPv4 only,
cross-site `Origin`/`Sec-Fetch-Site` rejected with 403, 5-attempt lockout,
total per-request wall-clock deadline against slowloris/drip-feed clients).

Protocol `continue-lan-v2` runs an ephemeral 2048-bit MODP Group 14
Diffie-Hellman exchange mixed with `PBKDF2-HMAC-SHA256` (100,000 iterations)
over the 6-digit PIN and both nonces. Both peers authenticate each other before
any profile data is accepted, and the profile JSON is encrypted with a SHA-256
CTR stream authenticated by HMAC-SHA256 (Encrypt-then-MAC). Passive Wi-Fi
sniffers cannot decrypt profile notes or offline-crack the PIN; against an
active on-LAN MITM attacker who intercepts the HTTP exchange, mutual
authentication prevents injecting forged profiles without the PIN and PBKDF2
slows offline guessing by 100,000x (far exceeding the 180 s session TTL). UDP
discovery replies never include the PIN and are accepted only when the
advertised host IP equals the UDP packet's sender IP. Only Resume Notes and
Card Layouts are transferred — never SteamIDs, saves, API keys, or local paths.

## Opt-in RetroAchievements (`local_trophies.py`)

RetroAchievements is strictly disabled by default (`ra_enabled: false`). No
network request is sent unless the user explicitly enables `ra_enabled`,
stores local credentials via `set_ra_credentials` (saved locally in
`DATA/ra_secret.json`, never exported in profile or LAN sync), and links a
numeric `ra_game_id` in `DATA/non_steam_links.json`. Requests go only to
`https://retroachievements.org/API/` with redirects blocked, bounded responses,
and a 15-minute local cache with failure backoff.
