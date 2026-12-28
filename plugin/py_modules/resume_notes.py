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
import weakref
from pathlib import Path
from typing import Optional

_MAX_CHARS: int = 240
_MAX_CONTROLS_CHARS: int = 160
_APPID_RE = re.compile(r"[0-9]{1,10}")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_LOCKS = weakref.WeakValueDictionary()
_LOCKS_GUARD = threading.Lock()


def _lock_for_path(path: Path):
    key = os.path.normcase(str(path.resolve()))
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.RLock())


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
    return str(n)


def _entry_to_note(value: "str | dict") -> str:
    """Extract note text from either legacy string or new dict entry."""
    if isinstance(value, dict):
        value = value.get("note", "")
    return _sanitize(value) if isinstance(value, str) else ""


def _entry_to_controls(value: "str | dict") -> str:
    """Extract controls text from either legacy string or new dict entry."""
    if isinstance(value, dict):
        text = value.get("controls", "")
        return _sanitize(text, _MAX_CONTROLS_CHARS) if isinstance(text, str) else ""
    return ""


class ResumeNotes:
    """Read and write per-game resume notes stored in a single JSON file."""

    def __init__(self, path: str) -> None:
        self._path = Path(path)
        self._last_load_error: Optional[Exception] = None
        # HTTP and RPC can hold separate instances for the same notes file.
        self._lock = _lock_for_path(self._path)
        self._recover_profile()

    def _recover_profile(self) -> None:
        if self._path.name == "resume_notes.json" and os.path.lexists(
                self._path.parent / ".profile-transaction.json"):
            # Import lazily: profile_sync also uses this storage class.
            from profile_sync import recover_profile_pair
            recover_profile_pair(self._path.parent)

    def _load(self) -> dict:
        self._recover_profile()
        self._last_load_error = None
        last_err: Optional[OSError] = None
        for attempt in range(5):
            try:
                data = json.loads(self._path.read_text(encoding="utf-8-sig"))
                if not isinstance(data, dict):
                    raise ValueError("Expected notes object")
                return data
            except FileNotFoundError:
                return {}
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.01 * (attempt + 1))
            except OSError as exc:
                self._last_load_error = exc
                return {}
            except (ValueError, UnicodeDecodeError) as exc:
                self._last_load_error = exc
                return {}
        if last_err is not None:
            self._last_load_error = last_err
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
            last_err: Optional[OSError] = None
            for attempt in range(8):
                try:
                    os.replace(tmp, str(self._path))
                    last_err = None
                    break
                except PermissionError as exc:
                    last_err = exc
                    time.sleep(0.015 * (attempt + 1))
            if last_err is not None:
                raise last_err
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
        Preserves controls in newer entries; legacy entries remain plain strings.
        """
        appid = _validate_appid(appid)
        sanitized = _sanitize(note)
        with self._lock:
            data = self._load()
            if self._last_load_error is not None:
                raise self._last_load_error
            previous = data.get(appid)
            controls = _entry_to_controls(previous)
            if isinstance(previous, dict) and controls.strip():
                data[appid] = {"note": sanitized if sanitized.strip() else "",
                               "controls": controls, "updated_at": int(time.time())}
                stored = sanitized if sanitized.strip() else None
            elif not sanitized.strip():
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
            if self._last_load_error is not None:
                raise self._last_load_error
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
