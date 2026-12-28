"""Read-only Non-Steam shortcut resolver and emulator/store matcher.

Parses Steam's local binary ``userdata/<uid>/config/shortcuts.vdf`` (bounded,
symlink/junction-safe, pure Python stdlib) to resolve Non-Steam shortcut AppIDs
into:
  1. Matching built-in Continue? save-reader AppIDs (so Epic / GOG / Heroic /
     Lutris copies of supported PC games automatically get save-reader cards).
  2. Detected emulator engine (RPCS3, shadPS4, PPSSPP, PCSX2, Dolphin,
     RetroArch) and safe game serial / TitleID.
  3. Optional user-configured per-shortcut links in ``DATA/non_steam_links.json``.

Privacy contract:
  - Never returns or logs filesystem paths, OS usernames, SteamIDs, or raw
    command lines. Only sanitized display names, normalized store/emulator tags,
    and strict serial / TitleID tokens leave this module.
"""
from __future__ import annotations

import json
import os
import re
import stat
import struct
import tempfile
import threading
import time
import zlib
from pathlib import Path
from typing import Any, Optional

from ddsaves._engines import bounded_read_bytes
from sfw import valid_appid

_USER_LINKS_LOCK = threading.RLock()

_MAX_SHORTCUTS_BYTES = 4 * 1024 * 1024
_MAX_LINKS_BYTES = 512 * 1024
_MAX_BVDF_DEPTH = 16
_MAX_BVDF_NODES = 60_000
_MAX_NAME_CHARS = 120
_MAX_USER_LINKS = 500
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# Strict serial / TitleID patterns (never match arbitrary paths).
_NPWR_RE = re.compile(r"\b(NPWR[0-9]{5}_[0-9]{2})\b", re.IGNORECASE)
_PS4_CUSA_RE = re.compile(r"\b(CUSA[0-9]{5})\b", re.IGNORECASE)
_PS3_SERIAL_RE = re.compile(
    r"\b((?:BLUS|BLES|BLJM|BLJS|BLAS|BCUS|BCES|BCJS|BCAS|NPUB|NPEB|NPJB|NPJA)[0-9]{5})\b",
    re.IGNORECASE,
)
_PSP_SERIAL_RE = re.compile(
    r"\b((?:ULUS|ULES|ULJM|ULJS|UCUS|UCES|UCJS|NPUG|NPEG|NPJH)[0-9]{5})\b",
    re.IGNORECASE,
)
_PS2_SERIAL_RE = re.compile(
    r"\b((?:SLUS|SLES|SLPM|SLPS|SCUS|SCES|SCPS|SLKA|SCKA)[-_][0-9]{5})\b",
    re.IGNORECASE,
)
_BRACKET_ID6_RE = re.compile(r"\[([A-Z0-9]{6})\]")
_HEX16_ID_RE = re.compile(r"\b([0-9A-Fa-f]{16})\b")
_VALID_TITLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{3,31}\Z")

VALID_EMULATORS = frozenset({
    "rpcs3", "shadps4", "ppsspp", "pcsx2", "dolphin", "retroarch", "custom",
})

