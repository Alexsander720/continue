"""God of War Ragnarök (appid 2322010): GOWRSAVE<N> in "Saved Games/God of War Ragnarök/<id>/".

What is read, checked on 22 slots of one playthrough:
  - place and quest: the line the game itself writes into the header, in its own language: "Realm - Area - Quest"
    (0x50..0x190). The string id beside it (0x1B0) points at exactly this text in r_lang_<language>.wad;
  - play time (0x190) and the counter of saves (0x1BC), which tells the newest slot;
  - Hacksilver: the hero's wallet, the item hashed 0x5AE80674... (0x198 of the header is everything earned over the
    whole game, not the number on the screen);
  - the counters of the favors: Table 1 of the save (`journal`), the counters named in quests_main.dcb. Saves from
    before the counter of Odin's Ravens existed fall back to the item 0x482780EF... + 3 x the gifts 0x28FB7355...;
  - Nornir Chests, Idunn Apples and Horns of Blood Mead (`nornir`): only when the total agrees with the tiers in the
    wallet;
  - weapon levels (`weapon_levels`, the equipment block Char_HeroA00) are not proven and stay off the card.
"""
from __future__ import annotations

import os
import struct
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from ddsaves._common import dur, empty, fact, finish, lang, num, own_saves, proton_user, read_bytes, read_prefix, table

APPID = 2322010
MAGIC_VERSION = 0x00660404
STRING_OFFSET, STRING_END = 0x50, 0x190
HERO_WALLET_HASH = 0x00004895C643225F
RAVEN_ITEM, RAVEN_GIFT, RAVENS_TOTAL = 0x482780EFF18ED57E, 0x28FB73555D08478B, 48
HACKSILVER = 0x5AE80674D240529E
TABLE1_OFFSET = 0x08840            # uint32 number of records, then records <QQII>: hash, value, two service words
TABLE1_BOOL_TRUE = 0x0000A8CE0F4DDD8B
# Counters of the steps of the favors in the game's journal: key -> (hash of the counter, total). Value = val >> 11.
JOURNAL_COUNTERS = {
    "odin_ravens": (0x105A6147D2E88AE8, 48),      # The Eyes of Odin: ravens killed
    "raven_gifts": (0x5828350B43A63BC4, 6),       # The Eyes of Odin: gifts of the Tree opened
    "draugr_holes": (0x3464C4E41540373B, 6),      # Born of Fire: draugr holes
    "hel_tears": (0x76EBCCCDE0AFC298, 6),         # Hel to Pay: Hel tears
    "lindwyrms_caught": (0x372C8AB1144B79B4, 6),  # The Lost Lindwyrms: caught
    "lindwyrms_returned": (0x778379D9A83DEFDE, 6),  # ... returned
    "stags": (0xC2EAEC29A54569F6, 4),             # Stag of All Seasons
    "berserkers": (0xB2C7E8EEBFB1CD22, 12),       # Fit for a King: berserker souls
    "flowers": (0x7C7737D8EC5FC8D1, 9),           # Nine Realms in Bloom
    "tyr_statue": (0x79F50DA8F445A91E, 4),        # The Guiding Light: statue of Týr
}
# The row of favors on the card, in this order. Names: data/god_of_war_ragnarok.json; icons: assets/game_icons/2322010/fav_*.png.
FAVOR_ROW = ("odin_ravens", "draugr_holes", "hel_tears", "lindwyrms_caught", "stags", "berserkers", "flowers")
# Nornir Chests: all opened and the Horns of Blood Mead are items of the wallet; Idunn Apples = chests - horns. Shown
# only when this agrees with the tiers of the upgrades (parts T1..T5 in the wallet).
NORNIR_CHESTS, BLOOD_MEAD_HORNS = 0x554185F25EFB1F0A, 0x2C22FF2C43DDDA89
RAGE_TIERS = (0x6CF01AFB41A1421E, 0x6CF01AFB41A15E6F, 0x6CF01AFB41A15A78, 0x6CF01AFB41A15649, 0x6CF01AFB41A1525A)
HEALTH_TIERS = (0x638E76C7E822F035, 0x638E76C7E822F424, 0x638E76C7E8220BD3, 0x638E76C7E8220FC2, 0x638E76C7E82203F1)
# Weapon levels: the equipment block Char_HeroA00 (hash of the item, tag 3, int32 tier; level = tier + 1). Not proven,
# so they are only in `progress`.
WEAPONS = (("axe", 0x083E95365CC16313), ("blades", 0x5EDA95A2FC221AEE), ("spear", 0xA1E318FD889AD3BA))
FOLDERS = ("God of War Ragnarök", "God of War Ragnarok")


