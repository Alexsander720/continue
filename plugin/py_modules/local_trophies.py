"""Universal local trophies & achievements reader (RPCS3, shadPS4, local packs, opt-in RetroAchievements).

Modeled on proven console/port trophy layouts (TROPCONF.SFM + TROPUSR.DAT,
shadPS4 TROP.XML, and declarative JSON + unlock log packs) so Non-Steam and
emulator games get working Steam-grade trophy progress and full lists on both
Steam Deck and Windows/Linux PC Big Picture.

Security & privacy contract:
  - 100% offline by default. Opt-in RetroAchievements requires explicit user
    consent (ra_enabled=True) and local credentials in DATA/ra_secret.json
    (never exported in profile_sync or LAN sync, never logged or returned).
  - Strictly read-only on emulator directories; bounded reads, Name Surrogate
    reparse guards (0x20000000), XML parsed via stdlib xml.parsers.expat
    (works even when xml.etree is stripped in Decky Python 3.14).
  - Never returns or logs filesystem paths, SteamIDs, OS usernames, or API keys.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
from itertools import islice
import os
import re
import ssl
import struct
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional
import pyexpat as expat

from ddsaves._engines import bounded_read_bytes
from non_steam_resolver import _is_unsafe_path, title_id_matches, title_match_rank
from sfw import valid_appid

_MAX_XML_BYTES = 2 * 1024 * 1024
_MAX_TROPUSR_BYTES = 2 * 1024 * 1024
_MAX_PACK_BYTES = 2 * 1024 * 1024
_MAX_LOG_BYTES = 512 * 1024
_MAX_ICON_BYTES = 64 * 1024
_MAX_ITEMS = 250
_MAX_DIR_SCAN = 256
_MAX_TITLE_CHARS = 140
_MAX_DESC_CHARS = 320
_MAX_RA_RESPONSE_BYTES = 2 * 1024 * 1024
_RA_CACHE_TTL_SEC = 900.0
_RA_BACKOFF_SEC = 180.0
_GREGORIAN_EPOCH_DIFF_SEC = 62135596800
_MIN_UNIX_TS = 946684800   # 2000-01-01
_MAX_UNIX_TS = 4102444800  # 2100-01-01

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_JPEG_MAGIC = b"\xff\xd8\xff"
_TROPUSR_MAGIC = b"\x81\x8f\x54\xad"
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_TROPHY_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,31}\Z")
_LOG_LINE_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9_.:-]{0,31})\s+([0-9]{1,12})\s*\Z")
_ICON_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}\.(?:png|jpg|jpeg)\Z", re.IGNORECASE)

_GRADE_MAP = {
    "p": "platinum", "platinum": "platinum",
    "g": "gold", "gold": "gold",
    "s": "silver", "silver": "silver",
    "b": "bronze", "bronze": "bronze",
    "achievement": "achievement",
}
_VALID_GRADES = ("platinum", "gold", "silver", "bronze")

# PlayStation TROP_XX.SFM language file suffixes matching Continue?'s 7 UI languages.
_PS_LANG_SFM = {
    "en": ("TROP_01.SFM", "TROP_18.SFM", "TROPCONF.SFM"),
    "ru": ("TROP_08.SFM", "TROPCONF.SFM"),
    "uk": ("TROP_08.SFM", "TROPCONF.SFM"),
    "de": ("TROP_04.SFM", "TROPCONF.SFM"),
    "es": ("TROP_03.SFM", "TROP_20.SFM", "TROPCONF.SFM"),
    "pt-br": ("TROP_17.SFM", "TROP_07.SFM", "TROPCONF.SFM"),
    "zh-cn": ("TROP_11.SFM", "TROP_10.SFM", "TROPCONF.SFM"),
}

_RA_LOCK = threading.Lock()
_RA_CRED_LOCK = threading.RLock()
_RA_BACKOFF_UNTIL: dict[int, float] = {}


def canonical_trophy_id(raw_id: Any) -> str:
    """Validate and canonicalize a trophy ID across packs, logs, watchers, and CLI."""
    if raw_id is None or isinstance(raw_id, bool):
        return ""
    s = str(raw_id).strip()
    if not s or not _TROPHY_ID_RE.fullmatch(s):
        return ""
    return str(int(s)) if s.isdigit() else s


def _replace_with_retry(src: str, dst: str, attempts: int = 5) -> None:
    last_err: Optional[OSError] = None
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.015 * (attempt + 1))
    if last_err is not None:
        raise last_err


def _clean(raw: Any, limit: int) -> str:
    if not isinstance(raw, str):
        return ""
    s = raw.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    s = _CTRL_RE.sub("", s)
    return re.sub(r"\s{2,}", " ", s).strip()[:limit]


def _active_lang(language: Optional[str] = None) -> str:
    code = (language or os.environ.get("CONTINUE_LANG") or "en").strip().lower()
    return code if code in _PS_LANG_SFM else "en"


def _pick_i18n(val: Any, lg: str, limit: int) -> str:
    if isinstance(val, str):
        return _clean(val, limit)
    if isinstance(val, dict):
        for k in dict.fromkeys((lg, "en", "ru")):
            v = val.get(k)
            if isinstance(v, str) and v.strip():
                return _clean(v, limit)
        for v in val.values():
            if isinstance(v, str) and v.strip():
                return _clean(v, limit)
    return ""


def _read_icon_data_url(icon_path: Path, root: Path) -> Optional[str]:
    if _is_unsafe_path(icon_path, root) or not icon_path.is_file():
        return None
    try:
        data = bounded_read_bytes(icon_path, max_bytes=_MAX_ICON_BYTES)
    except (OSError, ValueError):
        return None
    if data[:8] == _PNG_MAGIC:
        mime = "image/png"
    elif data[:3] == _JPEG_MAGIC:
        mime = "image/jpeg"
    else:
        return None
    return "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")


def _parse_ps_timestamp(raw: Any) -> int:
    """Convert PS3/PS4 Gregorian microseconds, ISO timestamp, or Unix seconds to Unix seconds."""
    if isinstance(raw, int):
        if raw <= 0:
            return 0
        if _MIN_UNIX_TS <= raw <= _MAX_UNIX_TS:
            return raw
        # PS3/PS4 microseconds since 0001-01-01
        unix_s = (raw // 1_000_000) - _GREGORIAN_EPOCH_DIFF_SEC
        if _MIN_UNIX_TS <= unix_s <= _MAX_UNIX_TS:
            return int(unix_s)
        # Milliseconds since Unix epoch
        unix_ms = raw // 1000
        if _MIN_UNIX_TS <= unix_ms <= _MAX_UNIX_TS:
            return int(unix_ms)
        return 0
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return 0
        if s.isdigit():
            return _parse_ps_timestamp(int(s))
        try:
            stamp = datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith(("Z", "z")) else s)
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            ts = stamp.timestamp()
            if _MIN_UNIX_TS <= ts <= _MAX_UNIX_TS:
                return int(ts)
        except (ValueError, OverflowError, OSError):
            return 0
    return 0


def _parse_trophy_xml(data: bytes) -> tuple[str, list[dict[str, Any]]]:
    """Parse RPCS3 TROPCONF.SFM or shadPS4 TROP.XML safely using stdlib pyexpat."""
    if not isinstance(data, (bytes, bytearray)) or not data or len(data) > _MAX_XML_BYTES:
        return "", []
    # Strip leading NUL/BOM padding if present
    raw = bytes(data).lstrip(b"\x00\xef\xbb\xbf")
    low_head = raw[:4096].lower()
    if b"<!doctype" in low_head or b"<!entity" in low_head:
        return "", []
    title_parts: list[str] = []
    items: list[dict[str, Any]] = []
    state: dict[str, Any] = {"tag": None, "trophy": None, "buf": []}

    def start(name: str, attrs: dict[str, str]):
        lname = name.lower()
        state["tag"] = lname
        state["buf"] = []
        if lname == "trophy":
            tid = str(attrs.get("id", "")).strip()
            grade = _GRADE_MAP.get(str(attrs.get("ttype", "B")).strip().lower(), "bronze")
            hidden = str(attrs.get("hidden", "no")).strip().lower() in ("yes", "true", "1")
            unlocked_attr = str(attrs.get("unlocked", "")).strip().lower()
            unlocked = unlocked_attr in ("yes", "true", "1")
            ts = _parse_ps_timestamp(attrs.get("timestamp") or attrs.get("unlocktime") or "")
            state["trophy"] = {
                "id": tid,
                "grade": grade,
                "hidden": hidden,
                "unlocked": unlocked,
                "unlock_time": ts if unlocked else 0,
                "name": "",
                "desc": "",
            }

    def char_data(chunk: str):
        if state["tag"] in ("title-name", "name", "detail"):
            if len(state["buf"]) < 256:
                state["buf"].append(chunk)

    def end(name: str):
        lname = name.lower()
        text = "".join(state["buf"])
        if lname == "title-name" and not title_parts:
            title_parts.append(_clean(text, _MAX_TITLE_CHARS))
        elif state["trophy"] is not None:
            if lname == "name":
                state["trophy"]["name"] = _clean(text, _MAX_TITLE_CHARS)
            elif lname == "detail":
                state["trophy"]["desc"] = _clean(text, _MAX_DESC_CHARS)
            elif lname == "trophy":
                if len(items) < _MAX_ITEMS and state["trophy"]["id"]:
                    items.append(state["trophy"])
                state["trophy"] = None
        state["tag"] = None
        state["buf"] = []

    def _forbid_dtd(*_args):
        raise ValueError("doctype_disallowed")

    try:
        parser = expat.ParserCreate("utf-8")
        parser.StartDoctypeDeclHandler = _forbid_dtd
        parser.EntityDeclHandler = _forbid_dtd
        parser.StartElementHandler = start
        parser.EndElementHandler = end
        parser.CharacterDataHandler = char_data
        parser.Parse(raw, True)
    except (expat.ExpatError, ValueError):
        return "", []
    return (title_parts[0] if title_parts else ""), items


def parse_rpcs3_tropusr(data: bytes, *, strict: bool = False) -> dict[int, int]:
    """Parse RPCS3 PS3 TROPUSR.DAT binary unlock database -> {trophy_id: unix_ts}.

    Supports standard Sony PS3 TROPUSR.DAT chunked record layout (magic 81 8F 54 AD,
    record type 6 = trophy unlock info entry with 96-byte payload). When strict=True,
    raises ValueError on truncated headers/records/trailing bytes (used by live watcher).
    """
    if not isinstance(data, (bytes, bytearray)) or len(data) < 64 or len(data) > _MAX_TROPUSR_BYTES:
        if strict:
            raise ValueError("Truncated or oversized TROPUSR.DAT")
        return {}
    if data[:4] != _TROPUSR_MAGIC:
        if strict:
            raise ValueError("Invalid TROPUSR.DAT magic")
        return {}
    n = len(data)
    unlocked: dict[int, int] = {}
    pos = 64
    records_read = 0
    while pos + 16 <= n and records_read < 4096:
        rec_type, rec_size, _seq, _res = struct.unpack_from(">IIII", data, pos)
        pos += 16
        records_read += 1
        if rec_size == 0 or pos + rec_size > n:
            if strict:
                raise ValueError("Truncated TROPUSR.DAT record")
            break
        if rec_type == 6 and rec_size >= 32:
            # Record Type 6 (Trophy Info Entry):
            # +0x00 uint32 trophy_id, +0x10 uint32 unlocked_flag, +0x18 uint64 timestamp
            tid = struct.unpack_from(">I", data, pos)[0]
            flag = struct.unpack_from(">I", data, pos + 16)[0]
            ts_raw = struct.unpack_from(">Q", data, pos + 24)[0]
            if tid < 1000 and flag != 0:
                unlocked[tid] = _parse_ps_timestamp(ts_raw)
        pos += rec_size
    if strict and pos != n:
        raise ValueError("Truncated trailing bytes in TROPUSR.DAT")
    return unlocked


def parse_unlock_log(data: bytes) -> dict[str, int]:
    """Parse plain-text trophy unlock log ('<id> <unix_ts>' per line)."""
    if not isinstance(data, (bytes, bytearray)) or not data or len(data) > _MAX_LOG_BYTES:
        return {}
    out: dict[str, int] = {}
    for line in data.decode("utf-8", errors="replace").splitlines()[:2000]:
        m = _LOG_LINE_RE.match(line)
        if m:
            tid = canonical_trophy_id(m.group(1))
            if tid:
                out.setdefault(tid, _parse_ps_timestamp(int(m.group(2))))
    return out


def _finalize_trophy_set(
    source: str,
    title: str,
    raw_items: list[dict[str, Any]],
    *,
    include_items: bool,
) -> dict[str, Any]:
    items = raw_items[:_MAX_ITEMS]
    total = len(items)
    unlocked_items = [it for it in items if it.get("unlocked")]
    unlocked_count = len(unlocked_items)
    pct = round(unlocked_count * 100.0 / total, 1) if total > 0 else 0.0
    graded = any(it.get("grade") in _VALID_GRADES for it in items)
    grades: dict[str, dict[str, int]] = {}
    if graded:
        for g in _VALID_GRADES:
            sub = [it for it in items if it.get("grade") == g]
            grades[g] = {"got": sum(1 for it in sub if it.get("unlocked")), "total": len(sub)}

    recent_sorted = sorted(unlocked_items, key=lambda it: -(int(it.get("unlock_time") or 0)))
    latest = recent_sorted[0] if recent_sorted else None
    summary: dict[str, Any] = {
        "source": source,
        "title": _clean(title, _MAX_TITLE_CHARS),
        "unlocked": unlocked_count,
        "total": total,
        "pct": pct,
        "graded": graded,
        "grades": grades,
        "latest_name": latest["name"] if latest else "",
        "latest_ts": int(latest.get("unlock_time") or 0) if latest else 0,
    }
    if not include_items:
        return summary
    summary["items"] = items
    return summary


# ─── Source 1: RPCS3 (PS3) & Source 2: shadPS4 (PS4) ────────────────────────

def _home_dir() -> Path:
    try:
        from ddsaves._common import deck_home
        return deck_home()
    except Exception:
        return Path.home()


def _rpcs3_trophy_roots(
    roots_override: Optional[list[Path]] = None,
    data_dir: Optional[Path | str] = None,
) -> list[Path]:
    if roots_override is not None:
        return [Path(p) for p in roots_override]
    explicit = os.environ.get("CONTINUE_RPCS3_TROPHY_DIR")
    candidates: list[Path] = [Path(explicit)] if explicit else []
    if data_dir is not None:
        try:
            import emulator_saves as es
            for emu_key in ("rpcs3", "custom"):
                for cr in es._emu_save_roots(emu_key, data_dir=data_dir):
                    pcr = Path(cr)
                    candidates.extend([
                        pcr.parent / "trophy",
                        pcr / "trophy",
                        pcr / "dev_hdd0" / "home" / "00000001" / "trophy",
                    ])
        except Exception:
            pass
    home = _home_dir()
    appdata = Path(os.environ.get("APPDATA", "")) if os.environ.get("APPDATA") else None
    localapp = Path(os.environ.get("LOCALAPPDATA", "")) if os.environ.get("LOCALAPPDATA") else None
    if sys.platform == "win32":
        if appdata:
            candidates.append(appdata / "rpcs3" / "dev_hdd0" / "home" / "00000001" / "trophy")
        if localapp:
            candidates.append(localapp / "rpcs3" / "dev_hdd0" / "home" / "00000001" / "trophy")
    candidates.extend([
        home / ".config" / "rpcs3" / "dev_hdd0" / "home" / "00000001" / "trophy",
        home / ".var" / "app" / "net.rpcs3.RPCS3" / "config" / "rpcs3" / "dev_hdd0" / "home" / "00000001" / "trophy",
    ])
    out: list[Path] = []
    seen: set[str] = set()
    for p in candidates:
        if _is_unsafe_path(p) or not p.is_dir():
            continue
        key = os.path.normcase(str(p))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def _shadps4_trophy_roots(
    roots_override: Optional[list[Path]] = None,
    data_dir: Optional[Path | str] = None,
) -> list[Path]:
    if roots_override is not None:
        return [Path(p) for p in roots_override]
    explicit = os.environ.get("CONTINUE_SHADPS4_TROPHY_DIR")
    candidates: list[Path] = [Path(explicit)] if explicit else []
    if data_dir is not None:
        try:
            import emulator_saves as es
            for emu_key in ("shadps4", "custom"):
                for cr in es._emu_save_roots(emu_key, data_dir=data_dir):
                    pcr = Path(cr)
                    candidates.extend([
                        pcr,
                        pcr / "game_data",
                        pcr / "user" / "game_data",
                        pcr / "user" / "trophy",
                        pcr.parent / "game_data",
                        pcr.parent / "trophy",
                    ])
        except Exception:
            pass
    home = _home_dir()
    appdata = Path(os.environ.get("APPDATA", "")) if os.environ.get("APPDATA") else None
    if sys.platform == "win32" and appdata:
        candidates.extend([
            appdata / "shadPS4" / "user" / "game_data",
            appdata / "shadPS4" / "game_data",
            appdata / "shadPS4" / "user" / "trophy",
        ])
    candidates.extend([
        home / ".local" / "share" / "shadPS4" / "user" / "game_data",
        home / ".local" / "share" / "shadPS4" / "game_data",
        home / ".local" / "share" / "shadPS4" / "user" / "trophy",
    ])
    out: list[Path] = []
    seen: set[str] = set()
    for p in candidates:
        if _is_unsafe_path(p) or not p.is_dir():
            continue
        key = os.path.normcase(str(p))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def _trophy_match_rank(folder_name: str, xml_title: str, title_id: Optional[str], display_name: str) -> int:
    if title_id_matches(folder_name, title_id):
        return 3
    return title_match_rank(xml_title, display_name)


def rpcs3_sfo_title_for_serial(
    serial: Optional[str],
    *,
    roots_override: Optional[list[Path]] = None,
    data_dir: Optional[Path | str] = None,
) -> str:
    """Resolve a PS3 disc/digital serial (e.g. BLUS30428) to its savedata PARAM.SFO TITLE."""
    norm = re.sub(r"[^A-Z0-9]", "", str(serial or "").upper())
    if len(norm) < 7 or norm.startswith("NPWR"):
        return ""
    try:
        import emulator_saves as es
    except Exception:
        return ""
    sd_roots: list[Path] = []
    seen_roots: set[str] = set()

    def _add_sd(cand: Path) -> None:
        try:
            key = os.path.normcase(str(cand))
        except Exception:
            return
        if key not in seen_roots:
            seen_roots.add(key)
            sd_roots.append(cand)

    for t_root in _rpcs3_trophy_roots(roots_override, data_dir=data_dir):
        _add_sd(Path(t_root).parent / "savedata")
    if roots_override is None:
        try:
            for sr in es._emu_save_roots("rpcs3", data_dir=data_dir):
                _add_sd(Path(sr))
        except Exception:
            pass
        if data_dir is not None:
            try:
                for cr in es._emu_save_roots("custom", data_dir=data_dir):
                    pcr = Path(cr)
                    _add_sd(pcr)
                    _add_sd(pcr / "savedata")
                    _add_sd(pcr / "dev_hdd0" / "home" / "00000001" / "savedata")
            except Exception:
                pass

    for sd_root in sd_roots:
        if _is_unsafe_path(sd_root) or not sd_root.is_dir():
            continue
        try:
            folders = sorted(islice(sd_root.iterdir(), _MAX_DIR_SCAN), key=lambda p: p.name)
        except OSError:
            continue
        for folder in folders:
            if _is_unsafe_path(folder, sd_root) or not folder.is_dir():
                continue
            fname_norm = re.sub(r"[^A-Z0-9]", "", folder.name.upper())
            if not fname_norm.startswith(norm):
                continue
            sfo = folder / "PARAM.SFO"
            if _is_unsafe_path(sfo, sd_root) or not sfo.is_file():
                continue
            try:
                raw = bounded_read_bytes(sfo, max_bytes=262144)
                meta = es.parse_param_sfo(raw)
            except (OSError, ValueError):
                continue
            title = str(meta.get("TITLE") or "").strip()
            if title:
                return title
    return ""


def read_rpcs3_trophies(
    *,
    title_id: Optional[str] = None,
    display_name: str = "",
    language: Optional[str] = None,
    include_items: bool = True,
    roots_override: Optional[list[Path]] = None,
    data_dir: Optional[Path | str] = None,
) -> Optional[dict[str, Any]]:
    lg = _active_lang(language)
    sfm_names = _PS_LANG_SFM.get(lg, ("TROPCONF.SFM",))
    sfo_title: Optional[str] = None
    best: Optional[tuple[int, float, Path, Path, str, list[dict[str, Any]]]] = None
    for root in _rpcs3_trophy_roots(roots_override, data_dir=data_dir):
        if _is_unsafe_path(root) or not root.is_dir():
            continue
        try:
            folders = sorted(islice(root.iterdir(), _MAX_DIR_SCAN), key=lambda p: p.name)
        except OSError:
            continue
        for folder in folders:
            if _is_unsafe_path(folder, root) or not folder.is_dir():
                continue
            sfm_path = None
            for cand_name in sfm_names:
                cand = folder / cand_name
                if not _is_unsafe_path(cand, root) and cand.is_file():
                    sfm_path = cand
                    break
            if sfm_path is None:
                continue
            try:
                xml_bytes = bounded_read_bytes(sfm_path, max_bytes=_MAX_XML_BYTES)
            except (OSError, ValueError):
                continue
            title, items = _parse_trophy_xml(xml_bytes)
            if not items:
                continue
            rank = _trophy_match_rank(folder.name, title, title_id, display_name)
            if rank <= 0 and title_id:
                if sfo_title is None:
                    sfo_title = rpcs3_sfo_title_for_serial(title_id, roots_override=roots_override, data_dir=data_dir)
                if sfo_title:
                    rank = title_match_rank(title, sfo_title)
            if rank <= 0:
                continue
            fresh_ts = 0.0
            usr_cand = folder / "TROPUSR.DAT"
            for mpath in (usr_cand, sfm_path):
                if not _is_unsafe_path(mpath, root) and mpath.is_file():
                    try:
                        fresh_ts = max(fresh_ts, mpath.stat().st_mtime)
                    except OSError:
                        pass
            if best is None or (rank, fresh_ts) > (best[0], best[1]):
                best = (rank, fresh_ts, root, folder, title, items)
    if best is None:
        return None
    _rank, _fresh_ts, root, folder, title, items = best
    # Merge unlock status from TROPUSR.DAT (binary) and optional .log fallback
    unlocks: dict[int, int] = {}
    usr = folder / "TROPUSR.DAT"
    if not _is_unsafe_path(usr, root) and usr.is_file():
        try:
            unlocks.update(parse_rpcs3_tropusr(bounded_read_bytes(usr, max_bytes=_MAX_TROPUSR_BYTES)))
        except (OSError, ValueError):
            pass
    out_items: list[dict[str, Any]] = []
    for it in items:
        raw_id = str(it["id"])
        if not re.fullmatch(r"[0-9]{1,9}", raw_id):
            continue
        tid_int = int(raw_id)
        is_unlocked = bool(it["unlocked"]) or (tid_int in unlocks)
        uts = unlocks.get(tid_int, int(it.get("unlock_time") or 0)) if is_unlocked else 0
        row: dict[str, Any] = {
            "id": str(tid_int if tid_int >= 0 else it["id"]),
            "name": it["name"],
            "desc": it["desc"],
            "grade": it["grade"],
            "hidden": bool(it["hidden"]),
            "unlocked": is_unlocked,
            "unlock_time": uts,
        }
        if include_items and tid_int >= 0:
            icon_p = folder / f"TROP{tid_int:03d}.PNG"
            data_url = _read_icon_data_url(icon_p, root)
            if data_url:
                row["icon_data_url"] = data_url
        out_items.append(row)
    return _finalize_trophy_set("rpcs3", title or display_name, out_items, include_items=include_items)


def read_shadps4_trophies(
    *,
    title_id: Optional[str] = None,
    display_name: str = "",
    language: Optional[str] = None,
    include_items: bool = True,
    roots_override: Optional[list[Path]] = None,
    data_dir: Optional[Path | str] = None,
) -> Optional[dict[str, Any]]:
    _ = _active_lang(language)
    best: Optional[tuple[int, float, Path, Path, str, list[dict[str, Any]]]] = None
    for root in _shadps4_trophy_roots(roots_override, data_dir=data_dir):
        if _is_unsafe_path(root) or not root.is_dir():
            continue
        try:
            folders = sorted(islice(root.iterdir(), _MAX_DIR_SCAN), key=lambda p: p.name)
        except OSError:
            continue
        for folder in folders:
            if _is_unsafe_path(folder, root) or not folder.is_dir():
                continue
            xml_candidates = (
                folder / "trophyfiles" / "trophy00" / "Xml" / "TROP.XML",
                folder / "trophy00" / "Xml" / "TROP.XML",
                folder / "Xml" / "TROP.XML",
                folder / "TROP.XML",
            )
            xml_path = None
            for cand in xml_candidates:
                if not _is_unsafe_path(cand, root) and cand.is_file():
                    xml_path = cand
                    break
            if xml_path is None:
                continue
            try:
                xml_bytes = bounded_read_bytes(xml_path, max_bytes=_MAX_XML_BYTES)
            except (OSError, ValueError):
                continue
            title, items = _parse_trophy_xml(xml_bytes)
            if not items:
                continue
            rank = _trophy_match_rank(folder.name, title, title_id, display_name)
            if rank <= 0:
                continue
            fresh_ts = 0.0
            try:
                fresh_ts = xml_path.stat().st_mtime
            except OSError:
                pass
            if best is None or (rank, fresh_ts) > (best[0], best[1]):
                best = (rank, fresh_ts, root, xml_path, title, items)
    if best is None:
        return None
    _rank, _fresh_ts, root, xml_path, title, items = best
    icons_dir = xml_path.parent.parent / "Icons"
    out_items: list[dict[str, Any]] = []
    for it in items:
        raw_id = str(it["id"])
        if not re.fullmatch(r"[0-9]{1,9}", raw_id):
            continue
        tid_int = int(raw_id)
        row: dict[str, Any] = {
            "id": str(tid_int if tid_int >= 0 else it["id"]),
            "name": it["name"],
            "desc": it["desc"],
            "grade": it["grade"],
            "hidden": bool(it["hidden"]),
            "unlocked": bool(it["unlocked"]),
            "unlock_time": int(it.get("unlock_time") or 0) if it["unlocked"] else 0,
        }
        if include_items and tid_int >= 0 and icons_dir.is_dir() and not _is_unsafe_path(icons_dir, root):
            for fname in (f"TROP{tid_int:03d}.PNG", f"trop{tid_int:03d}.png"):
                data_url = _read_icon_data_url(icons_dir / fname, root)
                if data_url:
                    row["icon_data_url"] = data_url
                    break
        out_items.append(row)
    return _finalize_trophy_set("shadps4", title or display_name, out_items, include_items=include_items)


# ─── Source 3: Universal Local Trophy Pack (DATA/trophies/<appid>.json + .log) ─

def read_local_trophy_pack(
    data_dir: Path | str,
    appid: Any,
    *,
    language: Optional[str] = None,
    include_items: bool = True,
) -> Optional[dict[str, Any]]:
    """Read declarative local trophy pack DATA/trophies/<appid>.json (+ optional <appid>.log)."""
    if isinstance(appid, bool) or not valid_appid(appid):
        return None
    aid_str = str(int(appid))
    root = Path(data_dir)
    tdir = root / "trophies"
    if _is_unsafe_path(tdir, root) or not tdir.is_dir():
        return None
    pack_path = tdir / f"{aid_str}.json"
    if _is_unsafe_path(pack_path, root) or not pack_path.is_file():
        return None
    try:
        doc = json.loads(bounded_read_bytes(pack_path, max_bytes=_MAX_PACK_BYTES).decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(doc, dict):
        return None
    raw_items = doc.get("items") or doc.get("all")
    if not isinstance(raw_items, list) or not raw_items:
        return None

    # Optional append-only unlock log (<id> <unix_ts>)
    log_unlocks: dict[str, int] = {}
    log_path = tdir / f"{aid_str}.log"
    if not _is_unsafe_path(log_path, root) and log_path.is_file():
        try:
            log_unlocks = parse_unlock_log(bounded_read_bytes(log_path, max_bytes=_MAX_LOG_BYTES))
        except (OSError, ValueError):
            log_unlocks = {}

    lg = _active_lang(language)
    title = _pick_i18n(doc.get("title"), lg, _MAX_TITLE_CHARS)
    icons_dir = tdir / aid_str
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw_items[:_MAX_ITEMS]):
        if not isinstance(entry, dict):
            continue
        raw_id = entry.get("id", idx)
        tid = canonical_trophy_id(raw_id)
        if not tid or tid in seen_ids:
            continue
        name = _pick_i18n(entry.get("name"), lg, _MAX_TITLE_CHARS)
        if not name:
            continue
        seen_ids.add(tid)
        desc = _pick_i18n(entry.get("desc") or entry.get("description"), lg, _MAX_DESC_CHARS)
        grade = _GRADE_MAP.get(str(entry.get("grade") or "achievement").strip().lower(), "achievement")
        hidden = entry.get("hidden") is True
        unlocked = entry.get("unlocked") is True or (tid in log_unlocks)
        uts = log_unlocks.get(tid) if tid in log_unlocks else _parse_ps_timestamp(entry.get("unlock_time"))
        row: dict[str, Any] = {
            "id": tid,
            "name": name,
            "desc": desc,
            "grade": grade,
            "hidden": hidden,
            "unlocked": unlocked,
            "unlock_time": int(uts or 0) if unlocked else 0,
        }
        if include_items:
            icon_name = entry.get("icon")
            if isinstance(icon_name, str) and _ICON_NAME_RE.fullmatch(icon_name) and icons_dir.is_dir():
                data_url = _read_icon_data_url(icons_dir / icon_name, root)
                if data_url:
                    row["icon_data_url"] = data_url
        items.append(row)
    if not items:
        return None
    return _finalize_trophy_set("pack", title, items, include_items=include_items)


# ─── Source 4: Opt-in RetroAchievements (OFF by default, strict HTTPS + cache) ─

def _ra_secret_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / "ra_secret.json"


def _ra_cache_path(data_dir: Path | str, ra_game_id: int) -> Path:
    return Path(data_dir) / "ra_cache" / f"{int(ra_game_id)}.json"


def load_ra_credentials(data_dir: Path | str) -> tuple[str, str]:
    with _RA_CRED_LOCK:
        path = _ra_secret_path(data_dir)
        if _is_unsafe_path(path, Path(data_dir)) or not path.is_file():
            return "", ""
        try:
            doc = json.loads(bounded_read_bytes(path, max_bytes=8192).decode("utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            return "", ""
        if not isinstance(doc, dict):
            return "", ""
        user = str(doc.get("username") or "").strip()
        key = str(doc.get("api_key") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,40}", user) or not re.fullmatch(r"[A-Za-z0-9]{16,64}", key):
            return "", ""
        return user, key


def _invalidate_ra_cache(root: Path) -> None:
    """Discard progress on an identity change; never use credentials in cache names."""
    cache_dir = root / "ra_cache"
    if _is_unsafe_path(cache_dir, root) or not cache_dir.is_dir():
        return
    with _RA_LOCK:
        for path in cache_dir.glob("*.json"):
            if not _is_unsafe_path(path, root):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass  # Username-bound envelopes also reject leftover entries.


def save_ra_credentials(data_dir: Path | str, username: str, api_key: str) -> dict[str, Any]:
    root = Path(data_dir)
    if _is_unsafe_path(root):
        raise ValueError("Unsafe data directory")
    root.mkdir(parents=True, exist_ok=True)
    dest = _ra_secret_path(root)
    if _is_unsafe_path(dest, root):
        raise ValueError("Unsafe credential path")
    u = str(username or "").strip()
    k = str(api_key or "").strip()
    if not u and not k:
        with _RA_CRED_LOCK:
            _invalidate_ra_cache(root)
            try:
                dest.unlink(missing_ok=True)
            except OSError:
                pass
        return {"ok": True, "configured": False}
    if not re.fullmatch(r"[A-Za-z0-9_.-]{2,40}", u):
        raise ValueError("Invalid RetroAchievements username")
    if not re.fullmatch(r"[A-Za-z0-9]{16,64}", k):
        raise ValueError("Invalid RetroAchievements API key")
    payload = json.dumps({"username": u, "api_key": k}, sort_keys=True).encode("utf-8")
    with _RA_CRED_LOCK:
        previous_user, _ = load_ra_credentials(root)
        fd, tmp_name = tempfile.mkstemp(prefix=".ra_secret.", suffix=".tmp", dir=str(root))
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
            if os.name != "nt":
                try:
                    os.chmod(tmp, 0o600)
                except OSError:
                    pass
            _replace_with_retry(str(tmp), str(dest))
            if previous_user.casefold() != u.casefold():
                _invalidate_ra_cache(root)
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
    return {"ok": True, "configured": True}


def _parse_ra_payload(doc: Any, *, include_items: bool) -> Optional[dict[str, Any]]:
    if not isinstance(doc, dict):
        return None
    ach_map = doc.get("Achievements")
    if not isinstance(ach_map, dict) or not ach_map:
        return None
    title = _clean(doc.get("Title") or "", _MAX_TITLE_CHARS)
    items: list[dict[str, Any]] = []
    for aid, entry in list(ach_map.items())[:_MAX_ITEMS]:
        if not isinstance(entry, dict):
            continue
        name = _clean(entry.get("Title") or "", _MAX_TITLE_CHARS)
        if not name:
            continue
        desc = _clean(entry.get("Description") or "", _MAX_DESC_CHARS)
        earned_hc = entry.get("DateEarnedHardcore")
        earned_sc = entry.get("DateEarned")
        ts = _parse_ps_timestamp(earned_hc) or _parse_ps_timestamp(earned_sc)
        unlocked = bool(earned_hc or earned_sc)
        points = entry.get("Points")
        grade = "achievement"
        if isinstance(points, int):
            grade = "gold" if points >= 25 else ("silver" if points >= 10 else "bronze")
        items.append({
            "id": str(entry.get("ID") or aid),
            "name": name,
            "desc": desc,
            "grade": grade,
            "hidden": False,
            "unlocked": unlocked,
            "unlock_time": ts if unlocked else 0,
        })
    if not items:
        return None
    return _finalize_trophy_set("retroachievements", title, items, include_items=include_items)


def read_retroachievements(
    data_dir: Path | str,
    ra_game_id: int,
    *,
    enabled: bool = False,
    include_items: bool = True,
    fetcher: Any = None,
) -> Optional[dict[str, Any]]:
    """Read cached or opt-in fetched RetroAchievements progress. Zero network unless enabled=True."""
    if not isinstance(ra_game_id, int) or isinstance(ra_game_id, bool) or ra_game_id <= 0:
        return None
    root = Path(data_dir)
    user, key = load_ra_credentials(root)
    if not user or not key:
        return None
    cache_user = user.casefold()
    cache_path = _ra_cache_path(root, ra_game_id)
    cached_doc = None
    cache_fresh = False
    if not _is_unsafe_path(cache_path, root) and cache_path.is_file():
        try:
            age = time.time() - cache_path.stat().st_mtime
            envelope = json.loads(bounded_read_bytes(cache_path, max_bytes=_MAX_RA_RESPONSE_BYTES).decode("utf-8"))
            if isinstance(envelope, dict) and envelope.get("username") == cache_user:
                cached_doc = envelope.get("payload")
                cache_fresh = age < _RA_CACHE_TTL_SEC
        except (OSError, ValueError, UnicodeDecodeError):
            cached_doc = None

    def cached_result() -> Optional[dict[str, Any]]:
        # Keep identity validation and parsing atomic with credential changes.
        with _RA_CRED_LOCK:
            current_user, current_key = load_ra_credentials(root)
            if not current_key or current_user.casefold() != cache_user:
                return None
            return _parse_ra_payload(cached_doc, include_items=include_items) if cached_doc is not None else None

    if cache_fresh and cached_doc is not None:
        return cached_result()
    if not enabled:
        return cached_result()

    now = time.time()
    with _RA_LOCK:
        backed_off = now < _RA_BACKOFF_UNTIL.get(ra_game_id, 0.0)
    # Credential writers acquire _RA_CRED_LOCK before _RA_LOCK.
    if backed_off:
        return cached_result()

    url = (
        "https://retroachievements.org/API/API_GetGameInfoAndUserProgress.php?"
        + urllib.parse.urlencode({"g": str(ra_game_id), "u": user, "y": key})
    )
    try:
        if fetcher is not None:
            raw = fetcher(url)
            if not isinstance(raw, (bytes, bytearray)) or len(raw) > _MAX_RA_RESPONSE_BYTES:
                raise ValueError("oversized response")
        else:
            class _NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, req, fp, code, msg, headers, newurl):
                    raise urllib.error.HTTPError(req.full_url, code, "Redirects blocked", headers, fp)

            req = urllib.request.Request(url, headers={"User-Agent": "Continue-Plugin/0.2"})
            ctx = _ssl_context()
            opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx), _NoRedirect())
            with opener.open(req, timeout=8) as resp:
                raw = resp.read(_MAX_RA_RESPONSE_BYTES + 1)
                if len(raw) > _MAX_RA_RESPONSE_BYTES:
                    raise ValueError("oversized response")
        doc = json.loads(bytes(raw).decode("utf-8"))
        parsed = _parse_ra_payload(doc, include_items=include_items)
        if parsed is not None:
            # An in-flight request must not publish a previous user's progress.
            if load_ra_credentials(root)[0].casefold() != cache_user:
                return None
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                if not _is_unsafe_path(cache_path, root):
                    fd, tmp_name = tempfile.mkstemp(prefix=".ra.", suffix=".tmp", dir=str(cache_path.parent))
                    tmp = Path(tmp_name)
                    try:
                        with os.fdopen(fd, "wb") as fh:
                            fh.write(json.dumps({"username": cache_user, "payload": doc}, ensure_ascii=False).encode("utf-8"))
                        with _RA_CRED_LOCK, _RA_LOCK:
                            if load_ra_credentials(root)[0].casefold() == cache_user:
                                _replace_with_retry(str(tmp), str(cache_path))
                            else:
                                tmp.unlink(missing_ok=True)
                                return None
                    except Exception:
                        tmp.unlink(missing_ok=True)
            except OSError:
                pass
            return parsed
    except Exception:
        with _RA_LOCK:
            _RA_BACKOFF_UNTIL[ra_game_id] = time.time() + _RA_BACKOFF_SEC
    return cached_result()


def _ssl_context() -> ssl.SSLContext:
    """Use certifi or SteamOS system CA bundle so HTTPS works inside Decky's embedded Python."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        cafile = "/etc/ssl/certs/ca-certificates.crt"
        return ssl.create_default_context(cafile=cafile if os.path.isfile(cafile) else None)


