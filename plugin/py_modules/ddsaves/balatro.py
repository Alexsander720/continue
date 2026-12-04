"""Bounded non-executing Balatro (.jkr raw-DEFLATE Lua table) reader.

Sequential playthrough evidence and provenance: games/balatro/proof.md.
Never executes Lua, never returns profile names, and fails closed on invalid data.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import re
import zlib

from ddsaves._common import LANGUAGES, empty, finish, lang, newest, proton_user, table
from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 2379780
MAX_COMPRESSED = 2 * 1024 * 1024
MAX_DECOMPRESSED = 8 * 1024 * 1024
MAX_NODES = 100_000
MAX_DEPTH = 64

_NUMBER = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
_LONG = re.compile(r"\[(=*)\[")

_FACT_ORDER = (
    ("wins", "wins"),
    ("ante", "furthest_ante"),
    ("rounds", "rounds"),
    ("discovered", "discovered"),
)


def _char_at(text: str, index: int) -> str:
    return text[index : index + 1]


class _LuaParser:
    """Strict literal-only Lua table parser; rejects calls, functions, and expressions."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0
        self.nodes = 0

    def whitespace(self) -> None:
        while self.pos < len(self.text):
            if self.text[self.pos].isspace():
                self.pos += 1
            elif self.text.startswith("--", self.pos):
                self.pos += 2
                match = _LONG.match(self.text, self.pos)
                if match:
                    self.long_string(match)
                else:
                    end = self.text.find("\n", self.pos)
                    self.pos = len(self.text) if end < 0 else end + 1
            else:
                break

    def take(self, token: str) -> None:
        self.whitespace()
        if not self.text.startswith(token, self.pos):
            raise SaveFormatError("unexpected Lua token")
        self.pos += len(token)

    def long_string(self, match: re.Match[str]) -> str:
        start = match.end()
        end_token = "]" + match.group(1) + "]"
        end = self.text.find(end_token, start)
        if end < 0:
            raise SaveFormatError("unterminated Lua block")
        self.pos = end + len(end_token)
        value = self.text[start:end]
        if value.startswith("\r\n"):
            return value[2:]
        if value.startswith("\n"):
            return value[1:]
        return value

    def string(self) -> str:
        quote = self.text[self.pos]
        self.pos += 1
        chars: list[str] = []
        escapes = {
            "a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r",
            "t": "\t", "v": "\v", "\\": "\\", '"': '"', "'": "'",
        }
        while self.pos < len(self.text):
            ch = self.text[self.pos]
            self.pos += 1
            if ch == quote:
                return "".join(chars)
            if ch in "\r\n":
                raise SaveFormatError("unescaped Lua newline")
            if ch == "\\":
                if self.pos >= len(self.text):
                    raise SaveFormatError("truncated Lua escape")
                esc = self.text[self.pos]
                self.pos += 1
                if esc.isascii() and esc.isdigit():
                    digits = esc
                    while len(digits) < 3 and self.pos < len(self.text) and self.text[self.pos] in "0123456789":
                        digits += self.text[self.pos]
                        self.pos += 1
                    if int(digits) > 255:
                        raise SaveFormatError("Lua byte escape out of range")
                    chars.append(chr(int(digits)))
                elif esc in escapes:
                    chars.append(escapes[esc])
                elif esc == "\n":
                    chars.append("\n")
                elif esc == "\r":
                    if self.text.startswith("\n", self.pos):
                        self.pos += 1
                    chars.append("\n")
                else:
                    raise SaveFormatError("unsupported Lua escape")
            else:
                chars.append(ch)
        raise SaveFormatError("unterminated Lua string")

    def value(self, depth: int = 0):
        self.nodes += 1
        if depth > MAX_DEPTH or self.nodes > MAX_NODES:
            raise SaveFormatError("Lua complexity limit")
        self.whitespace()
        if self.pos >= len(self.text):
            raise SaveFormatError("truncated Lua value")
        ch = self.text[self.pos]
        if ch == "{":
            self.pos += 1
            result: dict = {}
            array_index = 1
            while True:
                self.whitespace()
                if self.pos >= len(self.text):
                    raise SaveFormatError("truncated Lua table")
                if self.text[self.pos] == "}":
                    self.pos += 1
                    return result
                key = None
                match = _IDENT.match(self.text, self.pos)
                if _char_at(self.text, self.pos) == "[" and not _LONG.match(self.text, self.pos):
                    self.pos += 1
                    key = self.value(depth + 1)
                    if type(key) not in (str, int):
                        raise SaveFormatError("unsupported Lua key")
                    self.take("]")
                    self.take("=")
                elif match:
                    saved = self.pos
                    self.pos = match.end()
                    self.whitespace()
                    if _char_at(self.text, self.pos) == "=":
                        key = match.group()
                        self.pos += 1
                    else:
                        self.pos = saved
                if key is None:
                    key = array_index
                    array_index += 1
                item = self.value(depth + 1)
                if key in result:
                    raise SaveFormatError("duplicate Lua key")
                result[key] = item
                self.whitespace()
                if _char_at(self.text, self.pos) in (",", ";"):
                    self.pos += 1
                elif _char_at(self.text, self.pos) != "}":
                    raise SaveFormatError("expected Lua separator")
        if ch in ('"', "'"):
            return self.string()
        match = _LONG.match(self.text, self.pos)
        if match:
            return self.long_string(match)
        match = _NUMBER.match(self.text, self.pos)
        if match:
            self.pos = match.end()
            token = match.group()
            if len(token) > 128:
                raise SaveFormatError("Lua number size")
            num = float(token) if any(c in token for c in ".eE") else int(token)
            if isinstance(num, float) and not math.isfinite(num):
                raise SaveFormatError("nonfinite Lua number")
            return num
        match = _IDENT.match(self.text, self.pos)
        if match and match.group() in ("true", "false", "nil"):
            self.pos = match.end()
            return {"true": True, "false": False, "nil": None}[match.group()]
        raise SaveFormatError("Lua executable or unsupported syntax")


