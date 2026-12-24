"""The texts and the scripts of the games of Supergiant, for games/hades/tables.py and games/hades2/tables.py.

    game = Game("<library>/steamapps/common/Hades", scripts=["QuestData.lua"], texts=["HelpText"])
    game.table("QuestOrderData")            # a table of the scripts, read by tools/lua_data.py
    game.name("QuestLogScreen_Title")       # {"en": "The Fated List", "ru": ...} without the markup of the game

Both kinds of files lie next to the game as plain text. The SHA-256 of every file that was read goes into `_source`.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lua_data

LANGUAGES = {"en": "en", "ru": "ru", "uk": "uk", "de": "de", "es": "es", "pt-br": "pt-BR", "zh-cn": "zh-CN"}
ENTRY = re.compile(r'\{\s*Id\s*=\s*"([^"]*)"(.*?)\n\s*\}', re.S)
FIELD = re.compile(r'^\s*(DisplayName|InheritFrom)\s*=\s*"((?:[^"\\]|\\.)*)"', re.M)
WORD = re.compile(r"[^\W\d_]{2,}")
SMALL = {"DE", "LA", "DEL", "DA", "DO", "OF"}


def calm(text: str) -> str:
    """"Slain by the CHAMPIONS of ELYSIUM" is written "Slain by the Champions of Elysium"."""
    return WORD.sub(lambda m: m[0].lower() if m[0] in SMALL else m[0].capitalize() if m[0].isupper() else m[0], text)


class Game:
    def __init__(self, folder, scripts, texts):
        self.folder, self.files, self.scripts = Path(folder) / "Content", {}, {}
        for script in scripts:
            lua_data.parse(self.read(f"Scripts/{script}"), self.scripts)
        self.texts = {}
        for language, code in LANGUAGES.items():
            if (self.folder / "Game/Text" / code).is_dir():
                self.texts[language] = known = {}
                for text in texts:
                    for ident, body in ENTRY.findall(self.read(f"Game/Text/{code}/{text}.{code}.sjson")):
                        known.setdefault(ident, dict(FIELD.findall(body)))

    def read(self, name: str) -> str:
        raw = (self.folder / name).read_bytes()
        self.files["Content/" + name] = hashlib.sha256(raw).hexdigest()
        return raw.decode("utf-8-sig")

    def table(self, path: str):
        value = lua_data.named(self.scripts, path)
        if value is None:
            raise KeyError(path)
        return value

    def listed(self, path: str) -> list:
        return self.lines(self.table(path))

    @staticmethod
    def lines(table) -> list:
        """The numbered part of a table; of no table, nothing."""
        return lua_data.listed(table or {})

    def inherited(self, table: dict, key: str, field: str, seen=()):
        """A field of a row, or of the rows it inherits from: every room gets the texts of its region this way."""
        row = table.get(key)
        if not isinstance(row, dict) or key in seen:
            return None
        if row.get(field) is not None:
            return row[field]
        for parent in self.lines(row.get("InheritFrom")):
            found = self.inherited(table, parent, field, (*seen, key))
            if found is not None:
                return found
        return None

    def raw(self, ident: str, language: str) -> str:
        """The text as it is written; a text that a language does not repeat is the English one."""
        for known in (self.texts[language], self.texts["en"]):
            row = known.get(ident)
            while row and "DisplayName" not in row and "InheritFrom" in row:
                row = known.get(row["InheritFrom"])
            if row and row.get("DisplayName", "").strip():
                return row["DisplayName"]
        raise KeyError(ident)

    def plain(self, text: str, language: str) -> str:
        """Without the markup. `[Erebus]{$Path}` says how the name behind the path is written in this sentence."""
        def linked(match):
            ident = match[1].removeprefix("Keywords.")
            value = lua_data.named(self.scripts, ident) if "." in ident else ident
            return self.plain(self.raw(value, language), language)

        text = re.sub(r"\[([^\]]*)\]\{\$[^}]*\}", r"\1", text)
        text = re.sub(r"\{\$([\w.]+)\}", linked, text)
        text = re.sub(r"\{[#!][^}]*\}", "", text).replace("\\n", " ")
        text = re.sub(r"(?<=[a-zà-ÿа-џґ])(?=[A-ZÀ-ÞЀ-ЯҐ]{2})", " ", text)   # "Morto naBARCA": a space got lost in the game
        text = " ".join(text.split())
        if not text or re.search(r"[{}\[\]\\]", text):
            raise ValueError(f"markup left: {text!r}")
        return text

    def name(self, ident: str, number: str | None = None) -> dict:
        """The text in every language; a language the game does not have gets the English one.

        `number` is the path of a number inside of the text: "chamber {$CurrentRun.RunDepthCache}" -> "chamber {n}".
        """
        said = {}
        for language in self.texts:
            text = self.raw(ident, language)
            if number:
                text = text.replace("{$%s}" % number, "\0")
            text = calm(self.plain(text, language))
            said[language] = text.replace("\0", "{n}") if number else text[:1].upper() + text[1:]
        return {language: said.get(language, said["en"]) for language in LANGUAGES}

    def source(self) -> dict:
        lacking = [language for language in LANGUAGES if language not in self.texts]
        return {"files": self.files, **({"fallbacks": {language: "en" for language in lacking}} if lacking else {})}
