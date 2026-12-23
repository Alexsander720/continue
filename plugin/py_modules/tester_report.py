"""Local tester diagnostics: bounded, sanitized JSON only, never raw saves."""
from __future__ import annotations
import getpass
import json
import os
from pathlib import Path
import platform
import re
import time
import uuid
import zipfile

MAX_REPORT_BYTES = 512 * 1024
MAX_LOG_BYTES = 32768
SETTING_KEYS = ('preset', 'bg_source', 'disk_limit_gb', 'youtube_consent', 'recording_enabled',
                'theme_music_consent', 'home_live', 'home_music', 'hub_music', 'live_bg',
                'home_installed_first', 'brightness_bar', 'pdb_button', 'pdb_tiles', 'game_source', 'game_bg',
                'hide_launch_notice', 'music_provider', 'library_tabs', 'community_catalog', 'universal_steam_facts',
                'universal_screenshot', 'max_visible_facts', 'hide_duplicate_playtime', 'trophy_toast_enabled',
                'ra_enabled', 'tekken_wavu_enabled', 'media_quality', 'media_fallback', 'launch_curtain', 'pc_glyphs',
                'pc_pads', 'desktop_page', 'desktop_video', 'desktop_drive_filter', 'desktop_tidy', 'desktop_activity',
                'desktop_show_news', 'desktop_show_dlc', 'desktop_show_review', 'desktop_show_community')
CACHE_KEYS = ('cached_backgrounds', 'cached_games', 'files', 'bytes', 'disk_limit_gb', 'limit_bytes',
              'ffmpeg', 'yt_dlp', 'yt_dlp_verified', 'youtube_experimental', 'error', 'busy')

SCHEMA_KEYS = frozenset(SETTING_KEYS + CACHE_KEYS + (
    'schema', 'versions', 'plugin', 'decky', 'steamos', 'steam', 'windows', 'python', 'VERSION_ID', 'BUILD_ID',
    'language', 'settings', 'log_tail', 'games', 'background_cache', 'privacy', 'unavailable_versions',
    'appid', 'name', 'status', 'error', 'card', 'place', 'facts', 'id', 'label', 'value', 'parse_ms',
))


def home_dir():
    from ddsaves._common import deck_home
    return deck_home()


def usernames():
    values = {home_dir().name, os.environ.get('USER', ''), os.environ.get('USERNAME', '')}
    try:
        values.add(getpass.getuser())
    except (OSError, KeyError):
        pass
    return sorted(x for x in values if x and x not in ('/', '<user>'))


def steam_identities(steam_root):
    values = []
    try:
        with (Path(steam_root) / 'config/loginusers.vdf').open('rb') as stream:
            text = stream.read(262144).decode('utf-8', 'replace')
        values.extend(re.findall(r'"(?:AccountName|PersonaName)"\s+"([^"\n]+)"', text, re.I))
        for identity in re.findall(r'"(7656119\d{10})"', text):
            values.append(str(int(identity) & 0xFFFFFFFF))
    except OSError:
        pass
    return [x for x in values if x]


