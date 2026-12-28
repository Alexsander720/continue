"""Hades: where Zagreus is, how the last escape attempt ended, and what the House of Hades has collected.

ddsaves/_supergiant.py reads the save, which is the state of the game itself. The names and the rules come from the
scripts and texts of the game through games/hades/tables.py. Evidence: games/hades/proof.md.
"""
from math import ceil

from ddsaves import _supergiant
from ddsaves._card import Facts, num
from ddsaves._common import empty, finish, read_candidates, select, table, ui
from ddsaves._engines import SaveFormatError
from ddsaves._supergiant import minutes, number, part, reach, valid_number

APPID = 1145360
VERSION = 16
WANTED = ("GameState", "CurrentRun", "CodexStatus", "SpeechRecord", "TextLinesRecord")
HOUSE = ("prophecies", "codex", "keepsakes", "companions", "arms", "aspects", "mirror", "fish")
_NONMONOTONIC = {
    "best_time": "a record: a better one is shorter",
    "heat": "the Pact of Punishment is set anew for every attempt",
    **dict.fromkeys(("darkness", "gemstones", "chthonic_keys", "nectar", "ambrosia", "titan_blood", "diamonds"),
                    "is spent in the House"),
    **dict.fromkeys(("hit_points", "obols", "last_stands", "chamber"), "belongs to one attempt"),
}


def _attempt(names, run, runs, home):
    """"Escape attempt 31: slain by the Champions of Elysium", the way the Security Log of the House says it."""
    word = names["word"]
    said = {"attempt": select(word["attempt"]), "n": num(runs + 1)}
    if not home:
        chamber = select(word["chamber"]).format(n=num(number(run.get("RunDepthCache"))))
        return select(word["run_chamber"]).format(chamber=chamber, **said)
    result = word["escaped"] if run.get("Cleared") else next(
        (names["results"][ident] for ident, rooms in names["rooms"].items() if run.get("EndingRoomName") in rooms), None)
    return select(word["run_result"]).format(result=select(result), **said) if result else None


def _weapon(names, run, home):
    """(the weapon of the attempt, its aspect or None). The game writes the caches down when an attempt ends."""
    used = part(run, "WeaponsCache" if home else "Hero.Weapons")
    traits = part(run, "TraitCache") if home else {
        trait.get("Name") for trait in part(run, "Hero.Traits").values() if isinstance(trait, dict)}
    weapon = next((weapon for weapon in names["weapons"] if weapon in used), None)
    return weapon, next((aspect for aspect in names["aspect_names"] if aspect in traits), None)


def _codex(state):
    """Entries with the first of their paragraphs open, as the counter under the book of the game."""
    return sum(bool(isinstance(entry, dict) and isinstance(entry.get(1), dict) and entry[1].get("Unlocked"))
               for chapter in part(state, "CodexStatus").values() if isinstance(chapter, dict) for entry in chapter.values())


def _collected(names, state):
    """What the House has of each kind, by the questions the game itself asks before it shows a thing as unlocked."""
    gifts, unlocks = part(state, "GameState.Gift"), part(state, "GameState.WeaponUnlocks")
    active, saved = part(state, "GameState.MetaUpgrades"), part(state, "GameState.MetaUpgradeState")
    chosen = set(part(state, "GameState.MetaUpgradesSelected").values())
    owned = part(state, "GameState.WeaponsUnlocked")

    def given(rows):
        return sum(number(part(gifts, person).get("Value")) >= level for person, level in rows)

    return {"keepsakes": given(names["keepsakes"]), "companions": given(names["companions"]),
            "arms": sum(bool(owned.get(weapon)) for weapon in names["weapons"]),
            "aspects": sum(number(part(unlocks, weapon).get(index)) > 0 for weapon, index in names["aspects"]),
            "mirror": sum(number((active if talent in chosen else saved).get(talent)) > 0
                          for sides in names["mirror"] for talent in sides),
            "fish": sum(number(count) > 0 for count in part(state, "GameState.TotalCaughtFish").values())}


