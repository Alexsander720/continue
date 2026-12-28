"""OneShot: World Machine Edition (2915460) JSON save blueprint.

Decompiled from OneShotMG.exe (MasterSaveManager / GameSaveManager / SaveData / PermaSaveData).
Reads plain UTF-8 JSON save.dat and p-settings.dat without exposing playerName.
Proven facts remain empty until 3+ sequential playthrough saves are collected.
"""
from __future__ import annotations

import os
from pathlib import Path
from ddsaves._common import newest, proton_user
from ddsaves._engines import SaveFormatError, bounded_read_bytes, parse_json_safe

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

APPID = 2915460
MAX_BYTES = 2 * 1024 * 1024

# Bit indices from gamedata/oneshot_flag_names.json:
# Wallpapers: 401..416 (16 total)
# Friend profiles: 426..451 (george1..6 count as distinct flags, 26 flags)
# Themes: 461..469 (9 total)
_WALLPAPER_FLAGS = range(401, 417)
_FRIEND_FLAGS = range(426, 452)
_THEME_FLAGS = range(461, 470)


def _unsafe(path: Path) -> bool:
    raw = Path(path)
    if ".." in raw.parts:
        return True
    resolved = Path(os.path.abspath(raw))
    for part in (resolved, *resolved.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or _is_reparse_link(info):
                return True
        except FileNotFoundError:
            continue
    return False


def _empty() -> dict:
    return {
        "place": None,
        "chapter": None,
        "objective": None,
        "progress": {},
        "facts": [],
        "proven": [],
        "unproven": ["current_map", "inventory_count", "friends_unlocked", "wallpapers_unlocked", "themes_unlocked"],
        "fact_sources": {},
    }


def _flag_set(words: list[int], bit_index: int) -> bool:
    word_idx = bit_index // 64
    bit_off = bit_index % 64
    if word_idx < 0 or word_idx >= len(words):
        return False
    val = words[word_idx]
    if type(val) is not int or not 0 <= val < (1 << 64):
        raise SaveFormatError("invalid uint64 flag word")
    return bool((val >> bit_off) & 1)


def find(path_or_dir=None) -> Path | None:
    if path_or_dir is not None:
        raw = Path(path_or_dir)
        if _unsafe(raw):
            return None
        p = Path(os.path.abspath(raw))
        if p.is_file():
            return p if p.name == "save.dat" else None
        cand = p / "save.dat"
        return cand if not _unsafe(cand) and cand.is_file() else None
    roots: list[Path] = []
    if os.environ.get("APPDATA"):
        roots.append(Path(os.environ["APPDATA"]) / "OneShotWME")
    roots.extend(u / "AppData/Roaming/OneShotWME" for u in proton_user(APPID))
    found = [r / "save.dat" for r in roots if not _unsafe(r) and not _unsafe(r / "save.dat") and (r / "save.dat").is_file()]
    return newest(found)


def read(path_or_dir=None, *, language=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty()
        data = parse_json_safe(bounded_read_bytes(path, max_bytes=MAX_BYTES), max_bytes=MAX_BYTES)
        if not isinstance(data, dict):
            raise SaveFormatError("expected JSON object")
        tmap = data.get("tileMapSaveData")
        inv = data.get("inventoryData")
        flags = data.get("flagData")
        if not isinstance(tmap, dict) or not isinstance(inv, list) or not isinstance(flags, list):
            raise SaveFormatError("missing SaveData required arrays")
        cur_map = tmap.get("currentMap")
        if type(cur_map) is not int or not 0 <= cur_map <= 10_000:
            raise SaveFormatError("invalid currentMap")
        if any(type(x) is not bool for x in inv):
            raise SaveFormatError("invalid inventoryData")
        if any(type(x) is not int or not 0 <= x < (1 << 64) for x in flags):
            raise SaveFormatError("invalid flagData")

        # Optional perma data must not invalidate a readable main save.
        perma_path = path.with_name("p-settings.dat")
        times_cleared = None
        try:
            if not _unsafe(perma_path) and perma_path.is_file():
                pdata = parse_json_safe(bounded_read_bytes(perma_path, max_bytes=MAX_BYTES), max_bytes=MAX_BYTES)
                if isinstance(pdata, dict) and isinstance(pdata.get("permaVarData"), list):
                    pvars = pdata["permaVarData"]
                    if len(pvars) > 1 and type(pvars[1]) is int and 0 <= pvars[1] <= 100_000:
                        times_cleared = pvars[1]  # var 77 = 76 + 1 ('times game cleared')
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            pass

        progress = {
            "current_map": cur_map,
            "inventory_count": sum(x is True for x in inv),
            "wallpapers_unlocked": sum(_flag_set(flags, b) for b in _WALLPAPER_FLAGS),
            "friends_unlocked": sum(_flag_set(flags, b) for b in _FRIEND_FLAGS),
            "themes_unlocked": sum(_flag_set(flags, b) for b in _THEME_FLAGS),
        }
        if times_cleared is not None:
            progress["times_cleared"] = times_cleared
        out = _empty()
        out["progress"] = progress
        return out
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return _empty()