# Normalized display titles -> built-in Continue? Steam AppIDs (public readers).
# Enables automatic save-reader matching for Epic / GOG / Heroic / Lutris shortcuts.
BUILTIN_TITLE_TO_APPID: dict[str, int] = {
    "hollow knight": 367520,
    "nine sols": 1809540,
    "inscryption": 1092790,
    "undertale": 391540,
    "slay the spire": 646570,
    "little nightmares": 424840,
    "little nightmares enhanced edition": 2149010,
    "little nightmares ii": 860510,
    "little nightmares 2": 860510,
    "marvels spider man 2": 2651280,
    "spider man 2": 2651280,
    "reanimal": 2129530,
    "alan wake": 108710,
    "alan wake remastered": 108710,
    "nier automata": 524220,
    "life is strange 2": 532210,
    "horizon forbidden west": 2420110,
    "horizon forbidden west complete edition": 2420110,
    "clair obscur expedition 33": 1903340,
    "expedition 33": 1903340,
    "until dawn": 2172010,
    "silent hill 2": 2124490,
    "silent hill 2 remake": 2124490,
    "it takes two": 1426210,
    "hogwarts legacy": 990080,
    "life is strange double exposure": 1874000,
    "god of war ragnarok": 2322010,
    "the last of us part ii": 2531310,
    "the last of us part ii remastered": 2531310,
    "the last of us part 2": 2531310,
    "the last of us part 2 remastered": 2531310,
    "uncharted legacy of thieves collection": 1659420,
    "uncharted legacy of thieves": 1659420,
    "sally face": 541570,
    "sally face episode one": 541570,
    "graveyard keeper 2": 4358690,
    "hades": 1145360,
    "hades ii": 1145350,
    "hades 2": 1145350,
    "balatro": 2379780,
    "ghost of tsushima": 2215430,
    "ghost of tsushima directors cut": 2215430,
    "dispatch": 2592160,
    "silent hill f": 2947440,
    "crash bandicoot n sane trilogy": 731490,
    "dead cells": 588650,
    "stardew valley": 413150,
    "celeste": 504230,
    "cyberpunk 2077": 1091500,
    "cult of the lamb": 1313140,
    "death stranding directors cut": 1850570,
    "death stranding": 1850570,
    "fran bow": 362680,
}

# Emulator detection signatures checked against exe, launch options, and tags.
_EMULATOR_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("rpcs3", re.compile(r"\brpcs3\b|net\.rpcs3\.rpcs3", re.IGNORECASE)),
    ("shadps4", re.compile(r"\bshadps4\b", re.IGNORECASE)),
    ("ppsspp", re.compile(r"\bppsspp(?:windows|sdl|qt|64)?\b|org\.ppsspp\.ppsspp", re.IGNORECASE)),
    ("pcsx2", re.compile(r"\bpcsx2(?:qt|x64)?\b|net\.pcsx2\.pcsx2", re.IGNORECASE)),
    ("dolphin", re.compile(r"\bdolphin(?:-emu|emu)?\b|org\.dolphinemu", re.IGNORECASE)),
    ("retroarch", re.compile(r"\bretroarch\b|org\.libretro\.retroarch", re.IGNORECASE)),
)

_STORE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("heroic", re.compile(r"\bheroic\b|com\.heroicgameslauncher", re.IGNORECASE)),
    ("epic", re.compile(r"com\.epicgames\.launcher|epicgameslauncher|\blegendary\b", re.IGNORECASE)),
    ("lutris", re.compile(r"\blutris\b|net\.lutris\.lutris", re.IGNORECASE)),
    ("gog", re.compile(r"\bgog[\s-]*galaxy\b|galaxyclient|\bgogdl\b|\bgog\b", re.IGNORECASE)),
)


def _stat_is_reparse_link(st: os.stat_result) -> bool:
    if stat.S_ISLNK(st.st_mode):
        return True
    tag = getattr(st, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000)
    return bool(getattr(st, "st_file_attributes", 0) & 0x400)


def _is_unsafe_path(path: Path, stop_at: Optional[Path] = None) -> bool:
    if "\x00" in str(path):
        return True
    cur = path
    seen: set[str] = set()
    stop_key = str(stop_at) if stop_at is not None else None
    while True:
        key = str(cur)
        if key in seen:
            break
        seen.add(key)
        try:
            st = cur.lstat()
        except FileNotFoundError:
            if stop_key is not None and key == stop_key:
                break
            parent = cur.parent
            if parent == cur:
                break
            cur = parent
            continue
        except OSError:
            return True
        if _stat_is_reparse_link(st):
            return True
        if stop_key is not None and key == stop_key:
            break
        parent = cur.parent
        if parent == cur:
            break
        cur = parent
    return False


def normalize_title(name: str) -> str:
    """Normalize a game title for deterministic fuzzy-free matching."""
    cleaned = _CTRL_RE.sub(" ", str(name or ""))
    cleaned = cleaned.replace("™", "").replace("®", "").replace("©", "")
    cleaned = cleaned.replace("'", "").replace("’", "").replace("`", "")
    cleaned = _NON_ALNUM_RE.sub(" ", cleaned.lower()).strip()
    return cleaned


_SEQ_TOKENS = frozenset({
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "10",
    "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x",
})

