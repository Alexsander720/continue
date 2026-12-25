"""The optional list of community save definitions from this project's own GitHub repository.

Off until the player turns it on. One JSON file then comes from one fixed address, at most once a week, and stays in
the data folder. The request is the same for everyone: no game, save or identifier is part of it.
A definition is data for ``community_readers``, never code. Each one passes the check that an imported file passes;
one that does not is left out on its own. Readers shipped with the plugin and files the player added come first.
"""
import http.client
import json
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import community_readers

URL = "https://raw.githubusercontent.com/Alexsander720/continue/main/community_readers/catalog-v1.json"
FILE = "community_catalog.json"
MAX_BYTES = 4 * 1024 * 1024
MAX_GAMES = 5000
EVERY = 7 * 86400
RETRY = (3600, 6 * 3600, 86400)   # after the first, the second and every later failure in a row
TIMEOUT = 10
DEADLINE = 45

_lock = threading.RLock()
_cache = (None, {}, {})   # (which file, its state, normalized title -> appid)
_turn = 0   # clear() moves it on, so a download that was already running cannot bring the file back


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The address is fixed; a redirect is a failure, not an instruction."""

    def redirect_request(self, *args, **kwargs):
        return None


def _download(etag):
    """(body, etag), or (None, etag) when the copy we have is still the current one."""
    from standalone_media import _ssl_context
    headers = {"User-Agent": "Continue", "Accept": "application/json", "Accept-Encoding": "identity"}
    if etag:
        headers["If-None-Match"] = etag
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_ssl_context()), _NoRedirect())
    deadline = time.monotonic() + DEADLINE
    try:
        with opener.open(urllib.request.Request(URL, headers=headers), timeout=TIMEOUT) as response:
            body = bytearray()
            while chunk := response.read1(65536):
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ValueError("catalogue too large")
                if time.monotonic() > deadline:
                    raise TimeoutError("catalogue download too slow")
            tag = response.headers.get("ETag") or ""
            return bytes(body), tag if len(tag) <= 256 and tag.isascii() and tag.isprintable() else ""
    except urllib.error.HTTPError as error:
        error.close()
        if error.code == 304 and etag:
            return None, etag
        raise


def accept(raw):
    """(definitions, date) from a catalogue; ValueError when it is not one. Bad entries are left out one by one."""
    data = json.loads(raw.decode("utf-8-sig"))
    if (not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1
            or not isinstance(data.get("readers"), dict)):
        raise ValueError("not a catalogue")
    readers = {}
    for appid, spec in list(data["readers"].items())[:MAX_GAMES]:
        try:
            community_readers.app_id(appid)
            community_readers.check_shared(spec)
        except (ValueError, TypeError, RecursionError, re.error):
            continue
        readers[appid] = spec
    if data["readers"] and not readers:
        raise ValueError("nothing in the catalogue can be used")
    updated = data.get("updated")
    if not isinstance(updated, str) or not re.fullmatch(r"20[0-9]{2}-[01][0-9]-[0-3][0-9]", updated):
        updated = ""
    return readers, updated


def turn():
    return _turn


def _read(data_dir):
    """(state, titles) of the stored list; parsed again only when the file changes."""
    global _cache
    path = Path(data_dir) / FILE
    try:
        info = os.stat(path)
        key = (str(path), info.st_ino, info.st_mtime_ns, info.st_size)
        with _lock:
            if _cache[0] == key:
                return _cache[1:]
        if info.st_size > 2 * MAX_BYTES:
            return {}, {}
        state = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(state, dict) or state.get("version") != 1 or not isinstance(state.get("readers"), dict):
            return {}, {}
        from non_steam_resolver import normalize_title
        titles = {normalize_title(spec["name"]): int(appid) for appid, spec in state["readers"].items()
                  if appid.isdigit() and isinstance(spec, dict) and isinstance(spec.get("name"), str)}
    except (OSError, ValueError, RecursionError):
        return {}, {}
    with _lock:
        _cache = (key, state, titles)
    return state, titles


def _load(data_dir):
    return _read(data_dir)[0]


def _save(data_dir, state):
    global _cache
    path = Path(data_dir) / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="." + FILE + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(state, stream, ensure_ascii=False, separators=(",", ":"))
        for attempt in range(8):
            try:
                os.replace(name, path)
                break
            except PermissionError:   # Windows: a reader or an antivirus holds the old copy for a moment
                if attempt == 7:
                    raise
                time.sleep(0.02 * (attempt + 1))
    finally:
        if os.path.exists(name):
            os.unlink(name)
    with _lock:   # two lists written within one tick of the clock look the same from outside
        _cache = (None, {}, {})


def _time(state, key):
    value = state.get(key)
    return float(value) if type(value) in (int, float) and value > 0 else 0.0


def due(data_dir, now=None):
    """Whether it is time to look for a newer list. A clock that was set back does not block the check for ever."""
    now = time.time() if now is None else now
    state = _load(data_dir)
    failures, failed, checked = state.get("failures"), _time(state, "failed"), _time(state, "checked")
    if type(failures) is int and failures > 0 and failed <= now:
        return now - failed >= RETRY[min(failures, len(RETRY)) - 1]
    return not checked or checked > now or now - checked >= EVERY


def status(data_dir):
    state = _load(data_dir)
    return {"games": len(state.get("readers") or {}), "updated": state.get("updated") or None,
            "checked": _time(state, "checked") or None, "error": state.get("error") or None}


def entry(appid, data_dir):
    """The definition for one game, or None. The caller checks it again before use."""
    spec = (_load(data_dir).get("readers") or {}).get(str(appid))
    return spec if isinstance(spec, dict) else None


def match(title, data_dir):
    """Which game from the list a non-Steam copy is, by its title; None when no title is the same."""
    from non_steam_resolver import match_title
    return match_title(title, _read(data_dir)[1]) if isinstance(title, str) else None


def refresh(data_dir, asked=None, *, now=None, download=None):
    """Look for a newer list once. A failure keeps the copy that is already here.

    ``asked`` is the turn() at which the player's switch was seen on; after a later clear() the result is dropped.
    """
    now = time.time() if now is None else now
    asked = turn() if asked is None else asked
    old = _load(data_dir)
    try:
        body, etag = (download or _download)(old.get("etag") if old.get("readers") else None)
        state = {**old, "checked": now} if body is None else {
            "version": 1, "checked": now, "etag": etag, **dict(zip(("readers", "updated"), accept(body)))}
        state.update(failed=0, failures=0, error="")
    except urllib.error.HTTPError as error:
        state = {"error": "missing" if error.code == 404 else "network"}
    except (OSError, http.client.HTTPException):
        state = {"error": "network"}
    except (ValueError, RecursionError):
        state = {"error": "damaged"}
    if state.get("error"):
        failures = old.get("failures")
        state = {"version": 1, "readers": {}, **old, **state, "failed": now,
                 "failures": (failures if type(failures) is int and failures > 0 else 0) + 1}
    with _lock:
        if asked == _turn:
            try:
                _save(data_dir, state)
            except OSError:
                return {**status(data_dir), "error": "storage"}
    return status(data_dir)


def clear(data_dir):
    """Forget the list: nothing from it is used once the switch is off."""
    global _turn, _cache
    path = Path(data_dir) / FILE
    with _lock:
        _turn += 1
        _cache = (None, {}, {})
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            _save(data_dir, {"version": 1, "readers": {}})
