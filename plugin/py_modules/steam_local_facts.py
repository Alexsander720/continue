"""Read-only Steam local facts: last-played timestamp, playtime, screenshots, achievements.

Reads localconfig.vdf, the Steam screenshot directory, and local offline
Steam Binary VDF achievement caches (appcache/stats/UserGameStats*.bin).
Works on Linux/SteamOS and Windows.  Pure Python stdlib only.
Never raises, never reads the network.
Privacy: SteamID and OS username are never returned or logged.
"""
from __future__ import annotations

import base64
from collections import OrderedDict
import json
import os
import re
import shutil
import stat
import struct
import sys
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional, Tuple

from sfw import valid_appid
from ddsaves._engines import bounded_read_bytes

_MAX_SCREENSHOT_BYTES: int = 8 * 1024 * 1024   # 8 MiB hard cap
_JPEG_MAGIC = b"\xff\xd8\xff"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_PREVIEW_CACHE = OrderedDict()
_PREVIEW_LOCK = threading.Lock()
_MAX_PREVIEW_BYTES = 12 * 1024
# Steam's own screenshots/thumbnails/<name> copy and tiny originals are sent as they are: no encoder needed.
_PASSTHROUGH_PREVIEW_BYTES = 64 * 1024

_MAX_VDF_BYTES: int = 16 * 1024 * 1024         # 16 MiB safety cap
_MAX_SCREENSHOT_SCAN: int = 500                # limit on dir entries scanned per game
_MAX_TIMELINE_BYTES: int = 512 * 1024          # 512 KiB cap per Game Recording timeline JSON
_MAX_TIMELINE_SCAN: int = 64                   # max timeline / clip entries scanned per dir
_MAX_MARKER_CHARS: int = 120
_MAX_STATS_SCHEMA_BYTES: int = 6 * 1024 * 1024 # 6 MiB safety cap for UserGameStatsSchema
_MAX_USER_STATS_BYTES: int = 512 * 1024        # 512 KiB safety cap for UserGameStats_<uid>
_MAX_USER_STATS_SCAN: int = 32                 # max matching UserGameStats files per stats dir
_MAX_BVDF_DEPTH: int = 16
_MAX_BVDF_NODES: int = 150_000
_MAX_ACH_NAME_CHARS: int = 160
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")

_SCHEMA_LANG_MAP = {
    "en": ("english",),
    "ru": ("russian", "english"),
    "uk": ("ukrainian", "english"),
    "de": ("german", "english"),
    "es": ("spanish", "latam", "LATAM", "english"),
    "pt-br": ("brazilian", "portuguese", "english"),
    "zh-cn": ("schinese", "sc_schinese", "english"),
}


# ─── Steam root discovery ───────────────────────────────────────────────────

def _steam_userdata_dirs(extra_userdata: Optional[list] = None) -> list:
    """Return existing, non-symlink Steam userdata directories for this platform."""
    candidates: list = []
    explicit = os.environ.get("CONTINUE_STEAM_USERDATA_DIR", "").strip()
    if explicit:
        for part in explicit.split(os.pathsep):
            if part.strip():
                candidates.append(Path(part.strip()))
    if extra_userdata:
        for item in extra_userdata:
            if item:
                candidates.append(Path(item))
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
                candidates.append(Path(base) / "Steam" / "userdata")
    else:
        try:
            from ddsaves._common import deck_home, real_root  # type: ignore
            roots = [real_root(deck_home() / sub) for sub in (".local/share/Steam", ".steam/steam")]
        except Exception:
            roots = [Path("/home/deck/.local/share/Steam")]
        candidates.extend(root / "userdata" for root in roots)
    out: list = []
    seen: set = set()
    for p in candidates:
        try:
            key = os.path.normcase(str(p))
        except Exception:
            continue
        if key in seen:
            continue
        seen.add(key)
        if not p.is_symlink() and p.is_dir():
            out.append(p)
    return out


def _resolve_userdata_dirs(extra_userdata: Optional[list] = None) -> list:
    """Call _steam_userdata_dirs with extra_userdata while staying compatible with 0-arg test stubs."""
    if not extra_userdata:
        return list(_steam_userdata_dirs())
    try:
        return list(_steam_userdata_dirs(extra_userdata))
    except TypeError:
        return list(_steam_userdata_dirs())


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


_STEAMID64_BASE: int = 0x0110000100000000


