"""Life is Strange: Reunion (2624870, codename Iris) Unreal GVAS slot blueprint.

Matches Deck Nine's Documents/My Games/LifeisStrangeReunion/Steam/Saved/SaveSlot_N.sav layout
(established via Steam Cloud remotecache.vdf root=2 and Iris-Win64-Shipping.exe).
Ignores Preferences.sav. Proven facts remain empty until 3+ sequential slot saves exist.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import struct
from ddsaves._common import documents_dirs, proton_user
from ddsaves._engines import SaveFormatError, bounded_read_bytes

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

APPID = 2624870
MAX_BYTES = 16 * 1024 * 1024
_SLOT = re.compile(r"SaveSlot_[0-9]+\.sav\Z", re.IGNORECASE)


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
        "unproven": ["gvas_version", "save_class"],
        "fact_sources": {},
    }


def find(path_or_dir=None) -> Path | None:
    if path_or_dir is not None:
        raw = Path(path_or_dir)
        if _unsafe(raw):
            return None
        p = Path(os.path.abspath(raw))
        if p.is_file():
            return p if _SLOT.fullmatch(p.name) else None
        folders = [p]
    else:
        folders = [d / "My Games/LifeisStrangeReunion/Steam/Saved" for d in documents_dirs()]
        folders.extend(u / "Documents/My Games/LifeisStrangeReunion/Steam/Saved" for u in proton_user(APPID))
    cands = []
    for folder in folders:
        if not _unsafe(folder) and folder.is_dir():
            for f in folder.iterdir():
                if _SLOT.fullmatch(f.name) and not _unsafe(f) and f.is_file():
                    cands.append(f)
    eligible = []
    for path in cands:
        try:
            eligible.append((path.stat().st_mtime_ns, str(path), path))
        except OSError:
            continue
    for _, _, path in sorted(eligible, reverse=True):
        try:
            _header(path)
            return path
        except (OSError, ValueError, struct.error):
            continue
    return None


def _header(path) -> dict:
    raw = bounded_read_bytes(path, max_bytes=MAX_BYTES)
    if len(raw) < 32 or raw[:4] != b"GVAS":
        raise SaveFormatError("not a GVAS save")
    gvas_ver, pkg_ver = struct.unpack_from("<II", raw, 4)
    return {"gvas_version": gvas_ver, "package_version": pkg_ver, "slot_bytes": len(raw)}


def read(path_or_dir=None, *, language=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty()
        out = _empty()
        out["progress"] = _header(path)
        return out
    except (OSError, ValueError, TypeError, struct.error):
        return _empty()
