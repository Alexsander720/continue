"""Celeste: bounded XML snapshot, official area names and sequentially proven totals.

Evidence and public-save identities: games/celeste/proof.md. Player text never
leaves the parser. No game code, network, external tools or save writes.
"""
from __future__ import annotations

import os
from pathlib import Path
import re

from ddsaves._common import LANGUAGES, deck_home, empty, finish, game_dirs, lang, newest, table
from ddsaves._engines import bounded_read_bytes, SaveFormatError

APPID = 504230
MAX_BYTES = 64 * 1024 * 1024
NATIVE_DIRS = [".local/share/Celeste/Saves"]
_SLOT = re.compile(r"[0-9]+\.celeste\Z")
_FIELDS = {"strawberries": "TotalStrawberries", "deaths": "TotalDeaths", "play_seconds": "Time"}


def _unsafe(path):
    if ".." in Path(path).parts:
        return True
    for part in (path, *path.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return True
        except FileNotFoundError:
            continue
    return False


def find(path_or_dir=None):
    if path_or_dir is not None:
        original = Path(path_or_dir)
        if ".." in original.parts:
            return None
        path = Path(os.path.abspath(original))
        if _unsafe(path):
            return None
        if path.is_file():
            return path if _SLOT.fullmatch(path.name) else None
        folders = (path, path / "Saves")
    else:
        folders = [root / "Saves" for root in game_dirs("Celeste")]
        home = deck_home()
        if home.is_absolute():
            folders.append(home / NATIVE_DIRS[0])
    candidates = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, path in enumerate(folder.iterdir()):
            if count >= 4096:
                raise SaveFormatError("directory entry bound")
            if _SLOT.fullmatch(path.name) and not _unsafe(path) and path.is_file():
                candidates.append(path)
    return newest(candidates)


def _xml(raw):
    """Expat rejects declarations/entities; bound nesting and total elements."""
    import pyexpat
    parser = pyexpat.ParserCreate()
    stack, roots = [], []
    count = 0

    def reject(*args):
        raise SaveFormatError("XML declaration forbidden")

    def start(tag, attrs):
        nonlocal count
        count += 1
        if count > 100_000 or len(stack) >= 64 or len(attrs) > 128:
            raise SaveFormatError("XML complexity bound")
        node = [tag, attrs, [], []]
        (stack[-1][3] if stack else roots).append(node)
        stack.append(node)

    def text(value):
        if stack:
            stack[-1][2].append(value)

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    parser.CharacterDataHandler = text
    parser.StartDoctypeDeclHandler = reject
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    try:
        parser.Parse(raw, True)
    except pyexpat.ExpatError as exc:
        raise SaveFormatError("invalid XML") from exc
    if len(roots) != 1 or roots[0][0] != "SaveData":
        raise SaveFormatError("unexpected XML root")
    return roots[0]


def _child(node, name):
    found = [item for item in node[3] if item[0] == name]
    if len(found) > 1:
        raise SaveFormatError("duplicate field")
    return found[0] if found else None


def _integer(node):
    if node is None or node[3]:
        raise SaveFormatError("missing or nested counter")
    text = "".join(node[2]).strip()
    if not text or len(text) > 19 or not text.isascii() or not text.isdigit():
        raise SaveFormatError("invalid counter")
    value = int(text)
    if value > 2**63 - 1:
        raise SaveFormatError("counter range")
    return value


def _empty(reason):
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def read(path_or_dir=None, *, language=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("celeste: save not found")
        root = _xml(bounded_read_bytes(path, max_bytes=MAX_BYTES))
        progress = {key: _integer(_child(root, name)) for key, name in _FIELDS.items()}
        progress["play_seconds"] //= 10_000_000
        source = table("celeste")
        code = lang() if language is None else (language if language in LANGUAGES else "en")
        area = _child(root, "LastArea")
        place = None
        if area is not None:
            place = source["areas"].get(area[1].get("ID"), {}).get(code)
            mode = source["modes"].get(area[1].get("Mode"), {}).get(code)
            if place and mode:
                place += " · " + mode
        h, rest = divmod(progress["play_seconds"], 3600)
        m, s = divmod(rest, 60)
        values = (str(progress["strawberries"]), str(progress["deaths"]), f"{h}:{m:02}:{s:02}")
        facts = [{"id": key, "icon": key, "label": source["labels"][key][code], "value": value}
                 for key, value in zip(_FIELDS, values)]
        out = _empty("")
        out.update(place=place, progress=progress, facts=facts,
                   proven=(["place"] if place else []) + list(_FIELDS),
                   fact_sources={key: key for key in _FIELDS},
                   field_sources={key: "SaveData/" + name for key, name in _FIELDS.items()},
                   play_seconds=progress["play_seconds"])
        if place:
            out["field_sources"]["place"] = "/".join(("SaveData", "LastArea"))
        return finish(out, path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, ImportError):
        return _empty("celeste: unreadable save")
