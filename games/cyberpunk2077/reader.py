"""Cyberpunk 2077 (AppID 1091500): read-only, stdlib reader for metadata.9.json.

Each save slot is a directory under:
  Windows:  %USERPROFILE%/Saved Games/CD Projekt Red/Cyberpunk 2077/<slot>/
  Proton:   compatdata/1091500/pfx/drive_c/users/steamuser/Saved Games/CD Projekt Red/Cyberpunk 2077/<slot>/

Each slot directory contains two relevant files:
  metadata.9.json  — JSON save metadata (readable, human-sized, ~1–8 KB)
  sav.dat          — binary Red Engine save state (requires RDAR tooling, not read here)

Candidate fields found in ``r6/cache/final.redscripts`` (binary proof, offset noted):
  ``saveVersion``   offset 263939  (Int32, schema version integer)
  ``gameVersion``   offset 263951  (string, e.g. "2.01")
  ``playTime``      offset 1784979 (float, cumulative playtime in seconds)
  ``difficulty``    offset 135557  (string enum)
  lifepath values:  ``Nomad`` offset 10685, ``StreetKid`` offset 10706, ``Corpo`` offset 10664
                    (found as ``LifepathNomadVariant``, ``LifepathStreetKidVariant``, ``LifepathCorpoVariant``)

Note: the **exact JSON key names** inside metadata.9.json have NOT been verified
from readable game files; they can only be confirmed by examining an actual save.
All fields are therefore **UNPROVEN** and hidden from the card.

Status: **BLOCKED** (awaiting 3+ sequential playthrough saves).
See proof.md for complete evidence requirements.
"""
from __future__ import annotations
import json
import os
from pathlib import Path

try:
    from ddsaves._common import proton_user, newest, read_bytes
except ImportError:  # pragma: no cover
    proton_user = None

    def newest(paths):
        best = None
        for p in paths:
            if p.is_file() and (best is None or p.stat().st_mtime > best.stat().st_mtime):
                best = p
        return best

    def read_bytes(path):
        return Path(path).read_bytes()

APPID = 1091500
WIN_SUB = "Saved Games/CD Projekt Red/Cyberpunk 2077"
# Save slot dirs contain metadata.9.json
META_GLOB = "*/metadata.9.json"
MAX_BYTES = 64 * 1024  # 64 KiB — metadata only; sav.dat is not read

KNOWN_DIFFICULTIES = frozenset({"Easy", "Normal", "Hard", "VeryHard"})
KNOWN_LIFEPATHS = frozenset({"Nomad", "StreetKid", "Corpo"})


def _candidate_metas() -> list:
    out = []
    up = os.environ.get("USERPROFILE")
    if up:
        base = Path(up) / WIN_SUB
        out.extend(base.glob(META_GLOB))
    if proton_user is not None:
        for pfx in proton_user(APPID):
            out.extend((pfx / WIN_SUB).glob(META_GLOB))
    return [p for p in out if p.is_file() and not p.is_symlink()]


def find(path_or_dir=None):
    if path_or_dir is not None:
        p = Path(path_or_dir)
        if p.is_file() and p.name == "metadata.9.json":
            return p if not p.is_symlink() else None
        if p.is_dir():
            candidates = [q for q in p.rglob("metadata.9.json") if not q.is_symlink()]
            return newest(candidates)
        return None
    return newest(_candidate_metas())


def _empty() -> dict:
    return {
        "place": None, "chapter": None, "objective": None,
        "progress": {}, "facts": [], "proven": [], "unproven": [], "fact_sources": {},
    }


def read(path_or_dir=None) -> dict:
    path = find(path_or_dir)
    if path is None:
        return _empty()
    try:
        if path.is_symlink():
            return _empty()
        if path.stat().st_size > MAX_BYTES:
            return _empty()
        raw = read_bytes(path)
        meta = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return _empty()
    if not isinstance(meta, dict):
        return _empty()

    play_time = meta.get("playTime")
    if isinstance(play_time, (int, float)) and not isinstance(play_time, bool):
        play_time = float(play_time)
    else:
        play_time = None

    save_version = meta.get("saveVersion")
    if not isinstance(save_version, int) or isinstance(save_version, bool):
        save_version = None

    game_version = meta.get("gameVersion")
    if not isinstance(game_version, str):
        game_version = None

    difficulty = meta.get("difficulty")
    if difficulty not in KNOWN_DIFFICULTIES:
        difficulty = None

    life_path = meta.get("lifePath")
    if life_path not in KNOWN_LIFEPATHS:
        life_path = None

    progress = {
        "play_time": play_time,
        "save_version": save_version,
        "game_version": game_version,
        "difficulty": difficulty,
        "life_path": life_path,
    }

    out = _empty()
    out["progress"] = progress
    # All fields are UNPROVEN until 3+ sequential saves demonstrate field meanings.
    out["unproven"] = [k for k, v in progress.items() if v is not None]
    return out


if __name__ == "__main__":
    import sys
    print(json.dumps(read(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=2))