def _saved_games_dirs() -> List[Path]:
    out: List[Path] = []
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                out.append(Path(os.path.expandvars(winreg.QueryValueEx(k, "{4C5C32FF-BB9D-43b0-B5B4-2D72E54EAAA4}")[0])))
        except OSError:
            pass
        home = Path(os.environ.get("USERPROFILE") or Path.home())
        out += [home / "Saved Games", home / "OneDrive/Saved Games"]
    out += [u / "Saved Games" for u in proton_user(APPID)]
    return out


def default_dirs() -> List[Path]:
    dirs = []
    for base in _saved_games_dirs():
        for name in FOLDERS:
            root = base / name
            if root.is_dir():
                dirs += [d for d in root.iterdir() if d.is_dir() and any(d.glob("GOWRSAVE*"))]
    return own_saves(dirs)


def header(buf: bytes) -> Optional[Dict[str, Any]]:
    if len(buf) < 0x1C0:
        return None
    if struct.unpack_from("<I", buf, 0x0C)[0] != MAGIC_VERSION or struct.unpack_from("<I", buf, 0x4C)[0] != MAGIC_VERSION:
        return None
    place = buf[STRING_OFFSET:STRING_END].split(b"\x00")[0].decode("utf-8", "replace").strip()
    return {"place": place,
            "play_seconds": struct.unpack_from("<I", buf, 0x190)[0],
            "objective_string_id": struct.unpack_from("<I", buf, 0x1B0)[0],
            "save_counter": struct.unpack_from("<I", buf, 0x1BC)[0]}


def split_place(place: str) -> Dict[str, Optional[str]]:
    """"Vanaheim - The Jungle - Travel to Muspelheim" -> realm / area / quest; the game writes the separator."""
    parts = [p.strip() for p in (place or "").split(" - ") if p.strip()]
    if len(parts) >= 3:
        return {"realm": parts[0], "area": " - ".join(parts[1:-1]), "objective": parts[-1]}
    if len(parts) == 2:
        return {"realm": parts[0], "area": None, "objective": parts[1]}
    return {"realm": parts[0] if parts else None, "area": None, "objective": None}


def wallet(data: bytes) -> Dict[int, int]:
    off = data.find(struct.pack("<Q", HERO_WALLET_HASH))
    if off < 0:
        return {}
    try:
        count = struct.unpack_from("<I", data, off + 8)[0]
    except struct.error:
        return {}
    wallet, cur = {}, off + 20
    for _ in range(min(count, 100000)):
        if cur + 16 > len(data):
            break
        h, q = struct.unpack_from("<QI", data, cur)
        wallet[h] = q
        cur += 16
    return wallet


def journal(data: bytes) -> Dict[str, Dict[str, int]]:
    """Counters of the favors from Table 1: {key: {"done", "total"}}; a favor not started has no record and no key."""
    if len(data) < TABLE1_OFFSET + 4:
        return {}
    count = struct.unpack_from("<I", data, TABLE1_OFFSET)[0]
    end = TABLE1_OFFSET + 4 + count * 24
    if not 0 < count < 20000 or end > len(data):
        return {}
    ints = {}
    for h, val, _a, _b in struct.iter_unpack("<QQII", data[TABLE1_OFFSET + 4:end]):
        if val != TABLE1_BOOL_TRUE and val < (1 << 32):
            ints[h] = val >> 11
    out = {}
    for key, (h, total) in JOURNAL_COUNTERS.items():
        done = ints.get(h)
        if isinstance(done, int) and 0 <= done <= total:
            out[key] = {"done": done, "total": total}
    return out


