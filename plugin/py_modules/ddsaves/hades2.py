"""Hades II: where Melinoë is, how the last night went, what is pinned, and what the Crossroads have collected.

ddsaves/_supergiant.py reads the save, which is the state of the game itself. The names and the rules come from the
scripts and texts of the game through games/hades2/tables.py. Evidence: games/hades2/proof.md.
"""
from math import ceil

from ddsaves import _supergiant
from ddsaves._card import Facts, num
from ddsaves._common import empty, finish, labels, read_candidates, select, table, ui
from ddsaves._engines import SaveFormatError
from ddsaves._supergiant import minutes, number, part, reach, valid_number

APPID = 1145350
VERSION = 18
WANTED = ("GameState", "CurrentRun")
TRIAL_WON, TRIAL_LOST, DREAMS = 5, 6, (9, 10)      # RunResultData of the game
VICTORIES = (1, 3, 7, 8, 9)
NO_RECORD = 999999
COLLECTED = ("prophecies", "incantations", "arcana", "aspects", "keepsakes", "familiars", "codex")
MORE = ("grasp", "arms", "bonds", "fish", "trials")
ROUTES = {"underworld": ("GameState.ClearedUnderworldRunsCache", "GameState.FastestUnderworldClearTimeCache"),
          "surface": ("GameState.ClearedSurfaceRunsCache", "GameState.FastestSurfaceClearTimeCache")}
_NONMONOTONIC = {
    **dict.fromkeys(("best_underworld", "best_surface"), "a record: a better one is shorter"),
    "fear": "the Oath of the Unseen is set anew for every night",
    **dict.fromkeys(("bones", "ashes", "psyche", "moon_dust", "nightmare", "nectar", "ambrosia", "kudos"),
                    "is spent at the Crossroads"),
    **dict.fromkeys(("hit_points", "magick", "crowns", "last_stands", "chamber"), "belongs to one night"),
}


def _night(names, run, nights, home):
    """"Night 87: failed in Elysium", the way the page of past deeds says it; on the way "Night 88, location 9"."""
    word, result = names["word"], run.get("RunResult")
    night = select(word["night"]).format(n=num(nights + 1))
    if run.get("ActiveBounty") in names["names"]:
        night = select(word["of_trial"]).format(night=night, trial=select(names["names"][run["ActiveBounty"]]))
    if result is None:
        chamber = select(word["chamber"]).format(n=num(number(run.get("RunDepthCache"))))
        return night if home else select(word["run_place"]).format(night=night, chamber=chamber)
    if result in (TRIAL_WON, TRIAL_LOST):
        said = word["trial_cleared" if result == TRIAL_WON else "trial_failed"]
    elif result in VICTORIES:
        said = word["cleared"]
    else:
        ident = next((ident for ident, rooms in names["rooms"].items() if run.get("EndingRoomName") in rooms), None)
        dream = names["results"].get(f"{ident}_Dream") if result in DREAMS else None
        said = dream or names["results"].get(ident) or word["trial_failed"]
    return select(word["run_result"]).format(night=night, result=select(said))


def _pin(names, state):
    """The newest Forget-Me-Not, the first on the page of the game, and what is still missing for it."""
    word, pins, have = names["word"], part(state, "GameState.StoreItemPins"), part(state, "GameState.Resources")
    for place in sorted(pins, key=number, reverse=True):
        pin = names["pins"].get(reach(pins[place], "Name"))      # boons can be pinned too, but have no price
        if pin:
            ident, rank, cost = pin
            name = select(names["names"][ident])
            if rank:
                name = select(word["ranked"]).format(name=name, rank=select(names["ranks"][str(rank)]))
            if any(thing in have and not valid_number(have[thing]) for thing in cost):
                continue
            missing = [(thing, count) for thing, count in cost.items() if number(have.get(thing)) < count]
            line = select(word["pin" if missing else "pin_ready"]).format(name=name)
            for thing, count in missing:
                line = select(word["needs"]).format(line=line, name=select(names["names"][thing]),
                                                    done=num(int(number(have.get(thing)))), all=num(count))
            return line
    return None


def _most(hero, kind):
    """The right number of a bar: without what a boon holds in reserve, the way the game shows it."""
    return max(ceil(number(hero.get("Max" + kind)) - sum(map(number, part(hero, f"Reserve{kind}Sources").values()))), 0)


def _weapon(names, run, over):
    """(the weapon of the night, its aspect or None). The game writes the caches down when a night ends."""
    used = part(run, "WeaponsCache" if over else "Hero.Weapons")
    traits = part(run, "TraitCache") if over else {
        trait.get("Name") for trait in part(run, "Hero.Traits").values() if isinstance(trait, dict)}
    weapon = next((weapon for weapon in names["free_aspects"] if used.get(weapon)), None)
    return weapon, next((aspect for aspect in names["collections"]["aspects"][1] if aspect in traits), None)


