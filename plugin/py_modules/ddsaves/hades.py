"""Hades: bounded SGB1 v16 header only; never decompress the Lua payload.

Public sequential evidence and the constant-location limitation: games/hades/proof.md.
"""
import os
from pathlib import Path
import re
import struct

from ddsaves._common import LANGUAGES, empty, finish, labels, lang, newest, proton_user, table
from ddsaves._engines import _open_regular

APPID = 1145360
MAX_HEADER = 4096
_PROFILE = re.compile(r"Profile[0-9]+\.sav\Z")
_FIELDS = ("runs", "darkness", "heat")


def _unsafe(path):
    p = Path(os.path.abspath(path))
    for part in (p, *p.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return True
        except FileNotFoundError:
            continue
    return False


def _folders():
    homes = ([Path(os.environ["USERPROFILE"])] if os.environ.get("USERPROFILE") else [])
    homes.extend(proton_user(APPID))
    for home in homes:
        base = home / "Saved Games/Hades"
        yield base
        yield base / "Saves"


def find(path_or_dir=None):
    if path_or_dir is not None:
        p = Path(path_or_dir)
        if _unsafe(p):
            return None
        if p.is_file():
            return p if p.suffix == ".sav" else None
        folders = (p, p / "Saves")
    else:
        folders = _folders()
    candidates = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, p in enumerate(folder.iterdir()):
            if count >= 4096:
                raise ValueError("directory entry bound")
            if _PROFILE.fullmatch(p.name) and not _unsafe(p) and p.is_file():
                candidates.append(p)
    return newest(candidates)


def _header(raw):
    if len(raw) < 24 or raw[:4] != b"SGB1" or struct.unpack_from("<I", raw, 8)[0] != 16:
        raise ValueError("unsupported SGB1 header")
    size = struct.unpack_from("<I", raw, 20)[0]
    end = 24 + size
    if not 0 < size <= 256 or len(raw) < end + 14:
        raise ValueError("truncated or oversized header")
    location = raw[24:end].decode("utf-8")
    runs, darkness, heat, god, hell = struct.unpack_from("<IIIBB", raw, end)
    if god not in (0, 1) or hell not in (0, 1):
        raise ValueError("invalid mode flags")
    return location, dict(zip(_FIELDS, (runs, darkness, heat)))


def _empty(reason):
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def read(path_or_dir=None, *, language=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("hades: save not found")
        with _open_regular(path) as descriptor:
            raw = os.read(descriptor, MAX_HEADER)
        location, progress = _header(raw)
        source = table("hades")
        code = lang() if language is None else (language if language in LANGUAGES else "en")
        place = source["locations"].get(location, {}).get(code)
        names = {**labels()["labels"], **source["labels"]}
        facts = [{"id": key, "icon": key, "label": names[key][code], "value": str(progress[key])}
                 for key in _FIELDS]
        out = _empty("")
        out.update(place=place, progress=progress, facts=facts, proven=list(_FIELDS),
                   unproven=["place", "god_mode", "hell_mode"],
                   fact_sources={key: key for key in _FIELDS},
                   field_sources={"place": "/".join(('SGB1', 'header', 'location')), "runs": "SGB1/header/runs",
                                  "darkness": "SGB1/header/active_meta_points",
                                  "heat": "SGB1/header/active_shrine_points"},
                   nonmonotonic={"heat": "active pact setting; changes per run",
                                 "darkness": "active allocated meta points; may decrease when refunded"})
        return finish(out, path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, struct.error):
        return _empty("hades: unreadable header")