# Only edition / region / platform qualifiers in the trailing suffix may differ
# in fuzzy rank-1 title matches. Standalone sequel/title words ('world',
# 'ultimate', 'game', 'of', 'the', 'year', 'ascension', 'silksong', ...) are rejected.
_EDITION_PHRASES: tuple[tuple[str, ...], ...] = (
    ("game", "of", "the", "year", "edition"),
    ("game", "of", "the", "year"),
    ("digital", "deluxe", "edition"),
    ("digital", "deluxe"),
    ("directors", "cut"),
    ("director", "cut"),
    ("ultimate", "edition"),
    ("definitive", "edition"),
    ("complete", "edition"),
    ("deluxe", "edition"),
    ("anniversary", "edition"),
    ("enhanced", "edition"),
    ("special", "edition"),
    ("collectors", "edition"),
    ("gold", "edition"),
    ("standard", "edition"),
    ("extended", "edition"),
    ("hd", "remastered"),
    ("hd", "remaster"),
    ("non", "steam"),
)
_EDITION_SINGLE_QUALIFIERS = frozenset({
    "remastered", "remaster", "remake", "hd", "definitive", "edition",
    "complete", "goty", "deluxe", "enhanced",
    "usa", "eur", "europe", "jpn", "japan", "rev", "v1", "v2",
    "ps3", "ps4", "ps2", "psp", "pc", "epic", "gog", "heroic", "lutris",
})
_BRACKETED_TAG_TOKENS = frozenset({
    "world", "usa", "us", "eur", "eu", "europe", "jpn", "jp", "japan", "asia", "kor", "kr", "korea",
    "aus", "au", "gb", "ca", "br", "tw", "hk", "cn", "mx", "latam", "419", "pal", "ntsc",
    "en", "fr", "de", "es", "it", "ru", "uk", "ja", "pt", "zh", "ko", "nl", "sv", "se", "no", "da", "dk",
    "fi", "pl", "gr", "el", "tr", "cs", "hu", "ro", "th", "vi", "id", "ar", "he", "hans", "hant",
    "rev", "v1", "v2", "ps3", "ps4", "ps2", "psp", "pc", "epic", "gog", "heroic", "lutris", "non", "steam",
})
_BRACKETED_REGION_CODES = frozenset({
    "u", "e", "j", "ju", "uj", "ue", "je", "ej", "jue", "uje", "eju", "uej", "jeu", "euj",
    "ntsc-u", "ntsc-j", "ntsc-c", "ntsc-k", "ntsc-u/c", "pal-m", "pal-e", "pal-n",
})
_BRACKET_GROUP_RE = re.compile(r"\s*(?:\(([^()]{1,48})\)|\[([^\[\]]{1,48})\])")
_BRACKET_REV_DISC_RE = re.compile(
    r"^(?:rev\.?\s*[0-9a-z]{1,3}(?:\.[0-9a-z]{1,2})?"
    r"|(?:disc|disk)\s*[0-9a-z]{1,2}(?:\s+of\s+\d{1,2})?"
    r"|v(?:er\.?)?\s*\d+(?:\.\d+){0,3}[a-z]?)$"
)
_SAVESTATE_EXT_RE = re.compile(r"\.(?:s\d{1,2}|sav|state\d*)\Z", re.IGNORECASE)


def _is_bracketed_rom_tag(inner: str, *, is_square: bool = False) -> bool:
    s = inner.strip()
    if not s:
        return False
    if is_square and s == "!":
        return True
    parts = [p.strip().lower() for p in s.split(",") if p.strip()]
    if not parts:
        return False
    for part in parts:
        if part in _BRACKETED_REGION_CODES or _BRACKET_REV_DISC_RE.fullmatch(part):
            continue
        toks = [tok for tok in _NON_ALNUM_RE.split(part) if tok]
        if toks and all(tok in _BRACKETED_TAG_TOKENS for tok in toks):
            continue
        return False
    return True


def _strip_bracketed_region_tags(raw: str) -> str:
    """Strip parenthesized/bracketed ROM tags (regions, languages, Rev/Disc/version, [!])."""
    def _repl(match: re.Match[str]) -> str:
        is_square = match.group(1) is None
        inner = match.group(2) if is_square else match.group(1)
        if _is_bracketed_rom_tag(inner or "", is_square=is_square):
            return " "
        return match.group(0)
    return _BRACKET_GROUP_RE.sub(_repl, raw)


