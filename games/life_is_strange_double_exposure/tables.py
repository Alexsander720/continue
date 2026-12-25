"""Builds plugin/py_modules/ddsaves/data/life_is_strange_double_exposure.json from an installed Life is Strange: Double Exposure.

    pip install pyooz
    python games/life_is_strange_double_exposure/tables.py "<library>/steamapps/common/LifeIsStrangeDoubleExposure"

tools/unreal_io.py reads the files of the game; none of them is encrypted. What is taken:
  chapters  {number in the save: "Chapter 1: Still Life"}
  scenes    {name in the save: its title, what happens in it, its photos to find}
  parts     a scene without a title of its own -> the scene it goes on with
  hints     {photo: where it lies}, the lines the album of the game shows while the photo is missing
  choices   the major choices in order: {id: question, answers {id: answer}}
"""
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from unreal_io import Files  # noqa: E402

OUT = ROOT / "plugin/py_modules/ddsaves/data/life_is_strange_double_exposure.json"
DATA = "/Game/Data/"
ALBUM = "/Game/UI/BP/Controls/PlayerMenu/Collectibles/BP_Collectibles_TabUI"
EPISODES = range(1, 6)
# A row of the tables of texts is a structure of the program: one text for every language, in this order.
COLUMNS = ("en", "fr", "de", "es-la", "es", "it", "pt-br", "zh-cn", "zh-tw", "ru", "ko", "ja")
LANGUAGES = ("en", "ru", "de", "es", "pt-br", "zh-cn")
OURS = {"hint": {"en": "Photo in this scene", "ru": "Снимок в этой сцене", "uk": "Знімок у цій сцені", "de": "Foto in dieser Szene",
                 "es": "Foto de esta escena", "pt-br": "Foto desta cena", "zh-cn": "本场景的照片"}}


def strings(data):
    """Every text of the engine in order: four bytes of length, the text, a zero."""
    out, at = [], 0
    while at + 5 < len(data):
        size = struct.unpack_from("<i", data, at)[0]
        text = data[at + 4:at + 4 + size] if 1 < size < 400 else b""
        if len(text) == size and text[-1:] == b"\0" and re.fullmatch(rb"[ -~]+", text[:-1]):
            out.append(text[:-1].decode("ascii"))
            at += 4 + size
        else:
            at += 1
    return out


def fields(data):
    """Every text of the game's own records in order: the number of the field, one byte of length, the text. Saves are written the same way."""
    out, at = [], 0
    while at + 2 < len(data):
        text = data[at + 2:at + 2 + data[at + 1]]
        if data[at] & 7 == 3 and 2 < len(text) == data[at + 1] < 128 and re.fullmatch(rb"[ -~]+", text):
            out.append(text.decode("ascii"))
            at += 2 + len(text)
        else:
            at += 1
    return out


class Game:
    def __init__(self, folder):
        paks = Path(folder) / "Chronos/Content/Paks"
        self._boxes = [Files(paks / f"pakchunk{number}-Windows.utoc") for number in range(6)]
        self.sums, self._texts = {}, {}
        for name in ["Global/Global_Localization", *(f"EP{n}/EP{n}_Global_Localization" for n in EPISODES)]:
            rows = self.package(DATA + "Localization/" + name).table([(column, "Str") for column in COLUMNS])
            for key, row in rows.items():
                self._texts.setdefault(key, row)

    def package(self, name):
        for box in self._boxes:
            try:
                found = box.package(name)
            except KeyError:
                continue
            self.sums[found.path] = hashlib.sha256(found.data).hexdigest()
            return found
        raise KeyError(name)

    def keys(self, pattern):
        return sorted(key for key in self._texts if re.fullmatch(pattern, key))

    def text(self, key, before=""):
        """A text in the languages of the plugin; `before` is the key of the words that stand before it with a colon."""
        row, first, out = self._texts[key], self._texts.get(before), {}
        assert row["en"].strip(), key
        for language in LANGUAGES:
            line = " ".join(row[language].split())
            if first and line:
                line = first[language] + ("：" if language == "zh-cn" else ": ") + line
            if line and (language == "en" or line != out["en"]):
                out[language] = line
        return {"_i18n": 1, **out}