def _active_account_id(userdata: Path) -> Optional[str]:
    """Return the active Steam3 accountid string from config/loginusers.vdf (MostRecent='1'), or None."""
    steam_root = userdata.parent
    login_vdf = steam_root / "config" / "loginusers.vdf"
    if login_vdf.is_symlink() or not login_vdf.is_file():
        return None
    if _ancestor_has_symlink(login_vdf, steam_root):
        return None
    try:
        if login_vdf.stat().st_size > _MAX_VDF_BYTES:
            return None
        text = login_vdf.read_text(encoding="utf-8", errors="replace")
    except (OSError, PermissionError):
        return None
    try:
        vdf = _parse(_tokenize(text))
    except Exception:
        return None
    users = vdf.get("users")
    if not isinstance(users, dict):
        return None
    best_ts = -1
    best_uid: Optional[str] = None
    for sid64_str, info in users.items():
        if not isinstance(info, dict):
            continue
        if str(info.get("mostrecent", "")).strip() != "1":
            continue
        sid_clean = str(sid64_str).strip()
        if not sid_clean.isdigit():
            continue
        try:
            account_id = int(sid_clean) - _STEAMID64_BASE
        except ValueError:
            continue
        if not (0 < account_id < 2 ** 32):
            continue
        ts_val = 0
        try:
            ts_raw = info.get("timestamp")
            if ts_raw is not None:
                ts_val = int(str(ts_raw).strip())
        except (ValueError, TypeError):
            ts_val = 0
        if ts_val >= best_ts:
            best_ts = ts_val
            best_uid = str(account_id)
    return best_uid


def _parse_localconfig_app(uid_dir: Path, userdata: Path, appid_str: str) -> Tuple[Optional[int], Optional[int]]:
    """Read (last_played_ts, playtime_minutes) for appid_str from one account's localconfig.vdf."""
    vdf_path = uid_dir / "config" / "localconfig.vdf"
    if vdf_path.is_symlink() or not vdf_path.is_file():
        return None, None
    if _ancestor_has_symlink(vdf_path, userdata):
        return None, None
    try:
        size = vdf_path.stat().st_size
        if size > _MAX_VDF_BYTES:
            return None, None
        text = vdf_path.read_text(encoding="utf-8", errors="replace")
    except (OSError, PermissionError):
        return None, None
    try:
        vdf = _parse(_tokenize(text))
    except Exception:
        return None, None
    node = _app_node(vdf, appid_str)
    if not isinstance(node, dict):
        return None, None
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
    return last_played, playtime


# ─── Data readers ────────────────────────────────────────────────────────────

def _read_app_data(appid: int, extra_userdata: Optional[list] = None) -> Tuple[Optional[int], Optional[int]]:
    """
    Return (last_played_ts, playtime_minutes) from localconfig.vdf, or (None, None).
    Prefers the active account from Steam config/loginusers.vdf (MostRecent="1");
    falls back to the account with the greatest LastPlayed for this app.
    Skips oversized files (> 16 MiB) and symlinks.
    """
    appid_str = str(appid)
    userdata_dirs = _resolve_userdata_dirs(extra_userdata)

    # 1. Prefer the active Steam account from config/loginusers.vdf
    for userdata in userdata_dirs:
        active_uid = _active_account_id(userdata)
        if not active_uid:
            continue
        uid_dir = userdata / active_uid
        if uid_dir.is_symlink() or not uid_dir.is_dir():
            continue
        last_played, playtime = _parse_localconfig_app(uid_dir, userdata, appid_str)
        if last_played or playtime:
            return last_played, playtime

    # 2. Fallback: pick the account with the greatest LastPlayed (tie-break by Playtime)
    best_rank: Optional[Tuple[int, int]] = None
    best_val: Tuple[Optional[int], Optional[int]] = (None, None)
    for userdata in userdata_dirs:
        for uid_dir in _uid_dirs(userdata):
            last_played, playtime = _parse_localconfig_app(uid_dir, userdata, appid_str)
            if not (last_played or playtime):
                continue
            rank = (last_played or 0, playtime or 0)
            if best_rank is None or rank > best_rank:
                best_rank = rank
                best_val = (last_played, playtime)
    return best_val


def _latest_screenshot(appid: int, extra_userdata: Optional[list] = None) -> Optional[Tuple[float, Path]]:
    """
    Return (mtime, path) for the most recent .jpg/.png screenshot, or None.
    Skips symlinks; scans at most _MAX_SCREENSHOT_SCAN entries per directory.
    """
    appid_str = str(appid)
    best_mtime: Optional[float] = None
    best_path: Optional[Path] = None
    for userdata in _resolve_userdata_dirs(extra_userdata):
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


_WIN_LINK_TAGS = frozenset(
    tag for tag in (
        getattr(stat, 'IO_REPARSE_TAG_SYMLINK', 0xA000000C),
        getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', 0xA0000003),
    ) if tag
)


def _stat_is_link(info) -> bool:
    if stat.S_ISLNK(getattr(info, 'st_mode', 0)):
        return True
    tag = getattr(info, 'st_reparse_tag', 0)
    if tag:
        return bool(tag & 0x20000000) or (tag in _WIN_LINK_TAGS)
    return bool(getattr(info, 'st_file_attributes', 0) & 0x400)


def _ancestor_has_symlink(path: Path, stop: Path) -> bool:
    """Reject symlinks and NTFS junctions while allowing Windows OneDrive cloud placeholders."""
    current = path.parent
    while True:
        try:
            info = current.lstat()
        except OSError:
            return True
        if _stat_is_link(info):
            return True
        if current == stop or current == current.parent:
            break
        current = current.parent
    return False


# ─── Bounded Valve Binary KeyValues (appcache/stats/*.bin) parser ────────────