def _is_edition_tail(tail: list[str]) -> bool:
    if not tail:
        return False
    i = 0
    n = len(tail)
    while i < n:
        matched = False
        for phrase in _EDITION_PHRASES:
            plen = len(phrase)
            if i + plen <= n and tuple(tail[i:i + plen]) == phrase:
                i += plen
                matched = True
                break
        if matched:
            continue
        if tail[i] in _EDITION_SINGLE_QUALIFIERS:
            i += 1
            continue
        return False
    return True


def _rank_normalized_titles(norm_c: str, norm_t: str) -> int:
    if not norm_c or not norm_t:
        return 0
    if len(norm_c) < 5 or len(norm_t) < 5:
        return 0
    if norm_c == norm_t:
        return 1
    toks_c = norm_c.split()
    toks_t = norm_t.split()
    if (set(toks_c) & _SEQ_TOKENS) != (set(toks_t) & _SEQ_TOKENS):
        return 0
    shorter, longer = (toks_c, toks_t) if len(toks_c) <= len(toks_t) else (toks_t, toks_c)
    if longer[:len(shorter)] != shorter:
        return 0
    tail = longer[len(shorter):]
    if _is_edition_tail(tail):
        return 1
    return 0


def title_match_rank(candidate: str, target: str) -> int:
    """Score how well a save/trophy title matches a game display title.

    Returns:
      2 — exact normalized title match
      1 — safe prefix token match (both >= 5 chars, identical sequel numbers,
          and every trailing token is an edition/region/platform qualifier)
      0 — no match (blocks short tokens, prefix mismatches, and sequel/subtitle false positives)
    """
    norm_c = normalize_title(candidate)
    norm_t = normalize_title(target)
    if not norm_c or not norm_t:
        return 0
    if norm_c == norm_t:
        return 2
    rank = _rank_normalized_titles(norm_c, norm_t)
    if rank:
        return rank
    raw_c = str(candidate or "")
    raw_t = str(target or "")
    stripped_c_raw = _strip_bracketed_region_tags(raw_c)
    stripped_t_raw = _strip_bracketed_region_tags(raw_t)
    if stripped_c_raw != raw_c or stripped_t_raw != raw_t:
        norm_sc = normalize_title(stripped_c_raw)
        norm_st = normalize_title(stripped_t_raw)
        if norm_sc and norm_sc == norm_st and len(norm_sc) >= 3:
            return 1
        return _rank_normalized_titles(norm_sc, norm_st)
    return 0


def title_id_matches(folder_or_name: str, title_id: Optional[str], *, is_file: bool = False) -> bool:
    """Return True when folder/file name matches a validated TitleID (>= 4 chars).

    Supports:
      - Folders: exact match (4-char Wii 'RMGE', 6-char GameCube 'GALE01', Sony/16-hex),
        Dolphin Wii ASCII-hex title folders ('524d4745' for 'RMGE'/'RMGE01'),
        prefix match for >= 6-char Sony slot folders ('BCUS98174SAVE01', 'NPWR00100_00'),
        or separator-delimited prefix for 4-5 char IDs ('RMGE_01').
      - Files: exact token component match (e.g. '01-GALE-SuperSmashBros.gci' for 'GALE',
        'SLUS-21287 (01234567).01.p2s' for 'SLUS-21287'), Dolphin 6-char GameCube
        '<maker>-<game4>-*.gci' matching ('GALE01' <-> '01-GALE-*.gci'), and 4-char
        TitleID matching 6-char Dolphin savestate stems ('GALE' <-> 'GALE01.s01').
    """
    if not title_id or not isinstance(title_id, str):
        return False
    tid_clean = re.sub(r"[-_]+", "", title_id.strip().upper())
    if len(tid_clean) < 4 or not re.fullmatch(r"[A-Z0-9]{4,32}", tid_clean):
        return False
    raw = str(folder_or_name or "")
    if not raw:
        return False
    if is_file:
        p = Path(raw)
        effective_p = Path(p.stem) if p.suffix.lower() in (".auto", ".bak") else p
        stem_up = effective_p.stem.upper()
        parts = [tok for tok in re.split(r"[^A-Z0-9]+", stem_up) if tok]
        parts_no_sep = [tok for tok in re.split(r"[^A-Z0-9]+", re.sub(r"[-_]+", "", stem_up)) if tok]
        if tid_clean in parts or tid_clean in parts_no_sep:
            return True
        if effective_p.suffix.lower() == ".gci" and len(tid_clean) == 6 and len(parts) >= 2:
            if parts[0] == tid_clean[4:] and parts[1] == tid_clean[:4]:
                return True
        if len(tid_clean) == 4 and _SAVESTATE_EXT_RE.fullmatch(effective_p.suffix) and parts:
            if len(parts[0]) == 6 and parts[0][:4] == tid_clean:
                return True
        return False
    raw_up = raw.upper()
    fname = re.sub(r"[-_]+", "", raw_up)
    if fname == tid_clean:
        return True
    if len(fname) == 8 and len(tid_clean) in (4, 6) and tid_clean[:4].isascii():
        if fname == tid_clean[:4].encode("ascii").hex().upper():
            return True
    if len(tid_clean) >= 6 and fname.startswith(tid_clean):
        return True
    if 4 <= len(tid_clean) < 6 and raw_up.startswith(tid_clean) and len(raw_up) > len(tid_clean):
        return not raw_up[len(tid_clean)].isalnum()
    return False


