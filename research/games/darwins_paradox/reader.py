"""Bounded DarwinParadox save inspection; gameplay serialization remains unverified.

Only copied bytes are inspected. Awaiting 3+ sequential playthrough saves. No gameplay fields or display names are guessed.
Diagnostics are technical evidence, never card display fields.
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

APPID = 2989180
MAX_BYTES = 64 * 1024 * 1024
SAMPLE_BYTES = 200_000
MAX_FILES = 512


def checked_path(path) -> Path:
    """Check lexical ancestors before resolution so links cannot disappear."""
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
    """Candidate locations only; this build's actual save root is not proven."""
    paths = []
    explicit = os.environ.get("CONTINUE_DARWINS_PARADOX_SAVE_DIR")
    if explicit:
        paths.append(Path(explicit))
    profile = os.environ.get("USERPROFILE")
    if profile:
        paths.append(Path(profile) / "Saved Games/DarwinParadox/Saved/SaveGames")
    local = os.environ.get("LOCALAPPDATA")
    if local:
        paths.append(Path(local) / "DarwinParadox/Saved/SaveGames")
    try:
        from ddsaves._common import proton_user, documents_dirs
        for profile in proton_user(APPID):
            paths.append(profile / "AppData/Local/DarwinParadox/Saved/SaveGames")
            paths.append(profile / "Saved Games/DarwinParadox/Saved/SaveGames")
        paths.extend(p / "DarwinParadox/Saved/SaveGames" for p in documents_dirs())
    except (ImportError, OSError, ValueError):
        pass
    return list(dict.fromkeys(paths))


def candidate_files(directory: Path) -> list[Path]:
    directory = checked_path(directory)
    if not directory.is_dir():
        return []
    candidates = []
    roots = [directory]
    local = directory / "LocalOnly"
    if local.exists():
        local = checked_path(local)
        if local.is_dir():
            roots.append(local)
    count = 0
    for root in roots:
        with os.scandir(root) as entries:
            for entry in entries:
                count += 1
                if count > MAX_FILES:
                    raise ValueError("directory entry bound")
                if Path(entry.name).suffix.casefold() not in (".sav", ".bak", ".bin"):
                    continue
                p = checked_path(entry.path)
                info = p.stat()
                if stat.S_ISREG(info.st_mode) and info.st_size <= MAX_BYTES:
                    candidates.append(p)
    return candidates


def snapshot_bytes(path) -> bytes:
    """Copy a regular bounded source before inspecting any payload bytes."""
    source = checked_path(path)
    info = source.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
        raise ValueError("nonregular or oversized save")
    with tempfile.TemporaryDirectory(prefix="continue-darwins_paradox-") as temporary:
        snapshot = Path(temporary) / "snapshot.bin"
        checked_path(source)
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
        with snapshot.open("rb") as copied_snapshot:
            return copied_snapshot.read(info.st_size)


def inspect_bytes(data: bytes) -> dict:
    """Describe opaque bytes without treating a generic header as a save schema."""
    if not isinstance(data, bytes) or len(data) > MAX_BYTES:
        raise ValueError("invalid or oversized payload")
    sample = data[:SAMPLE_BYTES]
    counts = Counter(sample)
    size = len(sample)
    entropy = -sum((n / size) * math.log2(n / size) for n in counts.values()) if size else 0.0
    return {"byte_count": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "sample_byte_count": size, "sample_entropy": entropy,
            "serialization_verified": False,
            "container_hint": "GVAS" if data.startswith(b"GVAS") else "unknown"}


def read(path_or_dir=None) -> dict:
    card = {"place": None, "chapter": None, "objective": None, "progress": {},
            "facts": [], "proven": [], "unproven": [], "fact_sources": {},
            "status": "blocked", "diagnostics": {}}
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
            paths = candidate_files(supplied) if supplied.is_dir() else [supplied]
        if paths:
            newest = max(paths, key=lambda p: p.stat().st_mtime_ns)
            card["diagnostics"] = inspect_bytes(snapshot_bytes(newest))
    except (OSError, ValueError, TypeError):
        pass
    return card
