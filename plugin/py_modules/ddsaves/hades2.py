"""Hades II: bounded SGB1 v18 header only; never decompress the Lua payload.

Public sequential evidence across seven stages of one playthrough: games/hades2/proof.md.
"""
import os
from pathlib import Path
import re
import struct

from ddsaves._common import LANGUAGES, empty, finish, labels, lang, num, proton_user, table
from ddsaves._engines import _open_regular

APPID = 1145350
MAX_HEADER = 16384
_PROFILE = re.compile(r"Profile[0-9]+(?:_Temp)?\.sav\Z")
_NUMERIC_FIELDS = ("runs", "arcana", "fear", "kudos")
_WEAPON_PREFIXES = (
    ("WeaponStaff", "Staff"),
    ("WeaponDagger", "Dagger"),
    ("WeaponTorch", "Torch"),
    ("WeaponAxe", "Axe"),
    ("WeaponLob", "Lob"),
    ("WeaponSuit", "Suit"),
)


def _unsafe(path):
    p = Path(os.path.abspath(path))
    for part in (p, *p.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return True
        except FileNotFoundError:
            continue
    return False


def _folders():
    homes = [Path(os.environ["USERPROFILE"])] if os.environ.get("USERPROFILE") else []
    homes.extend(proton_user(APPID))
    for home in homes:
        base = home / "Saved Games/Hades II"
        yield base
        yield base / "Saves"


def _header_timestamp(path: Path) -> int:
    try:
        with _open_regular(path) as descriptor:
            prefix = os.read(descriptor, 24)
        if len(prefix) == 24 and prefix[:4] == b"SGB1" and struct.unpack_from("<I", prefix, 8)[0] == 18:
            return struct.unpack_from("<Q", prefix, 12)[0]
    except OSError:
        return -1
    return 0


def find(path_or_dir=None):
    if path_or_dir is not None:
        p = Path(path_or_dir)
        if _unsafe(p):
            return None
        if p.is_file():
            return p if p.suffix == ".sav" else None
        folders = (p, p / "Saves")
    else:
        folders = _folders()
    candidates = []
    for folder in folders:
        if _unsafe(folder) or not folder.is_dir():
            continue
        for count, p in enumerate(folder.iterdir()):
            if count >= 4096:
                raise ValueError("directory entry bound")
            if _PROFILE.fullmatch(p.name) and not _unsafe(p) and p.is_file():
                try:
                    st = p.stat()
                except OSError:
                    continue
                if st.st_size <= 64 * 1024 * 1024:
                    candidates.append((p, _header_timestamp(p), st.st_mtime))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[1], item[2], item[0].name.endswith("_Temp.sav")))
    return candidates[-1][0]


def _weapon_from_keys(keys):
    for key in keys:
        if key in ("WeaponBlink", "WeaponSprint", "WeaponCast"):
            continue
        for prefix, weapon_id in _WEAPON_PREFIXES:
            if key == prefix or key.startswith(prefix):
                return weapon_id
    return None


def _header(raw):
    if len(raw) < 24 or raw[:4] != b"SGB1" or struct.unpack_from("<I", raw, 8)[0] != 18:
        raise ValueError("unsupported SGB1 v18 header")
    loc_size = struct.unpack_from("<I", raw, 20)[0]
    end = 24 + loc_size
    if not 0 < loc_size <= 256 or len(raw) < end + 26:
        raise ValueError("truncated or oversized header")
    location = raw[24:end].decode("utf-8")
    runs, _unused_meta, fear, arcana, kudos, god, hell = struct.unpack_from("<IIIIIBB", raw, end)
    if god not in (0, 1) or hell not in (0, 1):
        raise ValueError("invalid mode flags")
    key_count = struct.unpack_from("<I", raw, end + 22)[0]
    if key_count > 512:
        raise ValueError("excessive header keys")
    pos = end + 26
    keys = []
    for _ in range(key_count):
        if pos + 4 > len(raw):
            raise ValueError("truncated key length")
        key_len = struct.unpack_from("<I", raw, pos)[0]
        pos += 4
        if key_len > 256 or pos + key_len > len(raw):
            raise ValueError("truncated or oversized key")
        keys.append(raw[pos:pos + key_len].decode("utf-8"))
        pos += key_len
    progress = {
        "runs": runs,
        "arcana": arcana,
        "fear": fear,
        "kudos": kudos,
    }
    weapon_id = _weapon_from_keys(keys)
    if weapon_id is not None:
        progress["weapon_id"] = weapon_id
    return location, weapon_id, progress


def _empty(reason):
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def read(path_or_dir=None, *, language=None):
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("hades2: save not found")
        with _open_regular(path) as descriptor:
            raw = os.read(descriptor, MAX_HEADER)
        location, weapon_id, progress = _header(raw)
        source = table("hades2")
        code = lang() if language is None else (language if language in LANGUAGES else "en")
        place = source["locations"].get(location, {}).get(code)
        weapon_name = source["weapons"].get(weapon_id, {}).get(code) if weapon_id else None
        names = {**labels()["labels"], **source["labels"]}
        facts = [{"id": "runs", "icon": "runs", "label": names["runs"][code], "value": str(progress["runs"])}]
        fact_sources = {"runs": "runs"}
        proven = []
        unproven = ["god_mode", "hell_mode"]
        if place is not None:
            proven.append("place")
        else:
            unproven.append("place")
        proven.append("runs")
        if weapon_name is not None:
            facts.append({"id": "weapon", "icon": "weapon", "label": names["weapon"][code], "value": weapon_name})
            fact_sources["weapon"] = "weapon_id"
            proven.append("weapon_id")
        else:
            unproven.append("weapon_id")
        for key in ("arcana", "fear", "kudos"):
            val_str = num(progress[key]) if key == "kudos" else str(progress[key])
            facts.append({"id": key, "icon": key, "label": names[key][code], "value": val_str})
            fact_sources[key] = key
            proven.append(key)
        field_sources = {
            "place": "/".join(("SGB1", "v18", "location")),
            "runs": "/".join(("SGB1", "v18", "runs")),
            "weapon_id": "/".join(("SGB1", "v18", "equipped_weapon_key")),
            "arcana": "/".join(("SGB1", "v18", "active_grasp")),
            "fear": "/".join(("SGB1", "v18", "active_shrine_points")),
            "kudos": "/".join(("SGB1", "v18", "lifetime_cosmetics_points")),
        }
        out = _empty("")
        out.update(
            place=place,
            progress=progress,
            facts=facts,
            proven=proven,
            unproven=unproven,
            fact_sources=fact_sources,
            field_sources=field_sources,
            nonmonotonic={
                "fear": "active Oath of the Unseen vows; changes per night",
                "arcana": "active Altar of Ashes grasp allocation; may decrease when cards are unequipped",
            },
        )
        return finish(out, path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, struct.error):
        return _empty("hades2: unreadable header")
