"""Fran Bow (362680) dual-engine save blueprint (Unity Adventure Creator .savj & classic GameMaker .ini).

Decompiled from Fran Bow_Data/Managed/Assembly-CSharp.dll (AC.SaveSystem / FileFormatHandler_Json)
and classic Fran Bow GameMaker build. Proven facts remain empty until 3+ sequential saves exist.
"""
from __future__ import annotations

import configparser
import os
from pathlib import Path
from ddsaves._common import newest, proton_user
from ddsaves._engines import SaveFormatError, bounded_read_bytes, parse_json_safe

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

APPID = 362680
MAX_BYTES = 4 * 1024 * 1024


def _unsafe(path: Path) -> bool:
    raw = Path(path)
    if ".." in raw.parts:
        return True
    resolved = Path(os.path.abspath(raw))
    for part in (resolved, *resolved.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or _is_reparse_link(info):
                return True
        except FileNotFoundError:
            continue
    return False


def _empty() -> dict:
    return {
        "place": None,
        "chapter": None,
        "objective": None,
        "progress": {},
        "facts": [],
        "proven": [],
        "unproven": ["scene_name", "current_scene", "chapter", "inventory_items"],
        "fact_sources": {},
    }


def _parse_savj(raw: bytes) -> dict:
    text = raw.decode("utf-8-sig")
    first_chunk = text.split("|ROOMDELIMITER|", 1)[0]
    root = parse_json_safe(first_chunk.encode("utf-8"), max_bytes=MAX_BYTES)
    if not isinstance(root, dict) or not isinstance(root.get("mainData"), dict):
        raise SaveFormatError("unexpected Adventure Creator .savj root")
    md = root["mainData"]
    progress: dict = {"format": "ac_savj"}
    if isinstance(md.get("currentSceneName"), str) and md["currentSceneName"].strip():
        progress["scene_name"] = md["currentSceneName"].strip()
    if type(md.get("currentScene")) is int and md["currentScene"] >= 0:
        progress["current_scene"] = md["currentScene"]
    pdata = root.get("playerData")
    if isinstance(pdata, list) and pdata and isinstance(pdata[0], dict):
        inv = pdata[0].get("inventoryData", "")
        if isinstance(inv, str):
            items = [tok for tok in inv.split("|") if tok.strip()]
            progress["inventory_items"] = len(items)
    return progress


def _parse_gm_ini(raw: bytes) -> dict:
    text = raw.decode("utf-8-sig", errors="strict")
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.read_string(text)
    progress: dict = {"format": "gamemaker_ini"}
    for sec in cp.sections():
        for key in ("chapter", "part", "room"):
            if cp.has_option(sec, key):
                val = cp.get(sec, key).strip().strip('"')
                if val.isdigit():
                    progress[key] = int(val)
    if len(progress) <= 1:
        raise SaveFormatError("no Fran Bow INI progress keys")
    return progress


def find(path_or_dir=None) -> Path | None:
    if path_or_dir is not None:
        raw = Path(path_or_dir)
        if _unsafe(raw):
            return None
        p = Path(os.path.abspath(raw))
        if p.is_file():
            return p
        cands = [
            f for f in p.iterdir()
            if not _unsafe(f) and f.is_file() and (f.suffix.lower() in (".savj", ".save", ".ini"))
        ] if p.is_dir() else []
        return newest(cands)
    roots: list[Path] = []
    if os.environ.get("USERPROFILE"):
        up = Path(os.environ["USERPROFILE"])
        roots.append(up / "AppData/LocalLow/Killmonday Games/Fran Bow")
        roots.append(up / "AppData/LocalLow/Killmonday Games AB/Fran Bow")
        roots.append(up / "AppData/Local/Fran_Bow")
    for u in proton_user(APPID):
        roots.append(u / "AppData/LocalLow/Killmonday Games/Fran Bow")
        roots.append(u / "AppData/LocalLow/Killmonday Games AB/Fran Bow")
        roots.append(u / "AppData/Local/Fran_Bow")
    found = []
    for r in roots:
        if not _unsafe(r) and r.is_dir():
            for f in r.iterdir():
                if not _unsafe(f) and f.is_file() and f.suffix.lower() in (".savj", ".ini"):
                    found.append(f)
    return newest(found)


def read(path_or_dir=None, *, language=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty()
        raw = bounded_read_bytes(path, max_bytes=MAX_BYTES)
        progress = _parse_gm_ini(raw) if path.suffix.lower() == ".ini" else _parse_savj(raw)
        out = _empty()
        out["progress"] = progress
        return out
    except (OSError, ValueError, TypeError, configparser.Error, UnicodeDecodeError):
        return _empty()
