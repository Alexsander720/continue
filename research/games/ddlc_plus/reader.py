"""Conservative DDLC+ container diagnostics; no progress field is proven.

Only snapshot copies are inspected. This does not deserialize BinaryFormatter
objects, execute game code, decode encrypted assets, or infer story progress.
"""
from __future__ import annotations

import math
import os
import stat
import struct
import tempfile
import sys
import zlib
from collections import Counter
from pathlib import Path

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

try:
    from ddsaves._common import deck_home, proton_user
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "plugin/py_modules"))
    from ddsaves._common import deck_home, proton_user

APPID = 1388880
MAX_BYTES = 64 * 1024 * 1024
SAVE_SUBDIR = Path("Team Salvato") / "Doki Doki Literature Club Plus"
SAVE_NAMES = (
    "save_lifecycle.sav", "save_persistent.sav", "save_launcher.sav",
    "save_lifecycle_launcher.sav", "save_text.sav",
    *("save_" + str(slot) + ".sav" for slot in range(54)),
)
_NRBF_TAIL = struct.pack("<iii", -1, 1, 0)


def guarded_path(path) -> Path:
    """Reject symlinks and every Windows reparse point, including ancestors."""
    raw = Path(path)
    if ".." in raw.parts:
        raise OSError("parent traversal is unsupported")
    candidate = Path(os.path.abspath(raw))
    for part in (candidate, *candidate.parents):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or _is_reparse_link(info):
            raise OSError("linked input is unsupported")
    return candidate


def bounded_bytes(path) -> bytes:
    candidate = guarded_path(path)
    info = candidate.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
        raise ValueError("input is not a bounded regular file")
    identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
    with candidate.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        before = (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns)
        if before != identity or not stat.S_ISREG(opened.st_mode):
            raise ValueError("input changed before snapshot")
        result = stream.read(info.st_size)
        closed = os.fstat(stream.fileno())
        after = (closed.st_dev, closed.st_ino, closed.st_size, closed.st_mtime_ns)
        if after != identity or len(result) != info.st_size:
            raise ValueError("input changed during snapshot")
    return result


def snapshot(path) -> bytes:
    """Copy bounded bytes before interpreting any save structure."""
    raw = bounded_bytes(path)
    with tempfile.TemporaryDirectory(prefix="continue-ddlc-plus-") as temporary:
        copied = Path(temporary) / "snapshot.sav"
        with copied.open("xb") as stream:
            stream.write(raw)
        return bounded_bytes(copied)


def entropy(raw: bytes) -> float:
    sample = raw[:204800]
    if not sample:
        return 0.0
    return -sum((count / len(sample)) * math.log2(count / len(sample))
                for count in Counter(sample).values())


def unpack_container(raw: bytes) -> tuple[str, bytes]:
    if len(raw) > MAX_BYTES:
        raise ValueError("input exceeds the size limit")
    if raw.startswith(bytes((31, 139))):
        # Bound each decompressor call before allocation. No unlimited flush,
        # MAX+1 output, or object deserialization. Truncated streams fail closed.
        remaining = raw
        chunks = []
        used = 0
        members = 0
        while remaining:
            members += 1
            if members > 128 or used >= MAX_BYTES:
                raise ValueError("gzip member or expansion limit exceeded")
            decoder = zlib.decompressobj(31)
            chunk = decoder.decompress(remaining, MAX_BYTES - used)
            if not decoder.eof:
                raise ValueError("truncated or oversized expanded input")
            chunks.append(chunk)
            used += len(chunk)
            remaining = decoder.unused_data.lstrip(bytes((0,)))
        return "gzip_nrbf", b"".join(chunks)
    return "nrbf", raw


def inspect_container(raw: bytes) -> dict:
    container, payload = unpack_container(raw)
    if (len(payload) < 18 or payload[0] != 0 or
            struct.unpack_from("<i", payload, 1)[0] <= 0 or
            payload[5:17] != _NRBF_TAIL):
        raise ValueError("unsupported save container")
    # An NRBF header does not validate the remaining object graph. Record only
    # its envelope; never scan the payload for plausible progress counters.
    return {"container": container, "stored_bytes": len(raw),
            "expanded_bytes": len(payload),
            "prefix_entropy_bits_per_byte": round(entropy(raw), 6)}


def candidate_directories() -> list[Path]:
    directories = []
    explicit = os.environ.get("CONTINUE_DDLC_PLUS_SAVE_DIR")
    if explicit:
        directories.append(Path(explicit))
    profile = os.environ.get("USERPROFILE")
    if profile:
        directories.append(Path(profile) / "AppData/LocalLow" / SAVE_SUBDIR)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        directories.append(Path(local).parent / "LocalLow" / SAVE_SUBDIR)
    directories.extend(user / "AppData/LocalLow" / SAVE_SUBDIR
                       for user in proton_user(APPID))
    # A conventional native Linux fallback; no native shipped build was tested.
    directories.append(deck_home() / ".config/unity3d" / SAVE_SUBDIR)
    return directories


def discover(path_or_dir=None) -> Path | None:
    directories = [Path(path_or_dir)] if path_or_dir is not None else candidate_directories()
    candidates = []
    for directory in directories:
        try:
            root = guarded_path(directory)
            if root.is_file():
                if path_or_dir is not None:
                    return root
                continue
            for name in SAVE_NAMES:
                try:
                    candidate = guarded_path(root / name)
                    if candidate.is_file() and candidate.stat().st_size <= MAX_BYTES:
                        candidates.append(candidate)
                except (OSError, ValueError):
                    continue
        except (OSError, ValueError):
            continue
    # Explicit files still report corruption through read(); directory discovery
    # chooses the newest readable envelope, never a corrupt shadowing sibling.
    eligible = []
    for candidate in candidates:
        try:
            eligible.append((candidate.stat().st_mtime_ns, str(candidate), candidate))
        except OSError:
            continue
    for _, _, candidate in sorted(eligible, reverse=True):
        try:
            inspect_container(snapshot(candidate))
            return candidate
        except (OSError, ValueError, EOFError, OverflowError, zlib.error):
            continue
    return None


def read(path_or_dir=None) -> dict:
    out = {"place": None, "chapter": None, "objective": None, "progress": {},
           "facts": [], "proven": [], "unproven": [], "fact_sources": {},
           "status": "blocked", "reason": "awaiting_sequential_saves_and_name_tables"}
    try:
        source = discover(path_or_dir)
        if source is None:
            out["reason"] = "save_not_found"
            return out
        out["diagnostics"] = inspect_container(snapshot(source))
    except (OSError, ValueError, EOFError, OverflowError, TypeError, RecursionError, zlib.error):
        out["reason"] = "unsupported_or_corrupt_save"
    return out