def clean_display_name(name: str) -> str:
    return _CTRL_RE.sub("", str(name or "")).strip()[:_MAX_NAME_CHARS]


def compute_shortcut_appid(exe: str, app_name: str) -> int:
    """Compute Steam's standard 32-bit Non-Steam shortcut AppID from exe + appname."""
    payload = (str(exe or "") + str(app_name or "")).encode("utf-8", errors="replace")
    return (zlib.crc32(payload) | 0x80000000) & 0xFFFFFFFF


def parse_shortcuts_vdf(data: bytes) -> list[dict[str, Any]]:
    """Parse Steam binary shortcuts.vdf safely. Pure stdlib, bounded, never raises."""
    if not isinstance(data, (bytes, bytearray)) or not data or len(data) > _MAX_SHORTCUTS_BYTES:
        return []
    n = len(data)
    pos = [0]
    nodes = [0]

    def _read_cstr() -> str:
        end = data.find(b"\x00", pos[0])
        if end == -1:
            raise ValueError("unterminated string")
        raw = bytes(data[pos[0]:end])
        pos[0] = end + 1
        return raw.decode("utf-8", errors="replace")

    def _read_map(depth: int) -> dict[str, Any]:
        if depth > _MAX_BVDF_DEPTH:
            raise ValueError("bvdf depth limit")
        out: dict[str, Any] = {}
        while pos[0] < n:
            tag = data[pos[0]]
            pos[0] += 1
            if tag == 0x08:
                return out
            nodes[0] += 1
            if nodes[0] > _MAX_BVDF_NODES:
                raise ValueError("bvdf node limit")
            key = _read_cstr().lower()
            if tag == 0x00:
                out[key] = _read_map(depth + 1)
            elif tag == 0x01:
                out[key] = _read_cstr()
            elif tag == 0x02:
                if pos[0] + 4 > n:
                    raise ValueError("truncated int32")
                out[key] = struct.unpack_from("<I", data, pos[0])[0]
                pos[0] += 4
            elif tag == 0x03:
                if pos[0] + 4 > n:
                    raise ValueError("truncated float32")
                out[key] = struct.unpack_from("<f", data, pos[0])[0]
                pos[0] += 4
            elif tag in (0x05, 0x06):  # ptr / color (4 bytes)
                if pos[0] + 4 > n:
                    raise ValueError("truncated 4-byte field")
                pos[0] += 4
            elif tag in (0x07, 0x0A):  # uint64 / int64
                if pos[0] + 8 > n:
                    raise ValueError("truncated 64-bit int")
                out[key] = struct.unpack_from("<Q", data, pos[0])[0]
                pos[0] += 8
            else:
                raise ValueError(f"unsupported bvdf tag {tag:#x}")
        return out

    try:
        parsed = _read_map(0)
    except (ValueError, IndexError, struct.error):
        return []

    shortcuts_node = parsed.get("shortcuts")
    if not isinstance(shortcuts_node, dict):
        return []
    entries: list[dict[str, Any]] = []
    for _idx, item in shortcuts_node.items():
        if not isinstance(item, dict):
            continue
        raw_app_name = item.get("appname") or ""
        app_name = clean_display_name(raw_app_name)
        exe = str(item.get("exe") or "")
        launch_options = str(item.get("launchoptions") or "")
        raw_appid = item.get("appid")
        appid = int(raw_appid) & 0xFFFFFFFF if isinstance(raw_appid, int) and raw_appid != 0 else compute_shortcut_appid(exe, raw_app_name)
        tags_raw = item.get("tags")
        tags: list[str] = []
        if isinstance(tags_raw, dict):
            for tv in tags_raw.values():
                if isinstance(tv, str) and tv.strip():
                    tags.append(clean_display_name(tv))
        entries.append({
            "appid": appid,
            "computed_appid": compute_shortcut_appid(exe, raw_app_name),
            "appname": app_name,
            "exe": exe,
            "launch_options": launch_options,
            "startdir": str(item.get("startdir") or ""),
            "icon": str(item.get("icon") or ""),
            "tags": tags,
        })
    return entries