def parse_lua(raw: bytes | str) -> dict:
    if len(raw) > MAX_DECOMPRESSED:
        raise SaveFormatError("Lua size limit")
    text = raw.decode("utf-8-sig") if isinstance(raw, (bytes, bytearray)) else raw
    if len(text.encode("utf-8")) > MAX_DECOMPRESSED:
        raise SaveFormatError("Lua size limit")
    parser = _LuaParser(text)
    parser.take("return")
    nxt = _char_at(text, parser.pos)
    if nxt and (nxt.isalnum() or nxt == "_"):
        raise SaveFormatError("invalid return keyword")
    result = parser.value()
    parser.whitespace()
    if parser.pos != len(text) or not isinstance(result, dict):
        raise SaveFormatError("trailing Lua syntax or non-table root")
    return result


def decode_jkr(raw: bytes) -> dict:
    if not raw or len(raw) > MAX_COMPRESSED:
        raise SaveFormatError("compressed size limit")
    if raw.startswith(b"return"):
        return parse_lua(raw)
    decoder = zlib.decompressobj(-15)
    try:
        decoded = decoder.decompress(raw, MAX_DECOMPRESSED + 1)
    except zlib.error as exc:
        raise SaveFormatError("invalid raw deflate") from exc
    if len(decoded) > MAX_DECOMPRESSED or decoder.unconsumed_tail or not decoder.eof or decoder.unused_data:
        raise SaveFormatError("oversized, incomplete or trailing deflate stream")
    return parse_lua(decoded)


def _unsafe(path: Path) -> bool:
    raw = Path(path)
    if ".." in raw.parts:
        return True
    resolved = Path(os.path.abspath(raw))
    for part in (resolved, *resolved.parents):
        try:
            info = part.lstat()
            if part.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                return True
        except FileNotFoundError:
            continue
    return False


def _select_profile(folder: Path) -> Path | None:
    if _unsafe(folder) or not folder.is_dir():
        return None
    direct = folder / "profile.jkr"
    if not _unsafe(direct) and direct.is_file():
        return direct
    settings = folder / "settings.jkr"
    if not _unsafe(settings) and settings.is_file():
        data = decode_jkr(bounded_read_bytes(settings, max_bytes=MAX_COMPRESSED))
        slot = data.get("profile")
        if type(slot) is not int or not 1 <= slot <= 3:
            raise SaveFormatError("invalid selected profile")
        sub = folder / str(slot)
        target = sub / "profile.jkr"
        if _unsafe(sub) or _unsafe(target) or not target.is_file():
            return None
        return target
    profiles = []
    for slot in range(1, 4):
        sub = folder / str(slot)
        cand = sub / "profile.jkr"
        if not _unsafe(sub) and not _unsafe(cand) and cand.is_file():
            profiles.append(cand)
    if len(profiles) == 1:
        return profiles[0]
    return None