def _collected(names, state):
    """How many things of each list the save has, asked the way the game asks."""
    counted = {}
    for kind, (where, things, *field) in names["collections"].items():
        there = part(state, where)
        counted[kind] = sum(bool(reach(there.get(thing), field[0]) if field else there.get(thing)) for thing in things)
    return {**counted, "codex": number(reach(state, "GameState.CodexEntriesUnlockedCache")),
            "grasp": number(reach(state, "GameState.MaxMetaUpgradeCostCache"))}


def _card(save, path):
    names, state = table("hades2"), save["state"]
    word, run, facts = names["word"], part(state, "CurrentRun"), Facts()
    nights, _, fear, *_ = save["counters"]
    place = names["places"].get(save["location"])
    progress = {"night": nights + 1, "fear": fear}
    chapter = objective = None
    if run:
        hero = part(run, "Hero")
        home = bool(hero.get("IsDead"))
        fulfilled, following = _supergiant.prophecies(state, names["prophecies"])
        chapter, objective = _night(names, run, nights, home), _pin(names, state) or _supergiant.prophecy(word, following)
        progress.update(prophecies=fulfilled, **_collected(names, state), petted=number(reach(state, "GameState.FrogPetRunCount")),
                        **{key: int(number(reach(state, f"GameState.Resources.{kind}"))) for key, kind in names["resources"].items()})
        for route, (won, record) in ROUTES.items():
            seconds = number(reach(state, record))
            progress.update({route: number(reach(state, won)), f"best_{route}": round(seconds, 1) if seconds < NO_RECORD else 0})
        if not home:
            progress.update(chamber=number(run.get("RunDepthCache")), crowns=int(number(reach(state, "GameState.Resources.Money"))),
                            last_stands=len(part(hero, "LastStands")))
            for kind, field, icon, label in (("Health", "hit_points", "heart", ui("health")),
                                              ("Mana", "magick", "potion", select(word["magick"]))):
                values = [hero.get(kind), hero.get("Max" + kind), *part(hero, f"Reserve{kind}Sources").values()]
                if all(valid_number(value) for value in values):
                    progress[field] = ceil(hero[kind]) if kind == "Health" else int(hero[kind])
                    facts.sfact(field, icon, label, f"{num(progress[field])} / {num(_most(hero, kind))}")
            for field, icon in (("crowns", "coins"), ("last_stands", "shield")):
                if progress[field]:
                    facts.sfact(field, icon, select(word[field]), num(progress[field]))
        weapon, aspect = _weapon(names, run, home)
        if weapon:
            progress["run_weapon"] = aspect or weapon
            facts.sfact("run_weapon", "sword", select(names["names"][weapon] if aspect else word["weapon"]),
                        select(names["names"][aspect or weapon]), picture=weapon)
        for route in ROUTES:
            if progress[f"best_{route}"]:
                facts.sfact(f"best_{route}", "clock", select(word["of_route"]).format(word=select(word["record"]), route=select(word[route])),
                            minutes(progress[f"best_{route}"]))
    else:
        facts.sfact("night", "moon", select(word["night"]).format(n="").strip(), num(nights + 1))
    for field, icon in (("fear", "zap"), ("petted", "beast")):
        if progress.get(field):
            facts.sfact(field, icon, select(word[field]), num(progress[field]))
    if run:
        for group, cells in (("victories", ROUTES), ("collected", COLLECTED), ("more", MORE), ("resources", names["resources"])):
            facts.counters(group, select(labels()["labels"]["more"] if group == "more" else word[group]),
                           [(key, select(names["names"][cells[key]] if group == "resources" else word[key]), progress[key],
                             names["total"].get(key)) for key in cells if progress[key]])
    proven = [key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value] + list(progress)
    if run:
        progress.update({f"{kind}_total": names["total"][kind] for kind in COLLECTED + MORE})
    if objective:
        progress["objective_desc"] = objective
    return finish({"place": select(place) if place else None, "chapter": chapter, "objective": objective, "progress": progress,
                   "facts": facts.items, "fact_sources": facts.sources, "proven": proven, "unproven": [],
                   "nonmonotonic": {key: reason for key, reason in _NONMONOTONIC.items() if key in proven}}, path,
                  extra=("best_underworld", "best_surface", "fear", "more", "resources"))


def _read_one(path_or_dir=None):
    try:
        path = _supergiant.find(path_or_dir, APPID, "Hades II", VERSION)
        if path is None:
            return empty("hades2: save not found")
        return _card(_supergiant.load(path, VERSION, 5, WANTED), path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, SaveFormatError):
        return empty("hades2: unreadable save")


def read(path_or_dir=None):
    return read_candidates(lambda path: _supergiant.candidates(path, APPID, "Hades II", VERSION),
                           _read_one, path_or_dir)
