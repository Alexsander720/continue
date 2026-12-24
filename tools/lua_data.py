"""Reads the data tables of Lua scripts without running them.

    tables = load(["QuestData.lua", "GiftData.lua"])      # {"QuestData": {...}, "GiftOrdering": {1: ..., 2: ...}}

For the scripts that build the name tables of a game (games/<slug>/tables.py). Only the top level of a file is read:
`Name = value`, `Name.Part = value` and the two calls with which the games of Supergiant add to a table:
`OverwriteTableKeys(Name, value)` and `AddTableKeysCheckDupes(Name, value)`, which refuses a key that is already there.
A value is a table, a text, a number, true, false or nil, and arithmetic between numbers. Everything else, such as a call
of a function or another variable, becomes a `Code` with its source, so a table never silently loses a part. Functions are
skipped.
"""
from __future__ import annotations

from pathlib import Path
import re


class Code(str):
    """An expression that is not plain data, as it is written in the script."""


TOKEN = re.compile(r"""
    (?P<skip>   \s+ | --\[(?P<c>=*)\[.*?\](?P=c)\] | --[^\n]* )
  | (?P<long>   \[(?P<s>=*)\[(?P<body>.*?)\](?P=s)\] )
  | (?P<text>   "(?:[^"\\\n]|\\.)*" | '(?:[^'\\\n]|\\.)*' )
  | (?P<number> 0[xX][0-9a-fA-F]+ | (?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)? )
  | (?P<name>   [A-Za-z_]\w* )
  | (?P<mark>   \.\.\. | \.\. | == | ~= | <= | >= | [-+*/%^\#<>=(){}\[\];:,.] )
""", re.S | re.X)
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\n": "\n", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}
OPERATORS = {"+", "-", "*", "/", "%", "^", "..", "==", "~=", "<", ">", "<=", ">=", "and", "or"}
OPENING = {"function", "if", "do", "repeat"}
CLOSING = {"end", "until"}
MERGES = {"OverwriteTableKeys", "AddTableKeysCheckDupes"}


def _plain(text):
    return re.sub(r"\\(\d{1,3}|.)", lambda m: chr(int(m[1])) if m[1].isdigit() else ESCAPES.get(m[1], m[1]), text, flags=re.S)