def find(path_or_dir=None) -> Path | None:
    if path_or_dir is not None:
        raw = Path(path_or_dir)
        if _unsafe(raw):
            return None
        path = Path(os.path.abspath(raw))
        if path.is_file():
            return path if path.name == "profile.jkr" else None
        return _select_profile(path)
    roots: list[Path] = []
    if os.environ.get("APPDATA"):
        roots.append(Path(os.environ["APPDATA"]) / "Balatro")
    roots.extend(p / "AppData/Roaming/Balatro" for p in proton_user(APPID))
    candidates: list[Path] = []
    for root in roots:
        try:
            prof = _select_profile(root)
            if prof is not None:
                candidates.append(prof)
        except (OSError, ValueError, TypeError, RecursionError):
            continue
    return newest(candidates)


def _int_counter(val) -> int:
    if type(val) is not int or not 0 <= val <= 2**53 - 1:
        raise SaveFormatError("invalid integer counter")
    return val


def _score_int(val) -> int:
    if type(val) not in (int, float) or type(val) is bool or not math.isfinite(val) or not 0 <= val <= 2**53 - 1:
        raise SaveFormatError("invalid score counter")
    if isinstance(val, float) and not val.is_integer():
        raise SaveFormatError("fractional ante")
    return int(val)


def _empty(reason: str) -> dict:
    out = empty(reason)
    out.update(proven=[], fact_sources={}, field_sources={})
    return out


def read(path_or_dir=None, *, language=None) -> dict:
    try:
        path = find(path_or_dir)
        if path is None:
            return _empty("balatro: profile.jkr not found")
        prof = decode_jkr(bounded_read_bytes(path, max_bytes=MAX_COMPRESSED))
        career = prof.get("career_stats")
        scores = prof.get("high_scores")
        if not isinstance(career, dict):
            raise SaveFormatError("missing career_stats")
        if scores is not None and not isinstance(scores, dict):
            raise SaveFormatError("invalid high_scores")

        progress: dict[str, int] = {}
        field_sources: dict[str, str] = {}

        if "c_wins" in career:
            progress["wins"] = _int_counter(career["c_wins"])
            field_sources["wins"] = "profile.jkr:career_stats.c_wins"
        if isinstance(scores, dict) and isinstance(scores.get("furthest_ante"), dict) and "amt" in scores["furthest_ante"]:
            progress["furthest_ante"] = _score_int(scores["furthest_ante"]["amt"])
            field_sources["furthest_ante"] = "profile.jkr:high_scores.furthest_ante.amt"
        if "c_rounds" in career:
            progress["rounds"] = _int_counter(career["c_rounds"])
            field_sources["rounds"] = "profile.jkr:career_stats.c_rounds"

        meta_path = path.with_name("meta.jkr")
        if not _unsafe(meta_path) and meta_path.is_file():
            meta = decode_jkr(bounded_read_bytes(meta_path, max_bytes=MAX_COMPRESSED))
            disc = meta.get("discovered")
            if disc is not None:
                if not isinstance(disc, dict) or any(type(v) is not bool for v in disc.values()):
                    raise SaveFormatError("invalid meta.discovered flags")
                progress["discovered"] = sum(v is True for v in disc.values())
                field_sources["discovered"] = "meta.jkr:discovered"

        if not progress:
            return _empty("balatro: no proven counters in profile")

        code = lang() if language is None else (language if language in LANGUAGES else "en")
        names = table("_labels")["labels"]
        facts = []
        fact_sources = {}
        for fid, pkey in _FACT_ORDER:
            if pkey in progress:
                facts.append({
                    "id": fid,
                    "icon": fid,
                    "label": names[fid][code],
                    "value": str(progress[pkey]),
                })
                fact_sources[fid] = pkey

        unproven = ["losses", "hands_played", "dollars_earned", "unlocked", "place"]
        out = _empty("")
        out.update(
            progress=progress,
            facts=facts,
            proven=list(progress),
            unproven=unproven,
            fact_sources=fact_sources,
            field_sources=field_sources,
        )
        return finish(out, path)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, zlib.error):
        return _empty("balatro: unreadable save")