def _parse_bvdf(
    data: bytes,
    *,
    max_depth: int = _MAX_BVDF_DEPTH,
    max_nodes: int = _MAX_BVDF_NODES,
) -> dict:
    """Parse Steam Binary KeyValues v1 into nested dicts. Strict bounds; raises ValueError on corrupt input."""
    pos = 0
    n = len(data)
    nodes = 0

    def _cstr() -> str:
        nonlocal pos
        end = data.find(0, pos)
        if end < 0:
            raise ValueError("unterminated cstr")
        s = data[pos:end].decode("utf-8", errors="replace")
        pos = end + 1
        return s

    def _node(depth: int) -> dict:
        nonlocal pos, nodes
        if depth > max_depth:
            raise ValueError("max_depth exceeded")
        out: dict = {}
        while pos < n:
            tag = data[pos]
            pos += 1
            if tag in (8, 11):
                return out
            nodes += 1
            if nodes > max_nodes:
                raise ValueError("max_nodes exceeded")
            key = _cstr()
            if tag == 0:
                out[key] = _node(depth + 1)
            elif tag == 1:
                out[key] = _cstr()
            elif tag in (2, 4, 6):
                if pos + 4 > n:
                    raise ValueError("truncated u32")
                out[key] = struct.unpack_from("<I", data, pos)[0]
                pos += 4
            elif tag == 3:
                if pos + 4 > n:
                    raise ValueError("truncated f32")
                out[key] = struct.unpack_from("<f", data, pos)[0]
                pos += 4
            elif tag == 5:
                end = pos
                while end + 1 < n and (data[end] != 0 or data[end + 1] != 0):
                    end += 2
                if end + 1 >= n:
                    raise ValueError("unterminated wstring")
                out[key] = data[pos:end].decode("utf-16-le", errors="replace")
                pos = end + 2
            elif tag == 7:
                if pos + 8 > n:
                    raise ValueError("truncated u64")
                out[key] = struct.unpack_from("<Q", data, pos)[0]
                pos += 8
            else:
                raise ValueError(f"unknown bvdf tag {tag}")
        return out

    return _node(0)


def _active_lang(language: Optional[str] = None) -> str:
    raw = (language or os.environ.get("CONTINUE_LANG") or "en").strip().lower()
    return raw if raw in _SCHEMA_LANG_MAP else "en"


def _pick_ach_name(name_node: object, language: str) -> str:
    if isinstance(name_node, str):
        raw = name_node
    elif isinstance(name_node, dict):
        raw = ""
        for key in _SCHEMA_LANG_MAP.get(language, ("english",)):
            val = name_node.get(key)
            if isinstance(val, str) and val.strip():
                raw = val
                break
        if not raw:
            for val in name_node.values():
                if isinstance(val, str) and val.strip():
                    raw = val
                    break
    else:
        return ""
    return _CTRL_RE.sub("", raw).strip()[:_MAX_ACH_NAME_CHARS]


def _steam_stats_dirs(extra_userdata: Optional[list] = None) -> list:
    """Return existing, non-symlink Steam appcache/stats directories paired with _steam_userdata_dirs()."""
    out: list = []
    seen: set = set()
    for userdata in _resolve_userdata_dirs(extra_userdata):
        steam_root = userdata.parent
        stats_dir = steam_root / "appcache" / "stats"
        key = str(stats_dir)
        if key in seen:
            continue
        seen.add(key)
        if stats_dir.is_symlink() or not stats_dir.is_dir():
            continue
        if _ancestor_has_symlink(stats_dir, steam_root):
            continue
        out.append((steam_root, stats_dir))
    return out