# ─── Unified Entry Points ───────────────────────────────────────────────────

_PS3_SERIAL_RE = re.compile(r"^(?:NPWR\d{5}|B[CL][A-Z]{2}\d{5}|NP[A-Z]{2}\d{5})")
_PS4_SERIAL_RE = re.compile(r"^(?:CUSA|PCJS|PLAS|PLJM|PCAS)\d{5}")


def get_trophies(
    data_dir: Path | str,
    appid: Any,
    *,
    shortcut_info: Optional[dict[str, Any]] = None,
    display_name: str = "",
    language: Optional[str] = None,
    include_items: bool = True,
    ra_enabled: bool = False,
) -> Optional[dict[str, Any]]:
    """Resolve trophies from local pack -> RPCS3 -> shadPS4 -> RetroAchievements. Never raises."""
    try:
        if isinstance(appid, bool) or not valid_appid(appid):
            return None
        # 1. Explicit local Trophy Pack (DATA/trophies/<appid>.json + .log) always wins
        pack = read_local_trophy_pack(data_dir, appid, language=language, include_items=include_items)
        if pack is not None:
            return pack

        info = shortcut_info or {}
        emu = info.get("emulator")
        tid = info.get("title_id")
        tid_norm = re.sub(r"[^A-Z0-9]", "", str(tid or "").upper())
        name = display_name or info.get("display_name") or ""

        # 2. Native console emulator trophies (RPCS3 PS3 / shadPS4 PS4)
        if emu == "rpcs3" or (tid_norm and _PS3_SERIAL_RE.match(tid_norm)):
            res = read_rpcs3_trophies(
                title_id=tid,
                display_name=name,
                language=language,
                include_items=include_items,
                data_dir=data_dir,
            )
            if res is not None:
                return res
        if emu == "shadps4" or (tid_norm and _PS4_SERIAL_RE.match(tid_norm)):
            res = read_shadps4_trophies(
                title_id=tid,
                display_name=name,
                language=language,
                include_items=include_items,
                data_dir=data_dir,
            )
            if res is not None:
                return res

        # 3. Opt-in RetroAchievements (strictly requires linked ra_game_id)
        ra_id = info.get("ra_game_id")
        if isinstance(ra_id, int) and ra_id > 0:
            res = read_retroachievements(data_dir, ra_id, enabled=ra_enabled, include_items=include_items)
            if res is not None:
                return res
    except Exception:
        return None
    return None
