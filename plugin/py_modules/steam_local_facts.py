"""Read-only Steam local facts: last-played timestamp, playtime, screenshots.

Reads localconfig.vdf and the Steam screenshot directory.
Works on Linux/SteamOS and Windows.  Pure Python stdlib only.
Never raises, never reads the network.
Privacy: SteamID and OS username are never returned or logged.
"""
from __future__ import annotations

import base64
import os
import stat
import sys
import time
from pathlib import Path
from typing import Optional, Tuple

from sfw import valid_appid
from ddsaves._engines import bounded_read_bytes

_MAX_SCREENSHOT_BYTES: int = 8 * 1024 * 1024   # 8 MiB hard cap
_JPEG_MAGIC = b"\xff\xd8\xff"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

_MAX_VDF_BYTES: int = 16 * 1024 * 1024   # 16 MiB safety cap
_MAX_SCREENSHOT_SCAN: int = 500           # limit on dir entries scanned per game


# ─── Steam root discovery ───────────────────────────────────────────────────

def _steam_userdata_dirs() -> list:
    """Return existing, non-symlink Steam userdata directories for this platform."""
    candidates: list = []
    if sys.platform == "win32":
        try:
            import winreg  # type: ignore
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                p = Path(winreg.QueryValueEx(k, "SteamPath")[0]) / "userdata"
                candidates.append(p)
        except Exception:
            pass
        for var in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432"):
            base = os.environ.get(var, "")
            if base:
                p = Path(base) / "Steam" / "userdata"
                if p not in candidates:
                    candidates.append(p)
    else:
        try:
            from ddsaves._common import deck_home  # type: ignore
            home: Path = deck_home()
        except Exception:
            home = Path("/home/deck")
        candidates.extend([
            home / ".local" / "share" / "Steam" / "userdata",
            home / ".steam" / "steam" / "userdata",
        ])
    return [p for p in candidates if not p.is_symlink() and p.is_dir()]


def _uid_dirs(userdata: Path):
    """Yield non-symlink uid subdirectories with numeric names."""
    try:
        for entry in userdata.iterdir():
            if not entry.is_symlink() and entry.is_dir() and entry.name.isdigit():
                yield entry
    except (OSError, PermissionError):
        pass


# ─── Minimal KeyValues v1 (VDF) parser ──────────────────────────────────────

def _tokenize(text: str) -> list:
    """Split a KeyValues v1 text into a flat token list."""
    tokens: list = []
    pos, n = 0, len(text)
    while pos < n:
        c = text[pos]
        if c in " \t\r\n":
            pos += 1
        elif c == '"':
            end = pos + 1
            while end < n:
                if text[end] == "\\":
                    end += 2
                elif text[end] == '"':
                    break
                else:
                    end += 1
            tokens.append(text[pos + 1:end])
            pos = end + 1
        elif c in "{}":
            tokens.append(c)
            pos += 1
        elif c == "/" and pos + 1 < n and text[pos + 1] == "/":
            nl = text.find("\n", pos)
            pos = nl + 1 if nl != -1 else n
        else:
            end = pos
            while end < n and text[end] not in ' \t\r\n{}"':
                end += 1
            tokens.append(text[pos:end])
            pos = end
    return tokens


def _parse(tokens: list) -> dict:
    """Parse a VDF token list into a nested dict (all keys lowercased)."""
    idx = [0]

    def _node() -> dict:
        d: dict = {}
        while idx[0] < len(tokens):
            tok = tokens[idx[0]]
            if tok == "}":
                idx[0] += 1
                return d
            idx[0] += 1
            if idx[0] >= len(tokens):
                break
            nxt = tokens[idx[0]]
            if nxt == "{":
                idx[0] += 1
                d[tok.lower()] = _node()
            else:
                idx[0] += 1
                d[tok.lower()] = nxt
        return d

    result: dict = {}
    while idx[0] < len(tokens):
        key = tokens[idx[0]]
        idx[0] += 1
        if idx[0] >= len(tokens):
            break
        nxt = tokens[idx[0]]
        if nxt == "{":
            idx[0] += 1
            result[key.lower()] = _node()
        else:
            idx[0] += 1
            result[key.lower()] = nxt
    return result


