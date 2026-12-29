#!/usr/bin/env python3
"""Build community_readers/catalog-v1.json, the list Continue? downloads, from the definitions beside it.

    python tools/build_community_catalog.py            after adding or changing community_readers/<appid>.json
    python tools/build_community_catalog.py --check    what CI runs: fails when the list is out of date
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin" / "py_modules"))

import community_readers
import deck_saves
from community_catalog import MAX_BYTES, MAX_GAMES, accept
from non_steam_resolver import normalize_title

LIST = "catalog-v1.json"


def collect(folder: Path) -> dict:
    """Every definition in the folder, by appid; ValueError names the first file that cannot be published."""
    readers, titles = {}, {}
    encoded_size = 0
    for path in folder.glob("*.json"):
        if path.name == LIST:
            continue
        try:
            if community_readers.app_id(path.stem) != path.stem:
                raise ValueError("the file name must be <appid>.json")
            if int(path.stem) in deck_saves.READERS:
                raise ValueError("this game already has a built-in reader")
            if len(readers) >= MAX_GAMES:
                raise ValueError(f"more than {MAX_GAMES} games")
            raw, _ = community_readers._read_file(path.absolute(), community_readers.MAX_SPEC)
            spec = community_readers._json_loads(raw.decode("utf-8-sig"))
            community_readers.check_shared(spec)
            encoded_size += len(json.dumps(spec, ensure_ascii=False).encode("utf-8"))
            if encoded_size > MAX_BYTES:
                raise ValueError("the list is larger than Continue? accepts")
            title = normalize_title(spec["name"])   # a non-Steam copy is found by it
            if not title or titles.setdefault(title, path.name) != path.name:
                raise ValueError(f"the same game name as in {titles.get(title)}")
        except (ValueError, TypeError, OSError) as error:
            raise ValueError(f"{path.name}: {error}") from error
        readers[path.stem] = spec
    return dict(sorted(readers.items(), key=lambda item: int(item[0])))


def render(readers: dict, updated: str) -> bytes:
    """One game per line, so a change to one game is a change to one line."""
    rows = ",\n".join(f"{json.dumps(appid)}: {json.dumps(spec, ensure_ascii=False)}" for appid, spec in readers.items())
    body = '{"version": 1, "updated": %s, "readers": {\n%s\n}}\n' % (json.dumps(updated), rows)
    raw = body.encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("the list is larger than Continue? accepts")
    if accept(raw) != (readers, updated) or not updated:
        raise ValueError("the runtime rejected catalogue data or its date")
    return raw


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only compare, write nothing")
    parser.add_argument("--folder", type=Path, default=ROOT / "community_readers", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    target = args.folder / LIST
    try:
        readers = collect(args.folder)
        try:
            old, _ = community_readers._read_file(target.absolute(), MAX_BYTES)
            old = old.replace(b"\r\n", b"\n")
            _, date = accept(old)
        except (FileNotFoundError, ValueError):
            date = ""
        if date and old == render(readers, date):
            print(f"{LIST} is up to date, games: {len(readers)}")
            return 0
        if args.check:
            print(f"{LIST} is out of date: run python tools/build_community_catalog.py", file=sys.stderr)
            return 1
        body = render(readers, datetime.date.today().isoformat())
        if not community_readers._unlinked(args.folder.absolute()) or target.is_symlink():
            raise ValueError("unsafe catalogue destination")
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=args.folder, delete=False) as output:
                tmp = Path(output.name)
                output.write(body)
            os.replace(tmp, target)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"{LIST} written, games: {len(readers)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
