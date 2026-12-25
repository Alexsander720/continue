"""Balatro: the run in progress (ante, blind, the score to beat) and what the profile has collected.

save.jkr, profile.jkr and meta.jkr are Lua tables packed with raw DEFLATE. They are parsed as data, never executed.
save.jkr exists only while a run is on; without it the card shows the deck and stake picked for the next one.
Evidence: games/balatro/proof.md. The name of the profile is never returned.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import re
import zlib

from ddsaves._card import Facts
from ddsaves._common import empty, finish, is_unsafe_path, newest, num, proton_user, select, table, ui
from ddsaves._engines import SaveFormatError, bounded_read_bytes

APPID = 2379780
MAX_COMPRESSED = 2 * 1024 * 1024
MAX_DECOMPRESSED = 8 * 1024 * 1024
MAX_NODES = 100_000
MAX_DEPTH = 64

_NUMBER = re.compile(r"-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
_LONG = re.compile(r"\[(=*)\[")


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
    return is_unsafe_path(path)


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


def _count(value) -> int:
    """A counter of the game. Lua keeps some whole numbers as floats: 12.0."""
    if type(value) not in (int, float) or not math.isfinite(value) or value != int(value) or not 0 <= value <= 2**53 - 1:
        raise SaveFormatError("invalid counter")
    return int(value)


def _score(value) -> str:
    """The game writes scores from a hundred billion on as 1.234e12."""
    if value >= 1e11:
        power = math.floor(math.log10(float(f"{value:.4g}")))
        return f"{value / 10**power:.3f}e{power}"
    return num(int(value))


# Score of the small blind for antes 1-8 and the three speeds of growth (get_blind_amount in functions/misc_functions.lua).
_AMOUNTS = {1: (300, 800, 2000, 5000, 11000, 20000, 35000, 50000),
            2: (300, 900, 2600, 8000, 20000, 36000, 60000, 100000),
            3: (300, 1000, 3200, 9000, 25000, 60000, 110000, 200000)}
_BLINDS = ("Small", "Big", "Boss")
# Numbers of one run go down again: the reasons are read by the proof gate.
_PER_RUN = {"run_ante": "a new run starts at ante 1", "run_round": "a new run starts at round 0",
            "stake": "chosen for every run", "goal": "every blind has a score of its own", "money": "spent in the shop",
            "jokers": "jokers are sold and destroyed; a new run starts without them", "hands": "given back every round"}


def _amount(ante: int, scaling: int) -> int:
    """What the small blind of an ante asks for; from ante 9 on (endless mode) the game grows it by this formula."""
    if ante < 1:
        return 100
    amounts = _AMOUNTS[scaling]
    if ante <= len(amounts):
        return amounts[ante - 1]
    over = ante - 8
    amount = math.floor(amounts[-1] * (1.6 + (0.75 * over) ** (1 + 0.2 * over)) ** over)
    return amount - amount % 10 ** math.floor(math.log10(amount) - 1)


def _run(save: dict, names: dict) -> dict:
    """What the saved run says; the numbers of the round only while a round is being played."""
    game, resets = save["GAME"], save["GAME"]["round_resets"]
    ante, last = _count(resets["ante"]), _count(game["win_ante"])
    out = {"run_ante": ante, "run_ante_total": last, "run_round": _count(game["round"]), "money": int(game["dollars"]),
           "jokers": len(save["cardAreas"]["jokers"].get("cards") or {}),
           "jokers_total": _count(save["cardAreas"]["jokers"]["config"]["card_limit"]),
           "deck": save["BACK"]["key"], "stake": _count(game["stake"]), "challenge": game.get("challenge")}
    if game.get("facing_blind"):
        out.update(blind=save["BLIND"]["config_blind"], goal=save["BLIND"]["chips"], hands=_count(game["current_round"]["hands_left"]))
        return out
    # After a round, in the shop or choosing: the first blind that still stands. A beaten boss opens the next ante.
    states, choices = resets["blind_states"], resets["blind_choices"]
    blind = next((choices.get(b) for b in _BLINDS if states.get(b) not in ("Defeated", "Skipped", "Hide")), None)
    level = int(resets.get("blind_ante") or ante) if blind else ante
    out["blind"] = blind = blind or choices.get("Small")
    try:
        out["goal"] = (_amount(level, (game.get("modifiers") or {}).get("scaling") or 1) * names["blind_mult"][blind]
                       * ((game.get("starting_params") or {}).get("ante_scaling") or 1))
    except (KeyError, OverflowError):
        pass   # an ante beyond the numbers of the game itself, or a blind of another version
    return out


def _load(path: Path) -> dict | None:
    if _unsafe(path) or not path.is_file():
        return None
    return decode_jkr(bounded_read_bytes(path, max_bytes=MAX_COMPRESSED))


def read(path_or_dir=None) -> dict:
    try:
        path = find(path_or_dir)
        profile = path and _load(path)
        if not profile:
            return empty("balatro: profile.jkr not found")
        names = table("balatro")
        career, scores = profile["career_stats"], profile.get("high_scores") or {}
        progress = {"wins": _count(career.get("c_wins", 0)), "rounds": _count(career.get("c_rounds", 0)),
                    "furthest_ante": _count((scores.get("furthest_ante") or {}).get("amt", 0))}
        # The box "Progress" of the game's profile page: tallies and totals as the game counts them.
        done = profile.get("progress") or {}
        for key, source in (("collection", "discovered"), ("challenges", "challenges"),
                            ("joker_stickers", "joker_stickers"), ("deck_stake_wins", "deck_stakes")):
            pair = done.get(source)
            if isinstance(pair, dict) and pair.get("of"):
                progress[key], progress[key + "_total"] = _count(pair["tally"]), _count(pair["of"])

        run, place, chapter, objective = {}, None, None, None
        run_path = path.with_name("save.jkr")
        try:
            saved = _load(run_path)
            if saved:
                run = _run(saved, names)
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            run = {}   # a run of another version: the profile still has its counters
        F = Facts()
        if run:
            ante, last = run["run_ante"], run["run_ante_total"]
            place = f"{select(names['word']['ante'])} {ante}" + (f"/{last}" if ante <= last else "")
            chapter = select(names["blind"].get(run.get("blind")))
            if run.get("goal"):
                objective = ui("score_at_least", n=_score(run["goal"]))
            challenge = select(names["challenge"].get(run["challenge"]))
            deck, stake = select(names["deck"].get(run["deck"])), run["stake"]
            stake = select(names["stake"][stake - 1]) if 1 <= stake <= len(names["stake"]) else None
            if challenge:
                F.sfact("challenge", "challenge", select(names["word"]["challenge"]), challenge)
            elif deck and stake:
                F.sfact("deck", "deck", None, deck, picture=run["deck"])
                F.sfact("stake", "stake", select(names["word"]["stake"]), stake, picture=f"stake_{run['stake']}")
            F.sfact("money", "money", select(names["word"]["money"]), ("-" if run["money"] < 0 else "") + "$" + num(abs(run["money"])))
            F.sfact("jokers", "jokers", select(names["word"]["jokers"]), f"{run['jokers']} / {run['jokers_total']}")
            if "hands" in run:
                F.sfact("hands", "hands", select(names["word"]["hands"]), run["hands"])
            path = newest([path, run_path]) or path
            progress.update({k: v for k, v in run.items() if v is not None})
        elif progress["rounds"]:
            # The page "New Run" opens with this deck and stake; the game keeps the English name of the deck.
            memory = profile.get("MEMORY") or {}
            deck = next((d for d in names["deck"].values() if d["en"] == memory.get("deck")), None)
            stake = memory.get("stake")
            if deck:
                place, progress["next_deck"] = select(deck), memory["deck"]
                if type(stake) is int and 1 <= stake <= len(names["stake"]):
                    chapter, progress["next_stake"] = select(names["stake"][stake - 1]), stake
        F.sfact("wins", "wins", None, num(progress["wins"]))
        if not run:
            F.sfact("ante", "ante", None, num(progress["furthest_ante"]), source="furthest_ante")
            F.sfact("rounds", "rounds", None, num(progress["rounds"]))
        F.counters("progress", select(names["word"]["progress"]),
                   [(key, select(names["word"][key]), progress[key], progress[key + "_total"])
                    for key in ("collection", "challenges", "joker_stickers", "deck_stake_wins") if key in progress])
        proven = [k for k in progress if not k.endswith("_total")] + [
            k for k, v in (("place", place), ("chapter", chapter), ("objective", objective)) if v]
        return finish({"place": place, "chapter": chapter, "objective": objective,
                       "progress": {**progress, **({"objective_desc": objective} if objective else {})}, "facts": F.items,
                       "fact_sources": F.sources, "proven": proven, "unproven": [],
                       "nonmonotonic": {k: v for k, v in _PER_RUN.items() if k in progress}}, path,
                      extra=("hands", "wins", "progress"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        return empty("balatro: unreadable save")
