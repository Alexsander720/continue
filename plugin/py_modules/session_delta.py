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
import math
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
from ui_i18n import date_text, lang as current_lang, t

_MAX_FILE_BYTES = 512 * 1024
_MAX_GAMES = 500
_MAX_HISTORY = 12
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


def _safe_float(val: Any, default: float = 0.0) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return default
    f = float(val)
    return f if math.isfinite(f) else default


def _safe_pos_int(val: Any) -> Optional[int]:
    if isinstance(val, bool) or not isinstance(val, int) or val < 0:
        return None
    return val


def _save_store(data_dir: Path, store: dict[str, dict[str, Any]]) -> None:
    if _is_unsafe_path(data_dir):
        return
    data_dir.mkdir(parents=True, exist_ok=True)
    dest = data_dir / "last_seen_cards.json"
    if _is_unsafe_path(dest, data_dir):
        return
    ordered = sorted(store.items(), key=lambda kv: _safe_float(kv[1].get("updated_at") if isinstance(kv[1], dict) else 0), reverse=True)
    if len(ordered) > _MAX_GAMES:
        ordered = ordered[:_MAX_GAMES]
    store = dict(ordered)
    payload = json.dumps(store, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("utf-8")
    while len(payload) > _MAX_FILE_BYTES and len(ordered) > 1:
        # Drop oldest ~10% (at least 1) so the store never freezes past ~230 games
        drop = max(1, len(ordered) // 10)
        ordered = ordered[:-drop]
        store = dict(ordered)
        payload = json.dumps(store, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("utf-8")
    if len(payload) > _MAX_FILE_BYTES and len(ordered) == 1:
        k_only, v_only = ordered[0]
        if isinstance(v_only, dict) and isinstance(v_only.get("history"), list):
            trimmed = dict(v_only)
            hist = list(v_only["history"])
            while hist and len(payload) > _MAX_FILE_BYTES:
                hist.pop(0)
                trimmed["history"] = hist
                store = {k_only: trimmed}
                payload = json.dumps(store, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("utf-8")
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
    d_min = _safe_pos_int(entry.get("delta_playtime_min"))
    if show_playtime and d_min is not None and d_min >= 5:
        parts.append("+" + _format_minutes_delta(d_min))
    d_ach = _safe_pos_int(entry.get("delta_ach"))
    if show_ach and d_ach is not None and d_ach > 0:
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
        raw_obs = _safe_float(observed_at, 0.0)
        cur_obs = raw_obs if raw_obs > 0 else 0.0
        if not cur_place and cur_pt is None and cur_ach is None:
            return ""

        ts_now = _safe_float(now, 0.0) if now is not None else float(time.time())
        if ts_now <= 0:
            ts_now = float(time.time())
        cur_lang = current_lang()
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
                    "lang": cur_lang,
                    "updated_at": ts_now,
                }
                _save_store(root, store)
                return ""

            prev_pt = _safe_pos_int(prev.get("playtime_min"))
            prev_ach = _safe_pos_int(prev.get("ach_unlocked"))
            prev_place = _clean_place(prev.get("place"))
            prev_obs = max(0.0, _safe_float(prev.get("observed_at"), 0.0))
            prev_lang = str(prev.get("lang") or "")

            d_pt = (cur_pt - prev_pt) if (cur_pt is not None and prev_pt is not None and cur_pt > prev_pt) else 0
            d_ach = (cur_ach - prev_ach) if (cur_ach is not None and prev_ach is not None and cur_ach > prev_ach) else 0
            lang_changed = bool(prev_lang and cur_lang and prev_lang != cur_lang)
            if cur_obs > 0.0 and prev_obs > 0.0:
                save_advanced = cur_obs > prev_obs
            elif not prev_lang:
                # Upgrading pre-lang store entry without monotonically advancing observed_at: never fabricate a place jump
                save_advanced = False
            else:
                save_advanced = not lang_changed
            # Never compare localized display place strings across two different UI languages
            place_moved = bool(
                not lang_changed
                and cur_place
                and prev_place
                and cur_place != prev_place
                and (save_advanced or d_pt >= 5 or d_ach > 0)
            )

            if d_pt >= 5 or d_ach > 0 or place_moved:
                prev_hist = prev.get("history") if isinstance(prev.get("history"), list) else []
                hist_entry = {
                    "ts": int(ts_now),
                    "delta_playtime_min": d_pt if d_pt >= 5 else 0,
                    "delta_ach": d_ach if d_ach > 0 else 0,
                    "prev_place": prev_place if place_moved else "",
                    "place": cur_place or prev_place,
                    "total_playtime_min": cur_pt if cur_pt is not None else prev_pt,
                    "total_ach": cur_ach if cur_ach is not None else prev_ach,
                }
                next_hist = (prev_hist + [hist_entry])[-_MAX_HISTORY:]
                updated = {
                    "place": cur_place or prev_place,
                    "playtime_min": cur_pt if cur_pt is not None else prev_pt,
                    "ach_unlocked": cur_ach if cur_ach is not None else prev_ach,
                    "observed_at": max(cur_obs, prev_obs),
                    "lang": cur_lang,
                    "prev_place": prev_place if place_moved else "",
                    "delta_playtime_min": d_pt if d_pt >= 5 else 0,
                    "delta_ach": d_ach if d_ach > 0 else 0,
                    "delta_ts": ts_now,
                    "updated_at": ts_now,
                    "history": next_hist,
                }
                store[aid] = updated
                _save_store(root, store)
                return format_recap(updated, show_place=show_place, show_ach=show_ach, show_playtime=show_playtime)

            # First time filling a previously missing baseline metric, or refreshing display place on UI language change,
            # without fabricating a session delta.
            changed_baseline = False
            if cur_place and (not prev_place or (lang_changed and cur_place != prev_place)):
                prev["place"] = cur_place
                if lang_changed:
                    # Drop previous-language prev_place so stale recaps never mix two languages ("Grand Hall → ...")
                    prev["prev_place"] = ""
                changed_baseline = True
            if cur_obs > prev_obs:
                prev["observed_at"] = cur_obs
                changed_baseline = True
            if cur_lang and prev_lang != cur_lang:
                prev["lang"] = cur_lang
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
            delta_ts = _safe_float(prev.get("delta_ts"), 0.0)
            if delta_ts > 0 and (ts_now - delta_ts) <= 30 * 86400:
                return format_recap(prev, show_place=show_place, show_ach=show_ach, show_playtime=show_playtime)
            return ""
    except Exception:
        return ""


def format_return_gap(last_played_ts: Any, *, now: Optional[float] = None) -> str:
    """Return a concise localized 'Back after N days/months' pill when away >= 14 days."""
    if isinstance(last_played_ts, bool) or not isinstance(last_played_ts, (int, float)):
        return ""
    ts = float(last_played_ts)
    if not math.isfinite(ts) or ts <= 0:
        return ""
    ref = _safe_float(now, float("nan")) if now is not None else float(time.time())
    if not math.isfinite(ref):
        return ""
    age = ref - ts
    if not math.isfinite(age) or age < 14 * 86400 or age > 10 * 365 * 86400:
        return ""
    days = int(age // 86400)
    if days >= 60:
        return t("return_gap_months", n=max(2, round(days / 30)))
    return t("return_gap_days", n=days)


def get_session_journal(data_dir: Path | str, appid: Any) -> dict[str, Any]:
    """Return chronological Playthrough Journal entries (newest first) for ``appid``."""
    try:
        if isinstance(appid, bool) or not valid_appid(appid):
            return {"ok": False, "error": "invalid_appid", "sessions": []}
        aid = str(int(appid))
        store = _load_store(Path(data_dir))
        entry = store.get(aid)
        if not isinstance(entry, dict):
            return {"ok": True, "appid": int(aid), "sessions": [], "total_sessions": 0}
        raw_hist = entry.get("history")
        items: list[dict[str, Any]] = []
        if isinstance(raw_hist, list) and raw_hist:
            src = raw_hist
        elif _safe_float(entry.get("delta_ts"), 0.0) > 0:
            src = [{
                "ts": int(_safe_float(entry.get("delta_ts"), 0.0)),
                "delta_playtime_min": _safe_pos_int(entry.get("delta_playtime_min")) or 0,
                "delta_ach": _safe_pos_int(entry.get("delta_ach")) or 0,
                "prev_place": entry.get("prev_place") or "",
                "place": entry.get("place") or "",
            }]
        else:
            src = []
        for h_item in reversed(src[-_MAX_HISTORY:]):
            if not isinstance(h_item, dict):
                continue
            ts_f = _safe_float(h_item.get("ts"), 0.0)
            ts_val = int(ts_f) if 0 < ts_f < 4_102_444_800 else 0
            parts: list[str] = []
            d_min = _safe_pos_int(h_item.get("delta_playtime_min"))
            if d_min is not None and d_min >= 5:
                parts.append("+" + _format_minutes_delta(d_min))
            d_ach = _safe_pos_int(h_item.get("delta_ach"))
            if d_ach is not None and d_ach > 0:
                parts.append(t("session_delta_ach_one") if d_ach == 1 else t("session_delta_ach", n=d_ach))
            prev_p = _clean_place(h_item.get("prev_place"))
            cur_p = _clean_place(h_item.get("place"))
            if prev_p and cur_p and prev_p != cur_p:
                parts.append(f"{prev_p} → {cur_p}")
            elif cur_p:
                parts.append(cur_p)
            if not parts:
                continue
            try:
                d_txt = date_text(ts_val) if ts_val > 0 else ""
            except (OverflowError, OSError, ValueError):
                d_txt = ""
            items.append({
                "ts": ts_val,
                "date_text": d_txt,
                "summary": " · ".join(parts),
                "delta_playtime_min": int(d_min) if d_min is not None and d_min > 0 else 0,
                "delta_ach": int(d_ach) if d_ach is not None and d_ach > 0 else 0,
                "prev_place": prev_p,
                "place": cur_p,
            })
        return {
            "ok": True,
            "appid": int(aid),
            "sessions": items,
            "total_sessions": len(items),
            "current_place": _clean_place(entry.get("place")),
        }
    except Exception:
        return {"ok": False, "error": "read_error", "sessions": []}
