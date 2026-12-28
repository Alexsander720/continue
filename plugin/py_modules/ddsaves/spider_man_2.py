"""Marvel's Spider-Man 2 card: current story mission, its objective and district, story / collectibles progress.

Save: DAT1 type 9, systems as serialized DDL (see _sm2_dat1.py). Names come only from the game's mission
graph, district and lobby configs and localization (data/spider_man_2/card_*.json). Save keys = Insomniac CRC32 of game names.

Fields:
  current mission  ObjectiveSystem graph node in state kAvailable/kActive whose name is a story mission
                   (GP_*, titled, CompletionWeight > 0 in the mission graph); PlayerSelectedMission breaks ties.
  objective        mission graph UIData.AvailableObjectiveDescription (kAvailable) / MissionDescription (kActive)
  place            mission graph UIData.OverrideDistrict -> district config LocTag
  story_done/total completed story missions / story missions in the graph
  game_percent     SaveFile.GamePercent
  level            HeroSystem.DisplayLevel
  spiderbots/photos/prowler  CollectibleSystemGame NumCompleted under CRC32(group); totals = sum of
                   DistrictCompletionEstimates.TotalNumExpected of that group over all district configs
  district groups  DistrictCompletionMissions lists (config) x mission states (save)
"""
from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from _card import Facts, empty, finish  # noqa: E402
from _sm2_dat1 import crc32, save_systems  # noqa: E402
from ddsaves._common import documents_dirs, localize, newest, percent, proton_user, read_bytes, select, ui  # noqa: E402

APPID = 2651280
DUMPS = HERE / "data" / "spider_man_2"
DONE = "kCompleteFinished"
OPEN_STATES = ("kAvailable", "kActive")
# collectible groups whose save NumCompleted never exceeded the config total on any stage
COUNTED_GROUPS = ("SpiderBots", "Photos", "ProwlerTech")

_TABLES = None


def tables():
    global _TABLES
    if _TABLES is None:
        ld = lambda n: json.loads((DUMPS / n).read_text(encoding="utf-8"))["data"]
        _TABLES = {"missions": ld("card_missions.json"), "districts": ld("card_districts.json"),
                   "meta": ld("card_meta.json")}
    return localize(_TABLES)


def find(path_or_dir=None):
    roots = [Path(path_or_dir)] if path_or_dir else [d / "Marvel's Spider-Man 2" for d in documents_dirs()]
    if not path_or_dir:
        roots += [p / "Documents" / "Marvel's Spider-Man 2" for p in proton_user(APPID)]
    files = []
    for r in roots:
        try:
            if r.is_symlink():
                continue
            if r.is_file():
                files.append(r)
            elif r.is_dir():
                files += [f for f in r.rglob("slot*-*.save") if not f.is_symlink() and f.is_file()]
        except OSError:
            continue
    return newest(files)


def is_story(m: dict) -> bool:
    return m["mission"].startswith("GP_") and bool((m.get("title") or {}).get("ru")) and (m.get("completion_weight") or 0) > 0


def ru(t):
    return (t or {}).get("ru") or None


_NEEDED_SYSTEMS = frozenset({
    "ObjectiveSystem", "CollectibleSystemGame", "HeroSystem", "SaveFile", "DifficultySystem",
})
_DEFAULT_SAVE_SYSTEMS = save_systems


