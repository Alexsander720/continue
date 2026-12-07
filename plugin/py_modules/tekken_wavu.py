"""Strictly opt-in, bounded public Wavu ranked-replay cards (stdlib only).

No requests at import time. Never stores response bodies, handles or opponent IDs.
Polaris IDs are case-sensitive. Wavu's API window is inclusive at ``before``.
"""
from __future__ import annotations

from datetime import datetime
import html as _html
import json
import math
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zlib

try:
    from html.parser import HTMLParser as _HTMLParser
except ImportError:  # Decky's frozen Python omits html.parser.
    _HTMLParser = None

BASE_URL = "https://wank.wavu.wiki"
MAX_AGE_S = 1800
MAX_HTML_BYTES = 1_500_000
MAX_JSON_BYTES = 2_000_000
TIMEOUT_S = 12
_LOCK = threading.Lock()
_ATTEMPTS = {}

RANKS = dict(enumerate((
    "Beginner", "1st Dan", "2nd Dan", "Fighter", "Strategist", "Combatant",
    "Brawler", "Ranger", "Cavalry", "Warrior", "Assailant", "Dominator",
    "Vanquisher", "Destroyer", "Eliminator", "Garyu", "Shinryu", "Tenryu",
    "Mighty Ruler", "Flame Ruler", "Battle Ruler", "Fujin", "Raijin", "Kishin",
    "Bushin", "Tekken King", "Tekken Emperor", "Tekken God",
    "Tekken God Supreme", "God of Destruction",
)))
CHARACTERS = {
    0: "Paul", 1: "Law", 2: "King", 3: "Yoshimitsu", 4: "Hwoarang", 5: "Xiaoyu",
    6: "Jin", 7: "Bryan", 8: "Kazuya", 9: "Steve", 10: "Jack-8", 11: "Asuka",
    12: "Devil Jin", 13: "Feng", 14: "Lili", 15: "Dragunov", 16: "Leo", 17: "Lars",
    18: "Alisa", 19: "Claudio", 20: "Shaheen", 21: "Nina", 22: "Lee", 23: "Kuma",
    24: "Panda", 28: "Zafina", 29: "Leroy", 32: "Jun", 33: "Reina", 34: "Azucena",
    35: "Victor", 36: "Raven", 38: "Eddy", 39: "Lidia", 40: "Heihachi", 47: "Bob",
}


def character_name(chara_id):
    return CHARACTERS.get(chara_id, "#" + str(chara_id))


def normalize_polaris_id(tekken_id: str) -> str | None:
    if not isinstance(tekken_id, str) or len(tekken_id) > 24:
        return None
    value = re.sub(r"[- ]", "", tekken_id)
    return value if re.fullmatch(r"[0-9A-Za-z]{12}", value) else None


def permitted(appid, settings):
    if (str(appid) != "1778820" or not isinstance(settings, dict)
            or settings.get("tekken_wavu_enabled") is not True
            or normalize_polaris_id(settings.get("tekken_id")) is None):
        return False
    hidden = settings.get("sfw_hidden_appids", [])
    if not isinstance(hidden, list):
        return False
    return not (settings.get("sfw_mode") is True and any(str(x) == "1778820" for x in hidden))


def _allowed_url(url):
    parts = urllib.parse.urlsplit(url)
    if (parts.scheme != "https" or parts.netloc != "wank.wavu.wiki"
            or parts.fragment or not re.fullmatch(
                r"/player/[A-Za-z0-9]{12}|/api/replays", parts.path)):
        raise ValueError("Wavu URL rejected")
    if parts.path == "/api/replays":
        if not re.fullmatch(r"before=[0-9]{1,12}", parts.query):
            raise ValueError("Wavu query rejected")
    elif parts.query:
        raise ValueError("Wavu query rejected")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Reject all redirects: no extra request, including same-host chains.
        raise ValueError("Wavu redirect rejected")