def _app_node(vdf: dict, appid_str: str) -> Optional[dict]:
    """Return the VDF apps section dict for appid_str, or None."""
    cur: object = vdf
    for key in ("userlocalconfigstore", "software", "valve", "steam", "apps"):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    if isinstance(cur, dict):
        return cur.get(appid_str)
    return None


# ─── Data readers ────────────────────────────────────────────────────────────

def _read_app_data(appid: int) -> Tuple[Optional[int], Optional[int]]:
    """
    Return (last_played_ts, playtime_minutes) from localconfig.vdf, or (None, None).
    Skips oversized files (> 16 MiB) and symlinks.
    """
    appid_str = str(appid)
    for userdata in _steam_userdata_dirs():
        for uid_dir in _uid_dirs(userdata):
            vdf_path = uid_dir / "config" / "localconfig.vdf"
            if vdf_path.is_symlink() or not vdf_path.is_file():
                continue
            try:
                size = vdf_path.stat().st_size
                if size > _MAX_VDF_BYTES:
                    continue
                text = vdf_path.read_text(encoding="utf-8", errors="replace")
            except (OSError, PermissionError):
                continue
            try:
                vdf = _parse(_tokenize(text))
            except Exception:
                continue
            node = _app_node(vdf, appid_str)
            if not isinstance(node, dict):
                continue
            last_played: Optional[int] = None
            playtime: Optional[int] = None
            try:
                v = node.get("lastplayed")
                if v:
                    last_played = int(v) or None
            except (ValueError, TypeError):
                pass
            try:
                v = node.get("playtime")
                if v:
                    playtime = int(v) or None
            except (ValueError, TypeError):
                pass
            if last_played or playtime:
                return last_played, playtime
    return None, None


def _latest_screenshot(appid: int) -> Optional[Tuple[float, Path]]:
    """
    Return (mtime, path) for the most recent .jpg/.png screenshot, or None.
    Skips symlinks; scans at most _MAX_SCREENSHOT_SCAN entries per directory.
    """
    appid_str = str(appid)
    best_mtime: Optional[float] = None
    best_path: Optional[Path] = None
    for userdata in _steam_userdata_dirs():
        for uid_dir in _uid_dirs(userdata):
            shots_dir = uid_dir / "760" / "remote" / appid_str / "screenshots"
            if shots_dir.is_symlink() or not shots_dir.is_dir():
                continue
            count = 0
            try:
                for entry in shots_dir.iterdir():
                    count += 1
                    if count > _MAX_SCREENSHOT_SCAN:
                        break
                    if entry.is_symlink() or not entry.is_file():
                        continue
                    if entry.suffix.lower() not in (".jpg", ".jpeg", ".png"):
                        continue
                    try:
                        mtime = entry.stat().st_mtime
                    except OSError:
                        continue
                    if best_mtime is None or mtime > best_mtime:
                        best_mtime = mtime
                        best_path = entry
            except (OSError, PermissionError):
                continue
    if best_mtime is not None and best_path is not None:
        return best_mtime, best_path
    return None


def _ancestor_has_symlink(path: Path, stop: Path) -> bool:
    """Reject symlinks and Windows reparse points, including junctions."""
    current = path.parent
    while True:
        try:
            info = current.lstat()
        except OSError:
            return True
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            return True
        if current == stop or current == current.parent:
            break
        current = current.parent
    return False


# ─── Public API ──────────────────────────────────────────────────────────────

def get_facts(appid: int) -> dict:
    """
    Return a dict of local Steam facts for appid.  Never raises.

    Keys (all optional — omitted when not found):
      last_played_ts (int)     Unix timestamp of the last play session.
      playtime_minutes (int)   Total minutes played.
      has_screenshot (bool)    True if at least one screenshot exists.
      screenshot_mtime (float) mtime of the most recent screenshot.
      screenshot_path (str)    Absolute path to screenshot — for local
                               serving only, never shown in the UI.

    SteamID and OS username are never included in any returned value.
    """
    if not valid_appid(appid):
        return {}
    result: dict = {}
    try:
        last_played, playtime = _read_app_data(appid)
        if last_played:
            result["last_played_ts"] = last_played
        if playtime:
            result["playtime_minutes"] = playtime
    except Exception:
        pass
    try:
        shot = _latest_screenshot(appid)
        if shot is not None:
            mtime, path = shot
            result["has_screenshot"] = True
            result["screenshot_mtime"] = mtime
            result["screenshot_path"] = str(path)
    except Exception:
        pass
    return result


