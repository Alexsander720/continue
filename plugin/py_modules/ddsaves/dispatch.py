"""Bounded read-only Dispatch (AdHoc Studio, appid 2592160) UE4 GVAS save reader.

Reads unencrypted Index.sav and SaveSlot0..3.sav (UAdHocSaveGameV1 / UAdHocSaveGameV2).
Sequential 4-stage playthrough proof and SHA-256 provenance: games/dispatch/proof.md.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import re
import stat
import struct

from ddsaves import gvas
from ddsaves._common import (
    empty, finish, is_unsafe_path, labels, lang, LANGUAGES, num, proton_user, read_candidates,
    save_candidates,
)

from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 2592160
MAX_BYTES = 16 * 1024 * 1024
MAX_INDEX_BYTES = 512 * 1024
MAX_DIR_ENTRIES = 512
MAX_SNAPSHOTS = 4096
MAX_KV_PAIRS = 16384

# Proven totals from unencrypted Master.strings.bank (Ep101..Ep108) and
# Dispatch-Win64-Shipping.exe reflection enum EShiftName::Shift_1..Shift_8c.
TOTAL_EPISODES = 8
TOTAL_SHIFTS = 13

_SLOT_RE = re.compile(r"SaveSlot([0-9]+)\.sav\Z", re.IGNORECASE)

_HERO_LITERAL_JOIN_KEYS = frozenset({
    "PHD_95aKZaF6Zkane31zuLSOTQ",
    "PHD_-p-VsXbF0kSrSTXW_cJ1Rw",
    "PHD_CRofULXuZkueK4hQ7Vz4NA",
    "PHD_sd6HA5viZkCLq3YPEQdV_w",
    "PHD_Xmiej1vzMU-bIQA7xYOsCg",
    "PHD_k2kbWhRTZEqBAd6MBzgBoA",
    "PHD_wbkOkc6I9UGmWHgYxmdjqA",
    "PHD_z11IY9uhfUaDx4AnKWxggw",
    "PHD_dwHWpzXf7kGt2J_fIUHuGQ",
})


def _unsafe(path: Path) -> bool:
    return is_unsafe_path(path)


def _default_dirs() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("CONTINUE_DISPATCH_SAVE_DIR")
    if explicit:
        roots.append(Path(explicit))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(Path(local) / "Dispatch/Saved/SaveGames")
    profile = os.environ.get("USERPROFILE")
    if profile:
        roots.append(Path(profile) / "AppData/Local/Dispatch/Saved/SaveGames")
        roots.append(Path(profile) / "Saved Games/Dispatch/Saved/SaveGames")
    for user in proton_user(APPID):
        roots.append(user / "AppData/Local/Dispatch/Saved/SaveGames")
        roots.append(user / "Saved Games/Dispatch/Saved/SaveGames")
    out: list[Path] = []
    seen: set[str] = set()
    for folder in roots:
        key = str(folder)
        if key not in seen and not _unsafe(folder) and folder.is_dir():
            seen.add(key)
            out.append(folder)
    return out


def _read_index_meta(folder: Path) -> tuple[str | None, dict[str, int]]:
    idx = folder / "Index.sav"
    if _unsafe(idx) or not idx.is_file():
        return None, {}
    try:
        raw = bounded_read_bytes(idx, max_bytes=MAX_INDEX_BYTES)
        parsed = gvas.read(raw)
    except Exception:
        return None, {}
    cls = str(parsed.get("class") or "")
    if "AdHocSaveIndex" not in cls:
        return None, {}
    props = parsed.get("props")
    if not isinstance(props, dict):
        return None, {}
    active_slot = None
    slot_enum = props.get("SaveSlot")
    if isinstance(slot_enum, str) and "Slot" in slot_enum:
        suffix = slot_enum.split("::")[-1]
        if suffix.startswith("Slot") and suffix[4:].isdigit():
            active_slot = f"saveslot{suffix[4:]}.sav"
    slot_times: dict[str, int] = {}
    meta_list = props.get("SaveMetadata")
    if isinstance(meta_list, list):
        for item in meta_list[:32]:
            if isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[1], dict):
                skey = str(item[0]).split("::")[-1]
                if skey.startswith("Slot") and skey[4:].isdigit():
                    ticks = item[1].get("SaveTimeUTC")
                    if type(ticks) is int and ticks >= 0:
                        slot_times[f"saveslot{skey[4:]}.sav"] = ticks
    return active_slot, slot_times


def _folder_slots(folder: Path) -> list[tuple[tuple[int, int, int], Path]]:
    if _unsafe(folder) or not folder.is_dir():
        return []
    subfolders = [folder]
    local_only = folder / "LocalOnly"
    if not _unsafe(local_only) and local_only.is_dir():
        subfolders.append(local_only)
    ranked: list[tuple[tuple[int, int, int], Path]] = []
    seen_entries = 0
    for cur in subfolders:
        active_name, slot_times = _read_index_meta(cur)
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    seen_entries += 1
                    if seen_entries > MAX_DIR_ENTRIES:
                        raise SaveFormatError("directory entry bound")
                    if not _SLOT_RE.fullmatch(entry.name):
                        continue
                    cand = Path(entry.path)
                    if _unsafe(cand):
                        continue
                    try:
                        st = cand.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES or st.st_size < 32:
                        continue
                    low = entry.name.lower()
                    is_active = 1 if (active_name and low == active_name) else 0
                    ticks = slot_times.get(low, 0)
                    ranked.append(((is_active, ticks, st.st_mtime_ns), cand))
        except OSError:
            continue
    ranked.sort(key=lambda item: item[0], reverse=True)
    return ranked


def _candidates(path_or_dir=None):
    if path_or_dir is not None:
        raw = Path(path_or_dir)
        if _unsafe(raw):
            return None
        resolved = Path(os.path.abspath(raw))
        if resolved.is_file():
            if resolved.name.lower() == "index.sav" or resolved.suffix.lower() != ".sav":
                return None
            return resolved
        if resolved.is_dir():
            sub_sg = resolved / "Saved/SaveGames"
            target_dir = sub_sg if (not _unsafe(sub_sg) and sub_sg.is_dir()) else resolved
            ranked = _folder_slots(target_dir)
            return [path for _, path in ranked]
        return None

    all_ranked: list[tuple[tuple[int, int, int], Path]] = []
    for folder in _default_dirs():
        all_ranked.extend(_folder_slots(folder))
    if not all_ranked:
        return None
    all_ranked.sort(key=lambda item: item[0], reverse=True)
    return [path for _, path in all_ranked]


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _parse_slot(raw: bytes) -> dict:
    if len(raw) < 32 or len(raw) > MAX_BYTES or raw[:4] != b"GVAS":
        raise SaveFormatError("not a GVAS Dispatch slot")
    try:
        parsed = gvas.read(raw)
    except Exception as exc:
        raise SaveFormatError("invalid GVAS stream") from exc
    cls = str(parsed.get("class") or "")
    if not (cls.endswith("AdHocSaveGameV2") or cls.endswith("AdHocSaveGameV1")):
        raise SaveFormatError("unexpected SaveGame class")
    props = parsed.get("props")
    if not isinstance(props, dict):
        raise SaveFormatError("missing SaveGame props")
    snapshots = props.get("SceneSnapshots")
    gdata_raw = props.get("GlobalDataSection")
    if not isinstance(snapshots, list) or len(snapshots) > MAX_SNAPSHOTS or not snapshots:
        raise SaveFormatError("missing SceneSnapshots")
    if isinstance(gdata_raw, list):
        gdata_keys = [str(item[0]) for item in gdata_raw[:MAX_KV_PAIRS] if isinstance(item, (list, tuple)) and item]
    elif isinstance(gdata_raw, dict):
        gdata_keys = [str(k) for k in list(gdata_raw.keys())[:MAX_KV_PAIRS]]
    else:
        raise SaveFormatError("missing GlobalDataSection")

    unlocked_eps: set[int] = set()
    artbook_chapters = 0
    comics_count = 0
    for key in gdata_keys:
        if "PlayerChoices.Episode" in key:
            tail = key.rsplit("Episode", 1)[-1]
            if tail.isdigit():
                ep = int(tail)
                if 1 <= ep <= TOTAL_EPISODES:
                    unlocked_eps.add(ep)
        elif "Artbook.Chapter" in key:
            tail = key.rsplit("Chapter", 1)[-1]
            if tail.isdigit():
                ch = int(tail)
                if 1 <= ch <= 32:
                    artbook_chapters = max(artbook_chapters, ch)
        elif "Comics.Comic" in key:
            tail = key.rsplit("Comic", 1)[-1]
            if tail.isdigit():
                cm = int(tail)
                if 1 <= cm <= 32:
                    comics_count = max(comics_count, cm)

    choices_set: set[str] = set()
    played_set: set[str] = set()
    bool_vars: dict[str, bool] = {}
    named_vars: dict[str, float] = {}
    sgp_props: dict = {}
    ec_seen: list[str] = []

    for snap in snapshots:
        if not isinstance(snap, dict):
            continue
        pairs = snap.get("KeyDataPairs")
        if not isinstance(pairs, list) or len(pairs) > MAX_KV_PAIRS:
            continue
        for item in pairs:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                continue
            k, v = item
            if not isinstance(k, str):
                continue
            if k.startswith("EC_"):
                if k not in ec_seen:
                    ec_seen.append(k)
            elif k.startswith("CHOICE_"):
                choices_set.add(k)
            elif k.startswith("PLAYED_"):
                played_set.add(k)
            elif k.startswith("BV_") and isinstance(v, dict):
                db = v.get("Data")
                if isinstance(db, (bytes, bytearray, list)) and len(db) >= 1:
                    bool_vars[k[3:]] = bool(db[0])
            elif k.startswith("NV_") and isinstance(v, dict):
                db = v.get("Data")
                if isinstance(db, (bytes, bytearray, list)) and len(db) >= 4:
                    fval = struct.unpack("<f", bytes(db[:4]))[0]
                    if math.isfinite(fval):
                        named_vars[k[3:]] = round(fval, 2)
            elif k.startswith("SGP_") and isinstance(v, dict):
                db = v.get("Data")
                if isinstance(db, (bytes, bytearray, list)) and 4 <= len(db) <= MAX_BYTES:
                    try:
                        sgp_props = gvas.Reader(bytes(db)).props()
                    except Exception:
                        pass

    heroes_props: dict[str, dict] = {}
    for snap in reversed(snapshots):
        if not isinstance(snap, dict):
            continue
        pairs = snap.get("KeyDataPairs")
        if not isinstance(pairs, list):
            continue
        for item in pairs:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                continue
            k, v = item
            if k in _HERO_LITERAL_JOIN_KEYS and k not in heroes_props and isinstance(v, dict):
                db = v.get("Data")
                if isinstance(db, (bytes, bytearray, list)) and 4 <= len(db) <= 512 * 1024:
                    try:
                        heroes_props[k] = gvas.Reader(bytes(db)).props()
                    except Exception:
                        pass
        if len(heroes_props) == len(_HERO_LITERAL_JOIN_KEYS):
            break

    raw_rating = sgp_props.get("BranchRating", 0.0)
    if not isinstance(raw_rating, (int, float)) or isinstance(raw_rating, bool) or not math.isfinite(raw_rating):
        raise SaveFormatError("invalid BranchRating")
    branch_rating = float(raw_rating)
    if not 0.0 <= branch_rating <= 5.0:
        raise SaveFormatError("out-of-range BranchRating")

    raw_rank = sgp_props.get("CurrentCareerRank", 0)
    career_rank = int(raw_rank) if type(raw_rank) is int and 0 <= raw_rank <= 100 else 0

    raw_hacks = sgp_props.get("FinishedHackingLevels", [])
    hacks_completed = len(raw_hacks) if isinstance(raw_hacks, list) else 0

    raw_shifts = sgp_props.get("SavedShiftStats", [])
    if not isinstance(raw_shifts, list):
        raw_shifts = []
    shift_ids: list[str] = []
    for entry in raw_shifts[:64]:
        sname = entry[0] if isinstance(entry, (list, tuple)) and entry else entry
        if isinstance(sname, str) and sname:
            shift_ids.append(sname.split("::")[-1])
    shifts_completed = len(shift_ids)

    # Effective episode count: unlocked episodes in GlobalDataSection, bounded by [1..8]
    # Note: on post-finale slots that reset Episode choice replay menu to 1 while retaining all 8 EC_ snapshots,
    # max(len(unlocked_eps), min(TOTAL_EPISODES, len(ec_seen))) reflects reached episode progress monotonically.
    episodes_reached = max(len(unlocked_eps), min(TOTAL_EPISODES, len(ec_seen)))
    if episodes_reached == 0 and shifts_completed == 0 and not choices_set:
        raise SaveFormatError("empty Dispatch progression")

    hero_levels_sum = 0
    scenarios_sent = 0
    scenarios_passed = 0
    for h in heroes_props.values():
        lvl = h.get("Level", 1)
        if type(lvl) is int and 0 <= lvl <= 100:
            hero_levels_sum += lvl
        sc = h.get("ScenarioData")
        if isinstance(sc, dict):
            sent = sc.get("ScenariosSent", 0)
            passed = sc.get("ScenariosPassed", 0)
            if type(sent) is int and 0 <= sent <= 100_000:
                scenarios_sent += sent
            if type(passed) is int and 0 <= passed <= 100_000:
                scenarios_passed += passed

    return {
        "episodes_reached": episodes_reached,
        "shifts_completed": shifts_completed,
        "last_shift": shift_ids[-1] if shift_ids else None,
        "branch_rating": branch_rating,
        "career_rank": career_rank,
        "scenarios_passed": scenarios_passed,
        "scenarios_sent": scenarios_sent,
        "hacks_completed": hacks_completed,
        "hero_levels_sum": hero_levels_sum,
        "heroes_count": len(heroes_props),
        "decisions_count": len(bool_vars),
        "choices_count": len(choices_set),
        "played_lines_count": len(played_set),
        "artbook_chapters": artbook_chapters,
        "comics_count": comics_count,
        "robert_hero_score": named_vars.get("Robert Hero", 0.0),
        "robert_antihero_score": named_vars.get("Robert Antihero", 0.0),
        "robert_mentor_counter": named_vars.get("RobertMentorCounter", 0.0),
    }


def _empty(reason: str) -> dict:
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def _read_one(path_or_dir=None, *, language=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("dispatch: save slot not found")
        parsed = _parse_slot(bounded_read_bytes(path, max_bytes=MAX_BYTES))
        progress = {
            "episodes_reached": parsed["episodes_reached"],
            "shifts_completed": parsed["shifts_completed"],
            "branch_rating": parsed["branch_rating"],
            "career_rank": parsed["career_rank"],
            "scenarios_passed": parsed["scenarios_passed"],
            "scenarios_sent": parsed["scenarios_sent"],
            "hacks_completed": parsed["hacks_completed"],
            "hero_levels_sum": parsed["hero_levels_sum"],
            "heroes_count": parsed["heroes_count"],
            "decisions_count": parsed["decisions_count"],
            "choices_count": parsed["choices_count"],
            "played_lines_count": parsed["played_lines_count"],
            "artbook_chapters": parsed["artbook_chapters"],
            "comics_count": parsed["comics_count"],
        }
        requested = language.strip().lower() if isinstance(language, str) else ""
        code = lang() if language is None else (requested if requested in LANGUAGES else "en")
        names, own = labels()["labels"], labels()["ui"]
        facts = [
            {
                "id": "shifts",
                "icon": "shifts",
                "label": names["shifts"][code],
                "value": f"{parsed['shifts_completed']} / {TOTAL_SHIFTS}",
            },
            {
                "id": "branch_rating",
                "icon": "branch_rating",
                "label": names["branch_rating"][code],
                "value": num(5.0 if parsed["branch_rating"] == 5.0 else min(round(parsed["branch_rating"], 2), 4.99), code, 2) + " / 5",
            },
            {
                "id": "dispatches",
                "icon": "dispatches",
                "label": names["dispatches"][code],
                "value": f"{parsed['scenarios_passed']} / {parsed['scenarios_sent']}",
            },
            {
                "id": "hacks",
                "icon": "hacks",
                "label": names["hacks"][code],
                "value": str(parsed["hacks_completed"]),
            },
        ]
        # The names of the episodes sit in the encrypted part of the game, so the card counts them in our own words.
        chapter = own["episode_of"][code].format(n=parsed["episodes_reached"], total=TOTAL_EPISODES) if parsed["episodes_reached"] else None
        proven = [*progress, "chapter"] if chapter else list(progress)
        card = finish(
            {
                "place": None,
                "chapter": chapter,
                "objective": None,
                "progress": progress,
                "facts": facts,
                "unproven": ["place", "objective"] if chapter else ["place", "chapter", "objective"],
            },
            path,
        )
        card["proven"] = proven
        card["fact_sources"] = {
            "shifts": "shifts_completed",
            "branch_rating": "branch_rating",
            "dispatches": "scenarios_passed",
            "hacks": "hacks_completed",
        }
        card["field_sources"] = {k: "SaveSlot GVAS" for k in proven}
        return card
    except (OSError, ValueError, TypeError, KeyError, struct.error, SaveFormatError) as exc:
        return _empty(f"dispatch: {type(exc).__name__}")


def read(path_or_dir=None, *, language=None):
    return read_candidates(_candidates, _read_one, path_or_dir, language=language)
