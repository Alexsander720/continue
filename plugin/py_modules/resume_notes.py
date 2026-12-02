"""Per-game resume notes stored in a local JSON file.

Notes are short user-written strings ("where I left off").
Storage is atomic (tmp-file + os.replace).  Input is sanitized.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Optional

_MAX_CHARS: int = 240
_APPID_RE = re.compile(r"^\d+$")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _sanitize(text: str) -> str:
    """Strip control characters and cap at _MAX_CHARS."""
    return _CTRL_RE.sub("", str(text))[:_MAX_CHARS]


def _validate_appid(appid: str) -> str:
    appid = str(appid)
    if not _APPID_RE.fullmatch(appid):
        raise ValueError(f"Invalid appid: {appid!r}")
    return appid


class ResumeNotes:
    """Read and write per-game resume notes stored in a single JSON file."""

    def __init__(self, path: str) -> None:
        self._path = Path(path)
        self._lock = threading.Lock()

    def _load(self) -> dict:
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _store(self, data: dict) -> None:
        """Atomically persist data: write to a tmp file then os.replace."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(
            prefix=self._path.stem + ".",
            suffix=".tmp",
            dir=str(self._path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, str(self._path))
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    def get(self, appid: str) -> Optional[str]:
        """Return the note for appid, or None.  Raises ValueError for invalid appid."""
        appid = _validate_appid(appid)
        with self._lock:
            return self._load().get(appid) or None

    def set(self, appid: str, note: str) -> Optional[str]:
        """
        Set the note for appid.  Empty / whitespace-only text deletes the note.
        Returns the stored text, or None if deleted.
        Raises ValueError for invalid appid.
        """
        appid = _validate_appid(appid)
        sanitized = _sanitize(note)
        with self._lock:
            data = self._load()
            if not sanitized.strip():
                data.pop(appid, None)
                stored = None
            else:
                data[appid] = sanitized
                stored = sanitized
            self._store(data)
        return stored
