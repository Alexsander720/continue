"""Bounded read-only Crash Bandicoot N. Sane Trilogy (appid 731490) Alchemy IGB save reader.

Reads unencrypted SAVE_0..11.sav and ALCHEMYXSAVE_0..11.sav summary tables (0xB400000C).
Sequential 5-stage playthrough proof and SHA-256 provenance: games/crash_bandicoot/proof.md.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import re
import struct

from ddsaves._common import LANGUAGES, empty, finish, lang, proton_user, steam_userdata, table
from ddsaves._engines import bounded_read_bytes

APPID = 731490
MAX_BYTES = 2 * 1024 * 1024
MAX_DIR_ENTRIES = 256
ALCHEMY_SAVE_MAGIC = 0xB400000C

_SLOT_RE = re.compile(r"(?:ALCHEMYXSAVE|SAVE|MACK)_([0-9]{1,2})\.sav\Z", re.IGNORECASE)
_EXCLUDED = frozenset({"alchemyxsave_options.sav", "options.sav", "graphicsoptions.sav", "windowdata.sav"})


def _unsafe(path: Path) -> bool:
    raw = Path(path)
    if ".." in raw.parts:
        return True
    for candidate in (raw, Path(os.path.abspath(raw))):
        for part in (candidate, *candidate.parents):
            try:
                info = part.lstat()
                if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                    return True
            except FileNotFoundError:
                continue
            except OSError:
                return True
    return False


def _default_dirs() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("CONTINUE_CRASH_BANDICOOT_SAVE_DIR")
    if explicit:
        roots.append(Path(explicit))
    appdata = os.environ.get("APPDATA")
    if appdata:
        roots.append(Path(appdata) / "Crash Bandicoot(TM) N. Sane Trilogy")
        roots.append(Path(appdata) / "Game")
    profile = os.environ.get("USERPROFILE")
    if profile:
        roots.append(Path(profile) / "AppData/Roaming/Crash Bandicoot(TM) N. Sane Trilogy")
        roots.append(Path(profile) / "AppData/Roaming/Game")
    for remote in steam_userdata(APPID, "remote"):
        roots.append(remote)
    for user in proton_user(APPID):
        roots.append(user / "AppData/Roaming/Crash Bandicoot(TM) N. Sane Trilogy")
        roots.append(user / "AppData/Roaming/Game")
    out: list[Path] = []
    seen: set[str] = set()
    for folder in roots:
        key = str(folder)
        if key not in seen and not _unsafe(folder) and folder.is_dir():
            seen.add(key)
            out.append(folder)
    return out


def _parse_slot(path: Path) -> dict | None:
    if _unsafe(path) or not path.is_file():
        return None
    low_name = path.name.lower()
    if low_name in _EXCLUDED or "options" in low_name:
        return None
    try:
        data = bounded_read_bytes(path, max_bytes=MAX_BYTES)
    except Exception:
        return None
    if len(data) < 0x48:
        return None
    magic = struct.unpack_from("<I", data, 0x2C)[0]
    if magic != ALCHEMY_SAVE_MAGIC:
        return None

    pos = 0x30
    tag, len_table = struct.unpack_from("<II", data, pos)
    if tag != 3 or len_table == 0 or len_table % 12 != 0 or len_table > 1200:
        return None
    if pos + 8 + len_table + 4 > len(data):
        return None

    table_bytes = data[pos + 8 : pos + 8 + len_table]
    off_keys = pos + 8 + len_table
    len_keys = struct.unpack_from("<I", data, off_keys)[0]
    if len_keys == 0 or len_keys > 16384 or off_keys + 4 + len_keys + 4 > len(data):
        return None
    keys_bytes = data[off_keys + 4 : off_keys + 4 + len_keys]

    off_vals = off_keys + 4 + len_keys
    len_vals = struct.unpack_from("<I", data, off_vals)[0]
    if len_vals == 0 or len_vals > 65536 or off_vals + 4 + len_vals > len(data):
        return None
    vals_bytes = data[off_vals + 4 : off_vals + 4 + len_vals]

    summary: dict[str, int | float | str] = {}
    for i in range(len_table // 12):
        vtype, koff, voff = struct.unpack_from("<III", table_bytes, i * 12)
        if koff >= len(keys_bytes):
            return None
        kname = keys_bytes[koff:].split(b"\x00", 1)[0].decode("ascii", errors="replace")
        if vtype == 0:
            if voff + 4 > len(vals_bytes):
                return None
            summary[kname] = struct.unpack_from("<i", vals_bytes, voff)[0]
        elif vtype == 1:
            if voff + 4 > len(vals_bytes):
                return None
            fval = struct.unpack_from("<f", vals_bytes, voff)[0]
            if not math.isfinite(fval):
                return None
            summary[kname] = round(fval, 1)
        elif vtype == 2:
            if voff >= len(vals_bytes):
                return None
            summary[kname] = vals_bytes[voff:].split(b"\x00", 1)[0].decode("ascii", errors="replace")[:256]

    required = ("percent_complete", "life_count", "gem_count", "crystal_count")
    if any(k not in summary for k in required):
        return None

    def _num(key: str, default: int | float | None = None) -> int | float | None:
        val = summary.get(key, default)
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
            return None
        return val

    pct_raw = _num("percent_complete")
    lives_raw = _num("life_count")
    gems_raw = _num("gem_count")
    crystals_raw = _num("crystal_count")
    keys_raw = _num("key_count", 0)
    sapphire_raw = _num("sapphire_count", 0)
    gold_raw = _num("gold_count", 0)
    platinum_raw = _num("platinum_count", 0)
    prev_raw = _num("previous_level_progression_index", -1)
    farthest_raw = _num("farthest_progression_index", 0)
    story_raw = _num("story_completed", 0)
    ver_raw = _num("save_version", 0)
    if any(
        v is None
        for v in (
            pct_raw,
            lives_raw,
            gems_raw,
            crystals_raw,
            keys_raw,
            sapphire_raw,
            gold_raw,
            platinum_raw,
            prev_raw,
            farthest_raw,
            story_raw,
            ver_raw,
        )
    ):
        return None

    pct = float(pct_raw)
    lives = int(lives_raw)
    gems = int(gems_raw)
    crystals = int(crystals_raw)
    keys = int(keys_raw)
    sapphire = int(sapphire_raw)
    gold = int(gold_raw)
    platinum = int(platinum_raw)
    if pct < 0 or pct > 200 or any(v < 0 for v in (lives, gems, crystals, keys, sapphire, gold, platinum)):
        return None

    relics_total = sapphire + gold + platinum
    prev_idx = int(prev_raw)
    farthest_idx = int(farthest_raw)
    raw_level = summary.get("previous_level_name", "")
    level_name = raw_level if isinstance(raw_level, str) else ""

    slot_match = _SLOT_RE.fullmatch(path.name)
    slot_idx = int(slot_match.group(1)) if slot_match else 0
    if level_name.startswith("crash1/"):
        trilogy_part = 1
    elif level_name.startswith("crash2/"):
        trilogy_part = 2
    elif level_name.startswith("crash3/"):
        trilogy_part = 3
    else:
        trilogy_part = 1 if slot_idx < 4 else (2 if slot_idx < 8 else 3)

    is_started = int(
        pct > 0.0 or prev_idx >= 0 or farthest_idx > 0 or crystals > 0 or gems > 0 or relics_total > 0
    )
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = None

    return {
        "path": path,
        "mtime": mtime,
        "is_started": is_started,
        "slot_index": slot_idx,
        "trilogy_part": trilogy_part,
        "level_id": level_name,
        "previous_progression_index": prev_idx,
        "farthest_progression_index": farthest_idx,
        "percent_complete": pct,
        "crystals": crystals,
        "gems": gems,
        "relics_sapphire": sapphire,
        "relics_gold": gold,
        "relics_platinum": platinum,
        "relics_total": relics_total,
        "lives": lives,
        "keys": keys,
        "story_completed": int(story_raw),
        "save_version": int(ver_raw),
    }


def _select_best(path_or_dir: str | Path | None) -> dict | None:
    if path_or_dir is not None:
        target = Path(path_or_dir)
        if _unsafe(target):
            return None
        if target.is_file():
            return _parse_slot(target)
        if not target.is_dir():
            return None
        roots = [target]
    else:
        roots = _default_dirs()

    candidates: list[tuple[tuple[int, float, float, str], dict]] = []
    for folder in roots:
        if _unsafe(folder) or not folder.is_dir():
            continue
        try:
            for idx, entry in enumerate(os.scandir(folder)):
                if idx >= MAX_DIR_ENTRIES:
                    break
                if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                    continue
                if not entry.name.lower().endswith(".sav"):
                    continue
                parsed = _parse_slot(Path(entry.path))
                if parsed is not None:
                    rank = (
                        int(parsed["is_started"]),
                        float(parsed["mtime"] or 0.0),
                        float(parsed["percent_complete"]),
                        entry.name.lower(),
                    )
                    candidates.append((rank, parsed))
        except OSError:
            continue
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _fmt_pct(pct: float) -> str:
    return f"{int(pct)}%" if pct.is_integer() else f"{pct:.1f}%"


def read(path_or_dir: str | Path | None = None, *, language: str | None = None) -> dict:
    req = (language or "").strip().lower()
    lg = req if req in LANGUAGES else lang()
    selected = _select_best(path_or_dir)
    if selected is None:
        return empty("Crash Bandicoot N. Sane Trilogy save slot not found or invalid")

    labels = table("_labels")["labels"]
    lbl = lambda key: labels[key].get(lg) or labels[key]["en"]

    facts: list[dict] = [
        {"id": "completion", "icon": "completion", "label": lbl("completion"), "value": _fmt_pct(selected["percent_complete"])},
        {"id": "crystals", "icon": "crystals", "label": lbl("crystals"), "value": str(selected["crystals"])},
        {"id": "gems", "icon": "gems", "label": lbl("gems"), "value": str(selected["gems"])},
        {"id": "relics", "icon": "relics", "label": lbl("relics"), "value": str(selected["relics_total"])},
        {"id": "lives", "icon": "lives", "label": lbl("lives"), "value": str(selected["lives"])},
    ]

    progress = {
        "trilogy_part": selected["trilogy_part"],
        "slot_index": selected["slot_index"],
        "level_id": selected["level_id"],
        "previous_progression_index": selected["previous_progression_index"],
        "farthest_progression_index": selected["farthest_progression_index"],
        "percent_complete": selected["percent_complete"],
        "crystals": selected["crystals"],
        "gems": selected["gems"],
        "relics_sapphire": selected["relics_sapphire"],
        "relics_gold": selected["relics_gold"],
        "relics_platinum": selected["relics_platinum"],
        "relics_total": selected["relics_total"],
        "lives": selected["lives"],
        "keys": selected["keys"],
        "story_completed": selected["story_completed"],
        "save_version": selected["save_version"],
    }

    proven = [
        "level_id",
        "previous_progression_index",
        "farthest_progression_index",
        "percent_complete",
        "crystals",
        "gems",
        "relics_gold",
        "relics_total",
        "lives",
    ]
    unproven = [
        "place",
        "chapter",
        "objective",
        "trilogy_part",
        "slot_index",
        "relics_sapphire",
        "relics_platinum",
        "keys",
        "story_completed",
        "save_version",
    ]
    fact_sources = {
        "completion": "percent_complete",
        "crystals": "crystals",
        "gems": "gems",
        "relics": "relics_total",
        "lives": "lives",
    }

    return finish(
        {
            "place": None,
            "chapter": None,
            "objective": None,
            "progress": progress,
            "facts": facts,
            "proven": proven,
            "unproven": unproven,
            "fact_sources": fact_sources,
            "nonmonotonic": {
                "lives": "Extra lives are gained from Wumpa fruit and lost on retries during normal progression."
            },
        },
        selected["path"],
    )