class _Script:
    def __init__(self, source):
        self.text, self.tokens, self.places, at = source, [], [], 0
        while at < len(source):
            match = TOKEN.match(source, at)
            if not match:
                raise ValueError(f"line {source.count(chr(10), 0, at) + 1}: unknown {source[at:at + 20]!r}")
            at = match.end()
            kind = match.lastgroup if match.lastgroup not in ("c", "s", "body") else "long"
            if match["skip"] is None:
                self.tokens.append((kind, match["body"] if kind == "long" else match[0]))
                self.places.append(match.span())
        self.tokens.append(("end", ""))
        self.at = 0

    def peek(self, *texts):
        kind, text = self.tokens[self.at]
        return kind in ("mark", "name") and text in texts

    def take(self, *texts):
        if texts and not self.peek(*texts):
            raise ValueError(f"{texts} expected, not {self.tokens[self.at:self.at + 6]}")
        self.at += 1
        return self.tokens[self.at - 1]

    def source(self, start):
        return Code(self.text[self.places[start][0]:self.places[self.at - 1][1]])

    def skip_block(self):
        """From a word that opens a block to the word that closes it."""
        depth = 0
        while True:
            kind, text = self.take()
            if kind == "end":
                raise ValueError("a block without an end")
            if kind == "name":
                depth += (text in OPENING) - (text in CLOSING)
                if text in CLOSING and depth == 0:
                    if text == "until":
                        self.value()
                    return

    def value(self):
        start = self.at
        left = self.one()
        while self.tokens[self.at][0] in ("mark", "name") and self.tokens[self.at][1] in OPERATORS:
            operator = self.take()[1]
            right = self.one()
            numbers = all(type(side) in (int, float) for side in (left, right))
            if numbers and operator in "+-*" or numbers and operator == "/" and right:
                left = {"+": left + right, "-": left - right, "*": left * right, "/": left / right if right else 0}[operator]
            else:
                left = self.source(start)
        return left

    def one(self):
        start = self.at
        kind, text = self.take()
        if kind == "text":
            return _plain(text[1:-1])
        if kind == "long":
            return text.removeprefix("\n")
        if kind == "number":
            return int(text, 0) if text.isdigit() or text[:2].lower() == "0x" else float(text)
        if text == "{":
            return self.table()
        if text in ("true", "false", "nil"):
            return {"true": True, "false": False, "nil": None}[text]
        if text in ("-", "not", "#"):
            inner = self.one()
            return -inner if text == "-" and type(inner) in (int, float) else self.source(start)
        if text == "function":
            self.at -= 1
            self.skip_block()
        elif text == "(":
            self.value()
            self.take(")")
        elif kind != "name":
            raise ValueError(f"a value expected, not {text!r}")
        while self.peek(".", ":", "[", "(", "{") or self.tokens[self.at][0] == "text":
            mark = self.take()[1]
            if mark in (".", ":"):
                self.take()
            elif mark == "[":
                self.value()
                self.take("]")
            elif mark == "(":
                while not self.peek(")"):
                    self.value()
                    if self.peek(","):
                        self.take()
                self.take(")")
            elif mark == "{":
                self.table()
        return self.source(start)

    def table(self):
        """A list gets the keys 1, 2, 3... as in Lua."""
        result, number = {}, 0
        while not self.peek("}"):
            if self.peek("["):
                self.take()
                key = self.value()
                self.take("]")
                self.take("=")
            elif self.tokens[self.at][0] == "name" and self.tokens[self.at + 1] == ("mark", "="):
                key = self.take()[1]
                self.take()
            else:
                number += 1
                key = number
            result[key] = self.value()
            if not self.peek("}"):
                self.take(",", ";")
        self.take("}")
        return result

    def path(self):
        parts = []
        while self.tokens[self.at][0] == "name":
            parts.append(self.take()[1])
            if not self.peek("."):
                break
            self.take()
        return ".".join(parts)

    def run(self, tables):
        while self.tokens[self.at][0] != "end":
            start = self.at
            if self.peek("local"):
                self.take()
            if self.peek(*OPENING):
                self.skip_block()
                continue
            path = self.path()
            if path and self.peek("="):
                self.take()
                value = self.at
                if self.path() == path and self.peek("or"):   # Name = Name or {}
                    self.take()
                    fallback = self.value()
                    if named(tables, path) is None:
                        tables[path] = fallback
                else:
                    self.at = value
                    tables[path] = self.value()
            elif path in MERGES and self.peek("("):
                self.take()
                call, path = path, self.path()
                self.take(",")
                added = self.value()
                self.take(")")
                if isinstance(added, Code):
                    added = named(tables, added)
                if not isinstance(added, dict):
                    raise ValueError(f"{path}: what is added to it has not been read yet")
                known = named(tables, path)
                known = known if isinstance(known, dict) else {}
                if call == "AddTableKeysCheckDupes" and known.keys() & added.keys():
                    raise ValueError(f"{path}: added twice: {sorted(map(str, known.keys() & added.keys()))[:5]}")
                tables[path] = {**known, **added}
            else:
                self.at = start + 1


def named(tables, path):
    """The value of `Name.Part`, wherever it was written: as an assignment of its own or inside of `Name`."""
    if path in tables:
        return tables[path]
    owner, _, part = path.rpartition(".")
    owner = named(tables, owner) if owner else None
    return owner.get(part) if isinstance(owner, dict) else None


def parse(source: str, tables: dict | None = None) -> dict:
    tables = {} if tables is None else tables
    _Script(source).run(tables)
    return tables


def load(paths) -> dict:
    """All tables of several files; a later file wins, as when the game loads them one after another."""
    tables = {}
    for path in paths:
        parse(Path(path).read_bytes().decode("utf-8-sig"), tables)
    return tables


def listed(table: dict) -> list:
    """The numbered part of a table, in order."""
    return [table[number] for number in range(1, len(table) + 1) if number in table]