def fetch_url(url, max_bytes, timeout=TIMEOUT_S):
    """Validate before opening; bound both compressed and decompressed bytes."""
    _allowed_url(url)
    request = urllib.request.Request(url, headers={
        "User-Agent": "Continue-public/1.0", "Accept-Encoding": "gzip, deflate",
        "Accept": "application/json" if "/api/" in url else "text/html",
    })
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    with opener.open(request, timeout=timeout) as response:
        _allowed_url(response.geturl())
        payload = response.read(max_bytes + 1)
        if len(payload) > max_bytes:
            raise ValueError("Wavu response too large")
        encoding = response.headers.get("Content-Encoding", "identity").lower()
        if encoding in ("gzip", "deflate"):
            decoder = zlib.decompressobj(31 if encoding == "gzip" else 15)
            payload = decoder.decompress(payload, max_bytes + 1)
            if len(payload) > max_bytes or not decoder.eof or decoder.unused_data:
                raise ValueError("Wavu compressed response rejected")
        elif encoding not in ("identity", ""):
            raise ValueError("Wavu encoding rejected")
        return payload


if _HTMLParser is None:
    class _HTMLParser:
        """Small tolerant fallback for the limited profile markup we consume."""
        _ATTR = re.compile(r"([^\s=/>]+)(?:\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+)))?")
        _TAG_NAME = re.compile(r"^\s*([A-Za-z][\w:-]*)")

        def __init__(self, convert_charrefs=True):
            self._raw_tag = None

        @staticmethod
        def _tag_end(data, start):
            quote = None
            for index in range(start, len(data)):
                char = data[index]
                if quote:
                    if char == quote:
                        quote = None
                elif char in ("'", '\"'):
                    quote = char
                elif char == ">":
                    return index
            return -1

        def _start(self, body, self_closing=False):
            match = self._TAG_NAME.match(body)
            if not match:
                return False
            tag = match.group(1).lower()
            attrs = []
            for attr in self._ATTR.finditer(body, match.end()):
                name = attr.group(1).lower()
                value = next((part for part in attr.groups()[1:] if part is not None), None)
                attrs.append((name, _html.unescape(value) if value is not None else None))
            self.handle_starttag(tag, attrs)
            if tag in ("script", "style") and not self_closing:
                self._raw_tag = tag
            if self_closing:
                self.handle_endtag(tag)
            return True

        def feed(self, data):
            index = 0
            while index < len(data):
                if self._raw_tag:
                    closing = re.search(r"</\s*" + re.escape(self._raw_tag) + r"\s*[^>]*>", data[index:], re.I)
                    if closing is None:
                        return
                    index += closing.start()
                if data.startswith("<!--", index):
                    end = data.find("-->", index + 4)
                    index = len(data) if end < 0 else end + 3
                    continue
                if data[index] != "<":
                    end = data.find("<", index)
                    if end < 0:
                        end = len(data)
                    self.handle_data(_html.unescape(data[index:end]))
                    index = end
                    continue
                end = self._tag_end(data, index + 1)
                if end < 0:
                    self.handle_data("<")
                    index += 1
                    continue
                token = data[index + 1:end]
                index = end + 1
                if token.startswith(("!", "?")):
                    continue
                if token.startswith("/"):
                    match = self._TAG_NAME.match(token[1:])
                    if match:
                        tag = match.group(1).lower()
                        self.handle_endtag(tag)
                        if tag == self._raw_tag:
                            self._raw_tag = None
                    continue
                self_closing = token.rstrip().endswith("/")
                if self_closing:
                    token = token.rstrip()[:-1]
                self._start(token, self_closing)


