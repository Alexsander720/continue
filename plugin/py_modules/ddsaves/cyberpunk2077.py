"""Cyberpunk 2077: metadata-only, bounded, read-only proven numeric facts.

Never opens sav.dat or returns player/debug strings or unresolved LocKey values.
Sequential evidence: games/cyberpunk2077/proof.md.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

from ddsaves._common import LANGUAGES, empty, finish, lang, newest, proton_user, table
from ddsaves._engines import bounded_read_bytes, parse_json_safe, SaveFormatError

APPID = 1091500
MAX_BYTES = 64 * 1024
SUB = Path("Saved Games/CD Projekt Red/Cyberpunk 2077")
_FIELDS = {"level": "level", "street_cred": "streetCred", "finished_quests": "finishedQuests", "play_seconds": "playTime"}


def _unsafe(path):
    if ".." in Path(path).parts:
        return True
    for part in (path, *path.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return True
        except FileNotFoundError:
            continue
    return False


def _folders():
    if os.environ.get("USERPROFILE"):
        yield Path(os.environ["USERPROFILE"]) / SUB
    yield from (user / SUB for user in proton_user(APPID))


def find(path_or_dir=None):
    if path_or_dir is not None:
        original = Path(path_or_dir)
        if ".." in original.parts:
            return None
        path = Path(os.path.abspath(original))
        if _unsafe(path):
            return None
        if path.is_file():
            return path if path.name == "metadata.9.json" else None
        folders = (path,)
    else:
        folders = _folders()
    candidates = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        direct = folder / "metadata.9.json"
        if not _unsafe(direct) and direct.is_file():
            candidates.append(direct)
        for count, slot in enumerate(folder.iterdir()):
            if count >= 4096:
                raise SaveFormatError("directory entry bound")
            if _unsafe(slot) or not slot.is_dir():
                continue
            candidate = slot / "metadata.9.json"
            if not _unsafe(candidate) and candidate.is_file():
                candidates.append(candidate)
    return newest(candidates)


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 2**63 - 1:
        raise SaveFormatError("invalid numeric metadata")
    return int(value)


def _empty(reason):
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def read(path_or_dir=None, *, language=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("cyberpunk2077: metadata not found")
        root = parse_json_safe(bounded_read_bytes(path, max_bytes=MAX_BYTES), max_bytes=MAX_BYTES)
        if not isinstance(root, dict) or not isinstance(root.get("Data"), dict):
            raise SaveFormatError("unexpected metadata root")
        md = root["Data"].get("metadata")
        if not isinstance(md, dict):
            raise SaveFormatError("unexpected metadata schema")
        progress = {}
        for key, name in _FIELDS.items():
            if name not in md:
                continue
            if key == "finished_quests":
                if not isinstance(md[name], str):
                    raise SaveFormatError("invalid quest tokens")
                progress[key] = len(md[name].split())
            else:
                progress[key] = _number(md[name])
        source = table("_labels")["labels"]
        code = lang() if language is None else (language if language in LANGUAGES else "en")
        facts = []
        for key, number in progress.items():
            value = str(number)
            if key == "play_seconds":
                h, rest = divmod(number, 3600)
                m, s = divmod(rest, 60)
                value = f"{h}:{m:02}:{s:02}"
            facts.append({"id": key, "icon": key, "label": source[key][code], "value": value})
        hidden = []
        if md.get("lifePath") in ("Nomad", "StreetKid", "Corporate", "Corpo"):
            hidden.append("life_path")
        if md.get("difficulty") in ("Story", "Easy", "Normal", "Hard", "VeryHard"):
            hidden.append("difficulty")
        out = _empty("")
        out.update(progress=progress, facts=facts, proven=list(progress), unproven=hidden,
                   fact_sources={key: key for key in progress},
                   field_sources={key: "Data/metadata/" + _FIELDS[key] for key in progress})
        if not progress:
            return _empty("cyberpunk2077: no supported metadata")
        if "play_seconds" in progress:
            out["play_seconds"] = progress["play_seconds"]
        return finish(out, path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return _empty("cyberpunk2077: unreadable metadata")