def _best_time(names, state):
    """The shortest of the records the game keeps for every weapon."""
    records = part(state, "GameState.WeaponRecordsClearTime")
    return round(min((number(records[weapon]) for weapon in names["weapons"] if number(records.get(weapon))), default=0), 1)


def _card(save, path):
    names, state = table("hades"), save["state"]
    word, run, facts = names["word"], part(state, "CurrentRun"), Facts()
    runs, _, heat = save["counters"]
    place = names["places"].get(save["location"])
    progress = {"attempt": runs + 1, "heat": heat}
    chapter = objective = None
    if run:
        home = bool(reach(run, "Hero.IsDead"))
        state["codex"] = _codex(state)
        fulfilled, following = _supergiant.prophecies(state, names["prophecies"])
        chapter, objective = _attempt(names, run, runs, home), _supergiant.prophecy(word, following)
        progress.update(escapes=number(reach(state, "GameState.TimesCleared")), best_time=_best_time(names, state),
                        petted=number(reach(state, "GameState.NumCerberusPettings")),
                        prophecies=fulfilled, codex=state["codex"], **_collected(names, state),
                        **{key: int(number(reach(state, f"GameState.Resources.{kind}"))) for key, (kind, _) in names["resources"].items()})
        if not home:
            hero = part(run, "Hero")
            progress.update(chamber=number(run.get("RunDepthCache")),
                            obols=int(number(run.get("Money"))), last_stands=len(part(hero, "LastStands")))
            if all(valid_number(hero.get(key)) for key in ("Health", "MaxHealth")):
                progress["hit_points"] = ceil(hero["Health"])
                facts.sfact("hit_points", "heart", ui("health"), f"{num(progress['hit_points'])} / {num(ceil(hero['MaxHealth']))}")
            if progress["obols"]:
                facts.sfact("obols", "coins", select(word["obols"]), num(progress["obols"]))
            if progress["last_stands"]:
                facts.sfact("last_stands", "shield", select(word["last_stands"]), num(progress["last_stands"]))
        weapon, aspect = _weapon(names, run, home)
        if weapon:
            progress["run_weapon"] = aspect or weapon
            facts.sfact("run_weapon", "sword", select(names["weapons"][weapon] if aspect else word["weapon"]),
                        select(names["aspect_names"][aspect] if aspect else names["weapons"][weapon]), picture=weapon)
    else:
        facts.sfact("attempt", "wheel", select(word["attempt"]), num(runs + 1))
    for field, icon, text in (("escapes", "trophy", num), ("best_time", "clock", minutes), ("heat", "zap", num), ("petted", "beast", num)):
        if progress.get(field):
            facts.sfact(field, icon, select(word[field]), text(progress[field]))
    if run:
        facts.counters("house", select(names["word"]["house"]),
                       [(kind, select(word[kind]), progress[kind], names["total"][kind]) for kind in HOUSE if progress[kind]])
        facts.counters("resources", select(word["resources"]),
                       [(key, select(name), progress[key]) for key, (_, name) in names["resources"].items() if progress[key]])
    proven = [key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value] + list(progress)
    if run:
        progress.update({f"{kind}_total": names["total"][kind] for kind in HOUSE})
    if objective:
        progress["objective_desc"] = objective
    return finish({"place": select(place) if place else None, "chapter": chapter, "objective": objective, "progress": progress,
                   "facts": facts.items, "fact_sources": facts.sources, "proven": proven, "unproven": [],
                   "nonmonotonic": {key: reason for key, reason in _NONMONOTONIC.items() if key in proven}}, path,
                  extra=("best_time", "heat", "resources"))


def _read_one(path_or_dir=None):
    try:
        path = _supergiant.find(path_or_dir, APPID, "Hades", VERSION)
        if path is None:
            return empty("hades: save not found")
        return _card(_supergiant.load(path, VERSION, 3, WANTED), path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, SaveFormatError):
        return empty("hades: unreadable save")


def read(path_or_dir=None):
    return read_candidates(lambda path: _supergiant.candidates(path, APPID, "Hades", VERSION),
                           _read_one, path_or_dir)
