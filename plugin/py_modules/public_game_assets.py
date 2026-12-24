"""The pictures of the games: assets/game_icons of the package and its copy in the data folder.

manifest.json of the pack names the picture of every fact: {appid: {id of the fact: "<appid>/<file>"}}. Decky and the local server
of the PC give the interface files of the data folder only, so the pack is copied there.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import time

from ddsaves._common import _is_link_or_reparse

MAX_FILE_BYTES = 2 * 1024 * 1024
_renewed = set()
_PATH = re.compile(r"([1-9][0-9]{0,9})/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\.(?:png|svg|jpg|jpeg|webp)")


def without_links(path, root) -> bool:
    """`path` lies inside `root`, and no part of it below or at `root` is a link. A cloud placeholder of OneDrive is not a link."""
    root, path = Path(root).absolute(), Path(path).absolute()
    below = [part for part in (path, *path.parents) if part == root or root in part.parents]
    return bool(below) and not any(map(_is_link_or_reparse, below))


def picture_path(relative, appid) -> str | None:
    """The path from a manifest when it is a picture in the folder of this game."""
    match = _PATH.fullmatch(relative) if isinstance(relative, str) else None
    return relative if match and match[1] == str(appid) else None


def packed_pictures(pack) -> dict:
    """The manifest of the pack: {appid: {id of the fact: path}}, only with pictures that are there."""
    pack = Path(pack)
    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    there = {appid: {key: path for key, path in rows.items() if picture_path(path, appid) and (pack / path).is_file()}
             for appid, rows in manifest.items()}
    return {appid: rows for appid, rows in there.items() if rows}


def _write(path: Path, raw: bytes):
    """A reader never sees half of a file. Windows may refuse for a moment while an antivirus looks at it."""
    part = path.with_name(path.name + ".part")
    part.write_bytes(raw)
    for attempt in range(8):
        try:
            return os.replace(part, path)
        except PermissionError:
            if attempt == 7:
                part.unlink(missing_ok=True)
                raise
            time.sleep(0.015 * (attempt + 1))


def renew(source: Path, copy: Path, root) -> bool:
    """Bring the copy in the data folder `root` to what the package has; True when it had to be written."""
    raw = source.read_bytes()
    if len(raw) > MAX_FILE_BYTES or not without_links(copy, root):
        raise OSError(f"not copied: {copy.name}")
    if copy.is_file() and copy.read_bytes() == raw:
        return False
    copy.parent.mkdir(parents=True, exist_ok=True)
    _write(copy, raw)
    return True


def renew_once(source: Path, copy: Path, root):
    """The same for a single file that is asked for with every card: the package cannot change while the program runs."""
    if copy not in _renewed or not copy.is_file():
        renew(source, copy, root)
        _renewed.add(copy)


def seed_game_icons(pack, data_root) -> int:
    """Make data_root/icons the same as the pack, return how many pictures were written.

    A new version may have drawn a picture anew under its old name, so a file that differs is replaced. The stamp spares reading
    all of them at every start.
    """
    pack, target = Path(pack), Path(data_root) / "icons"
    pictures = packed_pictures(pack)
    paths = sorted({path for rows in pictures.values() for path in rows.values()})
    manifest = json.dumps(pictures, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")
    seen = [(path, state.st_size, state.st_mtime_ns) for path in paths for state in ((pack / path).stat(),)]
    stamp = hashlib.sha256(manifest + repr(seen).encode("ascii")).hexdigest().encode("ascii")
    if not without_links(target, data_root):
        raise ValueError("the folder of the icons is a link")
    try:
        if (target / ".pack").read_bytes() == stamp and all((target / path).is_file() for path in paths):
            return 0
    except OSError:
        pass
    written, complete = 0, True
    for path in paths:
        try:
            written += renew(pack / path, target / path, target)
        except OSError:
            complete = False
    target.mkdir(parents=True, exist_ok=True)
    _write(target / "manifest.json", manifest)
    if complete:
        _write(target / ".pack", stamp)
    return written
