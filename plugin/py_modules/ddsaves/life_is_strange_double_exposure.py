"""Life is Strange: Double Exposure: the scene the slot goes on with, what happens in it, the photos found and the choices made.

A slot is three files: SaveSlot_<n>_header.sav names the scene, SaveSlot_<n>.sav keeps the scenes reached so far with the
variables of the story, PhotoSave_<n>.sav (GVAS) is the player's own album. The first two begin with the MD5 of what follows
and are written in the records of the studio. The words, the photos and the choices: games/life_is_strange_double_exposure/tables.py.
"""
import hashlib
import os
import re
from pathlib import Path

from ddsaves import gvas
from ddsaves._common import (
    documents_dirs, empty, finish, is_unsafe_path, num, proton_user, ranked_saves, read_candidates,
    save_candidates, select, table, ui,
)

from ddsaves._card import Facts
from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 1874000
MAX_BYTES = 32 * 1024 * 1024
MAX_FILES = 4096
FOLDER = "My Games/LifeIsStrangeDoubleExposure/Steam/Saved"
HEADER = re.compile(r"SaveSlot_(\d+)_header(_backup)?\.sav", re.I)
SLOT = re.compile(r"SaveSlot_(\d+)(_backup)?\.sav", re.I)
SCENE = re.compile(rb"(?s)PBL\xaa.{1,3}?\x64\x08.\x13(.)(\w+)\x1b(.)(\w+) ")
REACHED = re.compile(rb"(?s)PBL\xaa.{8,20}?\x02\\\+")
# One variable: its name, its value now, at first and before, its type and its name again.
VARIABLE = re.compile(rb"(?s)I\x0b(.)([ -~]{1,127})\x13.{1,3}?L\x0b(.{38})\x13.{38}\x1b.{38} .\((.)\x00K\x0b\x00\x00\x11\x0b\1\2#")
YES_NO, TEXT = 1, 20
THE_END = "End_Episode_5"
FOUND = "ds_unlocked_"


def _folders():
    for root in (*documents_dirs(), *(user / "Documents" for user in proton_user(APPID))):
        yield root / FOLDER


def _candidates(path_or_dir=None):
    """The header of a slot. The copies of the slots the game keeps are read only when one of them is asked for."""
    folders = _folders()
    if path_or_dir is not None:
        path = Path(os.path.abspath(path_or_dir))
        if ".." in Path(path_or_dir).parts or is_unsafe_path(path):
            return None
        if path.is_file():
            slot = SLOT.fullmatch(path.name)
            path = path.with_name(f"SaveSlot_{slot[1]}_header{slot[2] or ''}.sav") if slot else path
            return path if HEADER.fullmatch(path.name) and path.is_file() and not is_unsafe_path(path) else None
        folders = (path,)
    found = []
    for folder in folders:
        if is_unsafe_path(folder) or not folder.is_dir():
            continue
        for count, item in enumerate(folder.iterdir()):
            if count > MAX_FILES:
                raise SaveFormatError("too many files")
            name = HEADER.fullmatch(item.name)
            if name and not name[2] and not is_unsafe_path(item) and item.is_file():
                found.append(item)
    return ranked_saves(found)


def find(path_or_dir=None):
    return next(iter(save_candidates(_candidates(path_or_dir))), None)


def _open(path):
    data = bounded_read_bytes(path, max_bytes=MAX_BYTES)
    if hashlib.md5(data[32:], usedforsecurity=False).hexdigest().encode() != data[:32]:
        raise SaveFormatError("the checksum does not fit")
    return data


def _scene(path):
    """The scene the slot goes on with: EP2_S2_A."""
    found = SCENE.match(_open(path), 32)
    if not found or (found[1][0], found[3][0]) != (len(found[2]), len(found[4])):
        raise SaveFormatError("not the header of a slot")
    return f"{found[2].decode()}_{found[4].decode()}"


def _number(data, at):
    value = shift = 0
    while True:
        byte, at = data[at], at + 1
        value |= (byte & 127) << shift
        shift += 7
        if byte < 128:
            return value, at


def _reached(data):
    """The scenes in the order the player came to them."""
    head = REACHED.match(data, 32)
    if not head:
        raise SaveFormatError("no list of scenes")
    size, at = _number(data, head.end())
    end, order = at + size, {}
    count, at = _number(data, at)
    for _ in range(count):
        length, at = _number(data, at)
        name = data[at:at + length].decode("ascii")
        place, at = _number(data, at + length)
        order[name.removeprefix("Scene_")] = place
    if at != end:
        raise SaveFormatError("the list of scenes ends elsewhere")
    return sorted(order, key=order.get)


