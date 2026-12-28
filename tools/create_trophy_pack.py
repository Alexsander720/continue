#!/usr/bin/env python3
"""CLI helper to scaffold, validate, and test Continue? Local Trophy Packs.

Commands:
  init <appid> --title "My Game" --data-dir <dir>
      Create a starter DATA/trophies/<appid>.json pack with example Platinum/Gold/Silver/Bronze items.
  validate <pack.json>
      Validate a Trophy Pack JSON against Continue?'s runtime schema and security guards.
  unlock <appid> <trophy_id> --data-dir <dir> [--timestamp <unix>] [--force]
      Safely append an unlock entry to DATA/trophies/<appid>.log (triggers live in-game toast).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PY_MODS = ROOT / "plugin" / "py_modules"
if str(PY_MODS) not in sys.path:
    sys.path.insert(0, str(PY_MODS))

import local_trophies as lt  # noqa: E402
from ddsaves._engines import bounded_read_bytes  # noqa: E402
from non_steam_resolver import _is_unsafe_path  # noqa: E402
from sfw import valid_appid  # noqa: E402


def _bad_trophy_id(tid: Any) -> bool:
    if isinstance(tid, str) and any(ch in ("\n", "\r", "\x00") for ch in tid):
        return True
    return not lt.canonical_trophy_id(tid)


def cmd_init(appid: int, title: str, data_dir: Path, overwrite: bool = False) -> int:
    if not valid_appid(appid):
        print("Error: appid must be a positive 32-bit integer", file=sys.stderr)
        return 1
    if _is_unsafe_path(data_dir):
        print("Error: unsafe data directory", file=sys.stderr)
        return 1
    if data_dir.exists() and not data_dir.is_dir():
        print("Error: data directory path is not a directory", file=sys.stderr)
        return 1
    tdir = data_dir / "trophies"
    if _is_unsafe_path(tdir, data_dir):
        print("Error: unsafe trophies directory", file=sys.stderr)
        return 1
    try:
        tdir.mkdir(parents=True, exist_ok=True)
    except OSError:
        print("Error: cannot create trophies directory", file=sys.stderr)
        return 1
    dest = tdir / f"{appid}.json"
    if _is_unsafe_path(dest, data_dir):
        print("Error: unsafe pack path", file=sys.stderr)
        return 1
    if dest.exists() and not overwrite:
        print(f"Error: {dest.name} already exists (pass --overwrite to replace)", file=sys.stderr)
        return 1
    clean_title = title.strip()[:120] or f"Game {appid}"
    pack: dict[str, Any] = {
        "title": {"en": clean_title},
        "items": [
            {
                "id": 0,
                "grade": "platinum",
                "hidden": False,
                "name": {"en": "Master of Everything", "ru": "Мастер всего"},
                "desc": {"en": "Earn all other trophies.", "ru": "Получите все остальные трофеи."},
            },
            {
                "id": 1,
                "grade": "bronze",
                "hidden": False,
                "name": {"en": "First Steps", "ru": "Первые шаги"},
                "desc": {"en": "Complete the opening chapter.", "ru": "Завершите первую главу."},
            },
            {
                "id": 2,
                "grade": "silver",
                "hidden": False,
                "name": {"en": "Treasure Seeker", "ru": "Искатель сокровищ"},
                "desc": {"en": "Collect 10 hidden relics.", "ru": "Найдите 10 скрытых реликвий."},
            },
            {
                "id": 3,
                "grade": "gold",
                "hidden": True,
                "name": {"en": "Uncharted Legend", "ru": "Легенда"},
                "desc": {"en": "Finish the story on Hard difficulty.", "ru": "Пройдите сюжет на высокой сложности."},
            },
        ],
    }
    payload = (json.dumps(pack, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    tmp: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=".trophy_pack.", suffix=".tmp", dir=str(tdir))
        tmp = Path(tmp_name)
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
        os.replace(str(tmp), str(dest))
    except OSError:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
        print("Error: cannot write trophy pack file", file=sys.stderr)
        return 1
    print(f"Created trophy pack: {dest}")
    return 0


def validate_pack_file(path: Path) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if _is_unsafe_path(path) or not path.is_file():
        return False, ["Pack file not found or unsafe path"]
    try:
        raw = bounded_read_bytes(path, max_bytes=lt._MAX_PACK_BYTES)
    except ValueError:
        return False, [f"Pack exceeds {lt._MAX_PACK_BYTES} byte cap"]
    except OSError:
        return False, ["Could not read pack file"]
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        return False, [f"Invalid UTF-8 JSON: {exc}"]
    if not isinstance(doc, dict):
        return False, ["Top-level JSON value must be an object"]
    raw_items = doc.get("items") or doc.get("all")
    if not isinstance(raw_items, list) or not raw_items:
        return False, ["Pack must contain a non-empty 'items' array"]
    if len(raw_items) > lt._MAX_ITEMS:
        return False, [f"Pack exceeds maximum of {lt._MAX_ITEMS} items"]
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw_items):
        if not isinstance(entry, dict):
            errors.append(f"Item #{idx} must be an object")
            continue
        raw_id = entry.get("id")
        if raw_id is None or _bad_trophy_id(raw_id):
            errors.append(f"Item #{idx} has invalid or overlong 'id'")
        else:
            tid = lt.canonical_trophy_id(raw_id)
            if tid in seen_ids:
                errors.append(f"Duplicate trophy id: {tid}")
            else:
                seen_ids.add(tid)
        if not entry.get("name"):
            errors.append(f"Item {raw_id if raw_id is not None else idx} missing 'name'")
        for flag in ("unlocked", "hidden"):
            if flag in entry and type(entry[flag]) is not bool:
                errors.append(f"Item #{idx} '{flag}' must be a boolean")
        grade_raw = entry.get("grade")
        if grade_raw is not None:
            if not isinstance(grade_raw, str) or grade_raw.strip().lower() not in lt._GRADE_MAP:
                errors.append(f"Item {raw_id if raw_id is not None else idx} has unknown grade: {grade_raw!r}")
        icon = entry.get("icon")
        if icon is not None:
            if not isinstance(icon, str) or "/" in icon or "\\" in icon or ".." in icon or "\x00" in icon:
                errors.append(f"Item {raw_id or idx} has unsafe icon filename: {icon!r}")
    if errors:
        return False, errors

    # Round-trip verify via real runtime loader in an isolated temp dir
    with tempfile.TemporaryDirectory(prefix="tp_val_") as td:
        tmp_tdir = Path(td) / "trophies"
        tmp_tdir.mkdir()
        (tmp_tdir / "999999.json").write_bytes(raw)
        loaded = lt.read_local_trophy_pack(td, 999999, include_items=True)
        if not loaded or loaded["total"] != len(raw_items):
            dropped = len(raw_items) - (loaded["total"] if loaded else 0)
            return False, [f"Runtime loader rejected {dropped} of {len(raw_items)} item(s)"]
    return True, []


def cmd_validate(path: Path) -> int:
    ok, errors = validate_pack_file(path)
    if not ok:
        for e in errors:
            print(f"FAIL: {e}", file=sys.stderr)
        return 1
    print(f"OK: valid Continue? trophy pack ({path.name})")
    return 0


def cmd_unlock(appid: int, trophy_id: str, data_dir: Path, timestamp: int | None = None, force: bool = False) -> int:
    if not valid_appid(appid):
        print("Error: invalid appid", file=sys.stderr)
        return 1
    raw_tid = str(trophy_id)
    if _bad_trophy_id(raw_tid):
        print("Error: invalid trophy_id", file=sys.stderr)
        return 1
    tid = lt.canonical_trophy_id(raw_tid)
    ts = int(timestamp if timestamp is not None else time.time())
    if ts < 0 or ts > 4_102_444_800:
        print("Error: invalid timestamp", file=sys.stderr)
        return 1
    if _is_unsafe_path(data_dir):
        print("Error: unsafe data directory", file=sys.stderr)
        return 1
    if data_dir.exists() and not data_dir.is_dir():
        print("Error: data directory path is not a directory", file=sys.stderr)
        return 1
    tdir = data_dir / "trophies"
    if _is_unsafe_path(tdir, data_dir):
        print("Error: unsafe trophies directory", file=sys.stderr)
        return 1
    try:
        tdir.mkdir(parents=True, exist_ok=True)
    except OSError:
        print("Error: cannot create trophies directory", file=sys.stderr)
        return 1
    pack_path = tdir / f"{appid}.json"
    if not force:
        if not pack_path.is_file() or _is_unsafe_path(pack_path, data_dir):
            print(f"Error: trophy pack {pack_path.name} not found (run 'init' first or pass --force)", file=sys.stderr)
            return 1
        try:
            pack_doc = json.loads(bounded_read_bytes(pack_path, max_bytes=lt._MAX_PACK_BYTES).decode("utf-8"))
        except (OSError, ValueError, UnicodeDecodeError):
            print(f"Error: could not read trophy pack {pack_path.name}", file=sys.stderr)
            return 1
        raw_items = pack_doc.get("items") or pack_doc.get("all") if isinstance(pack_doc, dict) else None
        known_ids = {
            cid for item in (raw_items if isinstance(raw_items, list) else [])
            if isinstance(item, dict)
            for cid in (lt.canonical_trophy_id(item.get("id")),) if cid
        }
        if tid not in known_ids:
            print(f"Error: trophy_id '{tid}' not found in {pack_path.name} (pass --force to override)", file=sys.stderr)
            return 1
    log_path = tdir / f"{appid}.log"
    if _is_unsafe_path(log_path, data_dir):
        print("Error: unsafe log path", file=sys.stderr)
        return 1
    if not force and log_path.is_file():
        try:
            existing = lt.parse_unlock_log(bounded_read_bytes(log_path, max_bytes=lt._MAX_LOG_BYTES))
        except (OSError, ValueError):
            print("Error: unlock log unreadable or exceeds size limit", file=sys.stderr)
            return 1
        if tid in existing:
            print(f"Already unlocked: {tid}")
            return 0
    try:
        needs_nl = False
        if log_path.is_file():
            try:
                raw_tail = bounded_read_bytes(log_path, max_bytes=lt._MAX_LOG_BYTES)
                if raw_tail and not raw_tail.endswith(b"\n"):
                    needs_nl = True
            except ValueError:
                print("Error: unlock log exceeds size limit", file=sys.stderr)
                return 1
        with log_path.open("a", encoding="utf-8", newline="\n") as fh:
            if needs_nl:
                fh.write("\n")
            fh.write(f"{tid}\t{ts}\n")
    except OSError:
        print("Error: cannot write unlock log", file=sys.stderr)
        return 1
    print(f"Unlocked trophy {tid} for appid {appid} at {ts}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Scaffold, validate, and unlock Continue? Local Trophy Packs.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Create starter DATA/trophies/<appid>.json")
    p_init.add_argument("appid", type=int)
    p_init.add_argument("--title", default="")
    p_init.add_argument("--data-dir", required=True, type=Path)
    p_init.add_argument("--overwrite", action="store_true")

    p_val = sub.add_parser("validate", help="Validate a trophy pack JSON")
    p_val.add_argument("path", type=Path)

    p_un = sub.add_parser("unlock", help="Append an unlock event to DATA/trophies/<appid>.log")
    p_un.add_argument("appid", type=int)
    p_un.add_argument("trophy_id")
    p_un.add_argument("--data-dir", required=True, type=Path)
    p_un.add_argument("--timestamp", type=int, default=None)
    p_un.add_argument("--force", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "init":
        return cmd_init(args.appid, args.title, args.data_dir, overwrite=args.overwrite)
    if args.cmd == "validate":
        return cmd_validate(args.path)
    if args.cmd == "unlock":
        return cmd_unlock(args.appid, args.trophy_id, args.data_dir, timestamp=args.timestamp, force=args.force)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
