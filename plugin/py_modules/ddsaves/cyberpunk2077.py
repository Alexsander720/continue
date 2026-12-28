"""Cyberpunk 2077: where V is, the job that is tracked and what is done in every district of Night City.

A slot holds the save (sav.dat, never opened here) and a small JSON description of it, which the game reads for its own
list of saves. It names the place, the jobs and the objective by numbers and paths; the words behind them, the list of
gigs and scanner hustles and the district each of them counts for: games/cyberpunk2077/tables.py.
"""
import math
import os
from pathlib import Path

from ddsaves._common import (
    current_places, empty, finish, is_unsafe_path, num, proton_user, ranked_saves, read_candidates,
    save_candidates, select, table,
)

from ddsaves._card import Facts
from ddsaves._engines import bounded_read_bytes, parse_json_safe, SaveFormatError

APPID = 1091500
MAX_BYTES = 64 * 1024
MAX_SLOTS = 4096
SUB = Path("Saved Games/CD Projekt Red/Cyberpunk 2077")
NAME = "metadata.9.json"
TEXT = "LocKey#"
NUMBERS = {"level": "level", "street_cred": "streetCred", "play_seconds": "playTime"}


def _folders():
    if current_places() is None and os.environ.get("USERPROFILE"):
        yield Path(os.environ["USERPROFILE"]) / SUB
    yield from (user / SUB for user in proton_user(APPID))


def _candidates(path_or_dir=None):
    """The description of the newest slot; a file, a slot or the folder of all slots may be given."""
    folders = _folders()
    if path_or_dir is not None:
        if ".." in Path(path_or_dir).parts:
            return None
        path = Path(os.path.abspath(path_or_dir))
        if is_unsafe_path(path):
            return None
        if path.is_file():
            return path if path.name == NAME else None
        folders = (path,)
    found = []
    for folder in folders:
        if is_unsafe_path(folder) or not folder.is_dir():
            continue
        for count, slot in enumerate((folder, *folder.iterdir())):
            if count > MAX_SLOTS:
                raise SaveFormatError("too many slots")
            candidate = slot / NAME
            if not is_unsafe_path(slot) and slot.is_dir() and not is_unsafe_path(candidate) and candidate.is_file():
                found.append(candidate)
    return ranked_saves(found)


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _whole(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value < 2**53:
        raise SaveFormatError("not a number of the game")
    return int(value)


def _name(names, value):
    """The words behind "LocKey#9860"."""
    return select(names.get(value[len(TEXT):])) if isinstance(value, str) and value.startswith(TEXT) else None


def _objective(names, tracked):
    """The save keeps the path of the objective: folder/of/the/job/part/objective."""
    steps = tracked.removeprefix("ep1/").split("/") if isinstance(tracked, str) else ()
    for size in range(1, len(steps)):
        lines = names["journal"].get("/".join(steps[:size]))
        if lines and "/".join(steps[size:]) in lines:
            return select(names["lines"][lines["/".join(steps[size:])]])
    return None


def _done(names, md):
    """{kind or district: [done, all there are]}. Dogtown is there for those who have Phantom Liberty."""
    expansion = "EP1" in (md.get("additionalContentIds") or ())
    finished, rows = set(md.get("finishedQuests", "").split()), {}
    for activity, (kind, district) in names["activities"].items():
        if expansion or not activity.startswith("sts_ep1_"):
            for key in filter(None, (kind, district)):
                row = rows.setdefault(key, [0, 0])
                row[0] += activity in finished
                row[1] += 1
    return rows


def _card(md, path):
    """A field that some version of the game does not write only leaves its own line out."""
    names, F = table("cyberpunk2077"), Facts()
    word, done = names["word"], _done(names, md)
    place, chapter = _name(names["places"], md.get("locationName")), _name(names["jobs"], md.get("trackedQuest"))
    objective, main = _objective(names, md.get("trackedQuestEntry")), _name(names["jobs"], md.get("mainQuest"))
    path_of_life = names["life_paths"].get(md.get("lifePath"))
    attributes = {key: _whole(md[key]) for key in names["attributes"] if key in md}
    progress = {key: _whole(md[field]) for key, field in NUMBERS.items() if field in md}
    if not progress:
        raise SaveFormatError("not a description of a save")
    if "level" in progress:
        F.sfact("level", "level", None, num(progress["level"]))
    if "street_cred" in progress:
        F.sfact("street_cred", "star", select(word["street_cred"]), num(progress["street_cred"]))
    if main and main != chapter:
        progress["main_job"] = main
        F.sfact("main_job", "flag", select(word["main_job"]), main)
    if path_of_life:
        progress["life_path"] = select(path_of_life)
        F.sfact("life_path", "signpost", select(word["life_path"]), progress["life_path"], picture=md["lifePath"])
    for row in ("kinds", "districts"):
        F.counters(row, select(word["completed" if row == "kinds" else row]),
                   [(key, select(name), *done[key]) for key, name in names[row].items() if done.get(key, (0,))[0]])
    F.counters("attributes", select(word["attributes"]),
               [(key, select(names["attributes"][key]), value) for key, value in attributes.items()])
    progress.update(attributes, **{key: count for key, (count, _) in done.items()})
    proven = [*progress, *(key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value)]
    progress.update({key + "_total": total for key, (_, total) in done.items()})
    if objective:
        progress["objective_desc"] = objective
    out = {"place": place, "chapter": chapter, "objective": objective, "progress": progress, "facts": F.items,
           "proven": proven, "unproven": [], "fact_sources": F.sources, "play_seconds": progress.get("play_seconds")}
    # The game puts a picture of the spot into every slot; the reader only names it, it is not opened here.
    picture = path.with_name("screenshot.png")
    if picture.is_file():
        out["save_picture"] = str(picture)
    return finish(out, path, extra=("life_path", "districts", "attributes"))


def _read_one(path_or_dir=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("cyberpunk2077: save not found")
        description = parse_json_safe(bounded_read_bytes(path, max_bytes=MAX_BYTES), max_bytes=MAX_BYTES)
        return _card(description["Data"]["metadata"], path)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError, SaveFormatError):
        return empty("cyberpunk2077: the description of the save could not be read")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