def _read_local_achievements(appid: int, language: Optional[str] = None, extra_userdata: Optional[list] = None) -> dict:
    """
    Read offline Steam achievement progress and latest unlocked achievement from
    appcache/stats/UserGameStatsSchema_<appid>.bin + UserGameStats_<uid>_<appid>.bin.
    Never exposes SteamID/accountid, filesystem paths, or OS username. Never raises.
    """
    appid_str = str(appid)
    lg = _active_lang(language)
    user_re = re.compile(r"UserGameStats_[0-9]{1,12}_" + re.escape(appid_str) + r"\.bin\Z")
    best: Optional[Tuple[Tuple[int, int, float], dict]] = None

    for steam_root, stats_dir in _steam_stats_dirs(extra_userdata):
        schema_path = stats_dir / f"UserGameStatsSchema_{appid_str}.bin"
        if schema_path.is_symlink() or not schema_path.is_file():
            continue
        if _ancestor_has_symlink(schema_path, steam_root):
            continue
        try:
            schema_bytes = bounded_read_bytes(schema_path, max_bytes=_MAX_STATS_SCHEMA_BYTES)
            schema = _parse_bvdf(schema_bytes)
        except Exception:
            continue

        app_schema = schema.get(appid_str)
        stats_schema = app_schema.get("stats") if isinstance(app_schema, dict) else None
        if not isinstance(stats_schema, dict):
            continue

        ach_map: dict = {}
        stat_name_to_sid: dict = {}
        for sid, sdef in stats_schema.items():
            if not isinstance(sdef, dict):
                continue
            sname = sdef.get("name")
            if isinstance(sname, str) and sname.strip():
                stat_name_to_sid[sname.strip().lower()] = str(sid)
            bits = sdef.get("bits")
            if not isinstance(bits, dict):
                continue
            for bid, bdef in bits.items():
                if isinstance(bdef, dict):
                    ach_map[(str(sid), str(bid))] = bdef
        total = len(ach_map)
        if total <= 0:
            continue

        scanned = 0
        try:
            entries = list(stats_dir.iterdir())
        except (OSError, PermissionError):
            continue

        for entry in entries:
            if not user_re.fullmatch(entry.name):
                continue
            scanned += 1
            if scanned > _MAX_USER_STATS_SCAN:
                break
            if entry.is_symlink() or not entry.is_file():
                continue
            if _ancestor_has_symlink(entry, steam_root):
                continue
            try:
                mtime = entry.stat().st_mtime
                user_bytes = bounded_read_bytes(entry, max_bytes=_MAX_USER_STATS_BYTES)
                user_vdf = _parse_bvdf(user_bytes)
            except Exception:
                continue

            cache = user_vdf.get("cache")
            if not isinstance(cache, dict):
                continue

            unlocked_count = 0
            unlocked_keys: set = set()
            latest_ts = 0
            latest_name = ""
            for sid, snode in cache.items():
                if not isinstance(snode, dict):
                    continue
                mask = snode.get("data")
                if not isinstance(mask, int):
                    continue
                times = snode.get("AchievementTimes")
                if not isinstance(times, dict):
                    times = {}
                for bit_i in range(32):
                    key = (str(sid), str(bit_i))
                    if key not in ach_map:
                        continue
                    if not (mask & (1 << bit_i)):
                        continue
                    unlocked_count += 1
                    unlocked_keys.add(key)
                    ts_raw = times.get(str(bit_i))
                    ts = int(ts_raw) if isinstance(ts_raw, int) and ts_raw > 0 else 0
                    disp = ach_map[key].get("display")
                    title = _pick_ach_name(disp.get("name") if isinstance(disp, dict) else None, lg)
                    if title and (ts > latest_ts or (ts == latest_ts and not latest_name)):
                        latest_ts = ts
                        latest_name = title

            if unlocked_count <= 0:
                continue
            payload: dict = {
                "achievements_unlocked": unlocked_count,
                "achievements_total": total,
            }
            if latest_name:
                payload["last_achievement_name"] = latest_name
                if latest_ts > 0:
                    payload["last_achievement_ts"] = latest_ts

            # Nearest unhidden locked achievement (preferring one with active local stat progress)
            if unlocked_count < total:
                best_next_ratio = -1.0
                next_name = ""
                next_prog = ""
                for key, bdef in ach_map.items():
                    if key in unlocked_keys:
                        continue
                    disp = bdef.get("display")
                    if not isinstance(disp, dict):
                        continue
                    hidden_raw = disp.get("hidden")
                    if hidden_raw not in (None, 0, "0", False, "false", ""):
                        continue
                    title = _pick_ach_name(disp.get("name"), lg)
                    if not title:
                        continue
                    ratio = 0.0
                    prog_text = ""
                    prog_node = bdef.get("progress")
                    if isinstance(prog_node, dict):
                        val_node = prog_node.get("value")
                        op1 = val_node.get("operand1") if isinstance(val_node, dict) else None
                        try:
                            max_val = int(float(prog_node.get("max_val", 0)))
                        except (TypeError, ValueError):
                            max_val = 0
                        if isinstance(op1, str) and max_val > 0:
                            stat_sid = stat_name_to_sid.get(op1.strip().lower())
                            snode = cache.get(stat_sid) if stat_sid is not None else None
                            raw_cur = snode.get("data") if isinstance(snode, dict) else None
                            if isinstance(raw_cur, (int, float)) and not isinstance(raw_cur, bool) and 0 < raw_cur < max_val:
                                cur_int = int(raw_cur)
                                ratio = float(cur_int) / float(max_val)
                                prog_text = f"{cur_int}/{max_val}"
                    if ratio > best_next_ratio:
                        best_next_ratio = ratio
                        next_name = title
                        next_prog = prog_text
                if next_name:
                    payload["next_achievement_name"] = next_name
                    if next_prog:
                        payload["next_achievement_progress"] = next_prog

            rank = (latest_ts, unlocked_count, float(mtime))
            if best is None or rank > best[0]:
                best = (rank, payload)

    return best[1] if best is not None else {}


_MAX_CTRL_VDF_BYTES = 512 * 1024
_MAX_CTRL_FILES = 12
_CTRL_BUTTON_LABELS = {
    "button_a": "A", "button_b": "B", "button_x": "X", "button_y": "Y",
    "left_bumper": "LB", "right_bumper": "RB",
    "left_trigger": "LT", "right_trigger": "RT",
    "button_start": "Start", "button_select": "Select",
    "dpad_north": "D-Up", "dpad_south": "D-Down", "dpad_west": "D-Left", "dpad_east": "D-Right",
}


