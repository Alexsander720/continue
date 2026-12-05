"""Local privacy-safe Session Delta ('Last session recap') snapshot tracker.

Records compact per-game progress snapshots in ``DATA/last_seen_cards.json``
(bounded LRU max 500 games, atomic writes, Name Surrogate reparse guards,
zero filesystem paths, usernames, SteamIDs, or notes).

When a player returns after a session where playtime, unlocked achievements,
or saved location/chapter progressed, produces a concise 7-language recap line
(e.g. 'Last session: +1 h 25 min · +2 achievements · Greenpath → City of Tears').
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Optional

from ddsaves._engines import bounded_read_bytes
from non_steam_resolver import _is_unsafe_path
from sfw import valid_appid
from ui_i18n import t

_MAX_FILE_BYTES = 512 * 1024
_MAX_GAMES = 500
_MAX_PLACE_CHARS = 96
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_LOCK = threading.Lock()


def _clean_place(val: Any) -> str:
    if not isinstance(val, str):
        return ""
    return _CTRL_RE.sub("", val).strip()[:_MAX_PLACE_CHARS]


def _load_store(data_dir: Path, *, raise_on_io_error: bool = False) -> dict[str, dict[str, Any]]:
    path = data_dir / "last_seen_cards.json"
    if _is_unsafe_path(path, data_dir):
        if raise_on_io_error:
            raise ValueError("Unsafe session delta store path")
        return {}
    raw_bytes: Optional[bytes] = None
    last_err: Optional[OSError] = None
    for attempt in range(5):
        try:
            raw_bytes = bounded_read_bytes(path, max_bytes=_MAX_FILE_BYTES)
            last_err = None
            break
        except FileNotFoundError:
            return {}
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.01 * (attempt + 1))
        except OSError:
            if raise_on_io_error:
                raise
            return {}
        except ValueError:
            if raise_on_io_error:
                raise
            return {}
    if last_err is not None:
        if raise_on_io_error:
            raise last_err
        return {}
    if raw_bytes is None:
        return {}
    if not raw_bytes.strip():
        if raise_on_io_error:
            raise ValueError("Malformed empty session delta store")
        return {}
    try:
        raw = json.loads(raw_bytes.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        if raise_on_io_error:
            raise
        return {}
    if not isinstance(raw, dict):
        if raise_on_io_error:
            raise ValueError("Expected JSON object in last_seen_cards.json")
        return {}
    out: dict[str, dict[str, Any]] = {}
    for k, v in raw.items():
        if valid_appid(k) and isinstance(v, dict):
            out[str(int(k))] = v
    return out


def _save_store(data_dir: Path, store: dict[str, dict[str, Any]]) -> None:
    if _is_unsafe_path(data_dir):
        return
    data_dir.mkdir(parents=True, exist_ok=True)
    dest = data_dir / "last_seen_cards.json"
    if _is_unsafe_path(dest, data_dir):
        return
    if len(store) > _MAX_GAMES:
        # Keep the newest _MAX_GAMES entries by updated_at
        ordered = sorted(store.items(), key=lambda kv: float(kv[1].get("updated_at") or 0), reverse=True)
        store = dict(ordered[:_MAX_GAMES])
    payload = json.dumps(store, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if len(payload) > _MAX_FILE_BYTES:
        return
    fd, tmp_name = tempfile.mkstemp(prefix=".last_seen.", suffix=".tmp", dir=str(data_dir))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        last_err: Optional[OSError] = None
        for attempt in range(5):
            try:
                os.replace(str(tmp), str(dest))
                last_err = None
                break
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.015 * (attempt + 1))
        if last_err is not None:
            raise last_err
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _format_minutes_delta(mins: int) -> str:
    if mins >= 60:
        h, m = divmod(mins, 60)
        return t("hours_minutes", h=h, m=m) if m else t("steam_playtime_hours", h=h)
    return t("minutes", m=mins)


def format_recap(
    entry: dict[str, Any],
    *,
    show_place: bool = True,
    show_ach: bool = True,
    show_playtime: bool = True,
) -> str:
    """Format a localized 1-line recap string from a stored delta entry, or '' if empty."""
    parts: list[str] = []
    d_min = entry.get("delta_playtime_min")
    if show_playtime and isinstance(d_min, int) and d_min >= 5:
        parts.append("+" + _format_minutes_delta(d_min))
    d_ach = entry.get("delta_ach")
    if show_ach and isinstance(d_ach, int) and d_ach > 0:
        parts.append(t("session_delta_ach_one") if d_ach == 1 else t("session_delta_ach", n=d_ach))
    prev_p = _clean_place(entry.get("prev_place"))
    cur_p = _clean_place(entry.get("place"))
    if show_place and prev_p and cur_p and prev_p != cur_p:
        parts.append(f"{prev_p} → {cur_p}")
    if not parts:
        return ""
    return t("session_recap_prefix", summary=" · ".join(parts))


def observe_and_recap(
    data_dir: Path | str,
    appid: Any,
    *,
    place: Optional[str] = None,
    playtime_min: Optional[int] = None,
    ach_unlocked: Optional[int] = None,
    observed_at: Optional[float] = None,
    now: Optional[float] = None,
    show_place: bool = True,
    show_ach: bool = True,
    show_playtime: bool = True,
) -> str:
    """Update per-game snapshot when forward progress occurs and return localized recap string.

    Never raises; returns '' on first observation or when no visible delta exists.
    """
    try:
        if isinstance(appid, bool) or not valid_appid(appid):
            return ""
        aid = str(int(appid))
        cur_place = _clean_place(place)
        cur_pt = int(playtime_min) if isinstance(playtime_min, int) and not isinstance(playtime_min, bool) and playtime_min > 0 else None
        cur_ach = int(ach_unlocked) if isinstance(ach_unlocked, int) and not isinstance(ach_unlocked, bool) and ach_unlocked >= 0 else None
        cur_obs = float(observed_at) if isinstance(observed_at, (int, float)) and not isinstance(observed_at, bool) and observed_at > 0 else 0.0
        if not cur_place and cur_pt is None and cur_ach is None:
            return ""

        ts_now = float(now if now is not None else time.time())
        root = Path(data_dir)
        with _LOCK:
            store = _load_store(root, raise_on_io_error=True)
            prev = store.get(aid)
            if not isinstance(prev, dict):
                store[aid] = {
                    "place": cur_place,
                    "playtime_min": cur_pt,
                    "ach_unlocked": cur_ach,
                    "observed_at": cur_obs,
                    "updated_at": ts_now,
                }
                _save_store(root, store)
                return ""

            prev_pt = prev.get("playtime_min")
            prev_ach = prev.get("ach_unlocked")
            prev_place = _clean_place(prev.get("place"))
            prev_obs = float(prev.get("observed_at") or 0.0)

            d_pt = (cur_pt - prev_pt) if (cur_pt is not None and isinstance(prev_pt, int) and cur_pt > prev_pt) else 0
            d_ach = (cur_ach - prev_ach) if (cur_ach is not None and isinstance(prev_ach, int) and cur_ach > prev_ach) else 0
            place_moved = bool(cur_place and prev_place and cur_place != prev_place and (cur_obs == 0.0 or cur_obs >= prev_obs))

            if d_pt >= 5 or d_ach > 0 or place_moved:
                updated = {
                    "place": cur_place or prev_place,
                    "playtime_min": cur_pt if cur_pt is not None else prev_pt,
                    "ach_unlocked": cur_ach if cur_ach is not None else prev_ach,
                    "observed_at": max(cur_obs, prev_obs),
                    "prev_place": prev_place if place_moved else "",
                    "delta_playtime_min": d_pt if d_pt >= 5 else 0,
                    "delta_ach": d_ach if d_ach > 0 else 0,
                    "delta_ts": ts_now,
                    "updated_at": ts_now,
                }
                store[aid] = updated
                _save_store(root, store)
                return format_recap(updated, show_place=show_place, show_ach=show_ach, show_playtime=show_playtime)

            # First time filling a previously missing baseline metric without fabricating a delta
            changed_baseline = False
            if cur_place and not prev_place:
                prev["place"] = cur_place
                changed_baseline = True
            if cur_pt is not None and prev_pt is None:
                prev["playtime_min"] = cur_pt
                changed_baseline = True
            if cur_ach is not None and prev_ach is None:
                prev["ach_unlocked"] = cur_ach
                changed_baseline = True
            if changed_baseline:
                prev["updated_at"] = ts_now
                store[aid] = prev
                _save_store(root, store)

            # Reuse last recorded delta for up to 30 days on subsequent views of the same session
            delta_ts = float(prev.get("delta_ts") or 0.0)
            if delta_ts > 0 and (ts_now - delta_ts) <= 30 * 86400:
                return format_recap(prev, show_place=show_place, show_ach=show_ach, show_playtime=show_playtime)
            return ""
    except Exception:
        return ""