def sanitize(value, names=None):
    """Apply to keys too. All identities, including the author's, are private."""
    names = usernames() if names is None else names
    if isinstance(value, dict):
        return {str(k) if str(k) in SCHEMA_KEYS else sanitize(str(k), names): sanitize(v, names)
                for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize(v, names) for v in value]
    # Reader values are normally small counters, but a malformed/community
    # reader can return a SteamID as an integer.  JSON would otherwise bypass
    # all string redaction and the public STOP scanner would catch the leak.
    if isinstance(value, int) and re.fullmatch(r'7656119\d{10}', str(value)):
        return '<steamid>'
    if not isinstance(value, str):
        return value
    text = value
    text = re.sub(r'\\\\[^\\/"<>\r\n]+\\[^\\/"<>\r\n]+', r'\\\\<server>\\\\<share>', text)
    text = re.sub(r'(?i)([A-Z]:[\\/]+Users[\\/]+)[^\\/"<>\r\n]+', r'\1<user>', text)
    text = re.sub(r'(?i)\b[A-Z]:[\\/]+(?!Users[\\/]+)[^\\/"<>\r\n]+', '<path>/<secret>', text)
    text = re.sub(r'(?i)\b[A-Z]:[\\/]+', '<path>/', text)
    text = re.sub(r'/run/media/[^/"<>\r\n]+/[^/"<>\r\n]+', '/run/media/<user>/<volume>', text)
    text = re.sub(r'(/home/|/Users/|/run/media/)[^/"<>\r\n]+', r'\1<user>', text)
    text = re.sub(r'(?i)(userdata[\\/]+|SaveGames[\\/]+)\d+', r'\1<steamid>', text)
    text = re.sub(r'\b7656119\d{10}\b', '<steamid>', text)
    text = re.sub(r'\b\d{17}\b', '<steamid>', text)
    text = re.sub(r'\[U:\d+:\d+\]', '<steamid>', text, flags=re.I)
    text = re.sub(r'(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])', '<address>', text)
    text = re.sub(r'(?i)\b[0-9a-f]{2}(?::[0-9a-f]{2}){5}\b', '<address>', text)
    text = re.sub(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}', '<email>', text)
    text = re.sub(r'(?i)\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{30,}|AIza[A-Za-z0-9_-]{30,}|\d{8,10}:[A-Za-z0-9_-]{35,})\b', '<secret>', text)
    text = re.sub(r'(?i)(\bauthorization\s*[=:]\s*)(?:Bearer\s+)?[^\s,;]+', r'\1<secret>', text)
    text = re.sub(r'(?i)((?:token|password|secret|api[_-]?key|authorization)\s*[=:]\s*)[^\s,;]+', r'\1<secret>', text)
    for name in sorted(names, key=len, reverse=True):
        if not isinstance(name, str) or not name or name.startswith('<'):
            continue
        if len(name) <= 2:
            if text.casefold() == name.casefold():
                text = '<user>'
        else:
            # Underscores delimit embedded identities in generated save names.
            text = re.sub(r'(?i)(?<![A-Za-zА-Яа-яЁёІіЇїЄєҐґ0-9])(?<!<)' + re.escape(name) + r'(?![A-Za-zА-Яа-яЁёІіЇїЄєҐґ0-9])(?!>)', '<user>', text)
    return text


def privacy_names(steam_root):
    """Known local identities for reports and for errors raised while making one."""
    return usernames() + steam_identities(steam_root)


def encode(report):
    payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if len(payload.encode('utf-8')) > MAX_REPORT_BYTES:
        raise ValueError('Report exceeds the local size limit')
    return payload


def read_tail(path, count=100):
    try:
        with Path(path).open('rb') as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell() - MAX_LOG_BYTES))
            return '\n'.join(stream.read(MAX_LOG_BYTES).decode('utf-8', 'replace').splitlines()[-count:])
    except (OSError, ValueError):
        return ''


def installed(libraries):
    games = {}
    for library in libraries:
        for manifest in sorted((Path(library) / 'steamapps').glob('appmanifest_*.acf')):
            try:
                text = manifest.read_text(encoding='utf-8', errors='replace')[:65536]
                appid = int(re.search(r'"appid"\s+"(\d+)"', text)[1])
                name = re.search(r'"name"\s+"([^"\n]*)"', text)
                games[appid] = (name[1] if name else str(appid))[:180]
            except (OSError, ValueError, TypeError):
                continue
    return sorted(games.items())


def _is_sfw_hidden(plugin, appid, settings):
    if not (isinstance(settings, dict) and settings.get('sfw_mode') is True):
        return False
    sfw_fn = getattr(plugin, '_sfw_hidden', None)
    if callable(sfw_fn):
        try:
            return bool(sfw_fn(appid, settings))
        except Exception:
            return True
    adult_fn = getattr(plugin, '_adult_game', None)
    if callable(adult_fn):
        try:
            return bool(adult_fn(appid, settings))
        except Exception:
            return True
    return str(appid) in {str(x) for x in (settings.get('sfw_hidden_appids') or [])}


