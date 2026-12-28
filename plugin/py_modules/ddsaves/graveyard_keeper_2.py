"""Graveyard Keeper 2 (4358690): read-only save reader exported from games/graveyard_keeper_2/.

Reads the ``<slot>.info`` JSON sidecar (day, saveDateTime, graveyardQuality, churchQuality)
plus the typed ``happiness`` float variable from the sibling ``<slot>.dat`` binary.
Only proven fields from games/graveyard_keeper_2/proof.md (8 stages) are exposed;
``villageRep``, ``townCitizens``, and the ``/20`` cap stay hidden.
"""
from __future__ import annotations

import json
import math
import os
import struct
from datetime import datetime
from pathlib import Path

from ddsaves._common import (
    empty, fact, finish, is_unsafe_path, proton_user, ranked_saves, read_bytes, read_candidates,
)

from ddsaves._engines import parse_json_safe

APPID = 4358690
SUB = Path("AppData/LocalLow/Lazy Bear Games/Graveyard Keeper 2")
INFO_GLOB = "*.info"
TIME_FORMAT = "%m/%d/%Y %I:%M:%S %p"
DAT_MAX_BYTES = 64 * 1024 * 1024

_LABELS_RU = {
    "day": "День",
    "graveyard_quality": "Кладбище",
    "church_quality": "Церковь",
    "happiness": "Счастье",
}

_NONMONOTONIC = {
    "graveyard_quality": (
        "sum of the current graves' quality; falls when graves decay, "
        "are reworked or removed (28 -> 23 observed across stages 4 -> 5)"
    ),
    "church_quality": (
        "current church state, recomputed by the game; fell 36 -> 29 "
        "within one session (stages 6 -> 7)"
    ),
    "happiness": (
        "town happiness is a spendable resource; "
        "3 -> 0 observed between stages 3 and 4"
    ),
}


def _utf16(text: str) -> bytes:
    return text.encode("utf-16-le")


def _dat_variable(dat_path: Path, name: str):
    """Return float value of ``{type: <name>, value: <f32>}`` in sibling .dat, or None."""
    try:
        if dat_path.is_symlink() or not dat_path.is_file() or dat_path.stat().st_size > DAT_MAX_BYTES:
            return None
        blob = read_bytes(dat_path)
    except (OSError, ValueError):
        return None
    needle = struct.pack("<I", len(name)) + _utf16(name) + b"\x1f\x01\x05\x00\x00\x00" + _utf16("value")
    values = set()
    start = 0
    while True:
        at = blob.find(needle, start)
        if at < 0:
            break
        start = at + len(needle)
        if start + 4 <= len(blob):
            values.add(struct.unpack_from("<f", blob, start)[0])
    if len(values) != 1:
        return None
    value = values.pop()
    return value if math.isfinite(value) else None


def _candidate_dirs() -> list[Path]:
    out: list[Path] = []
    if os.environ.get("USERPROFILE"):
        out.append(Path(os.environ["USERPROFILE"]) / SUB)
    out.extend(user / SUB for user in proton_user(APPID))
    return out


def _info_paths(folder):
    """Bound root and nested discovery, including files in both in one ranking."""
    pending, entries = [(folder, 0)], 0
    while pending:
        base, depth = pending.pop()
        if depth > 32 or is_unsafe_path(base) or not base.is_dir():
            continue
        with os.scandir(base) as children:
            for child in children:
                entries += 1
                if entries > 4096:
                    raise ValueError("too many save directory entries")
                path = Path(child.path)
                if is_unsafe_path(path):
                    continue
                if child.is_dir(follow_symlinks=False):
                    pending.append((path, depth + 1))
                elif child.is_file(follow_symlinks=False) and path.match(INFO_GLOB):
                    yield path


def _candidates(path_or_dir=None):
    if path_or_dir is not None:
        path = Path(path_or_dir)
        if is_unsafe_path(path):
            return []
        if path.is_file():
            return [path]
        folders = [path]
    else:
        folders = _candidate_dirs()
    ranked = []
    for path in ranked_saves(p for folder in folders for p in _info_paths(folder)):
        try:
            info = parse_json_safe(read_bytes(path))
            if not isinstance(info, dict) or type(info.get("day")) is not int or not 0 <= info["day"] <= 2**31 - 1:
                continue
            modified = path.stat().st_mtime
            saved = _parse_time(info.get("saveDateTime"))
            ranked.append((saved if saved is not None else modified, modified, path))
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            continue
    ranked.sort(key=lambda row: row[:2], reverse=True)
    return [path for _, _, path in ranked]


def find(path_or_dir=None):
    return next(iter(_candidates(path_or_dir)), None)


def _parse_time(text):
    try:
        parsed = datetime.strptime(str(text), TIME_FORMAT)
        return parsed.timestamp() if 1970 <= parsed.year <= 2100 else None
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _read_one(path_or_dir=None) -> dict:
    path = find(path_or_dir)
    if path is None or path.is_symlink() or not path.is_file():
        return empty("Graveyard Keeper 2: save file not found")
    try:
        info = parse_json_safe(read_bytes(path))
    except (OSError, ValueError, UnicodeDecodeError, OverflowError, RecursionError):
        return empty("Graveyard Keeper 2: unreadable save sidecar")
    if not isinstance(info, dict):
        return empty("Graveyard Keeper 2: unexpected sidecar structure")
    day = info.get("day")
    if type(day) is not int or not 0 <= day <= 2**31 - 1:
        return empty("Graveyard Keeper 2: missing integer day")

    saved_at = _parse_time(info.get("saveDateTime"))
    happiness = _dat_variable(path.with_suffix(".dat"), "happiness")
    if happiness is not None and happiness == int(happiness):
        happiness = int(happiness)

    progress = {
        "happiness": happiness,
        "day": day,
        "saved_at": saved_at,
        "is_autosave": info.get("isAutoSave") is True,
        "game_save_version": info.get("gameSaveVersion"),
        "graveyard_quality": info.get("graveyardQuality"),
        "church_quality": info.get("churchQuality"),
        "village_rep": info.get("villageRep"),
        "town_citizens": info.get("townCitizens"),
    }

    facts = [fact("day", _LABELS_RU["day"], day, id="day")]
    fact_sources = {"day": "day"}
    proven = ["day", "saved_at"]
    unproven = ["village_rep", "town_citizens", "is_autosave", "game_save_version"]

    for field in ("graveyard_quality", "church_quality", "happiness"):
        value = progress[field]
        if isinstance(value, int) and not isinstance(value, bool):
            facts.append(fact(field, _LABELS_RU[field], value, id=field))
            fact_sources[field] = field
            proven.append(field)
        else:
            unproven.append(field)

    out = empty()
    out.update({
        "progress": progress,
        "facts": facts,
        "proven": proven,
        "unproven": unproven,
        "fact_sources": fact_sources,
        "nonmonotonic": dict(_NONMONOTONIC),
    })
    finish(out, path)
    if saved_at is not None:
        out["observed_at"] = saved_at
    return out


def read(path_or_dir=None) -> dict:
    return read_candidates(_candidates, _read_one, path_or_dir)
