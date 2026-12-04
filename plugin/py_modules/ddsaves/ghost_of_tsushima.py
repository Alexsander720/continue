"""Bounded read-only Ghost of Tsushima DIRECTOR'S CUT (appid 2215430) save reader.

Reads Sucker Punch v334 single-player slot files (auto.sav, manual_*.sav, backup_*.sav).
Sequential 7-stage playthrough proof: games/ghost_of_tsushima/proof.md.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import struct

from ddsaves._common import LANGUAGES, documents_dirs, empty, finish, lang, newest, proton_user, table
from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 2215430
SAVE_VERSION = 334
MIN_BYTES = 1024
MAX_BYTES = 4 * 1024 * 1024

_SLOT_NAME = re.compile(r"(?:auto|manual_[0-9]{4}|backup_[0-9]{2}|quick_[0-9]{2}|ngp_[A-Za-z0-9_]+)\.sav\Z", re.IGNORECASE)
_REGION_SIG = b"\x04\x00\x00\x00\x07\x00\x00\x00Izuhara\x00\x08\x00\x00\x00Toyotama\x00\x09\x00\x00\x00Kamiagata\x00\x03\x00\x00\x00Iki\x00"
_KATANA_SIG = b"\x0b\x00\x00\x00SwordKatana"


def _unsafe(path: Path) -> bool:
    raw = Path(path)
    if ".." in raw.parts:
        return True
    resolved = Path(os.path.abspath(raw))
    for part in (resolved, *resolved.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return True
        except FileNotFoundError:
            continue
    return False


def _default_dirs() -> list[Path]:
    roots: list[Path] = []
    for doc in documents_dirs():
        base = doc / "Ghost of Tsushima DIRECTOR'S CUT"
        if not _unsafe(base) and base.is_dir():
            for count, sub in enumerate(base.iterdir()):
                if count >= 256:
                    break
                if not _unsafe(sub) and sub.is_dir():
                    roots.append(sub)
    for user in proton_user(APPID):
        base = user / "Documents/Ghost of Tsushima DIRECTOR'S CUT"
        if not _unsafe(base) and base.is_dir():
            for count, sub in enumerate(base.iterdir()):
                if count >= 256:
                    break
                if not _unsafe(sub) and sub.is_dir():
                    roots.append(sub)
    return roots


def find(path_or_dir=None) -> Path | None:
    if path_or_dir is not None:
        raw = Path(path_or_dir)
        if _unsafe(raw):
            return None
        path = Path(os.path.abspath(raw))
        if path.is_file():
            return path if path.suffix.lower() == ".sav" and path.name.lower() != "user.sav" else None
        folders = [path]
    else:
        folders = _default_dirs()

    candidates: list[Path] = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, item in enumerate(folder.iterdir()):
            if count >= 4096:
                raise SaveFormatError("directory entry bound")
            if _SLOT_NAME.fullmatch(item.name) and not _unsafe(item) and item.is_file():
                candidates.append(item)
    return newest(candidates)


def _parse_slot(raw: bytes) -> dict[str, int]:
    if len(raw) < MIN_BYTES or len(raw) > MAX_BYTES:
        raise SaveFormatError("unexpected Ghost of Tsushima save size")
    version, declared_size = struct.unpack_from("<II", raw, 0)
    if version != SAVE_VERSION or declared_size != len(raw):
        raise SaveFormatError("unexpected Ghost of Tsushima header")
    if raw.find(_REGION_SIG, 0, 4096) == -1:
        raise SaveFormatError("missing Tsushima region header table")

    # 1. Sakai Katana upgrade level (<I 11>"SwordKatana"<8B dye hash><I tier 0..7><I 3>"Nil")
    kat_pos = raw.find(_KATANA_SIG)
    if kat_pos == -1 or kat_pos + len(_KATANA_SIG) + 19 > len(raw):
        raise SaveFormatError("missing SwordKatana record")
    tier_off = kat_pos + len(_KATANA_SIG) + 8
    raw_tier, nil_len = struct.unpack_from("<II", raw, tier_off)
    if nil_len != 3 or raw[tier_off + 8 : tier_off + 11] != b"Nil" or not 0 <= raw_tier <= 15:
        raise SaveFormatError("malformed SwordKatana record")
    katana_level = raw_tier + 1

    # 2. Unlocked charm slots across all 6 ArmorAcc1..ArmorAcc6 records
    charm_slots = 0
    total_slots = 0
    search_cursor = 0
    for idx in range(1, 7):
        key = f"ArmorAcc{idx}".encode("ascii")
        needle = struct.pack("<I", len(key)) + key
        pos = raw.find(needle, search_cursor)
        if pos == -1 or pos + len(needle) + 5 > len(raw):
            raise SaveFormatError(f"missing ArmorAcc{idx} record")
        eq_off = pos + len(needle)
        eq_len = struct.unpack_from("<I", raw, eq_off)[0]
        if not 1 <= eq_len <= 64 or eq_off + 4 + eq_len + 1 > len(raw):
            raise SaveFormatError(f"malformed ArmorAcc{idx} item name")
        eq_bytes = raw[eq_off + 4 : eq_off + 4 + eq_len]
        if not all(32 <= b < 127 for b in eq_bytes):
            raise SaveFormatError(f"non-ASCII ArmorAcc{idx} item")
        unlocked_flag = raw[eq_off + 4 + eq_len]
        if unlocked_flag not in (0, 1):
            raise SaveFormatError(f"invalid ArmorAcc{idx} flag")
        total_slots += 1
        if unlocked_flag == 1:
            charm_slots += 1
        search_cursor = eq_off + 4 + eq_len + 1

    # 3. Supplies & Flowers from the 48-entry inventory table (<I len><name><5I>)
    inv_values: dict[str, int] = {}
    for item_name in ("Supplies", "Flowers"):
        kb = item_name.encode("ascii")
        needle = struct.pack("<I", len(kb)) + kb
        pos = raw.find(needle, search_cursor)
        if pos == -1 or pos + len(needle) + 20 > len(raw):
            raise SaveFormatError(f"missing {item_name} inventory record")
        flag, qty, z1, z2, _ = struct.unpack_from("<5I", raw, pos + len(needle))
        if flag not in (0, 1, 2, 3) or z1 != 0 or z2 != 0 or qty > 10_000_000:
            raise SaveFormatError(f"malformed {item_name} inventory record")
        inv_values[item_name] = qty if flag else 0

    return {
        "katana_level": katana_level,
        "charm_slots": charm_slots,
        "charm_slots_total": total_slots,
        "supplies": inv_values["Supplies"],
        "flowers": inv_values["Flowers"],
    }


def _empty(reason: str) -> dict:
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def read(path_or_dir=None, *, language=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("ghost_of_tsushima: save slot not found")
        parsed = _parse_slot(bounded_read_bytes(path, max_bytes=MAX_BYTES))
        progress = {
            "katana_level": parsed["katana_level"],
            "charm_slots": parsed["charm_slots"],
            "supplies": parsed["supplies"],
            "flowers": parsed["flowers"],
        }
        code = lang() if language is None else (language if language in LANGUAGES else "en")
        names = table("_labels")["labels"]
        facts = [
            {
                "id": "katana_level",
                "icon": "katana_level",
                "label": names["katana_level"][code],
                "value": str(parsed["katana_level"]),
            },
            {
                "id": "charm_slots",
                "icon": "charm_slots",
                "label": names["charm_slots"][code],
                "value": f"{parsed['charm_slots']} / {parsed['charm_slots_total']}",
            },
            {
                "id": "supplies",
                "icon": "supplies",
                "label": names["supplies"][code],
                "value": str(parsed["supplies"]),
            },
            {
                "id": "flowers",
                "icon": "flowers",
                "label": names["flowers"][code],
                "value": str(parsed["flowers"]),
            },
        ]
        out = _empty("")
        out.update(
            progress=progress,
            facts=facts,
            proven=["katana_level", "charm_slots", "supplies", "flowers"],
            unproven=["place", "chapter", "objective", "stances", "legend_rank"],
            fact_sources={k: k for k in progress},
            field_sources={
                "katana_level": "SwordKatana.tier",
                "charm_slots": "ArmorAcc1..6.unlocked",
                "supplies": "Inventory.Supplies",
                "flowers": "Inventory.Flowers",
            },
            nonmonotonic={
                "supplies": "spendable upgrade resource",
                "flowers": "spendable merchant currency",
            },
        )
        return finish(out, path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, struct.error):
        return _empty("ghost_of_tsushima: unreadable save")
