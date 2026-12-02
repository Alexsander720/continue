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
import time
from pathlib import Path
from typing import Optional

_MAX_CHARS: int = 240
_MAX_CONTROLS_CHARS: int = 160
_APPID_RE = re.compile(r"^\d{1,10}$")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _sanitize(text: str, max_chars: int = _MAX_CHARS) -> str:
    """Strip control characters and cap at max_chars."""
    return _CTRL_RE.sub("", str(text))[:max_chars]


def _validate_appid(appid: str) -> str:
    appid = str(appid)
    if not _APPID_RE.fullmatch(appid):
        raise ValueError(f"Invalid appid: {appid!r}")
    n = int(appid)
    if n < 1 or n > 4294967295:
        raise ValueError(f"Invalid appid: {appid!r}")
    return appid


def _entry_to_note(value: "str | dict") -> str:
    """Extract note text from either legacy string or new dict entry."""
    if isinstance(value, dict):
        return value.get("note", "") or ""
    return value or ""


def _entry_to_controls(value: "str | dict") -> str:
    """Extract controls text from either legacy string or new dict entry."""
    if isinstance(value, dict):
        return value.get("controls", "") or ""
    return ""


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
        """Return the note text for appid, or None.  Raises ValueError for invalid appid."""
        appid = _validate_appid(appid)
        with self._lock:
            value = self._load().get(appid)
            if value is None:
                return None
            text = _entry_to_note(value)
            return text or None

    def set(self, appid: str, note: str) -> Optional[str]:
        """
        Set the note for appid.  Empty / whitespace-only text deletes the note.
        Returns the stored text, or None if deleted.
        Raises ValueError for invalid appid.
        Stores plain string in JSON (backward compat).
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

    def get_entry(self, appid: str) -> dict:
        """Return {note, controls, updated_at} for appid.  Raises ValueError for invalid appid."""
        appid = _validate_appid(appid)
        with self._lock:
            value = self._load().get(appid)
        if value is None:
            return {"note": "", "controls": "", "updated_at": None}
        return {
            "note": _entry_to_note(value),
            "controls": _entry_to_controls(value),
            "updated_at": value.get("updated_at") if isinstance(value, dict) else None,
        }

    def set_entry(self, appid: str, note: str, controls: str) -> Optional[dict]:
        """
        Set the note and controls for appid.  Clears the entry when both are empty.
        Returns the stored entry dict, or None if deleted.
        Stores dict in JSON format.
        Raises ValueError for invalid appid.
        """
        appid = _validate_appid(appid)
        clean_note = _sanitize(note)
        clean_controls = _sanitize(controls, _MAX_CONTROLS_CHARS)
        with self._lock:
            data = self._load()
            if not clean_note.strip() and not clean_controls.strip():
                data.pop(appid, None)
                stored = None
            else:
                entry = {
                    "note": clean_note,
                    "controls": clean_controls,
                    "updated_at": int(time.time()),
                }
                data[appid] = entry
                stored = entry
            self._store(data)
        return stored