class _ProfileHTML(_HTMLParser):
    """Extract table cells and replay timestamps; ignore scripts and names."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None
        self.heading = None
        self.section = ""
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "style"):
            self.skip += 1
        if tag in ("h2", "h3"):
            self.heading = []
        if tag == "tr":
            self.row = {"section": self.section, "cells": [], "times": []}
        if tag in ("td", "th") and self.row is not None:
            self.cell = []
        if tag == "time" and self.row is not None:
            stamp = attrs.get("datetime") or attrs.get("data-unix")
            if stamp:
                try:
                    ts = int(stamp) if stamp.isascii() and stamp.isdigit() else int(
                        datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp())
                    if 0 < ts < 10**12:
                        self.row["times"].append(ts)
                except (ValueError, OverflowError, OSError):
                    pass

    def handle_data(self, value):
        if self.skip:
            return
        if self.heading is not None:
            self.heading.append(value)
        if self.cell is not None:
            self.cell.append(value)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag in ("h2", "h3") and self.heading is not None:
            self.section = " ".join(self.heading).strip()
            self.heading = None
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row["cells"].append(" ".join(" ".join(self.cell).split()))
            self.cell = None
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def parse_profile(payload):
    parser = _ProfileHTML()
    parser.feed(payload.decode("utf-8", errors="strict"))
    characters, results, timestamps = [], [], []
    score_column = None
    for row in parser.rows:
        cells = row["cells"]
        if row["section"].lower().startswith("replays"):
            if "Score" in cells:
                score_column = cells.index("Score")
                continue
            # Score is its own cell; opponent handles cannot create a result.
            scores = cells[score_column:score_column+1] if score_column is not None else cells
            score = next((re.search(r"\b(WIN|LOSE)\b", c) for c in scores
                          if re.fullmatch(r"(?:\d\s*[-:]\s*\d\s*)?(?:WIN|LOSE)(?:\s*\d\s*[-:]\s*\d)?", c)), None)
            if score and len(results) < 50:
                results.append(score[1] == "WIN")
                timestamps.extend(row["times"])
            continue
        name = next((c for c in cells if c in CHARACTERS.values() or re.fullmatch(r"#[0-9]{1,5}", c)), None)
        if not name:
            continue
        text = " ".join(cells)
        rating = re.search(r"μ\s*([0-9]{1,5})(?![0-9.])", text)
        deviation = re.search(r"σ(?:²|2)?\s*([0-9]{1,5})(?![0-9.])", text)
        games = re.search(r"([0-9][0-9,]*)\s+games?\b", text)
        if rating and games:
            characters.append({"character": name, "rating": int(rating[1]),
                               "deviation": int(deviation[1]) if deviation else None,
                               "games": int(games[1].replace(",", ""))})
    if not characters:
        raise ValueError("Wavu profile layout unavailable")
    main = max(characters, key=lambda x: (x["games"], x["rating"]))
    return {**main, "wins": sum(results), "matches": len(results),
            "last_replay_at": max(timestamps) if timestamps else None}


def parse_replays(payload, polaris_id, before):
    rows = json.loads(payload)
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise ValueError("Wavu replay layout unavailable")
    matches = []
    for row in rows:
        ts = row.get("battle_at")
        if (row.get("battle_type") != 2 or type(ts) is not int
                or not before - 700 < ts <= before):
            continue
        for side in ("p1", "p2"):
            if row.get(side + "_polaris_id") == polaris_id:
                matches.append((ts, side, row))
    if not matches:
        return {}
    ts, side, row = max(matches, key=lambda x: x[0])
    result = {"rank_replay_at": ts}
    for field in ("rank", "power", "chara_id"):
        value = row.get(side + "_" + field)
        if type(value) is int and 0 <= value < 10**9:
            result[field] = value
    return result


def _read_cache(path):
    try:
        if path.stat().st_size > MAX_JSON_BYTES:
            return {}
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_cache(path, cache):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="tekken_wavu_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(cache, stream, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        last_err = None
        for attempt in range(8):
            try:
                os.replace(name, path)
                last_err = None
                break
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.015 * (attempt + 1))
        if last_err is not None:
            raise last_err
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _timestamp(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _valid_cached_profile(data):
    if not isinstance(data, dict) or data.get('character') not in CHARACTERS.values() and not (
            isinstance(data.get('character'), str) and re.fullmatch(r'#[0-9]{1,5}', data['character'])):
        return False
    for key in ('rating', 'games', 'wins', 'matches'):
        value = data.get(key)
        if type(value) is not int or not 0 <= value < 10**9:
            return False
    if not data['wins'] <= data['matches'] <= 50:
        return False
    for key in ('deviation', 'rank', 'power', 'chara_id', 'last_replay_at', 'rank_replay_at'):
        value = data.get(key)
        if value is not None and (type(value) is not int or not 0 <= value < 10**12):
            return False
    return True


def _profile(polaris_id, data_dir, fetcher, force, consent_check):
    path = Path(data_dir) / "tekken_wavu_cache.json"
    with _LOCK:
        cache = _read_cache(path)
        entry = cache.get(polaris_id, {})
        if not isinstance(entry, dict):
            entry = {}
        now = time.time()
        data = entry.get("data")
        if not _valid_cached_profile(data):
            data = None
            # A malformed success entry must not suppress recovery for 30 minutes.
            if 'data' in entry:
                entry = {}
        age = now - entry["fetched_at"] if _timestamp(entry.get("fetched_at")) else MAX_AGE_S
        attempted = entry.get("attempted_at", 0)
        memory_key = (str(path.resolve()), polaris_id)
        if memory_key in _ATTEMPTS:
            attempted = max(attempted, _ATTEMPTS[memory_key]) if type(attempted) in (int, float) else _ATTEMPTS[memory_key]
        since_attempt = now - attempted if _timestamp(attempted) else MAX_AGE_S
        if (not force and 0 <= age < MAX_AGE_S and data) or 0 <= since_attempt < (60 if force else MAX_AGE_S):
            return ({**data, "stale": not 0 <= age < MAX_AGE_S or entry.get("failed") is True} if data else None)
        def request(url, limit):
            if consent_check and not consent_check():
                raise ValueError("Wavu consent revoked")
            _allowed_url(url)
            value = fetcher(url, limit, timeout=TIMEOUT_S)
            if not isinstance(value, bytes) or len(value) > limit:
                raise ValueError("Wavu response rejected")
            return value
        _ATTEMPTS[memory_key] = now
        while len(_ATTEMPTS) > 64:
            _ATTEMPTS.pop(next(iter(_ATTEMPTS)))
        try:
            fresh = parse_profile(request(BASE_URL + "/player/" + polaris_id, MAX_HTML_BYTES))
            before = fresh.get("last_replay_at")
            if before:
                fresh.update(parse_replays(request(BASE_URL + "/api/replays?before=" + str(before),
                                                   MAX_JSON_BYTES), polaris_id, before))
            entry = {"data": fresh, "fetched_at": now, "attempted_at": now}
            result = {**fresh, "stale": False}
        except Exception:
            # No exception text: URLs may contain the user's private identifier.
            entry.update(attempted_at=now, failed=True)
            result = {**data, "stale": True} if data else None
        cache[polaris_id] = entry
        cache = dict(list(cache.items())[-64:])
        try:
            _write_cache(path, cache)
        except (OSError, ValueError):
            pass
        return result


def build_tekken_card(appid, settings, data_dir, language="en", *, fetcher=None,
                      force=False, consent_check=None):
    if not permitted(appid, settings):
        return None
    try:
        data = _profile(normalize_polaris_id(settings["tekken_id"]), data_dir,
                        fetcher or fetch_url, force, consent_check)
        if not data or (consent_check and not consent_check()):
            return None
        import ui_i18n
        from ddsaves._common import labels
        language = language if language in ui_i18n.I18N else "en"
        text = ui_i18n.I18N[language]
        rank = data.get("rank")
        rank_name = RANKS.get(rank) if type(rank) is int else None
        if type(rank) is int and rank >= 30:
            rank_name = "God of Destruction +" + str(rank - 29)
        values = {"tekken_rank": rank_name,
                  "tekken_power": f'{data["power"]:,}'.replace(",", " ") if "power" in data else None,
                  "tekken_rating": str(data["rating"]) + (f' ±{data["deviation"]}' if data.get("deviation") is not None else ""),
                  "tekken_matches": f'{round(100 * data["wins"] / data["matches"])}% ({data["wins"]}/{data["matches"]})' if data.get("matches") else None}
        fact_labels = labels()["labels"]
        facts = [{"id": key, "icon": key, "label": fact_labels[key][language], "value": value}
                 for key, value in values.items() if value is not None]
        same_character = character_name(data.get("chara_id")) == data["character"]
        place = data["character"] + (" · " + rank_name if rank_name and same_character else "")
        note = text["tekken_wavu_source"] + (" · " + text["tekken_wavu_stale"] if data.get("stale") else "")
        return {"appid": 1778820, "place": place, "facts": facts, "source": "wavu",
                "detail": note, "sub": note, "stale": data.get("stale", False),
                "block": {"title": place, "kicker": text["tekken_wavu_title"], "sub": note,
                          "detail": note, "source": "wavu"}}
    except Exception:
        return None