def _variables(data):
    """{name: value} of the yes-or-no and the text variables."""
    out = {}
    for row in VARIABLE.finditer(data):
        if row[1][0] == len(row[2]) and row[4][0] in (YES_NO, TEXT):
            text = row[3].split(b"\0")[0]
            out[row[2].decode("ascii").lower()] = row[3][0] if row[4][0] == YES_NO else text.decode("latin-1")
    return out


def _album(path):
    """How many different pictures the player took."""
    saved = gvas.unwrap(gvas.read(bounded_read_bytes(path, max_bytes=MAX_BYTES), only={"PhotoData", "PlayerSaveSlotName"})["props"])
    if saved.get("PlayerSaveSlotName") != path.stem:
        raise SaveFormatError("an album of another slot")
    return len({name for name, _photo in saved.get("PhotoData") or ()})


def _card(path):
    names, F = table("life_is_strange_double_exposure"), Facts()
    slot = HEADER.fullmatch(path.name)
    code, data = _scene(path), _open(path.with_name(f"SaveSlot_{slot[1]}{slot[2] or ''}.sav"))
    order, saved = _reached(data), _variables(data)
    parts, scenes, word = names["parts"], names["scenes"], names["word"]
    main = parts.get(code, code)
    scene = scenes.get(main) or {"name": None, "about": None, "photos": []}
    until = order[:order.index(code) + 1] if code in order else order
    story = len({parts.get(name, name) for name in until} & set(scenes))
    found = {photo for photo in names["hints"] if saved.get(FOUND + photo) == 1}
    made = [(key, choice["answers"][saved[key]]) for key, choice in names["choices"].items() if saved.get(key) in choice["answers"]]
    place, chapter, objective = select(scene["name"]), select(names["chapters"].get(code[:3])), select(scene["about"])
    progress = {"story": story, "photos": len(found), "choices": len(made)}

    over = order[-2:] == [code, THE_END]
    F.sfact("story", "scroll", None, ui("story_over") if over else ui("story_stage", n=story, total=len(scenes)))
    cells = []
    for number, chapter_id in enumerate(names["chapters"], 1):
        photos = [photo for name, row in scenes.items() if name.startswith(chapter_id) for photo in row["photos"]]
        if photos and any(name.startswith(chapter_id) for name in order):
            cells.append((f"chapter_{number}", select(word[f"chapter_{number}"]), len(found.intersection(photos)), len(photos)))
    F.counters("collections", select(word["photos"]), cells, source="photos")
    missing = next((photo for photo in scene["photos"] if photo not in found), None)
    if missing and not over:
        F.sfact("photo_hint", "map-pin", select(word["hint"]), select(names["hints"][missing]), source="photos")
    told = {"choice": made[-1]} if made else {}
    if len(made) > 1 and made[0][0] == next(iter(names["choices"])):
        told["chloe"] = made[0]                     # the first question of the game: what happened to Chloe
    for field, (key, answer) in told.items():
        F.sfact(field, "signpost", select(names["choices"][key]["question"]), select(answer), source="choices")
    if not slot[2]:
        try:
            progress["photos_taken"] = _album(path.with_name(f"PhotoSave_{slot[1]}.sav"))
        except (OSError, ValueError, TypeError, KeyError, SaveFormatError):
            pass                                    # an album can be missing: the slot is told without it
    if progress.get("photos_taken"):
        F.sfact("photos_taken", "camera", None, num(progress["photos_taken"]))
    proven = [*progress, *(key for key, value in (("place", place), ("chapter", chapter), ("objective", objective)) if value)]
    progress.update(story_total=len(scenes), photos_total=len(names["hints"]))
    if objective:
        progress["objective_desc"] = objective
    return finish({"place": place, "chapter": chapter, "objective": objective, "progress": progress, "facts": F.items,
                   "proven": proven, "unproven": [], "fact_sources": F.sources}, path, extra=("chloe", "photos_taken"))


def _read_one(path_or_dir=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return empty("life_is_strange_double_exposure: save not found")
        return _card(path)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, SaveFormatError):
        return empty("life_is_strange_double_exposure: the save could not be read")


def read(path_or_dir=None):
    return read_candidates(_candidates, _read_one, path_or_dir)
