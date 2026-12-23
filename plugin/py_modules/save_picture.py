"""The picture a game keeps next to its own save, shown on the card as «save screenshot».

Some games write a screenshot of the spot together with every save (Adventure Creator games such as Fran Bow,
Cyberpunk 2077). When such a game has no text for «where am I», that picture is the best answer to it.

A reader may name the file in `save_picture`; nothing it says is trusted. The picture must sit in the save's own
folder, be written together with that save, be a plain JPEG, PNG or WebP file (checked by its first bytes) and have
a sane size. It is copied into the plugin's media cache, because the page can only load files from there; the
game's folder is never written to.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Optional

from ddsaves._common import is_unsafe_path
from ddsaves._engines import bounded_read_bytes

MAX_BYTES = 8 * 1024 * 1024
SAME_SAVE_SECONDS = 300   # both files are written by one save; an older picture shows some other place
SUFFIXES = {".jpg": ".jpg", ".jpeg": ".jpg", ".png": ".png", ".webp": ".webp"}


def _kind(head: bytes) -> Optional[str]:
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    return ".webp" if head[:4] == b"RIFF" and head[8:12] == b"WEBP" else None


def _drop(media: Path, appid: int, keep: str = "") -> None:
    for ext in set(SUFFIXES.values()):
        name = f"{appid}_save{ext}"
        if name != keep:
            try:
                (media / name).unlink()
            except OSError:
                pass


def _copy(src: Path, info: os.stat_result, ext: str, target: Path) -> None:
    raw = bounded_read_bytes(src, max_bytes=MAX_BYTES)
    if len(raw) != info.st_size or _kind(raw[:16]) != ext:
        raise ValueError("not a finished picture")   # also when the game is writing it right now: next time
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, part = tempfile.mkstemp(prefix=target.stem + ".", suffix=".part", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(raw)
        os.utime(part, ns=(info.st_mtime_ns, info.st_mtime_ns))
        os.chmod(part, 0o644)
        os.replace(part, target)
    except BaseException:
        try:
            os.unlink(part)
        except OSError:
            pass
        raise


def publish(picture, source_path, appid, data) -> Optional[str]:
    """Copy the save's picture into the media cache; return its address relative to `data`, or None."""
    try:
        appid, media = int(appid), Path(data) / "media"
    except (TypeError, ValueError):
        return None
    try:
        if not picture or not source_path:
            raise ValueError("no picture")
        src, save = Path(picture), Path(source_path)
        ext = SUFFIXES.get(src.suffix.lower())
        if ext is None or not src.is_absolute() or src.parent != save.parent or is_unsafe_path(src):
            raise ValueError("not a picture of this save")
        info = src.stat()
        if not src.is_file() or not 0 < info.st_size <= MAX_BYTES:
            raise ValueError("not a picture file")
        if abs(info.st_mtime - save.stat().st_mtime) > SAME_SAVE_SECONDS:
            raise ValueError("picture of another save")
        target = media / f"{appid}_save{ext}"
        try:
            have = target.stat()
            fresh = (have.st_size, have.st_mtime_ns // 10 ** 9) == (info.st_size, info.st_mtime_ns // 10 ** 9)
        except OSError:
            fresh = False
        if not fresh:
            _copy(src, info, ext, target)
        _drop(media, appid, keep=target.name)
        # A new save replaces the picture under the same name, so the version belongs to the address.
        return f"media/{target.name}?v={info.st_mtime_ns // 10 ** 6}"
    except (OSError, ValueError, TypeError):
        _drop(media, appid)   # never leave the picture of a save that is gone
        return None
