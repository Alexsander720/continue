"""Bounded read-only SILENT HILL f (NeoBards / Konami, appid 2947440) UE5 GVAS save reader.

Reads unencrypted SaveSlot*.sav (/Script/GameNoce.NoceSaveGame) and optional
SaveSlotSystem.sav (/Script/GameNoce.NoceSystemSaveGame).
Sequential 5-stage playthrough proof and SHA-256 provenance: games/silent_hill_f/proof.md.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

from ddsaves import gvas
from ddsaves._common import LANGUAGES, empty, finish, lang, proton_user, table
from ddsaves._engines import bounded_read_bytes

APPID = 2947440
MAX_BYTES = 24 * 1024 * 1024
MAX_SYS_BYTES = 512 * 1024
MAX_DIR_ENTRIES = 512
TOTAL_ENDINGS = 5

_SLOT_RE = re.compile(r"SaveSlot([0-9]+)\.sav\Z", re.IGNORECASE)
_CHAPTER_RE = re.compile(r"Progress\.Story\.Ch([0-9]{1,2})([A-Za-z]?)")
_LOC_SUFFIX_RE = re.compile(r"(?:_CH[0-9]+|_Bridge)\Z", re.IGNORECASE)
_TABLE_PATH = Path(__file__).resolve().parent / "data/silent_hill_f.json"


def _unsafe(path: Path) -> bool:
    raw = Path(path)
    if ".." in raw.parts:
        return True
    for candidate in (raw, Path(os.path.abspath(raw))):
        for part in (candidate, *candidate.parents):
            try:
                info = part.lstat()
                if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                    return True
            except FileNotFoundError:
                continue
            except OSError:
                return True
    return False


def _pick_i18n(leaf: object, language: str) -> str | None:
    if isinstance(leaf, str):
        return leaf
    if not isinstance(leaf, dict):
        return None
    for code in dict.fromkeys((language, "en", "ru")):
        val = leaf.get(code)
        if isinstance(val, str) and val:
            return val
    return None


def _load_tables(language: str) -> dict:
    raw = json.loads(_TABLE_PATH.read_text(encoding="utf-8"))
    return {
        section: {
            k: _pick_i18n(v, language)
            for k, v in (raw.get(section) or {}).items()
        }
        for section in ("locations", "missions", "endings")
    }


def _default_dirs() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("CONTINUE_SILENT_HILL_F_SAVE_DIR")
    if explicit:
        roots.append(Path(explicit))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(Path(local) / "SHf/Saved/SaveGames")
    profile = os.environ.get("USERPROFILE")
    if profile:
        roots.append(Path(profile) / "AppData/Local/SHf/Saved/SaveGames")
    for user in proton_user(APPID):
        roots.append(user / "AppData/Local/SHf/Saved/SaveGames")
    out: list[Path] = []
    seen: set[str] = set()
    for folder in roots:
        key = str(folder)
        if key not in seen and not _unsafe(folder) and folder.is_dir():
            seen.add(key)
            out.append(folder)
    return out


def _iter_slot_dirs(folder: Path) -> list[Path]:
    if _unsafe(folder) or not folder.is_dir():
        return []
    dirs = [folder]
    try:
        for idx, entry in enumerate(os.scandir(folder)):
            if idx >= MAX_DIR_ENTRIES:
                break
            if entry.is_symlink():
                continue
            sub = Path(entry.path)
            if not _unsafe(sub) and entry.is_dir(follow_symlinks=False):
                dirs.append(sub)
    except OSError:
        pass
    return dirs


def _decode_nested_props(raw_data: object, ue5_ver: int) -> dict:
    if isinstance(raw_data, (bytes, bytearray)):
        blob = bytes(raw_data)
    elif isinstance(raw_data, list) and len(raw_data) <= 2 * 1024 * 1024:
        try:
            blob = bytes(raw_data)
        except (TypeError, ValueError):
            return {}
    else:
        return {}
    if len(blob) < 6:
        return {}
    for ver in dict.fromkeys((ue5_ver, 0)):
        for offset in (1, 0):
            try:
                reader = gvas.Reader(blob, ver)
                reader.p = offset
                parsed = reader.props(len(blob))
                if isinstance(parsed, dict) and parsed:
                    return parsed
            except Exception:
                continue
    return {}


def _resolve_location(loc_id: str, locations: dict) -> str | None:
    if not loc_id or not isinstance(locations, dict):
        return None
    if loc_id in locations and isinstance(locations[loc_id], str):
        return locations[loc_id]
    trimmed = _LOC_SUFFIX_RE.sub("", loc_id)
    if trimmed in locations and isinstance(locations[trimmed], str):
        return locations[trimmed]
    return None


def _parse_system_endings(sys_path: Path | None) -> int | None:
    if sys_path is None or _unsafe(sys_path) or not sys_path.is_file():
        return None
    try:
        raw = bounded_read_bytes(sys_path, max_bytes=MAX_SYS_BYTES)
        parsed = gvas.read(raw)
    except Exception:
        return None
    if "NoceSystemSaveGame" not in str(parsed.get("class") or ""):
        return None
    props = parsed.get("props")
    if not isinstance(props, dict):
        return None
    mask = props.get("EndingClearedBit")
    if type(mask) is int and mask >= 0:
        return bin(mask & 0x1F).count("1")
    return None


_SLOT_PROPS = frozenset(
    {
        "GameProgressTag",
        "LocationName",
        "PlayerStateRecord",
        "EndingClearedBit",
        "GameplayTime",
        "SaveDate",
        "ManualSaveCount",
    }
)


def _parse_slot(path: Path, sys_path: Path | None, language: str) -> dict | None:
    if _unsafe(path) or not path.is_file():
        return None
    try:
        raw = bounded_read_bytes(path, max_bytes=MAX_BYTES)
        parsed = gvas.read(raw, only=_SLOT_PROPS)
    except Exception:
        return None
    if "NoceSaveGame" not in str(parsed.get("class") or ""):
        return None
    props = parsed.get("props")
    if not isinstance(props, dict):
        return None
    ue5_ver = int((parsed.get("header") or {}).get("ue5") or 1012)

    tag_obj = props.get("GameProgressTag")
    progress_tag = tag_obj.get("TagName") if isinstance(tag_obj, dict) else None
    if not isinstance(progress_tag, str) or not progress_tag:
        return None
    chap_match = _CHAPTER_RE.search(progress_tag)
    if not chap_match:
        return None
    chapter_num = int(chap_match.group(1))
    chapter_code = f"Ch{chapter_num:02d}{chap_match.group(2) or ''}"

    loc_id = props.get("LocationName") if isinstance(props.get("LocationName"), str) else ""
    tables = _load_tables(language)
    place = _resolve_location(loc_id, tables.get("locations") or {})

    psr_rec = props.get("PlayerStateRecord") if isinstance(props.get("PlayerStateRecord"), dict) else {}
    psr = _decode_nested_props(psr_rec.get("Data"), ue5_ver)

    inv: dict = {}
    comp_list = psr_rec.get("ComponentRecords")
    if isinstance(comp_list, list):
        for comp in comp_list[:16]:
            if isinstance(comp, dict) and "NocePlayerInventoryComponent" in str(comp.get("Class") or ""):
                inv = _decode_nested_props(comp.get("Data"), ue5_ver)
                break

    letters = inv.get("Letters")
    if not isinstance(letters, list) or not letters or not all(isinstance(x, bool) for x in letters):
        return None
    documents_count = sum(1 for x in letters if x)
    documents_total = len(letters)

    nb_keys = ("NotebookCharacterIDs", "NotebookEnemyIDs", "NotebookInfoIDs", "NotebookPuzzleIDs")
    journal_count = 0
    journal_total = 0
    for nk in nb_keys:
        arr = inv.get(nk)
        if isinstance(arr, list) and all(isinstance(x, bool) for x in arr):
            journal_count += sum(1 for x in arr if x)
            journal_total += len(arr)
    if journal_total <= 0:
        return None

    omamori_list = inv.get("Omamories")
    viewed_omamori = inv.get("ViewedOmamories")
    if not isinstance(omamori_list, list) or not isinstance(viewed_omamori, list) or not viewed_omamori:
        return None
    omamori_count = len(omamori_list)
    omamori_total = len(viewed_omamori)

    slot_mask = props.get("EndingClearedBit")
    slot_endings = bin(slot_mask & 0x1F).count("1") if type(slot_mask) is int and slot_mask >= 0 else 0
    sys_endings = _parse_system_endings(sys_path)
    endings_cleared = min(slot_endings, sys_endings) if sys_endings is not None and slot_endings > 0 else (
        sys_endings if sys_endings is not None else slot_endings
    )

    ticks = props.get("GameplayTime")
    play_seconds = int(ticks // 10_000_000) if type(ticks) is int and ticks >= 0 else 0
    save_date_ticks = props.get("SaveDate") if type(props.get("SaveDate")) is int and props.get("SaveDate") >= 0 else 0
    manual_saves = props.get("ManualSaveCount") if type(props.get("ManualSaveCount")) is int and props.get("ManualSaveCount") >= 0 else 0

    mission_key = None
    mission_text = None
    lm = psr.get("LastMissionText")
    if isinstance(lm, dict) and isinstance(lm.get("key"), str):
        mk = lm["key"]
        if mk.startswith(f"Str_MH_{chapter_code}_") or mk.startswith(f"Str_MH_Ch{chapter_num:02d}_"):
            mission_key = mk
            m_val = (tables.get("missions") or {}).get(mk)
            if isinstance(m_val, str) and m_val:
                mission_text = m_val

    faith = psr.get("FaithValue") if type(psr.get("FaithValue")) is int else None
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = None

    return {
        "path": path,
        "mtime": mtime,
        "save_date_ticks": save_date_ticks,
        "place": place,
        "objective": mission_text,
        "location_id": loc_id,
        "progress_tag": progress_tag,
        "story_chapter_num": chapter_num,
        "documents_count": documents_count,
        "documents_total": documents_total,
        "journal_count": journal_count,
        "journal_total": journal_total,
        "omamori_count": omamori_count,
        "omamori_total": omamori_total,
        "endings_cleared": endings_cleared,
        "endings_total": TOTAL_ENDINGS,
        "play_seconds": play_seconds,
        "manual_saves": manual_saves,
        "faith": faith,
        "mission_hint_key": mission_key,
    }


def _select_best(path_or_dir: str | Path | None, language: str) -> dict | None:
    if path_or_dir is not None:
        target = Path(path_or_dir)
        if _unsafe(target):
            return None
        if target.is_file():
            if target.name.lower() == "saveslotsystem.sav":
                return None
            sys_cand = target.parent / "SaveSlotSystem.sav"
            return _parse_slot(target, sys_cand if sys_cand.is_file() else None, language)
        if not target.is_dir():
            return None
        roots = [target]
    else:
        roots = _default_dirs()

    candidates: list[tuple[tuple[int, float, str], dict]] = []
    for root in roots:
        for folder in _iter_slot_dirs(root):
            sys_cand = folder / "SaveSlotSystem.sav"
            sys_file = sys_cand if not _unsafe(sys_cand) and sys_cand.is_file() else None
            try:
                for idx, entry in enumerate(os.scandir(folder)):
                    if idx >= MAX_DIR_ENTRIES:
                        break
                    if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                        continue
                    if not _SLOT_RE.fullmatch(entry.name):
                        continue
                    parsed = _parse_slot(Path(entry.path), sys_file, language)
                    if parsed is not None:
                        rank = (
                            int(parsed["save_date_ticks"]),
                            float(parsed["mtime"] or 0.0),
                            entry.name.lower(),
                        )
                        candidates.append((rank, parsed))
            except OSError:
                continue
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def read(path_or_dir: str | Path | None = None, *, language: str | None = None) -> dict:
    req = (language or "").strip().lower()
    lg = req if req in LANGUAGES else lang()
    selected = _select_best(path_or_dir, lg)
    if selected is None:
        return empty("SILENT HILL f save slot (SaveSlot*.sav) not found or invalid")

    labels = table("_labels")["labels"]
    lbl = lambda key: _pick_i18n(labels[key], lg) or key

    facts: list[dict] = [
        {"id": "story_chapter", "icon": "story_chapter", "label": lbl("chapter"), "value": str(selected["story_chapter_num"])},
        {
            "id": "documents",
            "icon": "documents",
            "label": lbl("documents"),
            "value": f"{selected['documents_count']} / {selected['documents_total']}",
        },
        {
            "id": "journal",
            "icon": "journal",
            "label": lbl("journal"),
            "value": f"{selected['journal_count']} / {selected['journal_total']}",
        },
        {
            "id": "omamori",
            "icon": "omamori",
            "label": lbl("omamori"),
            "value": f"{selected['omamori_count']} / {selected['omamori_total']}",
        },
        {
            "id": "endings",
            "icon": "endings",
            "label": lbl("endings"),
            "value": f"{selected['endings_cleared']} / {selected['endings_total']}",
        },
    ]

    progress = {
        "location_id": selected["location_id"],
        "progress_tag": selected["progress_tag"],
        "story_chapter_num": selected["story_chapter_num"],
        "documents_count": selected["documents_count"],
        "documents_total": selected["documents_total"],
        "journal_count": selected["journal_count"],
        "journal_total": selected["journal_total"],
        "omamori_count": selected["omamori_count"],
        "omamori_total": selected["omamori_total"],
        "endings_cleared": selected["endings_cleared"],
        "endings_total": selected["endings_total"],
        "play_seconds": selected["play_seconds"],
        "manual_saves": selected["manual_saves"],
        "save_date_ticks": selected["save_date_ticks"],
        "faith": selected["faith"],
        "mission_hint_key": selected["mission_hint_key"],
    }

    proven = [
        "place",
        "location_id",
        "progress_tag",
        "story_chapter_num",
        "documents_count",
        "journal_count",
        "omamori_count",
        "endings_cleared",
        "play_seconds",
        "manual_saves",
        "save_date_ticks",
    ]
    unproven = [
        "chapter",
        "objective",
        "documents_total",
        "journal_total",
        "omamori_total",
        "endings_total",
        "faith",
        "mission_hint_key",
    ]
    fact_sources = {
        "story_chapter": "story_chapter_num",
        "documents": "documents_count",
        "journal": "journal_count",
        "omamori": "omamori_count",
        "endings": "endings_cleared",
    }

    return finish(
        {
            "place": selected["place"],
            "chapter": None,
            "objective": selected["objective"],
            "progress": progress,
            "facts": facts,
            "proven": proven,
            "unproven": unproven,
            "fact_sources": fact_sources,
        },
        selected["path"],
    )