def parse_steam_input_controls(text: str, language: Optional[str] = None) -> str:
    """Extract up to 4 readable gamepad bindings from a Steam Input controller VDF.

    Returns e.g. 'A: Jump · X: Attack · LB: Parry' or '' when no human-readable
    action labels are present. Pure stdlib, never raises.
    """
    if not isinstance(text, str) or not text or len(text) > _MAX_CTRL_VDF_BYTES:
        return ""
    try:
        vdf = _parse(_tokenize(text))
    except Exception:
        return ""
    root = vdf.get("controller_mappings")
    if not isinstance(root, dict):
        return ""
    lg = _active_lang(language)
    lang_prefs = _SCHEMA_LANG_MAP.get(lg, ("english",))

    # Build token -> localized display label map from controller_mappings.localization
    loc_map: dict[str, str] = {}
    loc_node = root.get("localization")
    if isinstance(loc_node, dict):
        for lang_key in reversed(lang_prefs):
            sub = loc_node.get(lang_key)
            if isinstance(sub, dict):
                for tk, tv in sub.items():
                    if isinstance(tv, str) and tv.strip():
                        clean_tv = _CTRL_RE.sub("", tv).strip()[:40]
                        if clean_tv:
                            loc_map[tk.lower().lstrip("#")] = clean_tv

    def _resolve_label(raw: Any) -> str:
        if not isinstance(raw, str):
            return ""
        s = raw.strip()
        if not s:
            return ""
        # Steam Input binding format: "game_action Default Attack, #Action_Attack" or "#Action_Parry"
        if "," in s:
            s = s.split(",", 1)[1].strip()
        elif s.lower().startswith("game_action "):
            parts = s.split()
            s = parts[-1] if len(parts) >= 3 else ""
        elif s.lower().startswith(("key_press ", "mouse_button ", "xinput_button ")):
            return ""  # raw key/button with no game action label
        if s.startswith("#"):
            resolved = loc_map.get(s[1:].lower())
            if resolved:
                return resolved
            s = s[1:]
        elif s.lower() in loc_map:
            return loc_map[s.lower()]
        # Clean snake_case / CamelCase tokens if readable
        if re.fullmatch(r"[A-Za-z0-9_ -]{2,32}", s) and not s.isdigit():
            pretty = re.sub(r"^(?:action|input|btn)_", "", s, flags=re.IGNORECASE).replace("_", " ").strip()
            return pretty[:28] if pretty else ""
        return _CTRL_RE.sub("", s).strip()[:28]

    bindings: list[str] = []
    seen_buttons: set[str] = set()
    groups = root.get("group")
    if not isinstance(groups, dict):
        return ""
    # Steam Input stores multiple "group" blocks; _parse merges or keeps last, so also handle indexed groups
    group_nodes = list(groups.values()) if any(isinstance(v, dict) and ("inputs" in v or "mode" in v) for v in groups.values()) else [groups]
    for gnode in group_nodes:
        if not isinstance(gnode, dict):
            continue
        inputs = gnode.get("inputs")
        if not isinstance(inputs, dict):
            continue
        for btn_key, btn_node in inputs.items():
            label_btn = _CTRL_BUTTON_LABELS.get(btn_key)
            if not label_btn or label_btn in seen_buttons or not isinstance(btn_node, dict):
                continue
            activators = btn_node.get("activators")
            if not isinstance(activators, dict):
                continue
            press = activators.get("full_press") or activators.get("regular_press") or next(iter(activators.values()), None)
            if not isinstance(press, dict):
                continue
            bmap = press.get("bindings")
            if not isinstance(bmap, dict):
                continue
            first_bind = bmap.get("binding") or next(iter(bmap.values()), None)
            action = _resolve_label(first_bind)
            if action:
                seen_buttons.add(label_btn)
                bindings.append(f"{label_btn}: {action}")
                if len(bindings) >= 4:
                    break
        if len(bindings) >= 4:
            break
    return " · ".join(bindings)[:140]


