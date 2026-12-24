"""Names of decks, stakes, blinds and challenges in the languages of the game, read from Balatro.exe (a ZIP) without running Lua.

    python games/balatro/tables.py "<Steam library>/steamapps/common/Balatro"

writes plugin/py_modules/ddsaves/data/balatro.json. The game has no Ukrainian: the general words below are ours,
names of things stay in English there, as the game itself shows them. "Challenge" in the singular is ours too.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT / "plugin/py_modules"))
from ddsaves.balatro import MAX_DECOMPRESSED, parse_lua
from ddsaves._engines import SaveFormatError

LANGUAGES = {"en": "en-us", "ru": "ru", "de": "de", "es": "es_ES", "pt-br": "pt_BR", "zh-cn": "zh_CN"}
WORDS = {"ante": "k_ante", "money": "k_money", "jokers": "b_jokers", "hands": "k_hud_hands", "stake": "k_stake", "progress": "k_progress",
         "collection": "k_collection", "challenges": "k_challenges", "joker_stickers": "k_joker_stickers",
         "deck_stake_wins": "k_deck_stake_wins"}
UKRAINIAN = {"ante": "Анте", "money": "Гроші", "jokers": "Джокери", "hands": "Руки", "stake": "Ставка", "progress": "Прогрес",
             "collection": "Колекція", "challenges": "Випробування", "joker_stickers": "Наліпки джокерів",
             "deck_stake_wins": "Перемоги колод"}
CHALLENGE = {"en": "Challenge", "ru": "Испытание", "uk": "Випробування", "de": "Herausforderung", "es": "Desafío",
             "pt-br": "Desafio", "zh-cn": "挑战"}
STAKES = ("white", "red", "green", "black", "blue", "purple", "orange", "gold")  # game.lua: P_STAKES by order


def member(archive: zipfile.ZipFile, name: str) -> bytes:
    info = archive.getinfo(name)
    if info.file_size > MAX_DECOMPRESSED or info.flag_bits & 1:
        raise SaveFormatError("oversized or encrypted ZIP member")
    return archive.read(info)


def build(game: Path) -> dict:
    exe = (Path(game) / "Balatro.exe").read_bytes()
    with zipfile.ZipFile(io.BytesIO(exe)) as archive:
        texts = {code: parse_lua(member(archive, f"localization/{name}.lua")) for code, name in LANGUAGES.items()}
        code = member(archive, "game.lua").decode("utf-8")
    english = texts["en"]
    words = lambda pick: {language: pick(text) for language, text in texts.items()}  # noqa: E731
    names = lambda group: {key: words(lambda text: text["descriptions"][group][key]["name"])  # noqa: E731
                           for key in english["descriptions"][group]}
    stakes = names("Stake")
    return {
        "_source": {"game": "Balatro", "file": "Balatro.exe", "sha256": hashlib.sha256(exe).hexdigest()},
        "word": {key: {**words(lambda text: text["misc"]["dictionary"][source]), "uk": UKRAINIAN[key]} for key, source in WORDS.items()}
        | {"challenge": CHALLENGE},
        "deck": names("Back"),
        "stake": [stakes["stake_" + colour] for colour in STAKES],
        "blind": names("Blind"),
        "blind_mult": {key: float(value) for key, value in re.findall(r"(bl_\w+)\s*=\s*\{name = [^\n]*?mult = ([\d.]+)", code)},
        "challenge": {key: words(lambda text: text["misc"]["challenge_names"][key]) for key in english["misc"]["challenge_names"]},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game", type=Path, help="the folder with Balatro.exe")
    parser.add_argument("--output", type=Path, default=ROOT / "plugin/py_modules/ddsaves/data/balatro.json")
    args = parser.parse_args()
    data = build(args.game)
    args.output.write_bytes((json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    print(args.output, {key: len(value) for key, value in data.items()})


if __name__ == "__main__":
    main()
