"""Plague Inc: Evolved (AppID 246620): fail-closed save inspector.

Save location (Windows):
  %USERPROFILE%\\AppData\\LocalLow\\Ndemic Creations\\Plague Inc Evolved\\

The game is Unity-based (Ndemic Creations).  The main game progress is stored
in binary files in the LocalLow application directory above.  The only binary
artifact found on this machine was a Steam Cloud settings file
(OutbreakSettings.data, 47 bytes) containing a single key-value record in a
custom length-prefixed binary format; it is a settings file, not a gameplay
save.  No gameplay save files were found, so the reader returns raw byte
measurements as unproven diagnostics only.

OutbreakSettings.data format (observed, 47 bytes):
  offset 0-2:   header marker bytes (observed: 05 03 01)
  offset 3-6:   LE uint32 record count (observed: 2 = one key + one value)
  per record:   04-byte type prefix (observed: 03 05 04 01)
                LE uint32 string length, then UTF-8 string bytes
  sample key:   "nc_last_mission_xp_bar" (22 bytes)
  sample value: "-1" (2 bytes)
This format is NOT decoded in read(); it is documented here as evidence only.

Status: BLOCKED (awaiting 3+ sequential playthrough saves).
See proof.md for complete evidence requirements.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import math
import os
from pathlib import Path
import stat
import tempfile

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

APPID = 246620
MAX_BYTES = 64 * 1024 * 1024
SAMPLE_BYTES = 200_000
MAX_FILES = 512
_SAVE_SUFFIXES = frozenset((".dat", ".sav", ".bin", ".save"))

SETTINGS_MAGIC = bytes.fromhex("050301")
SETTINGS_RECORD_PREFIX = bytes.fromhex("03050401")


def checked_path(path) -> Path:
    raw = Path(os.fspath(path))
    if ".." in raw.parts:
        raise ValueError("parent traversal")
    candidate = Path(os.path.abspath(raw))
    for part in (candidate, *candidate.parents):
        info = part.lstat()
        if (stat.S_ISLNK(info.st_mode)
                or _is_reparse_link(info)):
            raise ValueError("linked path")
    return candidate


def save_directories() -> list[Path]:
    """Candidate save directories; unverified without an actual installed game."""
    paths = []
    override = os.environ.get("CONTINUE_PLAGUE_INC_SAVES")
    if override:
        paths.append(Path(override))
    local_low = _local_low()
    if local_low:
        paths.append(local_low / "Ndemic Creations/Plague Inc Evolved")
    try:
        from ddsaves._common import proton_user
        for pfx in proton_user(APPID):
            paths.append(pfx / "AppData/LocalLow/Ndemic Creations/Plague Inc Evolved")
    except (ImportError, OSError, ValueError):
        pass
    return list(dict.fromkeys(paths))


def _local_low() -> Path | None:
    profile = os.environ.get("USERPROFILE")
    if profile:
        return Path(profile) / "AppData/LocalLow"
    return None


def candidate_files(directory: Path) -> list[Path]:
    directory = checked_path(directory)
    if not directory.is_dir():
        return []
    count = 0
    candidates = []
    with os.scandir(directory) as entries:
        for entry in entries:
            count += 1
            if count > MAX_FILES:
                raise ValueError("directory entry bound")
            if Path(entry.name).suffix.casefold() not in _SAVE_SUFFIXES:
                continue
            p = checked_path(entry.path)
            info = p.stat()
            if stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_BYTES:
                candidates.append(p)
    return candidates


def snapshot_bytes(path) -> bytes:
    """Copy a regular bounded source before inspecting any payload bytes."""
    source = checked_path(path)
    info = source.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
        raise ValueError("nonregular or oversized save")
    with tempfile.TemporaryDirectory(prefix="continue-plague-") as temporary:
        snapshot = Path(temporary) / "snapshot.bin"
        with source.open("rb") as src, snapshot.open("xb") as dest:
            opened = os.fstat(src.fileno())
            if (not stat.S_ISREG(opened.st_mode)
                    or (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns)
                    != (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)):
                raise ValueError("source changed before copy")
            copied = 0
            while copied < info.st_size:
                block = src.read(min(1024 * 1024, info.st_size - copied))
                if not block:
                    raise ValueError("save truncated during copy")
                copied += len(block)
                dest.write(block)
            after = os.fstat(src.fileno())
            if (copied != info.st_size or after.st_size != info.st_size
                    or after.st_mtime_ns != info.st_mtime_ns):
                raise ValueError("save changed during copy")
        with snapshot.open("rb") as snap:
            return snap.read(info.st_size)


def inspect_bytes(data: bytes) -> dict:
    """Measure raw bytes without claiming to decode save semantics."""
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
        "header_hex": data[:8].hex() if len(data) >= 8 else data.hex(),
        "sample_byte_count": size,
        "sample_entropy": round(entropy, 6),
        "serialization_verified": False,
        "is_settings_format": data[:3] == SETTINGS_MAGIC,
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
            newest = max(paths, key=lambda p: p.stat().st_mtime_ns)
            card["diagnostics"] = inspect_bytes(snapshot_bytes(newest))
    except (OSError, ValueError, TypeError):
        pass
    return card
