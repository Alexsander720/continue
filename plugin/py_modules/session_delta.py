"""Local privacy-safe Session Delta ('Last session recap') snapshot tracker.

Records compact per-game progress snapshots in ``DATA/last_seen_cards.json``
(bounded LRU max 500 games, atomic writes, Name Surrogate reparse guards,
zero filesystem paths, usernames, SteamIDs, or notes). When several Steam accounts
use the device, each has its own snapshot under a short digest (steam_account.tag).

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
from ui_i18n import lang as current_lang, plural, t

_MAX_FILE_BYTES = 512 * 1024
_MAX_GAMES = 500
_MAX_PLACE_CHARS = 96
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_PLAYER_KEY = re.compile(r"([0-9]{1,10})@([0-9a-f]{12})")
_CLOCK_SLACK = 15 * 60   # Steam counts whole minutes and writes them late; games round their own clocks too
_SAVE_KEYS = ("slot", "run_id", "save_seconds", "save_min", "save_observed_at", "last_save")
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
        if not isinstance(v, dict):
            continue
        player = _PLAYER_KEY.fullmatch(k)
        if valid_appid(player[1] if player else k):
            out[k if player else str(int(k))] = v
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


def _same_identity(prev: dict[str, Any], save: dict[str, Any]) -> bool:
    """Rotating file names need an explicit stable run id; a clock alone proves no identity."""
    old_run, new_run = prev.get("run_id"), save.get("run_id")
    if old_run or new_run:
        return bool(old_run and old_run == new_run)
    return bool(prev.get("slot") and prev.get("slot") == save.get("slot"))


def _save_clock_decreased(prev: dict[str, Any], save: dict[str, Any]) -> bool:
    latest = prev.get("last_save", prev)
    before = _safe_pos_int(latest.get("save_seconds"))
    after = _safe_pos_int(save.get("save_seconds"))
    return _same_identity(latest, save) and before is not None and after is not None and after < before


def _same_playthrough(prev: dict[str, Any], save: dict[str, Any], elapsed: float) -> bool:
    """The save continues the one seen before: not another slot, a new game or an older save.

    The clock inside a save goes on with the game, so it can only have moved by the time played since: what Steam
    counted, or for a game that Steam does not count, `elapsed` seconds between the two saves. Without that clock only
    the very same file is a continuation."""
    if not _same_identity(prev, save):
        return False
    if _save_clock_decreased(prev, save):
        return False
    before, after = _safe_pos_int(prev.get("save_seconds")), save.get("save_seconds")
    if after is None or before is None:
        return True
    then, counted = _safe_pos_int(prev.get("save_min")), save.get("save_min")
    limit = elapsed if counted is None or then is None else (counted - then) * 60
    return 0 <= after - before <= limit + _CLOCK_SLACK


def format_recap(
    entry: dict[str, Any],
    *,
    show_place: bool = True,
    show_ach: bool = True,
) -> str:
    """Format a localized 1-line recap string from a stored delta entry, or '' if empty."""
    parts: list[str] = []
    d_min = _safe_pos_int(entry.get("delta_playtime_min"))
    if d_min is not None and d_min >= 5:
        parts.append("+" + _format_minutes_delta(d_min))
    d_ach = _safe_pos_int(entry.get("delta_ach"))
    if show_ach and d_ach is not None and d_ach > 0:
        parts.append(t("session_delta_ach" + plural(d_ach), n=d_ach))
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
    player: str = "",
    slot: str = "",
    run_id: str = "",
    save_seconds: Optional[float] = None,
) -> str:
    """Update per-game snapshot when forward progress occurs and return localized recap string.

    `player`: steam_account.tag, empty on a device with one Steam account.
    `slot`, `save_seconds`: deck_saves._slot; they keep "where from → where to" within one playthrough.
    `run_id`: optional verified profile/run identity, stable across rotating autosave files.
    Never raises; returns '' on first observation or when no visible delta exists.
    """
    try:
        if isinstance(appid, bool) or not valid_appid(appid):
            return ""
        aid = str(int(appid))
        if player:
            aid = f"{aid}@{player}"
            if not _PLAYER_KEY.fullmatch(aid):
                return ""
        cur_place = _clean_place(place)
        cur_pt = int(playtime_min) if isinstance(playtime_min, int) and not isinstance(playtime_min, bool) and playtime_min >= 0 else None
        cur_ach = int(ach_unlocked) if isinstance(ach_unlocked, int) and not isinstance(ach_unlocked, bool) and ach_unlocked >= 0 else None
        raw_obs = _safe_float(observed_at, 0.0)
        cur_obs = raw_obs if raw_obs > 0 else 0.0
        seconds = _safe_float(save_seconds, -1.0)
        cur_save = {"slot": slot} if isinstance(slot, str) and slot else {}
        if isinstance(run_id, str) and run_id:
            cur_save["run_id"] = run_id
        if seconds >= 0:
            cur_save["save_seconds"] = int(seconds)
            cur_save["last_save"] = dict(cur_save)
            # Unlike observed_at, this timestamp advances only with the clock baseline.
            cur_save["save_observed_at"] = cur_obs
            if cur_pt is not None:
                cur_save["save_min"] = cur_pt   # Steam's hours at the same moment
        if not cur_place and cur_pt is None and cur_ach is None:
            return ""

        ts_now = _safe_float(now, 0.0) if now is not None else float(time.time())
        if ts_now <= 0:
            ts_now = float(time.time())
        cur_lang = current_lang()
        root = Path(data_dir)
        first = {
            "place": cur_place,
            "playtime_min": cur_pt,
            "ach_unlocked": cur_ach,
            "observed_at": cur_obs,
            "lang": cur_lang,
            "updated_at": ts_now,
            **cur_save,
        }
        with _LOCK:
            store = _load_store(root, raise_on_io_error=True)
            prev = store.get(aid)
            if not isinstance(prev, dict):
                store[aid] = first
                _save_store(root, store)
                return ""

            delta_ts = _safe_float(prev.get("delta_ts"), 0.0)
            if delta_ts > 0 and not 0 <= ts_now - delta_ts <= 30 * 86400:
                # A clock correction must not retain a future recap that could reappear later.
                # Keep the progress baseline so the next real session can still be compared.
                for key in ("delta_playtime_min", "delta_ach", "delta_ts", "prev_place"):
                    prev.pop(key, None)
                prev["updated_at"] = ts_now
                _save_store(root, store)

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
            clock_obs = _safe_float(prev.get("save_observed_at"), prev_obs)
            same = _same_playthrough(prev, cur_save, cur_obs - clock_obs)
            # Never compare localized display place strings across two different UI languages
            place_moved = bool(
                not lang_changed
                and cur_place
                and prev_place
                and cur_place != prev_place
                and (save_advanced or d_pt >= 5 or d_ach > 0)
                and same
            )

            if d_pt >= 5 or d_ach > 0 or place_moved:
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
                    # The place and what identifies its save stay together, also when the save cannot be read right now.
                    **(cur_save if cur_place else {k: prev[k] for k in _SAVE_KEYS if k in prev}),
                }
                store[aid] = updated
                _save_store(root, store)
                return format_recap(updated, show_place=show_place, show_ach=show_ach)

            if cur_place and (save_advanced or cur_obs == prev_obs) and not same and (
                    _save_clock_decreased(prev, cur_save) or not _same_identity(prev, cur_save)
                    or cur_pt is None or prev_pt is None):
                # A rollback or another identity starts here. Only a forward clock with lagging Steam hours waits.
                # Steam hours and achievements belong to the player, even when the save's run is unknown.
                first.update({key: prev[key] for key in ("delta_playtime_min", "delta_ach", "delta_ts") if key in prev})
                store[aid] = first
                _save_store(root, store)
                return format_recap(first, show_place=show_place, show_ach=show_ach)

            # First time filling a previously missing baseline metric, or refreshing display place on UI language change,
            # without fabricating a session delta.
            changed_baseline = False
            if "last_save" in cur_save and prev.get("last_save") != cur_save["last_save"]:
                prev["last_save"] = cur_save["last_save"]
                changed_baseline = True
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
            if delta_ts > 0 and 0 <= (ts_now - delta_ts) <= 30 * 86400:
                # An older save or another slot is on the card now: where that session led is not where you are.
                here = not cur_place or (same and cur_place == _clean_place(prev.get("place")))
                return format_recap(prev, show_place=show_place and here, show_ach=show_ach)
            return ""
    except Exception:
        return ""

