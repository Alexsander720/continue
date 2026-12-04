"""Diagnostic blueprint for Remastered; no legacy save schema is assumed.

Explicit input is copied before inspection. Encrypted data is never decrypted.
"""
from __future__ import annotations

import collections
import math
import os
from pathlib import Path, PureWindowsPath
import stat
import tempfile

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

APPID = 3884860
MAX_BYTES = 64 * 1024 * 1024
MAX_CANDIDATES = 1024
SAVE_ENV = "CONTINUE_WOLF_AMONG_US_SAVE"
ENCRYPTED = (b"\x1bLEn", b"ECTT", b"eCTT")


def guarded_path(path):
    """Reject links/junctions at every existing ancestor before following them."""
    raw = os.fspath(path)
    if ".." in Path(raw).parts or ".." in PureWindowsPath(raw).parts:
        raise ValueError("parent_path_component")
    target = Path(os.path.abspath(raw))
    for component in (target, *target.parents):
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or _is_reparse_link(info):
            raise ValueError("linked_path")
    return target


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def read_bounded(path):
    target = guarded_path(path)
    info = target.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("not_regular_file")
    if info.st_size > MAX_BYTES:
        raise ValueError("file_size_limit")
    with target.open("rb") as stream:
        if _identity(os.fstat(stream.fileno())) != _identity(info):
            raise ValueError("source_changed")
        data = stream.read(info.st_size)
        if len(data) != info.st_size or _identity(os.fstat(stream.fileno())) != _identity(info):
            raise ValueError("source_changed")
    return data


def entropy(data):
    sample = data[:204800]
    if not sample:
        return 0.0
    return -sum((count / len(sample)) * math.log2(count / len(sample))
                for count in collections.Counter(sample).values())


def _common():
    # Contribution tools expose this package. Standalone use can set
    # PYTHONPATH=plugin/py_modules; no private path is embedded here.
    try:
        from ddsaves import _common as helpers
    except ImportError:
        return None
    return helpers


def candidate_directories():
    """Candidate roots only; exact Remastered save subfolder is unknown."""
    home = Path.home()
    helpers = _common()
    docs = [home / "Documents"]
    prefixes = []
    if helpers is not None:
        docs = list(helpers.documents_dirs()) + docs
        prefixes = list(helpers.proton_user(APPID))
        prefixes += [library / "steamapps" / "compatdata" / str(APPID)
                     / "pfx" / "drive_c" / "users" / "steamuser"
                     for library in helpers.steam_libraries()]
    bases = docs + [home / "Saved Games", home / "AppData" / "Local",
                   home / "AppData" / "Roaming"]
    for name in ("LOCALAPPDATA", "APPDATA"):
        if os.environ.get(name):
            bases.append(Path(os.environ[name]))
    for prefix in prefixes:
        bases += [prefix / "Documents", prefix / "My Documents",
                  prefix / "Saved Games", prefix / "AppData" / "Local",
                  prefix / "AppData" / "Roaming"]
    seen = set()
    for base in bases:
        telltale = base / "Telltale Games"
        if str(telltale) in seen:
            continue
        seen.add(str(telltale))
        try:
            guarded_path(telltale)
            if not telltale.is_dir():
                continue
            with os.scandir(telltale) as children:
                for index, child in enumerate(children):
                    if index >= MAX_CANDIDATES:
                        break
                    if "wolf" in child.name.lower() or "fable" in child.name.lower():
                        candidate = guarded_path(child.path)
                        if candidate.is_dir():
                            yield candidate
        except (OSError, ValueError):
            continue


def candidate_files(directory):
    directory = guarded_path(directory)
    with os.scandir(directory) as children:
        for index, child in enumerate(children):
            if index >= MAX_CANDIDATES:
                break
            if Path(child.name).suffix.lower() not in (".save", ".prop"):
                continue
            candidate = guarded_path(child.path)
            if candidate.is_file():
                yield candidate


def _input(path_or_dir):
    explicit = path_or_dir if path_or_dir is not None else os.environ.get(SAVE_ENV)
    if explicit is not None:
        candidate = guarded_path(explicit)
        if candidate.is_file():
            return candidate
        folders = [candidate]
    else:
        folders = candidate_directories()
    candidates = []
    for folder in folders:
        candidates.extend(candidate_files(folder))
        if len(candidates) > MAX_CANDIDATES:
            raise ValueError("candidate_limit")
    return max(candidates, key=lambda item: item.stat().st_mtime_ns, default=None)


def _inspect_copy(source):
    source = guarded_path(source)
    info = source.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
        raise ValueError("invalid_source_size_or_type")
    with tempfile.TemporaryDirectory(prefix="continue-wolf-") as temp:
        target = Path(temp) / "stage.bin"
        with source.open("rb") as original, target.open("xb") as copied:
            if _identity(os.fstat(original.fileno())) != _identity(info):
                raise ValueError("source_changed")
            remaining = info.st_size
            while remaining:
                block = original.read(min(1024 * 1024, remaining))
                if not block:
                    raise ValueError("source_changed")
                copied.write(block)
                remaining -= len(block)
            if _identity(os.fstat(original.fileno())) != _identity(info):
                raise ValueError("source_changed")
        if _identity(guarded_path(source).stat()) != _identity(info):
            raise ValueError("source_changed")
        data = read_bounded(target)
    diagnostic = {"size_bytes": len(data), "prefix_hex": data[:4].hex(),
                  "entropy_first_200k": round(entropy(data), 6)}
    if any(data.startswith(marker) for marker in ENCRYPTED):
        return "blocked_encrypted", diagnostic
    return "blocked_unverified_save_format", diagnostic


def read(path_or_dir=None):
    card = {"place": None, "chapter": None, "objective": None, "progress": {},
            "facts": [], "proven": [], "unproven": [], "fact_sources": {},
            "status": "blocked", "reason": "missing_sequential_save_stages"}
    try:
        source = _input(path_or_dir)
        if source is not None:
            card["reason"], card["diagnostics"] = _inspect_copy(source)
    except (OSError, ValueError, TypeError, RuntimeError, OverflowError):
        card["reason"] = "unreadable_or_unsafe_input"
    return card
