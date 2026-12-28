"""REANIMAL (appid 2129530) card parser.

Save: Unreal Engine 5.4 GVAS SaveSystem format (UserMetaData.sav + Default_<N>.sav).
Names come from Everholm/Content/Localization/Game/{en,ru}/Game.locres, which lies in an encrypted archive of the
game (data/reanimal/). New tables are not made that way: see "Proof" in AGENTS.md.

Fields:
  chapter / place: title of the chapter (chapters.json)
  chapter_num: 1..9 from chapter row in DT_ChapterSelect / chapters.json
  collected: total base-game collectibles (masks + posters), only if every row is recognized
  masks: total masks found, only if every collectible row is recognized
  posters: total posters found
  active_gameplay_seconds: TotalPlayTime from Default_<N>.sav
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from _card import Facts, empty, finish
from ddsaves import gvas
from ddsaves._common import localize, dur, game_dirs, newest, proton_user, read_bytes

APPID = 2129530
DUMPS = HERE / "data" / "reanimal"
PROJECTS = ("REANIMAL", "Everholm")   # Steam's cloud knows both names of the folder

_DATA = None


def get_data() -> dict:
    global _DATA
    if _DATA is None:
        ch = json.loads((DUMPS / "chapters.json").read_text(encoding="utf-8"))["data"]
        it = json.loads((DUMPS / "items.json").read_text(encoding="utf-8"))["data"]
        _DATA = {
            "chapters": ch["chapters"],
            "chapter_by_row": {c["row"]: c for c in ch["chapters"]},
            "masks": it.get("masks", {}),
            "total_masks": it.get("total_masks", 21),
            "total_posters": it.get("total_posters", 20),
            "total_collectibles": it.get("total_collectibles", 41),
        }
    return localize(_DATA)


def default_dirs() -> List[Path]:
    local = [Path(os.environ["LOCALAPPDATA"])] if os.environ.get("LOCALAPPDATA") else []
    local += [user / "AppData/Local" for user in proton_user(APPID)]
    roots = [root / project / "Saved/SaveGames" for root in local for project in PROJECTS]
    roots += [root / "Everholm/Saved/SaveGames" for root in game_dirs("REANIMAL")]
    return [d for r in roots if r.is_dir() for d in (r, *r.iterdir()) if (d / "UserMetaData.sav").is_file()]


def find(path_or_dir: Optional[Union[str, Path]] = None) -> Optional[Path]:
    """Finds directory containing UserMetaData.sav."""
    if path_or_dir is not None:
        p = Path(path_or_dir)
        if p.is_file():
            p = p.parent
        if (p / "UserMetaData.sav").is_file():
            return p
        hit = newest(p.rglob("UserMetaData.sav")) if p.is_dir() else None
        return hit.parent if hit else None
    hit = newest(d / "UserMetaData.sav" for d in default_dirs())
    return hit.parent if hit else None


def read(path_or_dir: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    try:
        return _read(path_or_dir)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as e:
        return {**empty(f"REANIMAL save could not be read ({type(e).__name__})"),
                "proven": [], "fact_sources": {}}


def _read(path_or_dir: Optional[Union[str, Path]] = None) -> Dict[str, Any]:
    d = find(path_or_dir)
    if not d:
        return {**empty("REANIMAL save (UserMetaData.sav) not found"), "proven": [], "fact_sources": {}}

    meta_file = d / "UserMetaData.sav"
    try:
        meta = gvas.unwrap(gvas.records(read_bytes(meta_file)))
    except Exception as e:
        return finish({**empty(f"UserMetaData.sav could not be read ({type(e).__name__})"),
                       "proven": [], "fact_sources": {}}, meta_file)

    data = get_data()
    prof = meta.get("PlayerProfile", {})
    if not isinstance(prof, dict):
        raise ValueError("invalid PlayerProfile")
    slot = prof.get("LastSaveSlot", 0)
    slots = prof.get("SaveSlotToMetadata", [])
    if type(slot) is not int or slot < 0 or not isinstance(slots, (dict, list)):
        raise ValueError("invalid save slots")
    slots = dict(slots)
    if any(type(key) is not int or key < 0 or not isinstance(value, dict) for key, value in slots.items()):
        raise ValueError("invalid slot metadata")
    slot_meta = slots.get(slot, {})
    chapter_row = slot_meta.get("CurrentChapterRowName")
    if chapter_row is not None and not isinstance(chapter_row, str):
        raise ValueError("invalid chapter row name")
    unlocked = prof.get("UnlockedChapterRowNames", [])
    found = prof.get("CollectibleRowNames", [])
    if any(not isinstance(rows, list) or not all(isinstance(row, str) for row in rows)
           for rows in (unlocked, found)):
        raise ValueError("invalid profile row names")
    if len(found) > data["total_collectibles"] or any(not row.strip() for row in found):
        raise ValueError("invalid collectible rows")
    if len(set(found)) != len(found):
        raise ValueError("duplicate collectible rows")
    posters = [x for x in found if str(x).startswith("Poster_")]
    masks = [x for x in found if x in data["masks"]]
    if len(masks) > data["total_masks"] or len(posters) > data["total_posters"]:
        raise ValueError("invalid collectible counts")
    # Extra/DLC rows need not be in the base-game table. Their membership in the
    # 21 masks / 41 collectibles is unproven, so omit only those aggregates.
    collection_known = len(found) == len(posters) + len(masks)

    boy_mask_row = prof.get("BoyEquippedMaskName")
    girl_mask_row = prof.get("GirlEquippedMaskName")
    if any(row is not None and not isinstance(row, str) for row in (boy_mask_row, girl_mask_row)):
        raise ValueError("invalid equipped mask row name")
    boy_mask_name = (data["masks"].get(boy_mask_row) or {}).get("ru") if boy_mask_row else None
    girl_mask_name = (data["masks"].get(girl_mask_row) or {}).get("ru") if girl_mask_row else None

    play = None
    game_file = d / f"Default_{slot}.sav"
    source_file = meta_file
    if game_file.is_file():
        try:
            st = gvas.unwrap(gvas.records(read_bytes(game_file))).get("AEverholmIngameGameState") or {}
            play = st.get("TotalPlayTime")
            source_file = newest([game_file, meta_file]) or meta_file
        except Exception:
            pass
    if type(play) not in (int, float) or not math.isfinite(play) or play < 0:
        play = None

    ch_info = data["chapter_by_row"].get(chapter_row)
    num = ch_info["num"] if ch_info else None
    title_ru = ch_info["ru"] if ch_info else None

    place = title_ru
    chapter = place

    progress = {
        "chapter_num": num,
        "chapters_total": len(data["chapters"]),
        "chapters_unlocked": len(unlocked),
        "chapter_row": chapter_row,
        "collected": len(found) if collection_known else None,
        "posters": len(posters),
        "masks": len(masks) if collection_known else None,
        "total_masks": data["total_masks"],
        "total_posters": data["total_posters"],
        "total_collectibles": data["total_collectibles"],
        "active_gameplay_seconds": play,
        "boy_equipped_mask": boy_mask_name or boy_mask_row,
        "girl_equipped_mask": girl_mask_name or girl_mask_row,
    }

    F = Facts()
    if num:
        F.sfact("chapter_num", "flag", "Глава", f"{num}/{len(data['chapters'])}")
    if found:
        if collection_known:
            F.sfact("collected", "gem", "Находки", f"{len(found)}/{data['total_collectibles']}")
            F.sfact("masks", "mask", "Маски", f"{len(masks)}/{data['total_masks']}")
        F.sfact("posters", "scroll", "Плакаты", f"{len(posters)}/{data['total_posters']}")
    if play and play >= 60:
        F.sfact("active_gameplay_seconds", "clock", "В этом сейве", dur(play))

    proven = ["place", "chapter", "chapter_num", "collected", "masks", "posters", "active_gameplay_seconds"]
    proven = [key for key in proven if key not in progress or progress[key] is not None]
    unproven = ["chapters_unlocked", "boy_equipped_mask", "girl_equipped_mask"]
    if not collection_known:
        unproven += ["collected", "masks"]

    return finish({
        "place": place,
        "chapter": chapter,
        "objective": None,
        "progress": progress,
        "facts": F.items,
        "fact_sources": F.sources,
        "proven": proven,
        "unproven": unproven,
        "play_seconds": play,
    }, source_file, extra=("collected",))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(read(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=1))
