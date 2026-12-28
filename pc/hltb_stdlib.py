"""Optional HowLongToBeat metadata using only Python's standard library."""
import asyncio
import json
import math
import os
import re
import tempfile
import threading
import time
import unicodedata
import urllib.request

UA = 'Continue-PC/0.1'
BASE = {'Content-Type': 'application/json', 'Origin': 'https://howlongtobeat.com',
        'Referer': 'https://howlongtobeat.com/', 'User-Agent': UA}


def norm(value):
    s = re.sub(r"[™®©]", "", str(value or "")).lower()
    # Fold Latin accents only; decomposing other scripts can change their letters.
    folded = []
    for ch in unicodedata.normalize("NFC", s):
        decomposed = unicodedata.normalize("NFKD", ch)
        base = decomposed[0]
        if base.isalpha() and "LATIN" in unicodedata.name(base, ""):
            ch = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
        folded.append(ch)
    s = "".join(folded)
    s = re.sub(r"[^\w\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"(?:\s+(?:game of the (?:yorha|year)(?: edition)?|director s cut|goty(?: edition)?|"
               r"(?:definitive|complete|ultimate|deluxe|enhanced|anniversary|special|standard) edition|"
               r"remastered(?: edition)?|remaster))+$", "", s)
    romans = "i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx".split()
    return " ".join(str(romans.index(word) + 1) if word in romans else word for word in s.split())


def _score(name, candidate):
    a, b = norm(name), norm(candidate)
    # Only explicit aliases may omit content words; similarity cannot prove identity.
    aliases = {"expedition 33": "clair obscur expedition 33"}
    return int(bool(a and b) and aliases.get(a, a) == aliases.get(b, b))


def _valid_entry(entry):
    if not isinstance(entry, dict) or "fetched_at" not in entry:
        return False
    for key in ("fetched_at", "main", "extra", "complete"):
        value = entry.get(key)
        if value is None and key != "fetched_at":
            continue
        try:
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                return False
        except OverflowError:
            return False
    return True


class HLTB:
    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, 'hltb.json')
        self.lock = threading.Lock()
        try:
            with open(self.path, encoding='utf-8') as stream:
                self.cache = json.load(stream)
            if not isinstance(self.cache, dict):
                self.cache = {}
        except (OSError, ValueError):
            self.cache = {}
        self.cache = {k: v for k, v in self.cache.items() if _valid_entry(v)}

    def _entry(self, appid):
        entry = self.cache.get(str(appid)) if isinstance(self.cache, dict) else None
        return entry if _valid_entry(entry) else None

    def cached(self, appid):
        entry = self._entry(appid)
        return entry if isinstance(entry, dict) and entry.get('main') else None

    @staticmethod
    def _json(url, headers=None, data=None):
        request = urllib.request.Request(url, headers=headers or BASE, data=data)
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                raise ValueError('HLTB response too large')
            return json.loads(raw)

    def _lookup(self, appid, name, force):
        with self.lock:
            key = str(appid)
            old = self._entry(key) or {}
            if old and not force and time.time() - old['fetched_at'] < (30 if old.get('main') else 3) * 86400:
                return old if old.get('main') else None
            try:
                def candidates():
                    if name:
                        yield name
                    if 0 < int(appid) < 2**31:
                        try:
                            store = self._json('https://store.steampowered.com/api/appdetails?appids=%s&l=english&filters=basic' % int(appid))
                            yield ((store.get(key) or {}).get('data') or {}).get('name')
                        except Exception:
                            pass  # The supplied title remains usable when the Store is down.
                tried = set()
                for title in candidates():
                    query = norm(title)
                    if not query or query in tried:
                        continue
                    tried.add(query)
                    token = self._json('https://howlongtobeat.com/api/search/site/init?t=%s' % int(time.time() * 1000)).get('token')
                    body = {'searchType': 'games', 'searchTerms': query.split(), 'searchPage': 1, 'size': 10,
                            'searchOptions': {'games': {'userId': 0, 'platform': '', 'sortCategory': 'popular',
                            'rangeCategory': 'main', 'rangeTime': {'min': 0, 'max': 0},
                            'gameplay': {'perspective': '', 'flow': '', 'genre': '', 'difficulty': ''},
                            'modifier': 'hide_dlc'}, 'users': {}, 'filter': '', 'sort': 0, 'randomizer': 0}}
                    results = self._json('https://howlongtobeat.com/api/search/site',
                                         {**BASE, 'x-auth-token': token or ''}, json.dumps(body).encode())
                    ranked = []
                    for item in results.get('data') or []:
                        score = max((_score(query, item.get(k))
                                     for k in ('game_name', 'game_alias')), default=0)
                        ranked.append((score, item))
                    if ranked and max(x[0] for x in ranked) >= .6:
                        score, game = max(ranked, key=lambda x: x[0])
                        hours = lambda field: round(game[field] / 3600, 1) if game.get(field) else None
                        entry = {'main': hours('comp_main'), 'extra': hours('comp_plus'), 'complete': hours('comp_100'),
                                 'game_id': game.get('game_id'), 'name': game.get('game_name'),
                                 'match': round(score, 2), 'fetched_at': time.time()}
                        self.cache[key] = entry
                        self._save()
                        return entry
                self.cache[key] = {'fetched_at': time.time()}
                self._save()
            except Exception:
                return old if old.get('main') else None
            return None

    def _save(self):
        tmp = None
        try:
            parent = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(parent, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix='hltb.', suffix='.tmp', dir=parent)
            with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
                json.dump(self.cache, stream, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            for attempt in range(8):
                try:
                    os.replace(tmp, self.path)
                    tmp = None
                    break
                except PermissionError:
                    time.sleep(0.015 * (attempt + 1))
        except OSError:
            pass
        finally:
            if tmp and os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    async def get(self, appid, name, force=False):
        return await asyncio.get_running_loop().run_in_executor(None, self._lookup, int(appid), name, bool(force))
