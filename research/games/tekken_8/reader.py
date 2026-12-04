"""TEKKEN 8 (AppID 1778820): fail-closed GVAS save inspector.

Internal UE5 project name: Polaris.

Save location (Windows):
  %USERPROFILE%\\AppData\\Local\\Polaris\\Saved\\SaveGames\\

Save location (Proton):
  compatdata/1778820/pfx/drive_c/users/steamuser/AppData/Local/
    Polaris/Saved/SaveGames/

TEKKEN 8 uses Unreal Engine 5; save files are UE SaveGame objects serialised
in the GVAS format.  The GVAS magic is the four-byte ASCII string ``GVAS``
(0x47 0x56 0x41 0x53).  No .sav files were found on this machine; the
SaveGames directory did not exist under any probed profile path.

The reader detects the GVAS magic as a container hint but does NOT parse
any GVAS property tree, claim any gameplay field, or report any value as
proven.  Serialization is explicitly marked unverified.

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
    for part in (candidate, *candidate.parents):
        info = part.lstat()
        if (stat.S_ISLNK(info.st_mode)
                or _is_reparse_link(info)):
            raise ValueError("linked path")
    return candidate


def save_directories() -> list[Path]:
    """Candidate save directories; none have been verified on this machine."""
    paths = []
    override = os.environ.get("CONTINUE_TEKKEN8_SAVES")
    if override:
        paths.append(Path(override))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        paths.append(Path(local) / "Polaris/Saved/SaveGames")
    try:
        from ddsaves._common import proton_user
        for pfx in proton_user(APPID):
            paths.append(pfx / "AppData/Local/Polaris/Saved/SaveGames")
    except (ImportError, OSError, ValueError):
        pass
    return list(dict.fromkeys(paths))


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
            if Path(entry.name).suffix.casefold() not in (".sav", ".bak"):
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
    with tempfile.TemporaryDirectory(prefix="continue-tekken8-") as temporary:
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
        "container_hint": "GVAS" if data[:4] == GVAS_MAGIC else "unknown",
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