def read_latest_screenshot_preview(appid: int) -> dict:
    """
    Return a base64 data-URL preview for the most recent screenshot, or {ok:False}.

    Security guarantees:
    - Only .jpg/.jpeg/.png files inside the Steam screenshots directory.
    - No symlinks or junctions anywhere in the ancestor chain from userdata root.
    - File size capped at _MAX_SCREENSHOT_BYTES (8 MiB).
    - Magic bytes verified before returning data.
    - Never exposes filesystem path, SteamID, or OS username in result.
    """
    if not valid_appid(appid):
        return {"ok": False, "error": "invalid_appid"}
    appid_str = str(appid)
    best_mtime: Optional[float] = None
    best_path: Optional[Path] = None
    best_userdata: Optional[Path] = None

    for userdata in _steam_userdata_dirs():
        for uid_dir in _uid_dirs(userdata):
            shots_dir = uid_dir / "760" / "remote" / appid_str / "screenshots"
            if shots_dir.is_symlink() or not shots_dir.is_dir():
                continue
            count = 0
            try:
                for entry in shots_dir.iterdir():
                    count += 1
                    if count > _MAX_SCREENSHOT_SCAN:
                        break
                    if entry.is_symlink() or not entry.is_file():
                        continue
                    if entry.suffix.lower() not in (".jpg", ".jpeg", ".png"):
                        continue
                    try:
                        mtime = entry.stat().st_mtime
                    except OSError:
                        continue
                    if best_mtime is None or mtime > best_mtime:
                        best_mtime = mtime
                        best_path = entry
                        best_userdata = userdata
            except (OSError, PermissionError):
                continue

    if best_path is None or best_mtime is None or best_userdata is None:
        return {"ok": False, "error": "not_found"}

    if _ancestor_has_symlink(best_path, best_userdata):
        return {"ok": False, "error": "symlink_in_path"}

    try:
        size = best_path.stat().st_size
    except OSError:
        return {"ok": False, "error": "stat_failed"}
    if size > _MAX_SCREENSHOT_BYTES:
        return {"ok": False, "error": "too_large"}

    try:
        data = bounded_read_bytes(best_path, max_bytes=_MAX_SCREENSHOT_BYTES)
    except (OSError, ValueError):
        return {"ok": False, "error": "read_failed"}

    if data[:3] == _JPEG_MAGIC:
        mime = "image/jpeg"
    elif data[:8] == _PNG_MAGIC:
        mime = "image/png"
    else:
        return {"ok": False, "error": "invalid_magic"}

    data_url = "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")
    return {"ok": True, "mime": mime, "data_url": data_url, "mtime": int(best_mtime)}


def format_relative_time(ts: int, now: Optional[float] = None) -> str:
    """
    Format a Unix timestamp as a localized relative time string.
    Uses the active CONTINUE_LANG environment variable.
    Falls back to English if the i18n module is unavailable.
    """
    if now is None:
        now = time.time()
    days = int(max(0, now - ts) / 86400)
    try:
        from ui_i18n import t  # type: ignore
        if days == 0:
            return t("steam_last_played_today")
        if days == 1:
            return t("steam_last_played_yesterday")
        if days < 365:
            return t("steam_last_played_days", n=days)
        return t("steam_last_played_months", n=round(days / 30))
    except Exception:
        if days == 0:
            return "today"
        if days == 1:
            return "yesterday"
        return f"{days} days ago"


def format_playtime(minutes: int) -> str:
    """
    Format playtime in minutes as a localized string.
    E.g. '12.4 h' or '45 min'.  Falls back to English if i18n unavailable.
    """
    try:
        from ui_i18n import t  # type: ignore
        if minutes >= 60:
            return t("steam_playtime_hours", h=round(minutes / 60, 1))
        return t("minutes", m=minutes)
    except Exception:
        if minutes >= 60:
            return f"{round(minutes / 60, 1)} h"
        return f"{minutes} min"
