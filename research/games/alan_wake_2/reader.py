"""Alan Wake 2 (Northlight Engine) deterministic save slot reader.

Decodes unencrypted `aw2-savegame-slot-XX/header.chunk` (SaveGameHeader v8) and
`persistent.chunk` (SaveGameContent v12: Case Board cases & items, Words of Power
character upgrades, Lunchbox weapon upgrades, and active/completed chapter activities).
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import struct

from ddsaves._common import LANGUAGES, lang, steam_libraries, table
from ddsaves._engines import SaveFormatError, bounded_read_bytes

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

APPID = 2167188643
MAX_HEADER_BYTES = 64 * 1024
MAX_PERSISTENT_BYTES = 16 * 1024 * 1024
_SLOT_RE = re.compile(r"aw2-savegame-slot-[0-9]{2}\Z", re.IGNORECASE)

_MAP_TO_KEY = {
    "brightfalls": "LOCATION_TITLE_BRIGHT_FALLS",
    "cauldronlake": "LOCATION_TITLE_CAULDRON_LAKE",
    "watery": "LOCATION_TITLE_WATERY",
    "darkplace": "LOCATION_TITLE_DP_HOTEL",
    "ns_cauldronlake": "NIGHT_SPRINGS",
    "ns_watery": "NIGHT_SPRINGS",
    "ns_brightfalls": "NIGHT_SPRINGS",
    "lakehouse": "SAVE_SLOT_THELAKEHOUSE_1",
}

_DIFF_TO_KEY = {
    0: "MENU_DIFFICULTY_STORY",
    1: "MENU_DIFFICULTY_MEDIUM",
    2: "MENU_DIFFICULTY_HARD",
    3: "MENU_DIFFICULTY_NIGHTMARE",
    4: "MENU_DIFFICULTY_CUSTOM",
}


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


class _Cur:
    __slots__ = ("b", "pos")

    def __init__(self, b: bytes, pos: int = 0) -> None:
        self.b = b
        self.pos = pos

    def _need(self, n: int) -> None:
        if n < 0 or self.pos + n > len(self.b):
            raise SaveFormatError("truncated AW2 chunk")

    def u8(self) -> int:
        self._need(1)
        v = self.b[self.pos]
        self.pos += 1
        return v

    def u32(self) -> int:
        self._need(4)
        v = struct.unpack_from("<I", self.b, self.pos)[0]
        self.pos += 4
        return v

    def i32(self) -> int:
        self._need(4)
        v = struct.unpack_from("<i", self.b, self.pos)[0]
        self.pos += 4
        return v

    def u64(self) -> int:
        self._need(8)
        v = struct.unpack_from("<Q", self.b, self.pos)[0]
        self.pos += 8
        return v

    def f64(self) -> float:
        self._need(8)
        v = struct.unpack_from("<d", self.b, self.pos)[0]
        self.pos += 8
        if not math.isfinite(v):
            raise SaveFormatError("non-finite float64")
        return v

    def skip(self, n: int) -> None:
        self._need(n)
        self.pos += n

    def s(self, max_len: int = 512) -> str:
        ln = self.u32()
        if ln > max_len:
            raise SaveFormatError("AW2 string exceeds bound")
        self._need(ln)
        raw = self.b[self.pos:self.pos + ln]
        self.pos += ln
        try:
            return raw.decode("utf-8", "strict")
        except UnicodeDecodeError as exc:
            raise SaveFormatError("invalid UTF-8 in AW2 chunk") from exc

    def slist(self, max_items: int = 4096) -> list[str]:
        cnt = self.u32()
        if cnt > max_items:
            raise SaveFormatError("AW2 list exceeds bound")
        return [self.s() for _ in range(cnt)]


def parse_header_chunk(raw: bytes) -> dict:
    c = _Cur(raw)
    if (c.u32(), c.u32()) != (4, 4):
        raise SaveFormatError("unexpected AW2 chunk envelope")
    _crc = c.u32()
    if c.s(32) != "header":
        raise SaveFormatError("not an AW2 header chunk")
    chunk_ver, schema_ver = c.u32(), c.u32()
    if chunk_ver != 0 or schema_ver not in (7, 8, 9):
        raise SaveFormatError(f"unsupported SaveGameHeader version ({chunk_ver}, {schema_ver})")
    world = c.s(64)
    map_id = c.s(64)
    jump_point = c.s(128)
    ng_plus = bool(c.u8())
    timestamp = c.u64()
    play_seconds = c.f64()
    _b0, difficulty, _b2 = c.u8(), c.u8(), c.u8()
    mission_chapter = c.s(128)
    return {
        "world": world,
        "map_id": map_id,
        "jump_point": jump_point,
        "new_game_plus": ng_plus,
        "timestamp": timestamp,
        "play_seconds": max(0.0, play_seconds),
        "difficulty_id": difficulty,
        "mission_chapter": mission_chapter,
    }


def parse_persistent_chunk(raw: bytes) -> dict:
    c = _Cur(raw)
    if (c.u32(), c.u32()) != (4, 4):
        raise SaveFormatError("unexpected AW2 chunk envelope")
    _crc = c.u32()
    if c.s(32) != "persistent":
        raise SaveFormatError("not an AW2 persistent chunk")
    chunk_ver, schema_ver = c.u32(), c.u32()
    if chunk_ver != 1 or schema_ver not in (11, 12, 13):
        raise SaveFormatError(f"unsupported SaveGameContent version ({chunk_ver}, {schema_ver})")

    case_cnt = c.u32()
    if case_cnt > 256:
        raise SaveFormatError("unreasonable CaseBoard case count")
    for _ in range(case_cnt):
        if c.u32() != 3:
            raise SaveFormatError("unexpected StoredCaseBoardCase version")
        _cid = c.s(128)
        c.slist(512)
        _unlock_ctr = c.u32()
        c.slist(512)

    item_cnt = c.u32()
    if item_cnt > 10_000:
        raise SaveFormatError("unreasonable CaseBoard item count")
    placed_clues = 0
    unlocked_clues = 0
    manuscript_pages = 0
    for _ in range(item_cnt):
        if c.u32() != 11:
            raise SaveFormatError("unexpected StoredCaseBoardItem version")
        iid = c.s(128)
        _cid = c.s(128)
        is_unl = c.u8()
        is_plc = c.u8()
        c.skip(4 + 16)  # 4 bools + 2 vec2<f32>
        c.slist(256)
        c.s(128)
        c.s(128)
        c.slist(256)
        c.slist(256)
        _hier = c.u32()
        c.skip(2)
        c.s(128)
        _uorder = c.i32()
        c.skip(2)
        if is_unl and not iid.startswith("CASE_"):
            unlocked_clues += 1
            if iid.startswith("MANUSCRIPT_"):
                manuscript_pages += 1
        if is_plc and not iid.startswith("CASE_"):
            placed_clues += 1

    upg_cnt = c.u32()
    if upg_cnt > 256:
        raise SaveFormatError("unreasonable character upgrade count")
    words_of_power = 0
    for _ in range(upg_cnt):
        uver = c.u32()
        if uver != 1:
            raise SaveFormatError("unexpected StoredCharacterUpgrade version")
        urank = c.u32()
        _uname = c.s(128)
        if 0 <= urank <= 10:
            words_of_power += urank

    current_case = c.s(128)
    _world_age = c.f64()
    wpn_cnt = c.u32()
    if wpn_cnt > 256:
        raise SaveFormatError("unreasonable weapon upgrade count")
    c.skip(wpn_cnt * 4)
    active_activities = c.slist(256)
    completed_activities = c.slist(2048)

    return {
        "current_case": current_case,
        "placed_clues": placed_clues,
        "unlocked_clues": unlocked_clues,
        "manuscript_pages": manuscript_pages,
        "words_of_power": words_of_power,
        "weapon_upgrades": wpn_cnt,
        "active_activities": active_activities,
        "completed_activities_count": len(completed_activities),
    }


def _resolve_chapter_key(map_id: str, mission_chapter: str, active_acts: list[str]) -> str | None:
    prefer_alan = map_id == "darkplace"
    re_key = None
    in_key = None
    ns_key = None
    tlh_key = None
    for act in active_acts:
        m_re = re.match(r"^RE0?([0-9])_", act)
        if m_re:
            re_key = f"SAVE_SLOT_RETURN_{int(m_re.group(1))}"
        m_in = re.match(r"^IN0?([1-9])_", act)
        if m_in:
            in_key = f"SAVE_SLOT_INITIATION_{int(m_in.group(1))}"
        if act.startswith(("NS01_", "PEPPER")):
            ns_key = "SAVE_SLOT_NIGHTSPRINGS_1"
        elif act.startswith(("NS02_", "TURNIP")):
            ns_key = "SAVE_SLOT_NIGHTSPRINGS_2"
        elif act.startswith(("NS03_", "POTATO")):
            ns_key = "SAVE_SLOT_NIGHTSPRINGS_3"
        elif act.startswith("TLH_"):
            tlh_key = "SAVE_SLOT_THELAKEHOUSE_1"
    if map_id.startswith("ns_") and ns_key:
        return ns_key
    if "lakehouse" in map_id and tlh_key:
        return tlh_key
    if prefer_alan:
        return in_key or re_key
    return re_key or in_key or ns_key or tlh_key


def _candidate_slot_dirs(path_or_dir=None) -> list[Path]:
    if path_or_dir is not None:
        raw = Path(path_or_dir)
        if _unsafe(raw):
            return []
        p = Path(os.path.abspath(raw))
        if p.is_file():
            return [p.parent] if p.name.lower() == "header.chunk" and not _unsafe(p.parent) else []
        if not p.is_dir():
            return []
        if (p / "header.chunk").is_file():
            return [p]
        slots = []
        for child in p.iterdir():
            if not _unsafe(child) and child.is_dir():
                if _SLOT_RE.fullmatch(child.name) and (child / "header.chunk").is_file():
                    slots.append(child)
                else:
                    for sub in child.iterdir():
                        if not _unsafe(sub) and sub.is_dir() and _SLOT_RE.fullmatch(sub.name) and (sub / "header.chunk").is_file():
                            slots.append(sub)
        return slots

    roots: list[Path] = []
    if os.environ.get("LOCALAPPDATA"):
        roots.append(Path(os.environ["LOCALAPPDATA"]) / "Remedy" / "AlanWake2")
    if os.environ.get("APPDATA"):
        roots.append(Path(os.environ["APPDATA"]) / "Goldberg EpicEmu Saves" / "Remedy" / "AlanWake2")
    # Non-Steam shortcut IDs vary. Check prefixes in every discovered library,
    # including external Deck libraries, rather than assuming one Steam root.
    libraries = list(steam_libraries()) + [Path.home() / ".local/share/Steam"]
    for library in dict.fromkeys(libraries):
        steam_compat = library / "steamapps/compatdata"
        if not _unsafe(steam_compat) and steam_compat.is_dir():
            for cdir in steam_compat.iterdir():
                cand = cdir / "pfx/drive_c/users/steamuser/AppData/Local/Remedy/AlanWake2"
                if not _unsafe(cand) and cand.is_dir():
                    roots.append(cand)

    slots: list[Path] = []
    for r in roots:
        if _unsafe(r) or not r.is_dir():
            continue
        for child in r.iterdir():
            if _unsafe(child) or not child.is_dir():
                continue
            if _SLOT_RE.fullmatch(child.name) and (child / "header.chunk").is_file():
                slots.append(child)
            elif re.fullmatch(r"[0-9a-f]{16,64}", child.name, re.IGNORECASE):
                for sub in child.iterdir():
                    if not _unsafe(sub) and sub.is_dir() and _SLOT_RE.fullmatch(sub.name) and (sub / "header.chunk").is_file():
                        slots.append(sub)
    return slots


def find(path_or_dir=None) -> Path | None:
    best_slot: Path | None = None
    best_key: tuple[int, float] = (-1, -1.0)
    for slot in _candidate_slot_dirs(path_or_dir):
        hp = slot / "header.chunk"
        pp = slot / "persistent.chunk"
        if _unsafe(hp) or _unsafe(pp) or not hp.is_file() or not pp.is_file():
            continue
        try:
            hdr = parse_header_chunk(bounded_read_bytes(hp, max_bytes=MAX_HEADER_BYTES))
            # A usable slot consists of both chunks. Do not let a newer header
            # hide an older complete slot while its persistent chunk is corrupt.
            parse_persistent_chunk(bounded_read_bytes(pp, max_bytes=MAX_PERSISTENT_BYTES))
            mt = hp.stat().st_mtime
        except (OSError, ValueError):
            continue
        key = (int(hdr["timestamp"]), mt)
        if key > best_key:
            best_key = key
            best_slot = slot
    return best_slot


def _strings(language: str | None) -> dict[str, str]:
    code = lang() if language is None else (language.lower() if str(language).lower() in LANGUAGES else "en")
    for p in (
        Path(__file__).resolve().parent / "data" / "alan_wake_2.json",
        Path(__file__).resolve().parents[1] / "ddsaves" / "data" / "alan_wake_2.json",
    ):
        if p.is_file():
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
                langs = doc.get("languages") or {}
                return langs.get(code) or langs.get("en") or {}
            except (OSError, ValueError):
                pass
    return {}


def read(path_or_dir=None, *, language=None) -> dict:
    empty = {
        "place": None,
        "chapter": None,
        "objective": None,
        "progress": {},
        "facts": [],
        "proven": [],
        "unproven": ["play_seconds"],
        "fact_sources": {},
    }
    try:
        slot = find(path_or_dir)
        if slot is None:
            return empty
        hp = slot / "header.chunk"
        pp = slot / "persistent.chunk"
        hdr = parse_header_chunk(bounded_read_bytes(hp, max_bytes=MAX_HEADER_BYTES))
        pers = parse_persistent_chunk(bounded_read_bytes(pp, max_bytes=MAX_PERSISTENT_BYTES))
        tr = _strings(language)

        loc_key = _MAP_TO_KEY.get(hdr["map_id"], "")
        chap_key = _resolve_chapter_key(hdr["map_id"], hdr["mission_chapter"], pers["active_activities"]) or ""
        case_key = pers["current_case"]
        diff_key = _DIFF_TO_KEY.get(hdr["difficulty_id"], "")

        place = tr.get(loc_key) or None
        chapter = tr.get(chap_key) or None
        objective = tr.get(case_key) or None
        diff_text = tr.get(diff_key) or None

        progress = {
            "map_id": hdr["map_id"],
            "chapter_key": chap_key or None,
            "current_case": case_key or None,
            "placed_clues": pers["placed_clues"],
            "unlocked_clues": pers["unlocked_clues"],
            "manuscript_pages": pers["manuscript_pages"],
            "words_of_power": pers["words_of_power"],
            "weapon_upgrades": pers["weapon_upgrades"],
            "new_game_plus": hdr["new_game_plus"],
        }
        observed = float(hdr["timestamp"]) if hdr["timestamp"] > 0 else hp.stat().st_mtime
        # Research blueprint: 0 proven facts until 3+ sequential playthrough saves exist.
        out = dict(empty)
        out["progress"] = progress
        out["unproven"] = ["place", "chapter", "objective", "placed_clues", "manuscript_pages", "words_of_power", "weapon_upgrades", "difficulty"]
        return out
    except (OSError, ValueError, TypeError, KeyError, struct.error):
        return empty