def game_results(libraries, readers, read, data_dir, skip_appid=None):
    results = []
    for appid, name in installed(libraries):
        if callable(skip_appid) and skip_appid(appid):
            continue
        started = time.perf_counter()
        row = {'appid': appid, 'name': name, 'status': 'unsupported', 'error': None}
        if appid in readers:
            try:
                result = read(appid, data_dir)
                if isinstance(result, dict) and result.get('error'):
                    row.update(status='error', error=str(result['error'])[:1200])
                elif result:
                    row['status'] = 'found'
                    # Do not copy arbitrary reader dicts or raw progress. The
                    # visible result is enough to reproduce UI questions.
                    save = result.get('save') or {}
                    row['card'] = {'place': save.get('place'), 'chapter': save.get('chapter'),
                                   'facts': [{k: f.get(k) for k in ('id', 'label', 'value')}
                                             for f in (result.get('facts') or [])[:40]]}
                else:
                    row['status'] = 'missing'
            except Exception as error:
                safe_err = type(error).__name__ if isinstance(error, OSError) else f'{type(error).__name__}: {error}'[:1200]
                row.update(status='error', error=safe_err)
        row['parse_ms'] = round((time.perf_counter() - started) * 1000, 3)
        results.append(row)
    return results


def versions(plugin_dir, decky, steam_root):
    result = {'plugin': None, 'decky': None, 'steamos': None, 'steam': None, 'python': platform.python_version()}
    if os.name == 'nt':
        result['windows'] = platform.version()[:100]
    try:
        result['plugin'] = json.loads((Path(plugin_dir) / 'RELEASE.json').read_text(encoding='utf-8')).get('version')
    except (OSError, ValueError, AttributeError):
        pass
    decky_version = getattr(decky, 'DECKY_VERSION', None) or os.environ.get('DECKY_VERSION')
    if isinstance(decky_version, (str, int, float)):
        result['decky'] = str(decky_version)[:100]
    try:
        text = Path('/etc/os-release').read_text(encoding='utf-8')
        fields = dict(re.findall(r'^(VERSION_ID|BUILD_ID)=(.*)$', text, re.M))
        result['steamos'] = {k: v.strip('"')[:100] for k, v in fields.items()} or None
    except OSError:
        pass
    try:
        # One manifest per channel and architecture; an update leaves the old ones behind, the newest is the running client.
        found = []
        for manifest in sorted((Path(steam_root) / 'package').glob('steam_client_*.manifest'))[:16]:
            with manifest.open(encoding='utf-8', errors='replace') as stream:
                version = re.search(r'"version"\s+"(\d{6,12})"', stream.read(4096))
            if version:
                found.append(int(version[1]))
        result['steam'] = str(max(found)) if found else None
    except (OSError, TypeError):
        pass
    return result


