"""HowLongToBeat: how long the story, the story with extras and 100% take. Kept on disk, so it also works offline.

Since September 2026 /api/search/site/init answers with a {"token"} only, and the search takes nothing but that
x-auth-token (checked on 01.10.2026). HLTB does not find Russian titles, so for those the English name is asked
from the Steam store (appdetails?l=english).
"""
import json, math, os, re, ssl, time, tempfile
import unicodedata

import aiohttp

try:
    import certifi
    SSL = ssl.create_default_context(cafile=certifi.where())
except Exception:  # pragma: no cover
    SSL = ssl.create_default_context()

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
BASE = {"Content-Type": "application/json", "Origin": "https://howlongtobeat.com", "Referer": "https://howlongtobeat.com/", "User-Agent": UA}
TTL = 30 * 86400
MISS_TTL = 3 * 86400


def norm(s):
    s = re.sub(r"[™®©]", "", str(s or "")).lower()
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
        self.path = os.path.join(data_dir, "hltb.json")
        try:
            with open(self.path, encoding="utf-8") as stream:
                self.cache = json.load(stream)
        except Exception:
            self.cache = {}
        self.cache = {k: v for k, v in self.cache.items() if _valid_entry(v)} if isinstance(self.cache, dict) else {}

    def _entry(self, appid):
        entry = self.cache.get(str(appid)) if isinstance(self.cache, dict) else None
        return entry if _valid_entry(entry) else None

    def cached(self, appid):
        e = self._entry(appid)
        return e if e and e.get("main") else None

    def _save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix="hltb.", suffix=".tmp", dir=os.path.dirname(self.path))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(self.cache, stream, ensure_ascii=False, indent=1)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            last_err = None
            for attempt in range(8):
                try:
                    os.replace(tmp, self.path)
                    last_err = None
                    break
                except PermissionError as exc:
                    last_err = exc
                    time.sleep(0.015 * (attempt + 1))
            if last_err is not None:
                raise last_err
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    async def _english_name(self, session, appid):
        if int(appid) > 2**31:  # a shortcut that is not from Steam
            return None
        try:
            async with session.get(f"https://store.steampowered.com/api/appdetails?appids={appid}&l=english&filters=basic",
                                   ssl=SSL, timeout=aiohttp.ClientTimeout(total=10)) as r:
                js = await r.json(content_type=None)
            return ((js or {}).get(str(appid)) or {}).get("data", {}).get("name")
        except Exception:
            return None

    async def _search(self, session, name):
        async with session.get(f"https://howlongtobeat.com/api/search/site/init?t={int(time.time() * 1000)}", headers=BASE,
                               ssl=SSL, timeout=aiohttp.ClientTimeout(total=15)) as r:
            token = (await r.json(content_type=None)).get("token")
        body = {"searchType": "games", "searchTerms": norm(name).split(), "searchPage": 1, "size": 10,
                "searchOptions": {"games": {"userId": 0, "platform": "", "sortCategory": "popular", "rangeCategory": "main",
                                            "rangeTime": {"min": 0, "max": 0},
                                            "gameplay": {"perspective": "", "flow": "", "genre": "", "difficulty": ""},
                                            "modifier": "hide_dlc"}, "users": {}, "filter": "", "sort": 0, "randomizer": 0}}
        async with session.post("https://howlongtobeat.com/api/search/site", headers={**BASE, "x-auth-token": token or ""},
                                json=body, ssl=SSL, timeout=aiohttp.ClientTimeout(total=15)) as r:
            return (await r.json(content_type=None)).get("data") or []

    @staticmethod
    def _best(results, name):
        scored = []
        for g in results:
            score = max(_score(name, g.get(k)) for k in ("game_name", "game_alias"))
            scored.append((score, g))
        scored.sort(key=lambda x: -x[0])
        return scored[0] if scored and scored[0][0] >= 0.6 else (None, None)

    async def get(self, appid, name, force=False):
        key = str(appid)
        e = self._entry(key)
        if e and not force:
            age = time.time() - e.get("fetched_at", 0)
            if (e.get("main") and age < TTL) or (not e.get("main") and age < MISS_TTL):
                return e if e.get("main") else None
        async with aiohttp.ClientSession(headers={"User-Agent": UA}) as s:
            tried = []
            for q in [name, await self._english_name(s, appid)]:
                if not q or norm(q) in tried:
                    continue
                tried.append(norm(q))
                try:
                    score, g = self._best(await self._search(s, q), q)
                except Exception:
                    return e if e and e.get("main") else None  # no network: give what was there
                if g:
                    h = lambda sec: round(sec / 3600, 1) if sec else None
                    e = {"main": h(g.get("comp_main")), "extra": h(g.get("comp_plus")), "complete": h(g.get("comp_100")),
                         "game_id": g.get("game_id"), "name": g.get("game_name"), "match": round(score, 2), "fetched_at": time.time()}
                    self.cache[key] = e
                    self._save()
                    return e
        self.cache[key] = {"fetched_at": time.time(), "miss": tried}
        self._save()
        return None