def _detect_emulator(exe: str, launch_options: str, tags: list[str]) -> Optional[str]:
    haystack = " ".join((exe, launch_options, " ".join(tags)))
    for name, pattern in _EMULATOR_PATTERNS:
        if pattern.search(haystack):
            return name
    return None


def _detect_store(exe: str, launch_options: str, tags: list[str]) -> Optional[str]:
    haystack = " ".join((exe, launch_options, " ".join(tags)))
    for name, pattern in _STORE_PATTERNS:
        if pattern.search(haystack):
            return name
    return None


def extract_title_id(text: str, emulator: Optional[str] = None) -> Optional[str]:
    """Extract a strict console/emulator game serial or TitleID without leaking paths."""
    if not text:
        return None
    for pattern in (_NPWR_RE, _PS4_CUSA_RE, _PS3_SERIAL_RE, _PSP_SERIAL_RE):
        m = pattern.search(text)
        if m:
            return m.group(1).upper()
    m = _PS2_SERIAL_RE.search(text)
    if m:
        return m.group(1).upper().replace("_", "-")
    if emulator in ("dolphin", None):
        m = _BRACKET_ID6_RE.search(text)
        if m:
            return m.group(1).upper()
    if emulator in ("custom", None):
        m = _HEX16_ID_RE.search(text)
        if m:
            cand = m.group(1).upper()
            if cand != "0" * 16 and any(ch.isdigit() for ch in cand):
                return cand
    return None


def match_title(name: str, table: dict[str, int]) -> Optional[int]:
    """AppID for a game title from a table of normalized titles; store and edition tags are ignored."""
    norm = normalize_title(name)
    if not norm:
        return None
    if norm in table:
        return table[norm]
    # Strip trailing edition/store tags like "(Epic)", "[GOG]", "PC", "Non-Steam"
    stripped = re.sub(r"\b(?:epic|gog|heroic|lutris|non\s*steam|pc|edition|goty|remastered)\b", " ", norm)
    return table.get(" ".join(stripped.split()))


def match_builtin_reader_appid(name: str, known_appids: Optional[set[int] | frozenset[int]] = None) -> Optional[int]:
    """Match a Non-Steam game name to a built-in Continue? save reader AppID."""
    candidate = match_title(name, BUILTIN_TITLE_TO_APPID)
    if candidate is None:
        return None
    if known_appids is not None and candidate not in known_appids:
        return None
    return candidate


def _steam_userdata_dirs() -> list[Path]:
    override = os.environ.get("CONTINUE_STEAM_USERDATA_DIR")
    if override:
        p = Path(override)
        return [p] if not _is_unsafe_path(p) and p.is_dir() else []
    try:
        import steam_local_facts
        return list(steam_local_facts._steam_userdata_dirs())
    except Exception:
        return []


