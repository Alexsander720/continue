"""Bounded optional Steam 2x hero cache for the existing PC header treatment."""
import concurrent.futures
import json
import os
import secrets
import threading
import time
import urllib.request
from pathlib import Path

MAX_IMAGE = 16 * 1024 * 1024
class SteamOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        from urllib.parse import urlparse
        p = urlparse(newurl)
        if p.scheme != 'https' or p.hostname != 'shared.steamstatic.com' or p.username or p.port not in (None,443):
            raise ValueError('Steam image redirect rejected')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def _read_settings_locked_checked(settings_path: Path):
    """Return (settings_dict, read_error_or_None). Absent file -> ({}, None)."""
    try:
        import public_preferences
        lock = public_preferences.lock_for_path(settings_path)
    except Exception:
        lock = threading.RLock()
    with lock:
        last_err = None
        for attempt in range(5):
            try:
                if not os.path.lexists(str(settings_path)):
                    return {}, None
                if settings_path.is_symlink() or not settings_path.is_file():
                    return {}, ValueError('Invalid settings.json')
                raw = settings_path.read_bytes()[:1024 * 1024]
                if not raw.strip():
                    return {}, ValueError('Malformed empty settings.json')
                parsed = json.loads(raw.decode('utf-8-sig'))
                if not isinstance(parsed, dict):
                    return {}, ValueError('Malformed settings.json root')
                return parsed, None
            except FileNotFoundError:
                return {}, None
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.01 * (attempt + 1))
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                return {}, exc
        return {}, last_err or OSError('settings.json unreadable')


def _read_settings_locked(settings_path: Path) -> dict:
    return _read_settings_locked_checked(settings_path)[0]


def _is_adult_metadata_row(row) -> bool:
    if not isinstance(row, dict):
        return False
    data = row.get('data')
    rows = [row, data] if isinstance(data, dict) else [row]
    for item in rows:
        if any(item.get(k) is True for k in ('is_adult', 'adult_only', 'is_adult_only', 'adult', 'adult_game')):
            return True
        desc = item.get('content_descriptors')
        ids = desc.get('ids', []) if isinstance(desc, dict) else []
        if isinstance(ids, list) and any(type(x) in (int, str) and str(x) in ('3', '4') for x in ids):
            return True
    return False


class PublicVisuals:
    METHODS = {'get_hero4k'}
    def __init__(self, root, media_factory, work_allowed, sfw_hidden_fn=None):
        self.root, self.media_factory, self.work_allowed = Path(root), media_factory, work_allowed
        self.sfw_hidden_fn = sfw_hidden_fn
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix='pc-hero')
        self.lock, self.jobs, self.misses, self.closed = threading.Lock(), set(), {}, False

    def _is_sfw_hidden(self, appid: int) -> bool:
        if callable(self.sfw_hidden_fn):
            try:
                return bool(self.sfw_hidden_fn(appid))
            except Exception:
                return True
        settings, err = _read_settings_locked_checked(self.root / 'settings.json')
        if err is not None:
            return True
        if settings.get('sfw_mode') is not True:
            return False
        hidden = settings.get('sfw_hidden_appids')
        s_aid = str(appid)
        if isinstance(hidden, list) and any(not isinstance(x, bool) and str(x) == s_aid for x in hidden):
            return True
        verified = int(appid) >= 0x80000000
        for about_path in (self.root / 'data/about.json', self.root / 'about.json'):
            try:
                if not about_path.is_file() or about_path.is_symlink():
                    continue
                about = json.loads(about_path.read_text(encoding='utf-8-sig'))
                if isinstance(about, dict):
                    for k, row in about.items():
                        if (k == s_aid or k.startswith(s_aid + ':')) and isinstance(row, dict):
                            if _is_adult_metadata_row(row):
                                return True
                            data_row = row.get('data') if isinstance(row.get('data'), dict) else None
                            for item in ([row, data_row] if data_row else [row]):
                                if isinstance(item.get('content_descriptors'), dict) or isinstance(item.get('is_adult'), bool):
                                    verified = True
            except (OSError, ValueError, UnicodeDecodeError):
                continue
        return not verified

    def call(self, method, args):
        if method != 'get_hero4k' or len(args) != 1 or type(args[0]) is not int or not 1 <= args[0] <= 0xffffffff:
            raise ValueError('Invalid Steam hero request')
        appid = args[0]
        if self._is_sfw_hidden(appid):
            return {'file': None, 'pending': False}
        manager = self.media_factory()
        path = manager.media / f'{appid}_hero.jpg'
        if path.is_file() and not path.is_symlink() and 50000 < path.stat().st_size <= MAX_IMAGE:
            return {'file':manager._relative(path),'pending':False}
        with self.lock:
            if self.closed or appid >= 0x80000000 or not self.work_allowed() or time.time()-self.misses.get(appid,0) < 86400:
                return {'file':None,'pending':False}
            if appid not in self.jobs and len(self.jobs) < 2:
                self.jobs.add(appid)
                self.pool.submit(self.fetch, appid)
            return {'file':None,'pending':appid in self.jobs}

    def fetch(self, appid):
        try:
            if self.closed or not self.work_allowed() or self._is_sfw_hidden(appid):
                return
            manager = self.media_factory()
            settings_path = self.root / 'settings.json'
            settings, err = _read_settings_locked_checked(settings_path)
            if err is not None:
                return
            manager._configure(settings)
            # Same media budget as videos/music; do not exceed it for header art.
            if manager._cache_bytes() + MAX_IMAGE > manager._limit_bytes:
                return
            url=f'https://shared.steamstatic.com/store_item_assets/steam/apps/{appid}/library_hero_2x.jpg'
            opener=urllib.request.build_opener(SteamOnlyRedirect())
            with opener.open(urllib.request.Request(url,headers={'User-Agent':'ContinuePC/1.0'}),timeout=15) as response:
                data=response.read(MAX_IMAGE+1)
            if len(data)>MAX_IMAGE or len(data)<50000 or not data.startswith(b'\xff\xd8\xff'):
                return
            if self.closed or not self.work_allowed() or self._is_sfw_hidden(appid):
                return
            manager.media.mkdir(exist_ok=True,parents=True)
            path=manager.media/f'{appid}_hero.jpg'
            if path.is_symlink():
                return
            tmp = path.with_name(f'{path.name}.{secrets.token_hex(6)}.tmp')
            try:
                with tmp.open('xb') as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                last_err = None
                for attempt in range(8):
                    try:
                        os.replace(tmp, path)
                        last_err = None
                        break
                    except PermissionError as exc:
                        last_err = exc
                        time.sleep(0.015 * (attempt + 1))
                if last_err is not None:
                    raise last_err
            finally:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
        except (OSError,ValueError):
            with self.lock:
                self.misses[appid]=time.time()
                if len(self.misses)>512:
                    self.misses.pop(next(iter(self.misses)))
        finally:
            with self.lock:
                self.jobs.discard(appid)

    def close(self):
        self.closed=True
        self.pool.shutdown(wait=False,cancel_futures=True)
