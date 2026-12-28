"""Portable, privacy-safe profile export/import & merge for Continue? (PC <-> Steam Deck).

Exports and merges ONLY per-game resume notes/controls (resume_notes.json) and
per-game card layouts (card_layout.json). Never reads, exports, or touches game
saves, SteamIDs, OS usernames, filesystem paths, Tekken IDs, or media settings.
Pure Python stdlib only. Atomic writes + symlink/reparse-point guards.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

import card_layout
import resume_notes as rn

SCHEMA_VERSION: int = 1
MAX_PROFILE_BYTES: int = 2 * 1024 * 1024  # 2 MiB hard cap
MAX_GAMES: int = 500
MAX_SCAN_ENTRIES: int = 2048
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_MAX_TS: int = 4_102_444_800  # 2100-01-01 sanity upper bound
_PROFILE_NAME_RE = re.compile(r"^continue-profile[A-Za-z0-9._-]*\.json$")
_WIN_NAME_SURROGATE_BIT = 0x20000000
_WIN_LINK_TAGS = frozenset(
    tag for tag in (
        getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
        getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),
    ) if tag
)


def _is_link_or_junction(path: Path) -> bool:
    """Return True for symlinks and Microsoft name-surrogate reparse tags, NOT OneDrive cloud placeholders."""
    try:
        raw = os.fspath(path)
        if (isinstance(raw, str) and "\x00" in raw) or (isinstance(raw, bytes) and b"\x00" in raw):
            return True
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            return True
        info = path.lstat()
    except FileNotFoundError:
        return False
    except (OSError, ValueError, TypeError):
        return True
    if stat.S_ISLNK(getattr(info, "st_mode", 0)):
        return True
    tag = getattr(info, "st_reparse_tag", 0)
    return bool(tag and (bool(tag & _WIN_NAME_SURROGATE_BIT) or (tag in _WIN_LINK_TAGS)))


def _check_safe_path(path: Path, *, must_exist: bool = False) -> Path:
    """Reject symlinks and NTFS mount-point junctions on path and ancestors."""
    resolved_like = Path(os.path.abspath(os.fspath(path)))
    for candidate in (resolved_like, *resolved_like.parents):
        if _is_link_or_junction(candidate):
            raise ValueError("Unsafe symlink or reparse point in path")
    if resolved_like.exists():
        if not stat.S_ISREG(resolved_like.stat().st_mode):
            raise ValueError("Target must be a regular file")
    elif must_exist:
        raise FileNotFoundError("Profile file not found")
    return resolved_like


def _check_safe_dir(path: Path) -> bool:
    """Return True if path is an existing directory with no symlink/junction ancestors."""
    resolved_like = Path(os.path.abspath(os.fspath(path)))
    for candidate in (resolved_like, *resolved_like.parents):
        if _is_link_or_junction(candidate):
            return False
    try:
        return stat.S_ISDIR(resolved_like.stat().st_mode)
    except OSError:
        return False


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    """Atomically write bytes via temp file + fsync + os.replace."""
    safe = _check_safe_path(path)
    safe.parent.mkdir(parents=True, exist_ok=True)
    _check_safe_path(safe)
    fd, tmp = tempfile.mkstemp(prefix=f".{safe.stem}-", suffix=".tmp", dir=str(safe.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        _check_safe_path(safe)
        last_err: OSError | None = None
        for attempt in range(8):
            try:
                os.replace(tmp, str(safe))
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


def _parse_ts(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int) and 0 < value <= _MAX_TS:
        return value
    return 0


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate profile key")
        result[key] = value
    return result


def _recover_profile_pair(notes_path, layout_path):
    """An uncommitted journal always rolls back to the exact previous pair.

    Keep the journal until both restores finish, so even a failed rollback can
    be retried before any profile access while holding both storage locks.
    """
    journal = _check_safe_path(notes_path.parent / ".profile-transaction.json")
    if not journal.exists():
        return
    old = json.loads(journal.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(old, list) or len(old) != 2:
        raise ValueError("Invalid profile recovery journal")
    values = [bytes.fromhex(value) if isinstance(value, str) else None for value in old]
    if any(value is not None and not isinstance(value, str) for value in old):
        raise ValueError("Invalid profile recovery journal")
    for path, value in zip((notes_path, layout_path), values):
        _check_safe_path(path)
        if value is None:
            path.unlink(missing_ok=True)
        else:
            _atomic_write_bytes(path, value)
    journal.unlink()


def recover_profile_pair(data_dir: Union[str, os.PathLike]) -> None:
    """Restore an interrupted import before exposing notes/layouts to callers.

    Recovery errors propagate; the journal stays until both restores succeed.
    Startup paths can call this before making layout-only access available.
    """
    notes_path = Path(os.path.abspath(os.fspath(data_dir))) / "resume_notes.json"
    with rn._lock_for_path(notes_path), card_layout._LOCK:
        _check_safe_path(notes_path)
        layout_path = _check_safe_path(card_layout._path(data_dir))
        _recover_profile_pair(notes_path, layout_path)


def _commit_profile_pair(notes_path, notes_bytes, layout_path, layout_bytes):
    journal = _check_safe_path(notes_path.parent / ".profile-transaction.json")
    paths = (notes_path, layout_path)
    stages = [path.with_name(".profile-" + path.stem + ".next") for path in paths]
    old = []
    for path in paths:
        _check_safe_path(path)
        old.append(path.read_bytes().hex() if path.exists() else None)
    try:
        # Stage and fsync BOTH files before changing either destination.
        for stage, value in zip(stages, (notes_bytes, layout_bytes)):
            _atomic_write_bytes(stage, value)
        _atomic_write_bytes(journal, json.dumps(old).encode("utf-8"))
        try:
            for stage, path in zip(stages, paths):
                _check_safe_path(path)
                os.replace(stage, path)
            journal.unlink()  # commit point; before this, recovery restores both
        except BaseException:
            _recover_profile_pair(notes_path, layout_path)
            raise
    finally:
        for stage in stages:
            stage.unlink(missing_ok=True)


def _sanitize_note_entry(raw: Any) -> Dict[str, Any] | None:
    """Normalize a legacy string or dict note entry; return None if empty."""
    if isinstance(raw, str):
        note = rn._sanitize(raw)
        if not note.strip():
            return None
        return {"note": note, "controls": "", "updated_at": 0}
    if isinstance(raw, dict):
        raw_note = raw.get("note", "")
        raw_ctrl = raw.get("controls", "")
        note = rn._sanitize(raw_note) if isinstance(raw_note, str) else ""
        controls = rn._sanitize(raw_ctrl, rn._MAX_CONTROLS_CHARS) if isinstance(raw_ctrl, str) else ""
        if not note.strip() and not controls.strip():
            return None
        return {
            "note": note,
            "controls": controls,
            "updated_at": _parse_ts(raw.get("updated_at")),
        }
    return None


def _load_local_notes(data_dir: Union[str, os.PathLike]) -> Dict[str, Dict[str, Any]]:
    notes_path = Path(os.path.abspath(os.fspath(data_dir))) / "resume_notes.json"
    _check_safe_path(notes_path)
    store = rn.ResumeNotes(str(notes_path))
    with store._lock:
        raw = store._load()
        if store._last_load_error is not None:
            raise store._last_load_error
    cleaned: Dict[str, Dict[str, Any]] = {}
    for key, value in raw.items():
        try:
            aid = card_layout.validate_appid(str(key))
        except ValueError:
            continue
        entry = _sanitize_note_entry(value)
        if entry is not None:
            cleaned[aid] = entry
    return cleaned


def _load_local_layouts(data_dir: Union[str, os.PathLike]) -> Dict[str, Dict[str, Any]]:
    default = card_layout.default_layout()
    with card_layout._LOCK:
        path = card_layout._path(data_dir)
        raw = card_layout._load(path)
    cleaned: Dict[str, Dict[str, Any]] = {}
    for key, value in raw.items():
        try:
            aid = card_layout.validate_appid(str(key))
        except ValueError:
            continue
        layout = card_layout.sanitize_layout(value)
        if layout != default:
            cleaned[aid] = layout
    return cleaned


def _merge_single_layout(local: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    """Merge two sanitized per-game card layouts without dropping user customizations."""
    merged_hidden = list(dict.fromkeys(
        list(local.get("hidden_facts", [])) + list(incoming.get("hidden_facts", []))
    ))[:card_layout.MAX_HIDDEN_FACTS]
    merged_shown = list(dict.fromkeys(
        list(local.get("shown_facts", [])) + list(incoming.get("shown_facts", []))
    ))[:card_layout.MAX_HIDDEN_FACTS]
    merged_order = list(dict.fromkeys(
        list(incoming.get("fact_order", [])) + list(local.get("fact_order", []))
    ))[:card_layout.MAX_ORDER_FACTS]
    local_sec = local.get("sections", {})
    in_sec = incoming.get("sections", {})
    merged_sections = {
        k: bool(local_sec.get(k, True)) and bool(in_sec.get(k, True))
        for k in card_layout.SECTION_KEYS
    }
    merged_custom = list(local.get("custom_facts", []))
    seen_pairs = {(c["label"], c["value"]) for c in merged_custom}
    for item in incoming.get("custom_facts", []):
        pair = (item["label"], item["value"])
        if pair not in seen_pairs and len(merged_custom) < card_layout.MAX_CUSTOM_FACTS:
            seen_pairs.add(pair)
            merged_custom.append({"label": item["label"], "value": item["value"]})
    return card_layout.sanitize_layout({
        "details": incoming.get("details") or local.get("details"),
        "hidden_facts": merged_hidden,
        "shown_facts": merged_shown,
        "fact_order": merged_order,
        "sections": merged_sections,
        "custom_facts": merged_custom,
    })


def export_profile(data_dir: Union[str, os.PathLike]) -> Dict[str, Any]:
    """Build a portable, privacy-safe profile dict from data_dir."""
    notes_path = Path(os.path.abspath(os.fspath(data_dir))) / "resume_notes.json"
    with rn._lock_for_path(notes_path), card_layout._LOCK:
        recover_profile_pair(data_dir)
        notes = _load_local_notes(data_dir)
        layouts = _load_local_layouts(data_dir)
    return {
        "schema": SCHEMA_VERSION,
        "product": "Continue?",
        "exported_at": int(time.time()),
        "resume_notes": notes,
        "card_layout": layouts,
    }


def import_profile(
    data_dir: Union[str, os.PathLike],
    payload: Union[Dict[str, Any], str, bytes],
    *,
    mode: str = "merge",
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Validate, sanitize, and merge/replace resume notes & card layouts into data_dir."""
    if mode not in ("merge", "replace"):
        raise ValueError("Invalid mode: expected 'merge' or 'replace'")

    if isinstance(payload, (bytes, bytearray)):
        if len(payload) > MAX_PROFILE_BYTES:
            raise ValueError("Profile payload too large")
        try:
            obj = json.loads(bytes(payload).decode("utf-8-sig"), object_pairs_hook=_unique_object)
        except (ValueError, UnicodeError):
            raise ValueError("Invalid profile JSON") from None
    elif isinstance(payload, str):
        encoded = payload.encode("utf-8")
        if len(encoded) > MAX_PROFILE_BYTES:
            raise ValueError("Profile payload too large")
        try:
            obj = json.loads(payload, object_pairs_hook=_unique_object)
        except ValueError:
            raise ValueError("Invalid profile JSON") from None
    elif isinstance(payload, dict):
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if len(encoded) > MAX_PROFILE_BYTES:
            raise ValueError("Profile payload too large")
        obj = payload
    else:
        raise ValueError("Profile payload must be a JSON object")

    if not isinstance(obj, dict):
        raise ValueError("Profile payload must be a JSON object")
    if type(obj.get("schema")) is not int or obj["schema"] != SCHEMA_VERSION:
        raise ValueError(f"Unsupported profile schema: {obj.get('schema')!r}")
    if "product" in obj and obj["product"] != "Continue?":
        raise ValueError("Unsupported profile product")
    if mode == "replace" and not ({"resume_notes", "card_layout"} & obj.keys()):
        raise ValueError("Replacement requires explicit profile sections")

    raw_notes = obj.get("resume_notes", {})
    raw_layouts = obj.get("card_layout", {})
    if not isinstance(raw_notes, dict) or not isinstance(raw_layouts, dict):
        raise ValueError("Profile sections must be objects")
    if len(raw_notes) > MAX_GAMES or len(raw_layouts) > MAX_GAMES:
        raise ValueError(f"Profile exceeds maximum of {MAX_GAMES} games per section")

    skipped_invalid = 0
    in_notes: Dict[str, Dict[str, Any]] = {}
    for k, v in raw_notes.items():
        try:
            aid = card_layout.validate_appid(str(k))
        except ValueError:
            skipped_invalid += 1
            continue
        entry = _sanitize_note_entry(v)
        if entry is None:
            skipped_invalid += 1
            continue
        in_notes[aid] = entry

    default_layout = card_layout.default_layout()
    in_layouts: Dict[str, Dict[str, Any]] = {}
    for k, v in raw_layouts.items():
        try:
            aid = card_layout.validate_appid(str(k))
        except ValueError:
            skipped_invalid += 1
            continue
        if not isinstance(v, dict):
            skipped_invalid += 1
            continue
        cleaned = card_layout.sanitize_layout(v)
        if cleaned != default_layout:
            in_layouts[aid] = cleaned

    notes_path = Path(os.path.abspath(os.fspath(data_dir))) / "resume_notes.json"
    _check_safe_path(notes_path)
    notes_store = rn.ResumeNotes(str(notes_path))

    notes_added = notes_updated = notes_kept = 0
    layouts_added = layouts_updated = layouts_kept = 0

    with notes_store._lock, card_layout._LOCK:
        layout_path = _check_safe_path(card_layout._path(data_dir))
        _recover_profile_pair(notes_path, layout_path)
        # 1. Compute next resume_notes
        local_notes_raw = notes_store._load()
        if notes_store._last_load_error is not None:
            raise notes_store._last_load_error
        local_notes: Dict[str, Dict[str, Any]] = {}
        for k, v in local_notes_raw.items():
            try:
                aid = card_layout.validate_appid(str(k))
            except ValueError:
                continue
            entry = _sanitize_note_entry(v)
            if entry is not None:
                local_notes[aid] = entry

        if mode == "replace" and "resume_notes" in obj:
            next_notes = dict(in_notes)
            notes_added = sum(1 for aid in in_notes if aid not in local_notes)
            notes_updated = sum(
                1 for aid, val in in_notes.items()
                if aid in local_notes and local_notes[aid] != val
            )
            notes_kept = sum(
                1 for aid, val in in_notes.items()
                if aid in local_notes and local_notes[aid] == val
            )
        else:
            next_notes = dict(local_notes)
            for aid, inc in in_notes.items():
                cur = local_notes.get(aid)
                if cur is None:
                    next_notes[aid] = inc
                    notes_added += 1
                    continue
                cur_ts = _parse_ts(cur.get("updated_at"))
                inc_ts = _parse_ts(inc.get("updated_at"))
                if inc_ts > cur_ts:
                    next_notes[aid] = inc
                    notes_updated += 1
                elif inc_ts == cur_ts:
                    merged_note = cur["note"] if cur["note"].strip() else inc["note"]
                    merged_ctrl = cur["controls"] if cur["controls"].strip() else inc["controls"]
                    candidate = {"note": merged_note, "controls": merged_ctrl, "updated_at": max(cur_ts, inc_ts)}
                    if candidate != cur:
                        next_notes[aid] = candidate
                        notes_updated += 1
                    else:
                        notes_kept += 1
                else:
                    notes_kept += 1

        # 2. Compute next card_layout
        layout_path = card_layout._path(data_dir)
        local_layouts_raw = card_layout._load(layout_path)
        local_layouts: Dict[str, Dict[str, Any]] = {}
        for k, v in local_layouts_raw.items():
            try:
                aid = card_layout.validate_appid(str(k))
            except ValueError:
                continue
            cleaned = card_layout.sanitize_layout(v)
            if cleaned != default_layout:
                local_layouts[aid] = cleaned

        if mode == "replace" and "card_layout" in obj:
            next_layouts = dict(in_layouts)
            layouts_added = sum(1 for aid in in_layouts if aid not in local_layouts)
            layouts_updated = sum(
                1 for aid, val in in_layouts.items()
                if aid in local_layouts and local_layouts[aid] != val
            )
            layouts_kept = sum(
                1 for aid, val in in_layouts.items()
                if aid in local_layouts and local_layouts[aid] == val
            )
        else:
            next_layouts = dict(local_layouts)
            for aid, inc in in_layouts.items():
                cur = local_layouts.get(aid)
                if cur is None:
                    next_layouts[aid] = inc
                    layouts_added += 1
                    continue
                merged = _merge_single_layout(cur, inc)
                if merged != cur:
                    next_layouts[aid] = merged
                    layouts_updated += 1
                else:
                    layouts_kept += 1

        # Validate encoded card_layout size BEFORE writing anything
        encoded_layouts = json.dumps(next_layouts, ensure_ascii=False).encode("utf-8")
        if len(encoded_layouts) > card_layout.MAX_BYTES:
            raise ValueError("Merged card_layout exceeds maximum size")

        if not dry_run:
            encoded_notes = (json.dumps(next_notes, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
            _commit_profile_pair(notes_path, encoded_notes, layout_path, encoded_layouts)

    return {
        "ok": True,
        "schema": SCHEMA_VERSION,
        "mode": mode,
        "dry_run": bool(dry_run),
        "notes_added": notes_added,
        "notes_updated": notes_updated,
        "notes_kept": notes_kept,
        "layouts_added": layouts_added,
        "layouts_updated": layouts_updated,
        "layouts_kept": layouts_kept,
        "skipped_invalid": skipped_invalid,
    }


def export_profile_file(
    data_dir: Union[str, os.PathLike],
    out_path: Union[str, os.PathLike],
    *,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Export portable profile JSON atomically to out_path. Never returns absolute paths."""
    target = _check_safe_path(Path(out_path))
    if target.exists() and not overwrite:
        raise FileExistsError("Profile file already exists")
    profile = export_profile(data_dir)
    encoded = (json.dumps(profile, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(encoded) > MAX_PROFILE_BYTES:
        raise ValueError("Exported profile exceeds maximum size")
    _atomic_write_bytes(target, encoded)
    return {
        "ok": True,
        "schema": SCHEMA_VERSION,
        "filename": target.name,
        "sha256": hashlib.sha256(encoded).hexdigest(),
        "bytes": len(encoded),
        "notes_count": len(profile["resume_notes"]),
        "layouts_count": len(profile["card_layout"]),
    }


def import_profile_file(
    data_dir: Union[str, os.PathLike],
    in_path: Union[str, os.PathLike],
    *,
    mode: str = "merge",
    dry_run: bool = False,
    expected_sha256: str | None = None,
) -> Dict[str, Any]:
    """Read a portable profile JSON file with strict size/symlink checks and import it."""
    source = _check_safe_path(Path(in_path), must_exist=True)
    with source.open("rb") as stream:
        raw = stream.read(MAX_PROFILE_BYTES + 1)
    if len(raw) > MAX_PROFILE_BYTES:
        raise ValueError("Profile file too large")
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None:
        if not isinstance(expected_sha256, str) or not _SHA256_RE.match(expected_sha256):
            raise ValueError("Invalid expected_sha256")
        if digest != expected_sha256:
            return {"ok": False, "error": "profile_changed"}
    result = import_profile(data_dir, raw, mode=mode, dry_run=dry_run)
    result["sha256"] = digest
    return result


def _default_home() -> Path:
    if sys.platform == "win32":
        return Path.home()
    try:
        from ddsaves._common import deck_home
        return Path(deck_home())
    except Exception:
        return Path.home()


def _is_actual_home(home: Path) -> bool:
    try:
        return os.path.normcase(os.path.abspath(home)) == os.path.normcase(os.path.abspath(Path.home()))
    except OSError:
        return False


def default_exchange_dirs(home: Union[str, os.PathLike, None] = None) -> List[Tuple[str, Path]]:
    """Return safe, existing Desktop/Downloads candidates as (label, Path) pairs.

    On Windows, Shell Known Folders (including OneDrive\\Desktop and OneDrive\\Downloads)
    are prioritized ahead of %USERPROFILE%\\Desktop and %USERPROFILE%\\Downloads.
    """
    base = Path(home) if home is not None else _default_home()
    raw_candidates: List[Tuple[str, Path]] = []
    if sys.platform == "win32":
        try:
            from tester_report import windows_known_folder
            for label, guid in (
                ("Desktop", "B4BFCC3A-DB2C-424C-B029-7FE99A87C641"),
                ("Downloads", "374DE290-123F-4565-9164-39C4925E467B"),
            ):
                try:
                    folder = windows_known_folder(guid)
                    if folder and (_is_actual_home(base) or folder.is_relative_to(base)):
                        raw_candidates.append((label, folder))
                except (OSError, AttributeError, ValueError):
                    pass
        except ImportError:
            pass
    raw_candidates.append(("Desktop", base / "Desktop"))
    raw_candidates.append(("Downloads", base / "Downloads"))

    result: List[Tuple[str, Path]] = []
    seen: set[str] = set()
    for label, candidate in raw_candidates:
        norm = os.path.normcase(os.path.abspath(os.fspath(candidate)))
        if norm in seen:
            continue
        seen.add(norm)
        if _check_safe_dir(candidate):
            result.append((label, candidate))
    return result


def export_profile_to_downloads(
    data_dir: Union[str, os.PathLike],
    *,
    home: Union[str, os.PathLike, None] = None,
) -> Dict[str, Any]:
    """Export portable profile JSON into Desktop or Downloads. Never returns full paths."""
    dirs = default_exchange_dirs(home=home)
    if not dirs:
        raise ValueError("No writable Desktop or Downloads directory")

    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime())
    last_os_err: OSError | None = None
    for target_label, target_dir in dirs:
        candidate = target_dir / f"continue-profile-{stamp}.json"
        try:
            if candidate.exists():
                for suffix in range(2, 100):
                    alt = target_dir / f"continue-profile-{stamp}-{suffix}.json"
                    if not alt.exists():
                        candidate = alt
                        break
            summary = export_profile_file(data_dir, candidate, overwrite=False)
            summary["location"] = target_label
            return summary
        except OSError as exc:
            last_os_err = exc
            continue
    raise ValueError("No writable Desktop or Downloads directory") from last_os_err


def import_latest_profile_from_downloads(
    data_dir: Union[str, os.PathLike],
    *,
    mode: str = "merge",
    dry_run: bool = True,
    home: Union[str, os.PathLike, None] = None,
    expected_sha256: str | None = None,
) -> Dict[str, Any]:
    """Find newest safe continue-profile*.json in Desktop/Downloads and preview or import it."""
    if mode not in ("merge", "replace"):
        raise ValueError("Invalid mode: expected 'merge' or 'replace'")
    if expected_sha256 is not None:
        if not isinstance(expected_sha256, str) or not _SHA256_RE.match(expected_sha256):
            raise ValueError("Invalid expected_sha256")

    ranked: List[Tuple[int, str, str, Path]] = []
    for label, directory in default_exchange_dirs(home=home):
        matched_names: List[Tuple[str, Path]] = []
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if _PROFILE_NAME_RE.match(entry.name):
                        matched_names.append((entry.name, Path(entry.path)))
        except OSError:
            continue
        # Sort by filename descending (timestamps sort chronologically) so NTFS scan order
        # never hides newer exports behind older ones when bounding stat() work.
        matched_names.sort(key=lambda item: item[0], reverse=True)
        for name, cand_path in matched_names[:MAX_SCAN_ENTRIES]:
            try:
                if cand_path.is_symlink() or (hasattr(cand_path, "is_junction") and cand_path.is_junction()):
                    continue
                st = cand_path.lstat()
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            tag = getattr(st, "st_reparse_tag", 0)
            if tag and (bool(tag & _WIN_NAME_SURROGATE_BIT) or (tag in _WIN_LINK_TAGS)):
                continue
            if st.st_size <= 0 or st.st_size > MAX_PROFILE_BYTES:
                continue
            ranked.append((st.st_mtime_ns, name, label, cand_path))

    if not ranked:
        return {"ok": False, "error": "not_found"}

    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    if expected_sha256 is not None:
        # TOCTOU guard: apply ONLY the exact previewed file matching expected_sha256.
        for _, filename, location, path in ranked[:16]:
            try:
                summary = import_profile_file(
                    data_dir, path, mode=mode, dry_run=dry_run, expected_sha256=expected_sha256
                )
            except (OSError, ValueError):
                continue
            if summary.get("ok"):
                summary["filename"] = filename
                summary["location"] = location
                return summary
        return {"ok": False, "error": "profile_changed"}

    for _, filename, location, path in ranked[:16]:
        try:
            summary = import_profile_file(data_dir, path, mode=mode, dry_run=dry_run)
        except (OSError, ValueError):
            continue
        summary["filename"] = filename
        summary["location"] = location
        return summary
    return {"ok": False, "error": "not_found"}