def read(path_or_dir=None):
    path = find(path_or_dir)
    if path is None:
        return {**empty("Spider-Man 2 save not found"), "proven": [], "fact_sources": {}}
    try:
        raw = read_bytes(path)
        S = save_systems(raw, only=_NEEDED_SYSTEMS) if save_systems is _DEFAULT_SAVE_SYSTEMS else save_systems(raw)
    except (ValueError, KeyError, IndexError, UnicodeError, OSError, struct.error) as e:
        return finish({**empty(f"Spider-Man 2: unknown save format ({type(e).__name__})"),
                       "proven": [], "fact_sources": {}}, path)
    T = tables()
    M, districts = T["missions"], T["districts"]
    if not all(isinstance(S.get(key), dict) for key in
               ("ObjectiveSystem", "CollectibleSystemGame", "HeroSystem", "SaveFile", "DifficultySystem")):
        return finish({**empty("Spider-Man 2: a settings file or an incomplete story slot"),
                       "proven": [], "fact_sources": {}}, path)
    try:
        obj = S["ObjectiveSystem"]
        sysdata = obj["SystemData"]["Obj"]
        graph = next(iter(obj["GraphDataTable"].values()))
        nodes = graph["NodeDataTable"]
        state = {k: (n["NodeData"]["Obj"].get("MissionState")) for k, n in nodes.items()}
        graph_ok = str(graph.get("GraphAsset")) == str(int(T["meta"]["mission_graph_asset"], 16))

        # story progress
        story = {k: m for k, m in M.items() if is_story(m)}
        story_done = sum(1 for k in story if state.get(k) == DONE)

        # current story mission
        open_story = [k for k in story if state.get(k) in OPEN_STATES]
        sel = str(sysdata.get("PlayerSelectedMission") or 0)
        cur = sel if sel in open_story else (open_story[0] if len(open_story) == 1 else None)
        cm = M.get(cur) if cur else None
        cur_state = state.get(cur) if cur else None

        chapter = ru(cm["title"]) if cm else None
        objective = None
        if cm:
            objective = ru(cm["available_objective"]) if cur_state == "kAvailable" else ru(cm["description"])
        dist_by_enum = {d["district"]: d for d in districts if d.get("district")}
        place = None
        if cm and cm.get("override_district") in dist_by_enum:
            place = ru(dist_by_enum[cm["override_district"]]["name"])

        # collectibles
        col = S["CollectibleSystemGame"]["TypeSaveData"]
        collect = {}
        for g in COUNTED_GROUPS:
            total = sum((d["estimates"].get(g) or 0) for d in districts)
            done = (col.get(str(crc32(g))) or {}).get("NumCompleted")
            if type(done) is not int or not 0 <= done <= total:
                done = None
            collect[g] = {"done": done, "total": total}

        # mission groups per district (config lists x save states)
        groups_total, per_district = {}, {}
        for d in districts:
            name = ru(d["name"]) or d["asset_id"]
            row = {}
            for g, ms in d["missions"].items():
                n_done = sum(1 for m in ms if state.get(str(crc32(m))) == DONE)
                row[g] = f"{n_done}/{len(ms)}"
                t = groups_total.setdefault(g, [0, 0])
                t[0] += n_done
                t[1] += len(ms)
            per_district[name] = row

        hero = S["HeroSystem"]
        sf = S["SaveFile"]
        diff_id = S["DifficultySystem"].get("Difficulty")
        difficulty = ru(T["meta"]["difficulty"].get(diff_id)) if diff_id else None

        if type(sf["GamePercent"]) not in (int, float):
            raise ValueError("invalid game percentage type")
        game_percent = sf["GamePercent"] * 100
        if not math.isfinite(game_percent) or game_percent < 0:
            raise ValueError("invalid game percentage")

        progress = {
            "story_done": story_done,
            "story_total": len(story),
            "game_percent": game_percent,
            "level": hero.get("DisplayLevel") if type(hero.get("DisplayLevel")) is int and hero["DisplayLevel"] > 0 else None,
            "spiderbots_done": collect["SpiderBots"]["done"],
            "photos_done": collect["Photos"]["done"],
            "prowler_done": collect["ProwlerTech"]["done"],
            "collectible_totals": {g: v["total"] for g, v in collect.items()},
            "mission_groups": {g: f"{v[0]}/{v[1]}" for g, v in groups_total.items()},
            "district_groups": per_district,
            "current_mission_id": cm["mission"] if cm else None,
            "current_mission_state": cur_state,
            "open_story_missions": [M[k]["mission"] for k in open_story],
            "difficulty": difficulty,
            "difficulty_raw": diff_id,
            "act_raw": sysdata.get("CurrentAct"),
            "checkpoint_raw": sf.get("CurrentCheckpointName"),
            "new_game_plus": sf.get("NewGamePlus"),
            "mission_graph_matches_dump": graph_ok,
        }
        def finite(value):
            if isinstance(value, dict):
                return all(finite(v) for v in value.values())
            if isinstance(value, list):
                return all(finite(v) for v in value)
            return type(value) is not float or math.isfinite(value)
        if not finite(progress):
            raise ValueError("nonfinite save field")
    except (KeyError, IndexError, TypeError, ValueError, StopIteration, AttributeError, OverflowError) as e:
        return finish({**empty(f"Spider-Man 2: an incomplete or damaged story slot ({type(e).__name__})"),
                       "proven": [], "fact_sources": {}}, path)

    F = Facts()
    F.sfact("game_percent", "pie", "Прохождение", percent(progress['game_percent']))
    F.sfact("story_done", "sword", "Сюжет", f"{story_done}/{len(story)}")
    if progress["level"] is not None:
        F.sfact("level", "shield", "Уровень", progress["level"])
    if collect["SpiderBots"]["done"] is not None:
        F.sfact("spiderbots_done", "gem", "Паукоботы", f"{collect['SpiderBots']['done']}/{collect['SpiderBots']['total']}")
    if collect["Photos"]["done"] is not None:
        F.sfact("photos_done", "eye", "Фототочки", f"{collect['Photos']['done']}/{collect['Photos']['total']}")
    if collect["ProwlerTech"]["done"] is not None:
        F.sfact("prowler_done", "mask", "Тайники Бродяги", f"{collect['ProwlerTech']['done']}/{collect['ProwlerTech']['total']}")

    proven = ["chapter", "objective", "place", "story_done", "game_percent", "level",
              "spiderbots_done", "photos_done", "prowler_done"]
    unproven = ["difficulty", "mission_groups", "district_groups", "act_raw", "checkpoint_raw", "new_game_plus"]
    if not graph_ok:  # different game build: names may not match the save's graph
        place = chapter = objective = None
        unproven += [p for p in ("chapter", "objective", "place") if p in proven]
        proven = [p for p in proven if p not in ("chapter", "objective", "place")]
    proven = [p for p in proven if p not in progress or progress[p] is not None]
    return finish({"place": place, "chapter": chapter, "objective": objective, "progress": progress,
                   "facts": F.items, "fact_sources": F.sources, "proven": proven, "unproven": unproven,
                   "difficulty": difficulty}, path, extra=("level",))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(read(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=1))