def scenes(game):
    """The scenes of the chapter menu with the photos that can be found in them, then the ones that only have a title."""
    out, here = {}, None
    for text in fields(game.package(DATA + "GameData/GameData").data):
        if re.fullmatch(r"GAMEDATA_ST_EP\dS\d[A-Z]", text):
            here = {"name": game.text(text), "about": game.text(text + "DESC"), "photos": []}
        elif here and re.fullmatch(r"EP\d_S\d_[A-Z]", text):
            out.setdefault(text, here)
        elif here and text.lower().endswith("_collectible"):
            here["photos"].append(text.lower())
    assert [name[2] for name in out] == sorted(name[2] for name in out) and len(out) == 28
    for key in game.keys(r"GAMEDATA_ST_EP\dS\d[A-Z]"):
        name = f"{key[12:15]}_{key[15:17]}_{key[17]}"
        out.setdefault(name, {"name": game.text(key), "about": game.text(key + "DESC"), "photos": []})
    return out


def parts(game, titled):
    """The other scenes: the game gives each of them the title of a scene above."""
    names = {scene["name"]["en"]: name for name, scene in titled.items()}
    keys = game.keys(r"EP\d_S\d_[A-Z]_SCENENAME")
    return {key[:8]: names[game.text(key)["en"]] for key in keys if key[:8] not in titled}


def hints(game, photos):
    out, last = {}, None
    for text in strings(game.package(ALBUM).data):
        if text.lower().endswith("_collectible"):
            last = text.lower()
        elif text.startswith("COLLECTIBLEUI_BP_HINT") and last:
            out[last], last = game.text(text), None
    assert sorted(out) == sorted(photos), set(out) ^ set(photos)
    return out


def choices(game):
    """The major choices: the ones the game gives a large picture. They stand first in the list of their chapter."""
    out = {}
    for number in EPISODES:
        package = game.package(f"{DATA}PlayerChoices/DA_EP{number}_PlayerChoices")
        major = sum(bool(re.fullmatch(r"T_choice_ep\d_mayor_[A-Z]", name)) for name in package.names)
        last, asked = None, []
        for word in strings(package.data):
            if re.fullmatch(r"[0-9a-f]{32}|\d", word):
                last = word
            elif word.startswith("PLAYERCHOICES_"):
                if word.endswith("CHOICE"):
                    asked.append((last, {"question": game.text(word), "answers": {}}))
                else:
                    asked[-1][1]["answers"][last] = game.text(word)
                last = None
        assert major and all(asked_id and len(choice["answers"]) > 1 and None not in choice["answers"] for asked_id, choice in asked[:major])
        out.update(asked[:major])
    return out


def build(folder):
    game = Game(folder)
    titled = scenes(game)
    table = {
        "word": {"photos": game.text("PLAYERMENUWINDOW_BP_COLLECTIBLES"), "hint": {"_i18n": 1, **OURS["hint"]},
                 **{f"chapter_{n}": game.text(f"PLAYERCHOICESWINDOW_BP_CH{n}") for n in EPISODES}},
        "chapters": {f"EP{n}": game.text(f"GAMEDATA_ST_EP{n}", before=f"PLAYERCHOICESWINDOW_BP_CH{n}") for n in EPISODES},
        "scenes": titled,
        "parts": parts(game, titled),
        "hints": hints(game, [photo for scene in titled.values() for photo in scene["photos"]]),
        "choices": choices(game),
    }
    return {"_source": {"game": "Life is Strange: Double Exposure", "appid": 1874000, "files": dict(sorted(game.sums.items()))}, **table}


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    table = build(sys.argv[1])
    OUT.write_bytes(json.dumps(table, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    print(f"{OUT}: {len(table['scenes'])} scenes, {len(table['parts'])} parts, {len(table['hints'])} photos, "
          f"{len(table['choices'])} major choices, {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    main()