def list_shortcuts(userdata_dirs: Optional[list[Path]] = None) -> list[dict[str, Any]]:
    """Read all local Steam shortcuts.vdf entries (internal only — contains raw exe for matching)."""
    roots = list(userdata_dirs) if userdata_dirs is not None else _steam_userdata_dirs()
    out: list[dict[str, Any]] = []
    seen_appids: set[int] = set()
    import steam_account
    for userdata in roots:
        if _is_unsafe_path(userdata) or not userdata.is_dir():
            continue
        try:
            uid_entries = list(steam_account.uid_dirs(userdata))
        except OSError:
            continue
        for uid_dir in uid_entries:
            if not uid_dir.name.isdigit() or _is_unsafe_path(uid_dir, userdata) or not uid_dir.is_dir():
                continue
            vdf = uid_dir / "config" / "shortcuts.vdf"
            if _is_unsafe_path(vdf, userdata) or not vdf.is_file():
                continue
            try:
                raw = bounded_read_bytes(vdf, max_bytes=_MAX_SHORTCUTS_BYTES)
            except (OSError, ValueError):
                continue
            for entry in parse_shortcuts_vdf(raw):
                aid = entry["appid"]
                if aid not in seen_appids:
                    seen_appids.add(aid)
                    out.append(entry)
    return out


# ─── Optional per-shortcut user link store (DATA/non_steam_links.json) ──────

def _sanitize_link(raw: Any) -> Optional[dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    clean: dict[str, Any] = {}
    reader_id = raw.get("reader_appid")
    if reader_id is not None:
        if isinstance(reader_id, bool) or not valid_appid(reader_id):
            raise ValueError("Invalid reader_appid")
        clean["reader_appid"] = int(reader_id)
    emu = raw.get("emulator")
    if emu is not None and emu != "":
        emu_s = str(emu).strip().lower()
        if emu_s not in VALID_EMULATORS:
            raise ValueError("Unsupported emulator")
        clean["emulator"] = emu_s
    tid = raw.get("title_id")
    if tid is not None and tid != "":
        tid_s = str(tid).strip().upper()
        if not _VALID_TITLE_ID_RE.fullmatch(tid_s) or len(re.sub(r"[-_]+", "", tid_s)) < 4:
            raise ValueError("Invalid title_id")
        clean["title_id"] = tid_s
    ra_id = raw.get("ra_game_id")
    if ra_id is not None and ra_id != "":
        if isinstance(ra_id, bool) or not isinstance(ra_id, (int, str)) or not re.fullmatch(r"[1-9][0-9]{0,7}", str(ra_id)):
            raise ValueError("Invalid ra_game_id")
        clean["ra_game_id"] = int(ra_id)
    return clean if clean else None


def _replace_with_retry(src: str, dst: str, attempts: int = 5) -> None:
    last_err: Optional[OSError] = None
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.015 * (attempt + 1))
    if last_err is not None:
        raise last_err