def _tier(total: int):
    """Tier and parts from the total: tier t takes t parts (1, 2, 3 ...)."""
    if total <= 0:
        return (0, 0)
    t = 1
    while (t + 1) * t // 2 <= total:
        t += 1
    return (t, total - t * (t - 1) // 2)


def nornir(w: Dict[int, int]) -> Optional[Dict[str, int]]:
    """Nornir Chests, apples and horns, only when the total agrees with the parts of the tiers in the wallet."""
    if NORNIR_CHESTS not in w:
        return None
    chests, horns = w.get(NORNIR_CHESTS, 0), w.get(BLOOD_MEAD_HORNS, 0)
    apples = chests - horns
    if apples < 0:
        return None

    def wallet_tier(hashes):
        return next(((i + 1, w[h]) for i, h in enumerate(hashes) if w.get(h, 0) > 0), (0, 0))

    for total, hashes in ((horns, RAGE_TIERS), (apples, HEALTH_TIERS)):
        t, q = _tier(total)
        if q and wallet_tier(hashes) != (t, q):
            return None
    return {"chests": chests, "apples": apples, "horns": horns}


def weapon_levels(data: bytes) -> Dict[str, int]:
    pos = data.find(b"Char_HeroA00")
    if pos < 0:
        return {}
    want = {h: key for key, h in WEAPONS}
    out, cur, end = {}, pos, min(len(data), pos + 0x2000)
    while cur + 13 <= end:
        if data[cur + 8] == 3:
            h = struct.unpack_from("<Q", data, cur)[0]
            lvl = struct.unpack_from("<i", data, cur + 9)[0]
            if 0 <= lvl <= 9 and h != 0:
                if h in want and want[h] not in out:
                    out[want[h]] = lvl + 1
                cur += 13
                continue
        cur += 1
    return out


def _cell(key, name, value, done=None, total=None):
    return {"key": key, "name": name, "value": str(value), "done": done if done is not None else value, "total": total}


def _name(leaf: Dict[str, str], lang: str) -> str:
    return leaf.get(lang) or leaf["en"]


def favor_row(j: Dict[str, Dict[str, int]], lang: str = "en") -> Optional[Dict[str, Any]]:
    """A row of icons with counters; a favor not started is 0 of N."""
    if not j:
        return None
    names = table("god_of_war_ragnarok")
    people = []
    for key in FAVOR_ROW:
        total = JOURNAL_COUNTERS[key][1]
        done = (j.get(key) or {}).get("done", 0)
        people.append({"key": "fav:" + key, "name": _name(names["names"][key], lang),
                       "done": done, "total": total, "value": f"{done}/{total}"})
    return {"kind": "fav", "label": _name(names["heading"], lang), "people": people}


def panel_row(j, n, lang: str = "en") -> Optional[Dict[str, Any]]:
    """One fact made of groups of icons: Nornir Chests and the favors of the Nine Realms."""
    names = table("god_of_war_ragnarok")["names"]
    groups = []
    if n:
        groups.append({"kind": "fav", "label": _name(names["nornir"], lang), "people": [
            _cell("nornir:" + k, _name(names[k], lang), n[k]) for k in ("chests", "apples", "horns")]})
    fr = favor_row(j, lang)
    if fr:
        groups.append(fr)
    return {"id": "gow_favors", "groups": groups} if groups else None


def find(path_or_dir: Optional[Union[str, Path]] = None) -> Optional[Path]:
    """The newest slot by the game's own counter of saves: the file times of old copies can be mixed up."""
    if path_or_dir is not None and Path(path_or_dir).is_file():
        return Path(path_or_dir)
    dirs = [Path(path_or_dir)] if path_or_dir is not None else default_dirs()
    best, key = None, None
    for d in dirs:
        for p in d.glob("GOWRSAVE*"):
            try:
                h = header(read_prefix(p, 0x1C0))
            except (OSError, ValueError):
                continue
            if h and h["place"]:
                k = (h["save_counter"], p.stat().st_mtime)
                if key is None or k > key:
                    best, key = p, k
    return best


def read(path_or_dir: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    try:
        return _read(path_or_dir)
    except Exception as e:
        return empty(f"God of War Ragnarök save could not be read: {type(e).__name__ if isinstance(e, OSError) else e}")


def _read(path_or_dir: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    path = find(path_or_dir)
    if not path:
        return empty("God of War Ragnarök saves not found")
    data = read_bytes(path)
    h = header(data)
    if not h:
        return empty("Unknown header of the save")
    sp = split_place(h["place"])
    facts = []
    w = wallet(data)
    j = journal(data)
    rv = (j["odin_ravens"]["done"] if "odin_ravens" in j else
          w.get(RAVEN_ITEM, 0) + 3 * w.get(RAVEN_GIFT, 0) if (RAVEN_ITEM in w or RAVEN_GIFT in w) else None)
    silver = w.get(HACKSILVER)
    nn, wl = nornir(w), weapon_levels(data)
    row = panel_row(j, nn, lang())
    if rv is not None and not j:   # otherwise the ravens are in the row of favors
        facts.append(fact("raven", "Вороны Одина", f"{rv} / {RAVENS_TOTAL}"))
    if silver is not None:
        facts.append(fact("coins", "Серебро", num(silver)))
    if dur(h["play_seconds"]):
        facts.append(fact("clock", "Время игры", dur(h["play_seconds"])))
    if row:
        facts.append(row)
    return finish({
        "place": h["place"],   # as the game writes it: the card splits it at the last " - " into place and quest
        "objective": None,   # the quest is in `place`; given here too, the card would say it twice
        "progress": {"realm": sp["realm"], "area": sp["area"], "objective": sp["objective"],
                     "hacksilver": silver, "odin_ravens": rv, "save_counter": h["save_counter"],
                     "objective_string_id": h["objective_string_id"], "journal": j,
                     "nornir": nn, "weapon_levels": wl},
        "facts": facts,
        "play_seconds": h["play_seconds"],
        "proven": ["place", "objective", "hacksilver", "odin_ravens", "play_seconds", "journal", "nornir"],
        "unproven": ["weapon_levels"],
    }, path)


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(read(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=1, default=str))
