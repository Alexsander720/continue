"""TEKKEN 8 (1778820). Read-only container hints for opaque saves.

Status: BLOCKED (awaiting 3+ sequential playthrough saves).
No cipher, authentication scheme, or inner serialization is assumed.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import math
import os
from pathlib import Path
import stat
import re
import sys

try:
    from ddsaves._common import proton_user
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "plugin/py_modules"))
    from ddsaves._common import proton_user


def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

APPID = 1778820
MAX_BYTES = 64 * 1024 * 1024
SAMPLE_BYTES = 200_000
MAX_FILES = 512
GVAS_MAGIC = b"GVAS"


def checked_path(path) -> Path:
    raw = Path(os.fspath(path))
    if ".." in raw.parts:
        raise ValueError("parent traversal")
    candidate = Path(os.path.abspath(raw))
    for part in (*reversed(candidate.parents), candidate):
        info = part.lstat()
        if (stat.S_ISLNK(info.st_mode)
                or _is_reparse_link(info)):
            raise ValueError("linked path")
    return candidate


def save_directories() -> list[Path]:
    """Probe both the observed folder and the engine project fallback."""
    paths = []
    override = os.environ.get("CONTINUE_TEKKEN8_SAVES")
    if override:
        paths.append(Path(override))
    local = os.environ.get("LOCALAPPDATA")
    bases = [Path(local)] if local else []
    try:
        bases.extend(pfx / "AppData/Local" for pfx in proton_user(APPID))
    except (OSError, ValueError):
        pass
    for base in bases:
        for folder in ("TEKKEN 8", "Polaris"):
            paths.append(base / folder / "Saved/SaveGames")
    return list(dict.fromkeys(paths))


def save_family(path):
    name = Path(path).name.casefold().removesuffix(".bak")
    for family in ("global", "avatar_customize_save_data", "customize_save_data_",
                   "ghost_", "replay_game_", "replay_sys", "storage"):
        if re.fullmatch(family + r"[a-z0-9_]+\.sav", name):
            return family.rstrip("_")
    return "other"


def _single_file(info):
    return stat.S_ISREG(info.st_mode) and getattr(info, "st_nlink", 1) <= 1


def candidate_files(directory: Path) -> list[Path]:
    """Scan files and one level of numeric account directories under one budget."""
    directory = checked_path(directory)
    if not directory.is_dir():
        return []
    count = 0
    candidates = []
    pending = [directory]
    while pending:
        folder = pending.pop()
        with os.scandir(checked_path(folder)) as entries:
            for entry in entries:
                count += 1
                if count > MAX_FILES:
                    raise ValueError("directory entry bound")
                account = folder == directory and re.fullmatch(r"[0-9]{1,20}", entry.name)
                if not account and Path(entry.name).suffix.casefold() not in (".sav", ".bak"):
                    continue
                try:
                    p = checked_path(entry.path)
                    info = p.lstat()
                except (ValueError, OSError):
                    continue
                if account and stat.S_ISDIR(info.st_mode):
                    pending.append(p)
                elif not account and _single_file(info) and 0 < info.st_size <= MAX_BYTES:
                    candidates.append(p)
    return candidates


def snapshot_bytes(path) -> bytes:
    """Take one bounded, in-memory copy."""
    source = checked_path(path)
    info = source.lstat()
    if not _single_file(info) or info.st_size > MAX_BYTES:
        raise ValueError("nonregular, linked or oversized save")

    def unchanged(current):
        return (_single_file(current) and
                (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns)
                == (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))

    with source.open("rb") as stream:
        if not unchanged(os.fstat(stream.fileno())):
            raise ValueError("source changed before copy")
        data = stream.read(info.st_size)
        if len(data) != info.st_size or not unchanged(os.fstat(stream.fileno())):
            raise ValueError("save changed during copy")
    return data


def _hint(data, entropy):
    for prefix, label in ((GVAS_MAGIC, "GVAS"), (b"\x1f\x8b", "gzip"),
                          (b"\x28\xb5\x2f\xfd", "zstd"), (b"\x04\x22\x4d\x18", "lz4")):
        if data.startswith(prefix):
            return label
    if (len(data) >= 2 and data[0] & 15 == 8 and data[0] <= 120
            and int.from_bytes(data[:2], "big") % 31 == 0):
        return "zlib"
    if len(data) >= 4096 and len(data) % 16 == 0 and entropy > 7.8:
        return "opaque_aligned"
    return "unknown"


def inspect_bytes(data: bytes) -> dict:
    """Measure raw bytes; GVAS container hint does not establish save semantics."""
    if not isinstance(data, bytes) or len(data) > MAX_BYTES:
        raise ValueError("invalid or oversized payload")
    sample = data[:SAMPLE_BYTES]
    counts = Counter(sample)
    size = len(sample)
    entropy = (-sum((n / size) * math.log2(n / size) for n in counts.values())
               if size else 0.0)
    return {
        "byte_count": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "sample_byte_count": size,
        "sample_entropy": round(entropy, 6),
        "serialization_verified": False,
        "container_hint": _hint(data, entropy),
        "aligned_16": bool(data) and len(data) % 16 == 0,
        "encryption_verified": False,
    }


def read(path_or_dir=None) -> dict:
    card = {
        "place": None, "chapter": None, "objective": None,
        "progress": {}, "facts": [], "proven": [], "unproven": [], "fact_sources": {},
        "status": "blocked", "diagnostics": {},
    }
    try:
        if path_or_dir is None:
            paths = []
            for directory in save_directories():
                try:
                    paths.extend(candidate_files(directory))
                except (OSError, ValueError):
                    continue
        else:
            supplied = checked_path(path_or_dir)
            if supplied.is_dir():
                paths = candidate_files(supplied)
            elif supplied.is_file():
                paths = [supplied]
            else:
                paths = []
        if paths:
            newest = max(paths, key=lambda p: (save_family(p) == "global", p.stat().st_mtime_ns))
            card["diagnostics"] = inspect_bytes(snapshot_bytes(newest))
            card["diagnostics"]["family"] = save_family(newest)
    except (OSError, ValueError, TypeError):
        pass
    return card