def _read_steam_input_controls(appid: int, language: Optional[str] = None, extra_userdata: Optional[list] = None) -> str:
    """Locate and parse local offline Steam Input controller bindings for appid."""
    appid_str = str(appid)
    candidates: list[Tuple[float, Path, Path]] = []
    for userdata in _resolve_userdata_dirs(extra_userdata):
        for uid_dir in _uid_dirs(userdata):
            for folder in (
                uid_dir / "config" / "controller_configs" / "apps" / appid_str,
                uid_dir / "241100" / "remote" / "controller_config",
            ):
                if folder.is_symlink() or not folder.is_dir() or _ancestor_has_symlink(folder, userdata):
                    continue
                scanned = 0
                try:
                    entries = list(folder.iterdir())
                except (OSError, PermissionError):
                    continue
                for entry in entries:
                    if scanned >= _MAX_CTRL_FILES:
                        break
                    if entry.is_symlink() or not entry.is_file() or entry.suffix.lower() != ".vdf":
                        continue
                    if folder.name == "controller_config" and not (
                        entry.stem == appid_str or entry.name.startswith(appid_str + "_")
                    ):
                        continue
                    if _ancestor_has_symlink(entry, userdata):
                        continue
                    scanned += 1
                    try:
                        candidates.append((entry.stat().st_mtime, entry, userdata))
                    except OSError:
                        continue
    candidates.sort(key=lambda item: -item[0])
    for _mtime, path, _ud in candidates[:6]:
        try:
            raw = bounded_read_bytes(path, max_bytes=_MAX_CTRL_VDF_BYTES)
            text = raw.decode("utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        parsed = parse_steam_input_controls(text, language=language)
        if parsed:
            return parsed
    return ""


def _latest_clip_thumbnail(appid: int, extra_userdata: Optional[list] = None) -> Optional[Tuple[float, Path, Path]]:
    """
    Return (mtime, path, userdata) for the most recent Steam Game Recording
    clip thumbnail (gamerecordings/clips/clip_<appid>_*/thumbnail.{jpg,jpeg,png}),
    or None. Rejects symlinks and reparse points in the ancestor chain.
    """
    appid_str = str(appid)
    clip_re = re.compile(r"clip_" + re.escape(appid_str) + r"_[0-9]{8}_[0-9]{6}\Z")
    best_mtime: Optional[float] = None
    best_path: Optional[Path] = None
    best_userdata: Optional[Path] = None
    for userdata in _resolve_userdata_dirs(extra_userdata):
        for uid_dir in _uid_dirs(userdata):
            clips_dir = uid_dir / "gamerecordings" / "clips"
            if clips_dir.is_symlink() or not clips_dir.is_dir():
                continue
            if _ancestor_has_symlink(clips_dir, userdata):
                continue
            scanned = 0
            try:
                entries = list(clips_dir.iterdir())
            except (OSError, PermissionError):
                continue
            for entry in entries:
                if not clip_re.fullmatch(entry.name):
                    continue
                scanned += 1
                if scanned > _MAX_TIMELINE_SCAN:
                    break
                if entry.is_symlink() or not entry.is_dir():
                    continue
                for name in ("thumbnail.jpg", "thumbnail.jpeg", "thumbnail.png"):
                    thumb = entry / name
                    if thumb.is_symlink() or not thumb.is_file():
                        continue
                    if _ancestor_has_symlink(thumb, userdata):
                        continue
                    try:
                        mtime = thumb.stat().st_mtime
                    except OSError:
                        continue
                    if best_mtime is None or mtime > best_mtime:
                        best_mtime = mtime
                        best_path = thumb
                        best_userdata = userdata
                    break
    if best_mtime is not None and best_path is not None and best_userdata is not None:
        return best_mtime, best_path, best_userdata
    return None


def _parse_int_field(value: object) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _read_recording_context(appid: int, extra_userdata: Optional[list] = None) -> dict:
    """
    Read offline Steam Game Recording clips and timeline JSON metadata from
    userdata/<uid>/gamerecordings/{timelines,clips}.
    Never exposes SteamID/accountid, filesystem paths, or OS username. Never raises.
    """
    appid_str = str(appid)
    clip_re = re.compile(r"clip_" + re.escape(appid_str) + r"_[0-9]{8}_[0-9]{6}\Z")
    tl_re = re.compile(r"timeline_" + re.escape(appid_str) + r"_?[0-9]{8}_[0-9]{6}\.json\Z")

    clips_count = 0
    seen_timelines: dict = {}  # filename -> (date_ts, duration_min, markers_count, marker_text, mtime)

    def _inspect_timeline(path: Path, userdata: Path) -> None:
        if path.is_symlink() or not path.is_file():
            return
        if _ancestor_has_symlink(path, userdata):
            return
        try:
            mtime = float(path.stat().st_mtime)
            raw = bounded_read_bytes(path, max_bytes=_MAX_TIMELINE_BYTES)
            obj = json.loads(raw.decode("utf-8", errors="replace"))
        except Exception:
            return
        if not isinstance(obj, dict):
            return
        date_ts = _parse_int_field(obj.get("daterecorded"))
        if not date_ts or date_ts <= 0:
            date_ts = int(mtime) if mtime > 0 else 0
        start_ms = _parse_int_field(obj.get("starttime"))
        end_ms = _parse_int_field(obj.get("endtime"))
        duration_min = 0
        if start_ms is not None and end_ms is not None and end_ms > start_ms >= 0:
            mins = round((end_ms - start_ms) / 60000.0)
            if 1 <= mins <= 24 * 60:
                duration_min = int(mins)
        entries = obj.get("entries")
        markers_count = 0
        marker_text = ""
        best_entry_time = -1
        if isinstance(entries, list):
            for item in entries[:1000]:
                if not isinstance(item, dict):
                    continue
                markers_count += 1
                raw_label = item.get("title") or item.get("description") or ""
                if isinstance(raw_label, str):
                    clean = _CTRL_RE.sub("", raw_label).strip()[:_MAX_MARKER_CHARS]
                    if clean:
                        etime = _parse_int_field(item.get("time"))
                        rank = etime if etime is not None and etime >= 0 else markers_count
                        if rank >= best_entry_time:
                            best_entry_time = rank
                            marker_text = clean
        rec = (date_ts, duration_min, markers_count, marker_text, mtime)
        prev = seen_timelines.get(path.name)
        if prev is None or (markers_count, bool(marker_text), date_ts, mtime) > (
            prev[2], bool(prev[3]), prev[0], prev[4]
        ):
            seen_timelines[path.name] = rec

    for userdata in _resolve_userdata_dirs(extra_userdata):
        for uid_dir in _uid_dirs(userdata):
            gr_dir = uid_dir / "gamerecordings"
            if gr_dir.is_symlink() or not gr_dir.is_dir():
                continue
            if _ancestor_has_symlink(gr_dir, userdata):
                continue

            tl_dir = gr_dir / "timelines"
            if not tl_dir.is_symlink() and tl_dir.is_dir() and not _ancestor_has_symlink(tl_dir, userdata):
                scanned = 0
                try:
                    for entry in tl_dir.iterdir():
                        if not tl_re.fullmatch(entry.name):
                            continue
                        scanned += 1
                        if scanned > _MAX_TIMELINE_SCAN:
                            break
                        _inspect_timeline(entry, userdata)
                except (OSError, PermissionError):
                    pass

            clips_dir = gr_dir / "clips"
            if not clips_dir.is_symlink() and clips_dir.is_dir() and not _ancestor_has_symlink(clips_dir, userdata):
                scanned = 0
                try:
                    for cdir in clips_dir.iterdir():
                        if not clip_re.fullmatch(cdir.name):
                            continue
                        scanned += 1
                        if scanned > _MAX_TIMELINE_SCAN:
                            break
                        if cdir.is_symlink() or not cdir.is_dir():
                            continue
                        clips_count += 1
                        ctl_dir = cdir / "timelines"
                        if ctl_dir.is_symlink() or not ctl_dir.is_dir():
                            continue
                        sub_scanned = 0
                        try:
                            for tl in ctl_dir.iterdir():
                                if not tl_re.fullmatch(tl.name):
                                    continue
                                sub_scanned += 1
                                if sub_scanned > 4:
                                    break
                                _inspect_timeline(tl, userdata)
                        except (OSError, PermissionError):
                            pass
                except (OSError, PermissionError):
                    pass

    out: dict = {}
    if clips_count > 0:
        out["recording_clips_count"] = clips_count
    if not seen_timelines:
        return out

    records = list(seen_timelines.values())
    latest = max(records, key=lambda r: (r[0], r[4]))
    if latest[0] > 0:
        out["last_recording_ts"] = latest[0]
    if latest[1] > 0:
        out["last_recording_duration_min"] = latest[1]

    with_markers = [r for r in records if r[2] > 0]
    if with_markers:
        best_m = max(with_markers, key=lambda r: (r[0], r[2], r[4]))
        out["recording_markers_count"] = best_m[2]

    with_text = [r for r in records if r[3]]
    if with_text:
        best_t = max(with_text, key=lambda r: (r[0], r[4]))
        out["last_recording_marker"] = best_t[3]

    return out


# ─── Public API ──────────────────────────────────────────────────────────────

def get_facts(appid: int, *, language: Optional[str] = None, extra_userdata: Optional[list] = None) -> dict:
    """
    Return a dict of local Steam facts for appid.  Never raises.

    Keys (all optional — omitted when not found):
      last_played_ts (int)             Unix timestamp of the last play session.
      playtime_minutes (int)           Total minutes played.
      has_screenshot (bool)            True if a screenshot or clip thumbnail exists.
      screenshot_mtime (float)         mtime of the most recent screenshot/clip thumb.
      screenshot_path (str)            Absolute path to screenshot — for local
                                       serving only, never shown in the UI.
      screenshot_source (str)          "screenshot" or "clip" (Game Recording fallback).
      achievements_unlocked (int)      Offline unlocked achievements count (> 0).
      achievements_total (int)         Total achievements defined in Steam schema.
      last_achievement_name (str)      Localized title of the latest unlocked achievement.
      last_achievement_ts (int)        Unix timestamp of the latest unlocked achievement.
      recording_clips_count (int)      Count of saved Steam Game Recording clips.
      last_recording_ts (int)          Unix timestamp of the latest recording timeline.
      last_recording_duration_min (int)Duration of the latest recording in minutes.
      recording_markers_count (int)    Timeline marker count on the latest marked recording.
      last_recording_marker (str)      Latest labeled Steam Timeline marker/event title.

    SteamID and OS username are never included in any returned value.
    """
    if not valid_appid(appid):
        return {}
    result: dict = {}
    try:
        last_played, playtime = _read_app_data(appid, extra_userdata=extra_userdata)
        if last_played:
            result["last_played_ts"] = last_played
        if playtime:
            result["playtime_minutes"] = playtime
    except Exception:
        pass
    try:
        shot = _latest_screenshot(appid, extra_userdata=extra_userdata)
        if shot is not None:
            mtime, path = shot
            result["has_screenshot"] = True
            result["screenshot_mtime"] = mtime
            result["screenshot_path"] = str(path)
            result["screenshot_source"] = "screenshot"
        else:
            clip = _latest_clip_thumbnail(appid, extra_userdata=extra_userdata)
            if clip is not None:
                mtime, path, _ud = clip
                result["has_screenshot"] = True
                result["screenshot_mtime"] = mtime
                result["screenshot_path"] = str(path)
                result["screenshot_source"] = "clip"
    except Exception:
        pass
    try:
        ach = _read_local_achievements(appid, language=language, extra_userdata=extra_userdata)
        if ach:
            result.update(ach)
    except Exception:
        pass
    try:
        rec = _read_recording_context(appid, extra_userdata=extra_userdata)
        if rec:
            result.update(rec)
    except Exception:
        pass
    try:
        auto_ctrl = _read_steam_input_controls(appid, language=language, extra_userdata=extra_userdata)
        if auto_ctrl:
            result["auto_controls"] = auto_ctrl
    except Exception:
        pass
    return result


def _thumbnail_data_url(data, ffmpeg=None):
    """Use the existing optional media tool; never fall back to a full image."""
    tool = ffmpeg or shutil.which('ffmpeg')
    if not tool:
        return None
    from standalone_media import _clean_child_env
    options = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
    try:
        result = subprocess.run(
            [str(tool), '-v', 'error', '-nostdin', '-max_alloc', '67108864',
             '-threads', '1', '-protocol_whitelist', 'pipe', '-f', 'image2pipe', '-i', 'pipe:0', '-frames:v', '1',
             '-vf', 'scale=80:48:force_original_aspect_ratio=decrease,pad=80:48:(ow-iw)/2:(oh-ih)/2',
             '-threads', '1', '-pix_fmt', 'rgb24', '-f', 'image2pipe', '-vcodec', 'png', 'pipe:1'],
            input=data, capture_output=True, timeout=3, env=_clean_child_env(), **options)
    except (OSError, subprocess.SubprocessError):
        return None
    small = result.stdout
    if (result.returncode or len(small) > _MAX_PREVIEW_BYTES or len(small) < 24
            or not small.startswith(_PNG_MAGIC) or struct.unpack('>II', small[16:24]) != (80, 48)):
        return None
    return 'data:image/png;base64,' + base64.b64encode(small).decode('ascii')


def _steam_thumbnail(path: Path, userdata: Path):
    """Steam keeps a small copy of every screenshot in screenshots/thumbnails/<same name>."""
    thumb = path.parent / "thumbnails" / path.name
    try:
        if thumb.is_symlink() or not thumb.is_file() or _ancestor_has_symlink(thumb, userdata):
            return None
        info = thumb.stat()
    except OSError:
        return None
    return (thumb, info) if 0 < info.st_size <= _PASSTHROUGH_PREVIEW_BYTES else None


def read_latest_screenshot_preview(appid: int, *, extra_userdata: Optional[list] = None, ffmpeg=None) -> dict:
    """
    Return a small data-URL preview, cached by path/mtime/size (32 entries): Steam's own thumbnail when it exists,
    else an 80x48 PNG from the optional encoder, else a tiny original. Never send a large original.

    Security guarantees:
    - Only .jpg/.jpeg/.png files inside Steam screenshots or gamerecordings/clips.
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
    source = "screenshot"

    for userdata in _resolve_userdata_dirs(extra_userdata):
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
        clip = _latest_clip_thumbnail(appid, extra_userdata=extra_userdata)
        if clip is not None:
            best_mtime, best_path, best_userdata = clip
            source = "clip"

    if best_path is None or best_mtime is None or best_userdata is None:
        return {"ok": False, "error": "not_found"}

    if _ancestor_has_symlink(best_path, best_userdata):
        return {"ok": False, "error": "symlink_in_path"}

    try:
        info = best_path.stat()
        size = info.st_size
    except OSError:
        return {"ok": False, "error": "stat_failed"}
    if size > _MAX_SCREENSHOT_BYTES:
        return {"ok": False, "error": "too_large"}

    thumb = _steam_thumbnail(best_path, best_userdata) if source == "screenshot" else None
    read_path, read_info = thumb if thumb else (best_path, info)
    key = (str(read_path), read_info.st_mtime_ns, read_info.st_size)
    with _PREVIEW_LOCK:
        cached = _PREVIEW_CACHE.get(key)
        if cached is None:
            try:
                data = bounded_read_bytes(read_path, max_bytes=_MAX_SCREENSHOT_BYTES)
            except (OSError, ValueError):
                return {"ok": False, "error": "read_failed"}
            if data.startswith(_JPEG_MAGIC):
                mime = "image/jpeg"
            elif data.startswith(_PNG_MAGIC):
                mime = "image/png"
            else:
                return {"ok": False, "error": "invalid_magic"}
            if len(data) <= _PASSTHROUGH_PREVIEW_BYTES:
                data_url = "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")
            else:
                mime, data_url = "image/png", _thumbnail_data_url(data, ffmpeg)
            if data_url is None:
                return {"ok": False, "error": "thumbnail_unavailable"}
            cached = _PREVIEW_CACHE[key] = (mime, data_url)
            while len(_PREVIEW_CACHE) > 32:
                _PREVIEW_CACHE.popitem(last=False)
        _PREVIEW_CACHE.move_to_end(key)
    mime, data_url = cached
    return {"ok": True, "mime": mime, "data_url": data_url, "mtime": int(best_mtime), "source": source}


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