def load_user_links(data_dir: Path | str, *, raise_on_io_error: bool = False) -> dict[str, dict[str, Any]]:
    with _USER_LINKS_LOCK:
        path = Path(data_dir) / "non_steam_links.json"
        if _is_unsafe_path(path, Path(data_dir)):
            if raise_on_io_error:
                raise ValueError("Unsafe link store path")
            return {}
        raw_bytes: Optional[bytes] = None
        last_err: Optional[OSError] = None
        for attempt in range(5):
            try:
                raw_bytes = bounded_read_bytes(path, max_bytes=_MAX_LINKS_BYTES)
                last_err = None
                break
            except FileNotFoundError:
                return {}
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.01 * (attempt + 1))
            except OSError:
                if raise_on_io_error:
                    raise
                return {}
            except ValueError:
                if raise_on_io_error:
                    raise
                return {}
        if last_err is not None:
            if raise_on_io_error:
                raise last_err
            return {}
        if raw_bytes is None:
            return {}
        if not raw_bytes.strip():
            if raise_on_io_error:
                raise ValueError("Malformed empty link store")
            return {}
        try:
            raw = json.loads(raw_bytes.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            if raise_on_io_error:
                raise
            return {}
        if not isinstance(raw, dict):
            if raise_on_io_error:
                raise ValueError("Expected JSON object in non_steam_links.json")
            return {}
        out: dict[str, dict[str, Any]] = {}
        for k, v in list(raw.items())[:_MAX_USER_LINKS]:
            if not valid_appid(k):
                continue
            try:
                clean = _sanitize_link(v)
            except ValueError:
                continue
            if clean:
                out[str(int(k))] = clean
        return out


def set_user_link(data_dir: Path | str, appid: Any, link: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Save or clear a user-defined Non-Steam link atomically."""
    if isinstance(appid, bool) or not valid_appid(appid):
        raise ValueError("Invalid appid")
    aid_str = str(int(appid))
    root = Path(data_dir)
    if _is_unsafe_path(root):
        raise ValueError("Unsafe data directory")
    root.mkdir(parents=True, exist_ok=True)
    dest = root / "non_steam_links.json"
    if _is_unsafe_path(dest, root):
        raise ValueError("Unsafe link store path")
    clean = _sanitize_link(link) if link else None
    with _USER_LINKS_LOCK:
        links = load_user_links(root, raise_on_io_error=True)
        if not clean:
            links.pop(aid_str, None)
            saved: dict[str, Any] = {}
        else:
            if len(links) >= _MAX_USER_LINKS and aid_str not in links:
                raise ValueError("Link store limit reached")
            links[aid_str] = clean
            saved = dict(clean)
        payload = json.dumps(links, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(prefix=".non_steam_links.", suffix=".tmp", dir=str(root))
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            _replace_with_retry(str(tmp), str(dest))
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
    return {"ok": True, "appid": int(aid_str), "link": saved}


def resolve_shortcut(
    appid: Any,
    name: str = "",
    *,
    data_dir: Optional[Path | str] = None,
    known_reader_appids: Optional[set[int] | frozenset[int]] = None,
    userdata_dirs: Optional[list[Path]] = None,
) -> dict[str, Any]:
    """Resolve a Steam or Non-Steam AppID into safe semantic metadata. Never raises."""
    try:
        if isinstance(appid, bool) or not valid_appid(appid):
            return {"is_non_steam": False, "matched_reader_appid": None, "emulator": None,
                    "title_id": None, "store": None, "display_name": clean_display_name(name)}
        aid = int(appid)
    except Exception:
        return {"is_non_steam": False, "matched_reader_appid": None, "emulator": None,
                "title_id": None, "store": None, "display_name": clean_display_name(name)}

    user_link: dict[str, Any] = {}
    if data_dir is not None:
        try:
            user_link = load_user_links(data_dir).get(str(aid), {})
        except Exception:
            user_link = {}

    shortcut: Optional[dict[str, Any]] = None
    is_non_steam = aid >= 0x80000000
    if is_non_steam or (known_reader_appids is not None and aid not in known_reader_appids):
        try:
            for entry in list_shortcuts(userdata_dirs=userdata_dirs):
                if entry["appid"] == aid or entry["computed_appid"] == aid:
                    shortcut = entry
                    is_non_steam = True
                    break
        except Exception:
            shortcut = None

    display_name = clean_display_name((shortcut or {}).get("appname") or name)
    exe = (shortcut or {}).get("exe") or ""
    launch_options = (shortcut or {}).get("launch_options") or ""
    tags = (shortcut or {}).get("tags") or []

    emulator = user_link.get("emulator") or _detect_emulator(exe, launch_options, tags)
    store = _detect_store(exe, launch_options, tags)
    title_id = (
        user_link.get("title_id")
        or extract_title_id(launch_options, emulator=emulator)
        or extract_title_id(exe, emulator=emulator)
        or extract_title_id(display_name, emulator=emulator)
    )

    matched_reader: Optional[int] = user_link.get("reader_appid")
    if matched_reader is not None and known_reader_appids is not None and matched_reader not in known_reader_appids:
        matched_reader = None
    if matched_reader is None and is_non_steam and not emulator:
        matched_reader = match_builtin_reader_appid(display_name, known_appids=known_reader_appids)

    out: dict[str, Any] = {
        "is_non_steam": bool(is_non_steam),
        "matched_reader_appid": matched_reader,
        "emulator": emulator,
        "title_id": title_id,
        "store": store,
        "display_name": display_name,
    }
    if user_link.get("ra_game_id"):
        out["ra_game_id"] = int(user_link["ra_game_id"])
    return out