def collect(plugin, settings, decky, data_dir):
    from ddsaves._common import lang, steam_libraries
    import deck_saves
    manager = getattr(plugin, '_standalone_media', None)
    cache = manager.status() if manager is not None else {'cached_backgrounds': 0, 'busy': False}
    # Inspect only this plugin logger's file handler; never Decky's global log.
    logs = []
    for handler in getattr(decky.logger, 'handlers', []):
        filename = getattr(handler, 'baseFilename', None)
        if filename:
            logs.append(read_tail(filename))
    sfw_on = isinstance(settings, dict) and settings.get('sfw_mode') is True
    skip_fn = (lambda aid: _is_sfw_hidden(plugin, aid, settings)) if sfw_on else None
    safe_settings = {}
    for k in SETTING_KEYS:
        if k not in settings:
            continue
        val = settings[k]
        if sfw_on and k in ('game_bg', 'game_source') and isinstance(val, dict):
            val = {
                aid_k: aid_v for aid_k, aid_v in val.items()
                if not (str(aid_k).isdigit() and _is_sfw_hidden(plugin, int(aid_k), settings))
            }
        safe_settings[k] = val
    safe_cache = {k: cache[k] for k in CACHE_KEYS if k in cache}
    if sfw_on and isinstance(safe_cache.get('files'), list):
        safe_cache['files'] = [
            f for f in safe_cache['files']
            if not (isinstance(f, str) and re.match(r'^([1-9][0-9]{0,9})(?:[_\-.]|$)', f)
                    and _is_sfw_hidden(plugin, int(re.match(r'^([1-9][0-9]{0,9})', f).group(1)), settings))
        ]
    libs = []
    steam_root = plugin._steam_root()
    if steam_root:
        sr_path = Path(steam_root)
        if not sr_path.is_symlink() and (sr_path / 'steamapps').is_dir():
            libs.append(sr_path)
            vdf = sr_path / 'steamapps' / 'libraryfolders.vdf'
            try:
                if not vdf.is_symlink() and vdf.is_file():
                    text = vdf.read_text(encoding='utf-8', errors='replace')[:262144]
                    for m in re.findall(r'"path"\s+"([^"\n]+)"', text):
                        cand = Path(m.replace('\\\\', '\\'))
                        if not cand.is_symlink() and (cand / 'steamapps').is_dir():
                            libs.append(cand)
            except OSError:
                pass
    for lib in steam_libraries():
        if lib not in libs:
            libs.append(lib)
    report = {'schema': 1, 'versions': versions(plugin._plugin_dir(), decky, steam_root),
              'language': lang(), 'settings': safe_settings,
              'log_tail': '\n'.join(logs)[-MAX_LOG_BYTES:],
              'games': game_results(libs, deck_saves.READERS, deck_saves.read, data_dir, skip_appid=skip_fn),
              'background_cache': safe_cache,
              'privacy': 'Only this reviewed JSON is saved. No save files, account IDs, usernames, or media files.',
              'unavailable_versions': 'null means not available locally; no external requests were made'}
    return sanitize(report, privacy_names(steam_root))


def windows_known_folder(folder_id):
    import ctypes
    import os
    if os.name!='nt':return None
    guid=(ctypes.c_byte*16).from_buffer_copy(uuid.UUID(folder_id).bytes_le)
    result=ctypes.c_void_p()
    shell=ctypes.WinDLL('shell32',use_last_error=True)
    shell.SHGetKnownFolderPath.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_void_p,ctypes.POINTER(ctypes.c_void_p)]
    shell.SHGetKnownFolderPath.restype=ctypes.c_long
    if shell.SHGetKnownFolderPath(ctypes.byref(guid),0,None,ctypes.byref(result))!=0:return None
    try:return Path(ctypes.wstring_at(result))
    finally:
        ole=ctypes.WinDLL('ole32');ole.CoTaskMemFree.argtypes=[ctypes.c_void_p];ole.CoTaskMemFree(result)


def save(payload, home=None):
    # Saving accepts only the already-reviewed JSON text from the server token.
    if len(payload.encode('utf-8')) > MAX_REPORT_BYTES:
        raise ValueError('Report exceeds the local size limit')
    json.loads(payload)
    directories=[]
    if home is None:
        for folder in ('B4BFCC3A-DB2C-424C-B029-7FE99A87C641','374DE290-123F-4565-9164-39C4925E467B'):
            try:
                directory=windows_known_folder(folder)
                if directory:directories.append(directory)
            except (OSError,AttributeError):pass
    home = Path(home) if home is not None else home_dir()
    directories.extend(home/name for name in ('Desktop','Downloads'))
    errors = []
    for directory in dict.fromkeys(directories):
        if not directory.is_dir():
            continue
        destination = directory / ('continue-report-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8] + '.zip')
        try:
            with zipfile.ZipFile(destination, 'x', zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('report.json', payload.encode('utf-8'))
            return destination
        except OSError as error:
            errors.append(type(error).__name__)
            try:
                destination.unlink(missing_ok=True)
            except OSError:
                pass
    raise OSError('No writable Desktop/Downloads folder: ' + ', '.join(errors))
