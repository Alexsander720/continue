"""Continue? public Desktop Big Picture service. Packaged as pc/gamehub_bp.py.

This entrypoint requires an application RELEASE.json. It never imports the
owner's service or hub. Commands: run, stop, status [--json], bundle.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import concurrent.futures
import hashlib
import hmac
import importlib.util
import json
import logging
import logging.handlers
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import sys
import tempfile
import threading
import time
import types
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger('continue_pc')
MEDIA_TYPES = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp',
               '.mp4': 'video/mp4', '.webm': 'video/webm', '.mp3': 'audio/mpeg', '.ogg': 'audio/ogg',
               '.opus': 'audio/ogg', '.m4a': 'audio/mp4', '.svg': 'image/svg+xml'}


_LOCAL_PATH_LOCKS = {}
_LOCAL_PATH_LOCKS_GUARD = threading.Lock()


_CURTAIN_STEAM_FILE_LIMIT = 512 * 1024
_CURTAIN_LIBRARY_LIMIT = 64


def _curtain_libraries(common):
    # steam_libraries() probes every VDF path before returning. Count candidates
    # here, including missing directories, without resolving or probing them.
    libraries = dict.fromkeys(common.steam_roots()[:_CURTAIN_LIBRARY_LIMIT])
    for root in tuple(libraries):
        for directory in ('steamapps', 'config'):
            if len(libraries) >= _CURTAIN_LIBRARY_LIMIT:
                return libraries
            try:
                vdf = root / directory / 'libraryfolders.vdf'
                raw = common.read_prefix(vdf, _CURTAIN_STEAM_FILE_LIMIT + 1)
                if len(raw) > _CURTAIN_STEAM_FILE_LIMIT:
                    continue
                text = raw.decode('utf-8-sig')
            except (OSError, ValueError):
                continue
            for match in re.finditer(r'"path"\s+"([^"\r\n\x00]+)"', text):
                library = Path(match[1].replace('\\\\', '\\'))
                if not library.is_absolute() or '..' in library.parts:
                    continue
                libraries[library] = None
                if len(libraries) >= _CURTAIN_LIBRARY_LIMIT:
                    return libraries
    return libraries


def _curtain_install_dir(appid):
    """Best-effort Steam folder hint. Never use a client-supplied path."""
    if type(appid) is not int or not 0 < appid <= 0xffffffff:
        return None
    try:
        from ddsaves import _common
        libraries = _curtain_libraries(_common)
    except (ImportError, OSError, TypeError, ValueError):
        return None
    limit = _CURTAIN_STEAM_FILE_LIMIT
    for library in libraries:
        try:
            manifest = Path(library) / 'steamapps' / f'appmanifest_{appid}.acf'
            # read_prefix rejects linked ancestors, junctions and non-regular files.
            raw = _common.read_prefix(manifest, limit + 1)
            if len(raw) > limit:
                continue
            text = raw.decode('utf-8-sig')
            ids = re.findall(r'(?im)^[ \t]*"appid"[ \t]+"([^"\r\n]*)"[ \t]*\r?$', text)
            folders = re.findall(r'(?im)^[ \t]*"installdir"[ \t]+"([^"\r\n]*)"[ \t]*\r?$', text)
            if ids != [str(appid)] or len(folders) != 1:
                continue
            folder = folders[0]
            if (re.fullmatch(r'[^\\/:*?"<>|\x00-\x1f]{1,255}', folder)
                    and folder == folder.strip() and not folder.endswith('.')):
                return folder
        except (ImportError, OSError, TypeError, ValueError):
            continue
    return None


def _path_lock(path):
    try:
        import public_preferences as _pp
        return _pp.lock_for_path(path)
    except Exception:
        key = os.path.normcase(os.path.abspath(str(path)))
        with _LOCAL_PATH_LOCKS_GUARD:
            lk = _LOCAL_PATH_LOCKS.get(key)
            if lk is None:
                lk = threading.RLock()
                _LOCAL_PATH_LOCKS[key] = lk
            return lk


def read_json(path, default=None, *, raise_on_io_error=False):
    p = Path(path)
    last_err = None
    with _path_lock(p):
        for attempt in range(5):
            try:
                text = p.read_text(encoding='utf-8-sig')
                if not text.strip():
                    if raise_on_io_error:
                        raise ValueError('Malformed empty JSON file')
                    return default if default is not None else {}
                return json.loads(text)
            except FileNotFoundError:
                return default if default is not None else {}
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.01 * (attempt + 1))
            except OSError:
                if raise_on_io_error:
                    raise
                return default if default is not None else {}
            except (ValueError, UnicodeDecodeError):
                if raise_on_io_error:
                    raise
                return default if default is not None else {}
    if raise_on_io_error and last_err is not None:
        raise last_err
    return default if default is not None else {}


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _path_lock(path):
        fd, tmp_name = tempfile.mkstemp(prefix='.' + path.stem + '.', suffix='.tmp', dir=str(path.parent))
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(json.dumps(value, ensure_ascii=False) + '\n')
                fh.flush()
                os.fsync(fh.fileno())
            last_err = None
            for attempt in range(12):
                try:
                    os.replace(str(tmp), str(path))
                    last_err = None
                    break
                except PermissionError as exc:
                    last_err = exc
                    time.sleep(0.015 * (attempt + 1))
            if last_err is not None:
                raise last_err
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise


def is_windows():
    return sys.platform == 'win32'


def default_root():
    if is_windows():
        return Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData/Local') / 'Continue'
    data_home = os.environ.get('XDG_DATA_HOME', '')
    anchor = Path(data_home) if os.path.isabs(data_home) else Path.home() / '.local/share'
    return anchor / 'continue-bp'


def steam_registry_path():
    """Thin read-only wrapper; fixtures supply Config.steam explicitly."""
    if not is_windows():
        shared = str(Path(__file__).resolve().parents[1] / 'plugin/py_modules')
        if shared not in sys.path:
            sys.path.insert(0, shared)
        from ddsaves._common import real_root, steam_root_candidates
        home = Path.home()
        candidates = steam_root_candidates(home)
        return real_root(next((p for p in candidates if (p / 'steamapps').is_dir()), candidates[0]))
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as key:
        return Path(winreg.QueryValueEx(key, 'SteamPath')[0])


class Config:
    def __init__(self, app, root=None, steam=None, cdp_port=8080, media_port=8793):
        self.app = Path(app).resolve()
        self.root = Path(root or default_root()).resolve()
        marker = read_json(self.app / 'RELEASE.json')
        if marker.get('channel') != 'public' or not re.fullmatch(r'\d+\.\d+\.\d+', str(marker.get('version', ''))):
            raise ValueError('A public RELEASE.json is required')
        self.version = marker['version']
        self.plugin = self.app / 'plugin'
        self.steam = Path(steam).resolve() if steam else steam_registry_path().resolve()
        self.cdp_port, self.media_port = int(cdp_port), int(media_port)
        self.data, self.logs = self.root / 'data', self.root / 'logs'
        self.ready = self.root / 'service_ready.json'
        self.cef = 'http://127.0.0.1:%s' % self.cdp_port
        self.media_url = 'http://127.0.0.1:%s/' % self.media_port
        self.token = secrets.token_hex(32)


def setup_logging(config):
    config.logs.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(config.logs / 'bp.log', maxBytes=512000, backupCount=3, encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


class ServiceLock:
    """Cross-process, non-blocking lock scoped to one Continue data root."""

    def __init__(self, root):
        self.path = Path(root) / 'service.lock'
        self.file = None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open('a+b', buffering=0)
        try:
            if handle.seek(0, os.SEEK_END) == 0:
                handle.write(b'\0')
            handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, IOError):
            handle.close()
            return False
        self.file = handle
        return True

    def close(self):
        handle, self.file = self.file, None
        if handle is None:
            return
        try:
            handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        except (OSError, IOError):
            pass
        handle.close()


class HeaderLimit(Exception):
    pass


class LimitedReader:
    def __init__(self, stream):
        self.stream, self.used = stream, 0

    def readline(self, limit=-1):
        line = self.stream.readline(min(limit if limit >= 0 else 16385, 16385 - self.used))
        self.used += len(line)
        if self.used > 16384 or (line and not line.endswith(b'\n')):
            raise HeaderLimit()
        return line

    def __getattr__(self, name):
        return getattr(self.stream, name)


class MediaHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def setup(self):
        self.request.settimeout(5)
        super().setup()
        self.rfile = LimitedReader(self.rfile)

    def handle_one_request(self):
        self.rfile.used = 0
        try:
            super().handle_one_request()
        except HeaderLimit:
            self.requestline = getattr(self, 'requestline', '')
            self.request_version = getattr(self, 'request_version', 'HTTP/1.0')
            self.command = getattr(self, 'command', None)
            self.send_error(431, 'Headers too large')
            self.close_connection = True

    def log_message(self, *_args):
        pass

    def parse_request(self):
        # BaseHTTPRequestHandler normalizes // before dispatch. Check original.
        target = self.raw_requestline.split(b' ')[1:2]
        if target and (not target[0].startswith(b'/') or target[0].startswith(b'//')):
            self.request_version, self.requestline, self.command = 'HTTP/1.0', '', None
            self.send_error(400)
            return False
        if not super().parse_request():
            return False
        valid = {'127.0.0.1:%s' % self.server.server_port, 'localhost:%s' % self.server.server_port}
        if len(self.headers.get_all('Host', [])) != 1 or self.headers.get('Host') not in valid:
            self.send_error(403, 'Loopback Host required')
            return False
        return True

    def _is_sfw_hidden(self, appid):
        check = getattr(self.server, 'sfw_hidden_check', None)
        if callable(check):
            try:
                return bool(check(appid))
            except Exception:
                return True
        backend = getattr(self.server, 'backend', None)
        if backend is not None and hasattr(backend, 'is_sfw_hidden'):
            try:
                return bool(backend.is_sfw_hidden(appid))
            except Exception:
                return True
        data_dir = getattr(self.server, 'data', None)
        if data_dir is None:
            return False
        data_dir = Path(data_dir)
        sp = next((p for p in (data_dir.parent / 'settings.json', data_dir / 'settings.json') if os.path.lexists(str(p))), None)
        if sp is None:
            return False
        try:
            saved = read_json(sp, raise_on_io_error=True)
            if not isinstance(saved, dict):
                return True
        except (OSError, ValueError, UnicodeDecodeError):
            return True
        if saved.get('sfw_mode') is not True:
            return False
        about = read_json(data_dir / 'about.json')
        try:
            from sfw import is_sfw_hidden_cached
            return is_sfw_hidden_cached(appid, about, saved, require_verified=True)
        except ImportError:
            s_aid = str(int(appid))
            hidden = saved.get('sfw_hidden_appids')
            if isinstance(hidden, list) and any(not isinstance(x, bool) and str(x) == s_aid for x in hidden):
                return True
            verified = int(appid) >= 0x80000000
            if isinstance(about, dict):
                for k, row in about.items():
                    if (k == s_aid or k.startswith(s_aid + ':')) and isinstance(row, dict):
                        data_row = row.get('data') if isinstance(row.get('data'), dict) else None
                        for item in ([row, data_row] if data_row else [row]):
                            if any(item.get(f) is True for f in ('is_adult', 'adult_only', 'is_adult_only', 'adult', 'adult_game')):
                                return True
                            cd = item.get('content_descriptors')
                            ids = cd.get('ids', []) if isinstance(cd, dict) else []
                            if isinstance(ids, list) and any(type(x) in (int, str) and str(x) in ('3', '4') for x in ids):
                                return True
                            if isinstance(cd, dict) or isinstance(item.get('is_adult'), bool):
                                verified = True
            return not verified

    @staticmethod
    def _blocked_media_rel_parts(handler, rel_parts):
        if not rel_parts:
            return True
        top = rel_parts[0].lower()
        if top in ('hub', 'own'):
            return True
        if top in ('media', 'hero4k', 'trophies', 'icons', 'game_icons', 'scenes') and len(rel_parts) >= 2:
            mm = re.match(r'^([1-9][0-9]{0,9})(?:[_\-.]|$)', rel_parts[1])
            sfw_fn = getattr(handler, '_is_sfw_hidden', None)
            if mm and callable(sfw_fn) and sfw_fn(int(mm.group(1))):
                return True
        return False

    def resolve(self):
        path = urllib.parse.unquote(self.path.split('?', 1)[0])
        if (not path.startswith('/') or path.startswith('//') or re.search(r'%[0-9a-fA-F]{2}', path)
                or any(c in path for c in ('\\', ':', '\x00'))):
            return None
        parts = path[1:].split('/')
        if any(p in ('', '.', '..') or p.endswith('.') or p.endswith(' ') for p in parts):
            return None
        if MediaHandler._blocked_media_rel_parts(self, parts):
            return None
        root = self.server.data.resolve()
        candidate = root.joinpath(*parts)
        try:
            p = candidate
            while p != root:
                info = p.lstat()
                tag = getattr(info, 'st_reparse_tag', 0)
                is_link = (bool(tag & 0x20000000) or tag in (getattr(stat, 'IO_REPARSE_TAG_SYMLINK', 0xA000000C),
                                   getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', 0xA0000003))) if tag else bool(getattr(info, 'st_file_attributes', 0) & 0x400)
                if p.is_symlink() or stat.S_ISLNK(getattr(info, 'st_mode', 0)) or is_link:
                    return None  # symlinks and NTFS junctions, OneDrive cloud-safe
                p = p.parent
            resolved = candidate.resolve(strict=True)
            if root not in resolved.parents or resolved.suffix.lower() not in MEDIA_TYPES or not resolved.is_file():
                return None
            # Re-verify against canonical resolved NTFS/POSIX path (blocks case/8.3/alias bypasses).
            if MediaHandler._blocked_media_rel_parts(self, resolved.relative_to(root).parts):
                return None
            return resolved
        except (OSError, ValueError):
            return None

    def _allowed_cors_origin(self):
        headers = getattr(self, 'headers', None)
        origin = (headers.get('Origin') or '').strip() if headers else ''
        if not origin:
            return None
        port = getattr(getattr(self, 'server', None), 'server_port', None)
        allowed_origins = {
            'https://steamloopback.host',
            'http://steamloopback.host',
        }
        if port:
            allowed_origins.add(f'http://127.0.0.1:{port}')
            allowed_origins.add(f'http://localhost:{port}')
        return origin if origin.lower() in allowed_origins else None

    def _send_cors_headers(self):
        if getattr(self, '_cors_headers_sent', False):
            return
        origin = MediaHandler._allowed_cors_origin(self)
        if origin:
            self._cors_headers_sent = True
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Vary', 'Origin')
            self.send_header('Access-Control-Allow-Private-Network', 'true')

    def end_headers(self):
        MediaHandler._send_cors_headers(self)
        try:
            super().end_headers()
        finally:
            self._cors_headers_sent = False

    def do_OPTIONS(self):
        origin = MediaHandler._allowed_cors_origin(self)
        if not origin:
            self.send_error(403, 'Cross-site preflight rejected')
            return
        self.send_response(204)
        MediaHandler._send_cors_headers(self)
        self.send_header('Access-Control-Allow-Methods', 'GET, HEAD, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Range, Content-Type')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def _is_cross_site_post(self):
        """Reject cross-site browser POSTs (CSRF) while allowing Steam loopback and local CLI clients."""
        origin = (self.headers.get('Origin') or '').strip()
        if origin:
            return not MediaHandler._allowed_cors_origin(self)
        fetch_site = (self.headers.get('Sec-Fetch-Site') or '').strip().lower()
        if fetch_site == 'cross-site':
            return True
        return False

    def _card_layout_request(self, post=False, body=True):
        match = re.fullmatch(r'/api/card_layout/([^/]+)(/reset)?', self.path.split('?', 1)[0])
        if not match:
            return False
        if not hasattr(self.server, 'backend'):
            self.send_error(503)
            return True
        try:
            import card_layout
            appid = card_layout.validate_appid(match.group(1))
            if match.group(2) and not post:
                self.send_error(405)
                return True
            sfw_check = getattr(self, '_is_sfw_hidden', None)
            if callable(sfw_check) and sfw_check(int(appid)):
                self.send_error(404)
                return True
            args = [appid]
            method = 'get_card_layout'
            if post:
                length = int(self.headers.get('Content-Length') or 0)
                if not 0 <= length <= card_layout.MAX_BYTES:
                    self.send_error(413)
                    return True
                payload = self.rfile.read(length)
                if match.group(2):
                    method = 'reset_card_layout'
                else:
                    parsed = json.loads(payload.decode('utf-8'))
                    if not isinstance(parsed, dict):
                        raise ValueError('Expected a card_layout object')
                    args.append(parsed)
                    method = 'set_card_layout'
            result = self.server.backend.call(method, args)
            raw = json.dumps(result).encode('utf-8')
        except OSError:
            raw_err = json.dumps({'error': 'Card layout storage temporarily unavailable'}).encode('utf-8')
            self.send_response(503)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw_err)))
            self.end_headers()
            if body:
                self.wfile.write(raw_err)
            return True
        except (ValueError, TypeError, UnicodeError, RecursionError):
            self.send_error(400)
            return True
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        if body:
            self.wfile.write(raw)
        return True

    def _drop_unread_body(self, limit=65536):
        """Read a small unread request body before an early reply: on Windows, closing with unread bytes resets the
        connection and the client sees an abort instead of our status code."""
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            return
        if 0 < length <= limit:
            try:
                self.rfile.read(length)
            except OSError:
                pass

    def do_POST(self):
        if MediaHandler._is_cross_site_post(self):
            MediaHandler._drop_unread_body(self)
            self.send_error(403, 'Cross-site POST rejected')
            return
        if self._card_layout_request(post=True):
            return

        tokens = self.headers.get_all('X-Continue-Token', [])
        if self.path == '/__continue_stop' and not (
                len(tokens) == 1 and isinstance(tokens[0], str)
                and re.fullmatch(r'[a-f0-9]{64}', tokens[0])
                and hmac.compare_digest(tokens[0], self.server.token)):
            self.send_error(403)
            return
        if self.path == '/__continue_stop':
            self.send_response(204)
            self.send_header('Content-Length', '0')
            self.end_headers()
            self.server.stop_event.set()
            return
        if self.path.split('?', 1)[0] in ('/api/launch_curtain', '/api/launch_curtain/dismiss'):
            try:
                length = int(self.headers.get('Content-Length') or 0)
                if length < 0 or length > 6 * 1024 * 1024:
                    MediaHandler._drop_unread_body(self)
                    self.send_error(413)
                    return
                body = self.rfile.read(length) if length > 0 else b'{}'
                data = json.loads(body.decode('utf-8', 'replace'))
                if not isinstance(data, dict):
                    raise ValueError('Expected JSON object')
                import launch_curtain
                dismiss = self.path.split('?', 1)[0] == '/api/launch_curtain/dismiss'
                aid_raw = data.get('appid')
                from sfw import valid_appid
                if not dismiss and not valid_appid(aid_raw):
                    self.send_error(400)
                    return
                # Invalidate old art even if this launch is suppressed. Dismiss
                # remains available without an AppID after opt-out.
                res = None
                if dismiss and 'order' not in data:
                    launch_curtain.dismiss()
                    res = {'ok': True, 'started': False, 'dismissed': True}
                else:
                    ticket = launch_curtain.reserve(data.get('order'))
                    if ticket is None or self.server.stop_event.is_set():
                        res = {'ok': True, 'started': False}
                    elif dismiss:
                        res = {'ok': True, 'started': False, 'dismissed': True}
                backend_obj = getattr(self.server, 'backend', None)
                settings_obj = backend_obj.call('get_settings', []) if res is None and backend_obj is not None else {}
                expected_dir = None
                if res is None and isinstance(settings_obj, dict) and settings_obj.get('launch_curtain') is True:
                    expected_dir = _curtain_install_dir(aid_raw)
                # The settings bridge can block while an SFW change is committed.
                if res is None and MediaHandler._is_sfw_hidden(self, int(aid_raw)):
                    self.send_error(404)
                    return
                if res is None and (not isinstance(settings_obj, dict) or settings_obj.get('launch_curtain') is not True):
                    raw = json.dumps({'ok': True, 'started': False, 'disabled': True}).encode('utf-8')
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(raw)))
                    self._send_cors_headers()
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                if res is None:
                    res = launch_curtain.start_curtain(
                        generation=ticket, shutdown=self.server.stop_event,
                        bmp_b64=data.get('bmp_b64'),
                        clean_scene=bool(data.get('clean_scene')),
                        expected_dir=expected_dir,
                        reduced_motion=data.get('reduced_motion') is True,
                        accent_hex=launch_curtain.validate_accent_hex(data.get('accent_hex')),
                        title=str(data.get('title') or ''),
                        max_wait_s=1.4 if data.get('preview_only') is True else 9.0,
                        preview_only=data.get('preview_only') is True,
                        fade_s=0.2 if data.get('fade_s') == 0.2 else 0.55,
                        monitor_rect=launch_curtain.validate_monitor_rect(data.get('monitor_rect')),
                    )
            except (ValueError, KeyError, UnicodeDecodeError, OverflowError, RecursionError):
                self.send_error(400)
                return
            except Exception:
                self.send_error(500)
                return
            raw = json.dumps(res).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(raw)
            return
        m = re.fullmatch(r'/api/note/(\d{1,10})', self.path.split('?', 1)[0])
        if m and hasattr(self.server, 'notes'):
            if MediaHandler._is_sfw_hidden(self, int(m.group(1))):
                self.send_error(404)
                return
            try:
                length = int(self.headers.get('Content-Length') or 0)
                if length < 0 or length > 4096:
                    self.send_error(413)
                    return
                body = self.rfile.read(length) if length > 0 else b''
                data = json.loads(body.decode('utf-8', 'replace'))
                if not isinstance(data, dict):
                    raise ValueError('Expected a note object')
                note = data.get('note', data.get('text', ''))
                controls = data.get('controls', '')
                if not isinstance(note, str) or not isinstance(controls, str):
                    raise ValueError('Note and controls must be strings')
            except (ValueError, KeyError, UnicodeDecodeError, OverflowError, RecursionError):
                self.send_error(400)
                return
            try:
                stored = self.server.notes.set_entry(m.group(1), note, controls)
            except ValueError:
                self.send_error(400)
                return
            except OSError:
                raw = json.dumps({'error': 'Notes storage temporarily unavailable'}).encode('utf-8')
                self.send_response(503)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            raw = json.dumps(stored or {'note': '', 'controls': '', 'updated_at': None}).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        MediaHandler._drop_unread_body(self)
        self.send_error(403)

    def do_HEAD(self):
        self.do_GET(False)

    def do_GET(self, body=True):
        if self._card_layout_request(body=body):
            return
        if self.path == '/__continue_health':
            raw = json.dumps({'service': 'ContinueBigPicture', 'pid': os.getpid(), 'version': self.server.version,
                              'injection': self.server.injection_state}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            if body:
                self.wfile.write(raw)
            return
        m = re.fullmatch(r'/api/note/(\d{1,10})', self.path.split('?', 1)[0])
        if m and hasattr(self.server, 'notes'):
            if MediaHandler._is_sfw_hidden(self, int(m.group(1))):
                self.send_error(404)
                return
            try:
                entry = self.server.notes.get_entry(m.group(1))
            except ValueError:
                self.send_error(400)
                return
            except OSError:
                raw = json.dumps({'error': 'Notes storage temporarily unavailable'}).encode('utf-8')
                self.send_response(503)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                if body:
                    self.wfile.write(raw)
                return
            raw = json.dumps(entry).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            if body:
                self.wfile.write(raw)
            return
        m2 = re.fullmatch(r'/api/screenshot/(\d{1,10})', self.path.split('?', 1)[0])
        if m2 and hasattr(self.server, 'screenshot_provider'):
            try:
                result = self.server.screenshot_provider(int(m2.group(1)))
            except Exception:
                self.send_error(500)
                return
            if not result.get('ok'):
                self.send_error(404)
                return
            mime = result.get('mime', 'image/jpeg')
            import base64
            try:
                prefix = 'data:' + mime + ';base64,'
                data_url = result['data_url']
                img_bytes = base64.b64decode(data_url[len(prefix):])
            except Exception:
                self.send_error(500)
                return
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(img_bytes)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self._send_cors_headers()
            self.end_headers()
            if body:
                self.wfile.write(img_bytes)
            return
        path = self.resolve()
        if path is None:
            self.send_error(404)
            return
        try:
            stream = path.open('rb')
        except OSError:
            self.send_error(404)
            return
        with stream:
            size = os.fstat(stream.fileno()).st_size
            start, end, partial = 0, size - 1, False
            value = self.headers.get('Range')
            if value:
                match = re.fullmatch(r'bytes=(\d{0,18})-(\d{0,18})', value)
                invalid = not match or not any(match.groups()) or size == 0
                if not invalid:
                    first, last = match.groups()
                    if first:
                        start = int(first)
                        end = min(int(last), size - 1) if last else size - 1
                    else:
                        invalid = int(last) == 0
                        start = max(0, size - int(last))
                    invalid = invalid or start > end
                if invalid:
                    self.send_response(416)
                    self.send_header('Content-Range', 'bytes */%s' % size)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                partial = True
            self.send_response(206 if partial else 200)
            if partial:
                self.send_header('Content-Range', 'bytes %s-%s/%s' % (start, end, size))
            self.send_header('Content-Type', MEDIA_TYPES[path.suffix.lower()])
            self.send_header('Content-Length', str(max(0, end - start + 1)))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'max-age=86400')
            self._send_cors_headers()
            self.end_headers()
            if body:
                try:
                    stream.seek(start)
                    left = end - start + 1
                    while left > 0:
                        block = stream.read(min(left, 65536))
                        if not block:
                            break
                        self.wfile.write(block)
                        left -= len(block)
                except (OSError, ConnectionError):
                    pass


class _LoopbackHTTPServer(ThreadingHTTPServer):
    request_queue_size = 64


def media_server(data, port, token='', stop_event=None, version='fixture'):
    server = _LoopbackHTTPServer(('127.0.0.1', int(port)), MediaHandler)
    server.daemon_threads = True
    server.data, server.token, server.version = Path(data), token, version
    server.injection_state = 'waiting_steam'
    server.stop_event = stop_event or threading.Event()
    return server


def build_bundle(config):
    src = (config.plugin / 'dist/index.js').read_text(encoding='utf-8')
    body = src[src.index('const React = window.SP_REACT;'):src.index('var index = DFL.definePlugin(')]
    body, count = re.subn(r'^const DATA = .*;$', 'const DATA = %s;' % json.dumps(config.media_url), body, flags=re.M)
    if count != 1:
        raise ValueError('Expected single DATA declaration')
    achievement_row = '  if (ach?.got > 0) facts.push({ icon: card.ach_icon || "trophy", label: t("achievements"), value: `${ach.got} / ${ach.total} · ${completionPercent(ach.got, ach.total)}%`, full: ach.got >= ach.total });'
    if body.count(achievement_row) != 1:
        raise ValueError('Expected single native achievement fact row')
    body = body.replace(
        achievement_row,
        achievement_row.replace('if (ach?.got > 0)', 'if (ach?.got > 0 && card.display?.achievements !== false)')
        + '\n  if ((ach?.latest || card.universal?.last_achievement_name) && card.display?.latest_achievement !== false) '
        + 'facts.push({icon: ach?.latest ? ach.latest.icon : "trophy", label: t("last_achievement"), value: ach?.latest ? ach.latest.name : card.universal.last_achievement_name});',
    )
    for original, replacement in [
        ('usePlayBarHltb(rootRef, card && !sfwHidden ? pbItems : []);', 'usePcPlaytimeVisibility(rootRef, !sfwHidden && card?.display?.playtime === false);\n  usePlayBarHltb(rootRef, card && !sfwHidden && card.display?.playtime !== false ? pbItems : []);'),
        ('  const detail = block.title ? (lead || "") : lead;', '  const detail = card.display?.description === false ? "" : (block.title ? (lead || "") : lead);'),
        ('    if (audioFor === appid) return;', '    if (audioFor === appid && (audio || musicTimer)) return;'),
        ('        fadeTo(a, 0.5);', '        fadeTo(a, Math.max(0,Math.min(1,settings.music_volume ?? 0.4)));'),
        ('h("video", { key: videoRel, ref: videoRef, className: "gh-bg", src: DATA + videoRel,', 'h("video", { key: videoRel, ref: videoRef, className: "gh-bg", crossOrigin: "anonymous", src: DATA + videoRel,'),
        ('h("img", { className: "gh-bg", src: DATA + card.media.wall })', 'h("img", { className: "gh-bg", crossOrigin: "anonymous", src: DATA + card.media.wall })'),
    ]:
        if body.count(original) != 1:
            raise ValueError('Expected single public panel display insertion')
        body = body.replace(original, replacement)
    here = config.app / 'pc'
    prelude = (here / 'bp_prelude.js').read_text(encoding='utf-8')
    controls = (here / 'bp_public_controls.js').read_text(encoding='utf-8')
    settings_ui = (here / 'bp_public_settings.js').read_text(encoding='utf-8')
    controls = controls.replace('__PC_GAME_STYLES__', json.dumps(read_json(config.plugin / 'assets/game_styles.json'), ensure_ascii=False))
    # Author-licensed vectors are embedded once; glyph selection never requests a network asset.
    pack = here / 'assets/controller_glyphs'
    controller_glyphs = {}
    for family, buttons in read_json(pack / 'manifest.json').get('sets', {}).items():
        controller_glyphs[family] = {}
        for key, relative in buttons.items():
            vector = (pack / relative).resolve()
            if not vector.is_relative_to(pack.resolve()) or vector.suffix != '.svg':
                raise ValueError('Unexpected controller glyph path')
            controller_glyphs[family][key] = 'data:image/svg+xml,' + urllib.parse.quote(vector.read_text(encoding='utf-8'), safe='')
    controls = controls.replace('__PC_CONTROLLER_GLYPHS__', json.dumps(controller_glyphs))
    controls = controls.replace('__PC_ICON_NAMES__', json.dumps(sorted(file.stem for file in (config.plugin / 'assets/icons').glob('*.svg'))))
    suffix = (here / 'bp_suffix.js').read_text(encoding='utf-8')
    desktop = '\n'.join((here / name).read_text(encoding='utf-8') for name in (
        'desktop_page.js', 'desktop_drives.js', 'desktop_tidy.js',
    ))
    version = hashlib.sha256((prelude + body + controls + settings_ui + suffix + desktop).encode()).hexdigest()[:12]
    # Publish readiness only after every adapter has started. A late exception
    # must leave no successful marker, including when the caller disconnects.
    finish = '\nwindow.__ghPC.ver = %s;\n' % json.dumps(version)
    return '(() => {\nif (window.__ghPC) window.__ghPC.ver = null;\n' + prelude + '\n' + body + '\n' + controls + '\n' + settings_ui + '\n' + suffix + '\n' + desktop + finish + '\n})();', version


class Backend:
    PUBLIC = {'get_card_layout', 'set_card_layout', 'reset_card_layout', 'get_card', 'get_about', 'get_hltb', 'get_settings', 'set_setting', 'set_game_bg', 'get_power', 'get_drive_filter', 'get_desktop_achievement_icons',
              'get_aliases', 'get_music_map', 'get_music_files', 'get_status', 'set_lang', 'get_media_status',
              'set_game_source', 'refresh_media', 'set_media_context', 'clear_media_cache', 'install_ytdlp',
              'check_update', 'apply_pc_update', 'pc_update_status', 'preview_tester_report', 'save_tester_report', 'ensure_blank_movie', 'get_protondb', 'get_theme',
              'get_pc_media_status', 'media_job_status', 'update_music_loader',
              'get_resume_note', 'get_resume_entry', 'set_resume_note', 'get_universal_facts', 'get_universal_screenshot', 'collect_save_request_bundle',
              'export_profile', 'import_profile', 'export_profile_file', 'import_latest_profile',
              'lan_share_start', 'lan_share_status', 'lan_share_stop', 'lan_share_discover', 'lan_receive_profile',
              'get_non_steam_link', 'set_non_steam_link', 'get_custom_emu_roots', 'set_custom_emu_roots',
              'get_trophies', 'set_ra_credentials', 'import_community_reader', 'get_community_catalog', 'refresh_community_catalog',
              'import_scene_pack', 'remove_scene_pack',
              'test_launch_curtain',
              'poll_trophy_toasts', 'test_trophy_toast',
              'refresh_tekken_wavu'}

    def __init__(self, config):
        self.config = config
        self.gate = threading.RLock()  # shared settings mutations are ordered
        self._tidy_icon_gate = threading.Lock()
        self._tidy_icon_slots = threading.BoundedSemaphore(4)
        self._tidy_icon_cache = {}
        self.theme_gate = threading.Lock()
        self.update_gate = threading.Lock()
        self.update_status = {'ok': False, 'version': config.version, 'restarted': False, 'error': None, 'pending': False}
        self.stop_event = None
        backend = self
        stub = types.ModuleType('decky')
        stub.DECKY_PLUGIN_RUNTIME_DIR, stub.logger = str(config.data), log
        sys.modules['decky'] = stub
        sys.path[:0] = [str(config.app / 'pc'), str(config.plugin / 'py_modules'), str(config.plugin)]
        from public_preferences import PublicPreferences, filter_card
        self.preferences = PublicPreferences(
            config.root,
            settings_lock=self.gate,
            sfw_hidden_fn=lambda aid: backend.is_sfw_hidden(aid),
        )
        import hltb_stdlib
        sys.modules['hltb'] = hltb_stdlib
        spec = importlib.util.spec_from_file_location('continue_pc_plugin', config.plugin / 'main.py')
        main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(main)
        self.main, self.deck_saves = main, main.deck_saves
        # Public ddsaves uses native Windows profile discovery. No Deck->emulator rewrite.
        from ddsaves import _common
        self.libraries = _common.steam_libraries()

        class PCPlugin(main.Plugin):
            def _settings_path(self):
                return str(config.root / 'settings.json')

            def _settings_reader(self, path):
                data = read_json(path, raise_on_io_error=True)
                if not isinstance(data, dict):
                    raise ValueError('Expected JSON object in settings.json')
                self._pc_last_raw_settings = data
                return self._pc_last_raw_settings

            def _write_settings(self, settings):
                # Keep strict lock order: Backend.gate -> main._settings_io_lock -> _path_lock
                with main._settings_io_lock, _path_lock(config.root / 'settings.json'):
                    main._atomic_json(self._settings_path(), settings)

            def _steam_root(self):
                return str(config.steam)

            def _hub_index(self):
                return {'cards': {}}

            def _translate(self, *args):
                return None

            @staticmethod
            def _power_sync():
                if os.name == 'nt':
                    import ctypes
                    class Power(ctypes.Structure):
                        _fields_ = [('ac', ctypes.c_byte), ('flags', ctypes.c_byte), ('percent', ctypes.c_byte),
                                    ('reserved', ctypes.c_byte), ('life', ctypes.c_uint32), ('full', ctypes.c_uint32)]
                    power = Power()
                    if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)):
                        return {'ac': power.ac == 1, 'battery': power.percent if 0 <= power.percent <= 100 else None}
                return {'ac': True, 'battery': None}

            async def get_protondb(self, appid):
                return {'tier': None}  # Linux compatibility badge is irrelevant here

            async def get_card(self, appid, name=''):
                card = await super().get_card(appid, name)
                if isinstance(card, dict):
                    for fact in card.get('facts') or []:
                        if str(fact.get('icon') or '').startswith('img:'):
                            continue
                        if fact.get('label') == main.ui_i18n.t('label_progress') or fact.get('id') in ('progress', 'game_percent', 'completion'):
                            fact['icon'] = 'trend'
                        elif fact.get('id') in ('upgrades', 'loadout') or fact.get('label') in (
                            'Прокачка', 'Upgrades', 'Покращення', 'Verbesserungen', 'Mejoras', 'Melhorias', '升级'
                        ):
                            fact['icon'] = 'backpack'
                can_continue = bool(isinstance(card,dict) and (card.get('block') or {}).get('title'))
                _be = getattr(self, '_pc_backend', None)
                if _be is not None and hasattr(_be, 'preferences'):
                    # Offload get_card_preferences off the asyncio loop thread to prevent
                    # ABBA deadlock between self.loop and Backend.gate (_settings_lock).
                    preferences = (await asyncio.get_running_loop().run_in_executor(
                        None, _be.preferences.get_card_preferences, appid
                    ))['effective']
                else:
                    preferences = getattr(self, '_pc_display_snapshot', None)
                progress_state = card.get('progress_state') if isinstance(card, dict) else None
                card = filter_card(card, preferences)
                if isinstance(card, dict):
                    card['progress_state'] = progress_state
                    card['display'] = preferences
                    card['continue_available'] = can_continue
                return card

            async def ensure_blank_movie(self):
                # Created only by the explicit startup-movie control, never at install.
                source = config.plugin / 'assets/gh_no_startup.webm'
                target = config.steam / 'config/uioverrides/movies/continue_no_startup.webm'
                data = source.read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                if target.exists() and (target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest() != digest):
                    return False
                created = not target.exists()
                target.parent.mkdir(parents=True, exist_ok=True)
                if created:
                    target.write_bytes(data)
                prior = read_json(config.root / 'startup_movie.json')
                write_json(config.root / 'startup_movie.json', {'created': created or prior.get('created') is True, 'sha256': digest})
                return True

            @staticmethod
            def _valid_setting(key, value, standalone):
                if key in ('pc_glyphs', 'pc_pads'):
                    return isinstance(value, str) and value in ('owner', 'native', 'xbox', 'playstation', 'dualshock', 'steam', 'steam_controller')
                if key == 'pc_home':
                    return value in ('owner', 'native') and isinstance(value, str)
                if key == 'music_volume':
                    return type(value) in (int, float) and 0 <= value <= 1
                if key == 'media_quality':
                    return type(value) is int and value in (720, 1080, 2160)
                if key == 'disk_limit_gb':
                    return type(value) is int and value in (2, 4, 8, 16, 64)
                if key == 'media_fallback':
                    return type(value) is bool
                return main.Plugin._valid_setting(key, value, standalone)

            def _get_settings(self):
                self._pc_last_raw_settings = None
                settings = super()._get_settings()
                for key in ('pc_glyphs', 'pc_home', 'pc_pads'):
                    settings.setdefault(key, 'owner')
                saved = getattr(self, '_pc_last_raw_settings', None)
                if saved is None:
                    if getattr(self, '_settings_read_err', None) is not None:
                        saved = {}
                    else:
                        try:
                            saved = read_json(config.root / 'settings.json', raise_on_io_error=True)
                            if not isinstance(saved, dict):
                                raise ValueError('Expected JSON object in settings.json')
                        except (OSError, ValueError, UnicodeDecodeError) as exc:
                            self._settings_read_err = exc
                            saved = {}
                if not isinstance(saved, dict):
                    saved = {}
                settings['disk_limit_gb'] = saved.get('disk_limit_gb') if type(saved.get('disk_limit_gb')) is int and saved['disk_limit_gb'] in (2,4,8,16,64) else 2
                settings['media_quality'] = saved.get('media_quality') if type(saved.get('media_quality')) is int and saved['media_quality'] in (720,1080,2160) else 1080
                settings.setdefault('media_fallback', False)
                settings.setdefault('sfw_mode', False)
                settings.setdefault('sfw_hidden_appids', [])
                # The inherited settings validator and card client own Wavu consent.
                settings.setdefault('tekken_wavu_enabled', False)
                settings.setdefault('tekken_id', '')
                settings['preset'] = 'maximum'  # PC quality/location controls own playback policy.
                return settings

            async def get_aliases(self):
                return {}

            def _media_work_allowed(self):
                return not getattr(self,'_pc_stopping',False) and super()._media_work_allowed()

            async def _unload(self):
                self._pc_stopping = True
                await super()._unload()
                tasks = [row[1] for row in getattr(self,'_pc_media_jobs',{}).values() if not row[1].done()]
                for task in tasks:
                    task.cancel()
                if tasks:
                    await asyncio.gather(*tasks,return_exceptions=True)

            async def get_music_map(self):
                return {}

            async def get_music_files(self):
                files = await super().get_music_files()
                choices = (await self.get_settings()).get('music_choices') or {}
                return {appid: path for appid, path in files.items() if choices.get(str(appid)) != 'none'}

            async def get_theme(self, appid, name=''):
                if type(appid) is not int or not 1 <= appid <= 0xffffffff:
                    return None
                settings = await self.get_settings()
                if self._sfw_hidden(appid, settings):
                    return None
                if not settings.get('theme_music_consent') or settings.get('home_music') is False:
                    return None
                file = (await self.get_music_files()).get(str(appid))
                if not file and (settings.get('music_choices') or {}).get(str(appid)) != 'none':
                    await self.refresh_media(appid,name)
                return file

            def _media(self):
                manager = getattr(self, '_standalone_media', None)
                if manager is None:
                    from public_media_policy import PCMediaManager
                    from public_media_runtime import MediaRuntime
                    manager = PCMediaManager(config.data, config.plugin, allowed=self._media_work_allowed)
                    if is_windows():
                        manager.runtime = MediaRuntime(config.data, config.app / 'pc/assets/media_runtime.json', allowed=self._media_work_allowed)
                    self._standalone_media = manager
                return manager

            async def install_ytdlp(self, consent=False, force=False, purpose='youtube'):
                if not is_windows():
                    return {'ok': False, 'unsupported': True, 'platform': 'linux'}
                if consent is not True or type(force) is not bool or purpose not in ('youtube','theme'):
                    return {'ok': False, 'consent_required': True}
                jobs = getattr(self, '_pc_media_jobs', {})
                key = ('setup',purpose)
                for job, (prior_key, task) in jobs.items():
                    if key == prior_key and not task.done():
                        return {'ok': True, 'pending': True, 'job': job}
                async def prepare():
                    if not self._media_work_allowed():
                        return {'ok': False, 'deferred': 'power_or_game'}
                    manager = self._media()
                    async with self._media_lock():
                        ready = await asyncio.get_running_loop().run_in_executor(None, lambda: manager.runtime.prepare(consent=True))
                        if not ready.get('ok'):
                            return ready
                        await asyncio.get_running_loop().run_in_executor(None, lambda: backend.call('_enable_media_consent',[purpose],internal=True))
                        return await asyncio.get_running_loop().run_in_executor(None, lambda: manager.install_ytdlp(True,force))
                job = secrets.token_hex(12)
                if sum(not row[1].done() for row in jobs.values()) >= 4:
                    return {'ok': False, 'deferred': 'busy'}
                jobs[job] = (key,asyncio.create_task(prepare()))
                while len(jobs)>32:
                    prior=next((j for j,row in jobs.items() if row[1].done()),None)
                    if prior is None:break
                    jobs.pop(prior)
                self._pc_media_jobs = jobs
                return {'ok': True, 'pending': True, 'job': job}

            async def _enable_media_consent(self, purpose):
                with main._settings_io_lock:
                    settings = await self.get_settings()
                    read_err = getattr(self, '_settings_read_err', None)
                    if read_err is not None:
                        raise OSError('settings.json temporarily unreadable') from read_err
                    settings['theme_music_consent' if purpose == 'theme' else 'youtube_consent'] = True
                    self._write_settings(settings)

            async def refresh_media(self, appid, name='', game_running=False, source=None, force=False):
                if type(appid) is not int or not 1 <= appid <= 0xffffffff or type(force) is not bool:
                    return {'ok': False, 'error': 'Invalid media request'}
                jobs = getattr(self, '_pc_media_jobs', {})
                key = (appid, source, force)
                for job, (prior_key, task) in jobs.items():
                    if key == prior_key and not task.done():
                        return {'ok': True, 'pending': True, 'job': job}
                if sum(not row[1].done() for row in jobs.values()) >= 4:
                    return {'ok': False, 'deferred': 'busy'}
                job = secrets.token_hex(12)
                task = asyncio.create_task(super().refresh_media(appid, name, game_running, source, force))
                jobs[job] = (key, task)
                while len(jobs)>32:
                    prior=next((j for j,row in jobs.items() if row[1].done()),None)
                    if prior is None:break
                    jobs.pop(prior)
                self._pc_media_jobs = jobs
                return {'ok': True, 'pending': True, 'job': job}

            async def media_job_status(self, job):
                if not isinstance(job, str) or not re.fullmatch(r'[0-9a-f]{24}', job):
                    return {'done': True, 'result': {'ok': False, 'error': 'Invalid job'}}
                row = getattr(self, '_pc_media_jobs', {}).get(job)
                if row is None:
                    return {'done': True, 'result': {'ok': False, 'deferred': 'superseded'}}
                task = row[1]
                if not task.done():
                    return {'done': False}
                try:
                    result = task.result()
                except (Exception, asyncio.CancelledError):
                    result = {'ok': False, 'error': 'Media preparation failed'}
                return {'done': True, 'result': result}

            async def update_music_loader(self, consent=False, rollback=False):
                if consent is not True or type(rollback) is not bool:
                    return {'ok': False, 'consent_required': True}
                jobs = getattr(self, '_pc_media_jobs', {})
                if any(not row[1].done() for row in jobs.values()):
                    return {'ok': False, 'deferred': 'busy'}
                async def update():
                    async with self._media_lock():
                        if not self._media_work_allowed():
                            return {'ok': False, 'deferred': 'power_or_game'}
                        manager = self._media()
                        action = (lambda: manager.rollback_ytdlp(True)) if rollback else (lambda: manager.install_ytdlp(True, True))
                        return await asyncio.get_running_loop().run_in_executor(None, action)
                job = secrets.token_hex(12)
                jobs[job] = (('loader', rollback), asyncio.create_task(update()))
                while len(jobs) > 32:
                    prior = next((j for j, row in jobs.items() if row[1].done()), None)
                    if prior is None:
                        break
                    jobs.pop(prior)
                self._pc_media_jobs = jobs
                return {'ok': True, 'pending': True, 'job': job}

            async def get_pc_media_status(self, appid=None):
                from public_media_policy import get_game_media_status, get_media_capabilities
                import copy
                settings = copy.deepcopy(await self.get_settings())
                if appid is not None and (type(appid) is not int or not 1 <= appid <= 0xffffffff):
                    raise ValueError('Invalid appid')
                manager = self._media()
                def aggregate():
                    result = {'bytes': manager._cache_bytes(), 'capabilities': get_media_capabilities(settings, tool_lookup=manager.tool)}
                    result['runtime'] = manager.runtime.status() if manager.runtime else {'supported': False, 'platform': 'linux'}
                    loader = manager._state()
                    result['loader'] = {key: value for key, value in (loader.get('yt_dlp') or {}).items() if key in ('version', 'checked_at')}
                    result['rollback_available'] = bool(loader.get('yt_dlp_previous'))
                    if appid is not None:
                        if self._sfw_hidden(appid, settings):
                            hidden_info = {'status': 'disabled', 'state': 'disabled', 'file': None, 'reason': 'sfw_mode'}
                            result['background'] = dict(hidden_info)
                            result['music'] = dict(hidden_info)
                            return result
                        state = get_game_media_status(manager, appid, '', settings, cache_bytes=result['bytes'])
                        labels = {'no_video': 'unavailable', 'no_music': 'disabled', 'music_disabled': 'disabled', 'not_cached': 'waiting'}
                        active = manager.active
                        for old, new in [('video','background'),('music','music')]:
                            info = state[old]
                            info['state'] = labels.get(info['status'],info['status'])
                            if active and active['appid'] == appid and active['kind'] == new:
                                info['state'] = 'downloading'
                            if new == 'background' and (settings.get('live_bg', 'off') == 'off' or settings.get('game_bg',{}).get(str(appid)) in ('image','steam')):
                                info['state'] = 'disabled'
                            result[new] = info
                    return result
                return await asyncio.get_running_loop().run_in_executor(None, aggregate)

            async def test_launch_curtain(self, name='', payload=None):
                import launch_curtain
                from sfw import valid_appid
                data = payload if isinstance(payload, dict) else {}
                ticket = launch_curtain.reserve(data.get('order'))
                if ticket is None:
                    return {'ok': True, 'started': False}
                settings = await self.get_settings()
                if settings.get('launch_curtain') is not True:
                    return {'ok': True, 'started': False, 'disabled': True}
                def preview():
                    aid = data.get('appid')
                    safe = valid_appid(aid) and not self._pc_backend.is_sfw_hidden(int(aid))
                    # Legacy title-only callers remain supported. With SFW enabled,
                    # an unidentified title/art is never trusted.
                    legacy = payload is None and settings.get('sfw_mode') is not True
                    return launch_curtain.start_curtain(
                        generation=ticket, shutdown=getattr(self._pc_backend, 'stop_event', None),
                        title=str(name or 'Continue?') if safe or legacy else 'Continue?',
                        bmp_b64=data.get('bmp_b64') if safe else None,
                        clean_scene=bool(data.get('clean_scene')),
                        reduced_motion=data.get('reduced_motion') is True,
                        accent_hex=launch_curtain.validate_accent_hex(data.get('accent_hex')) if safe else None,
                        monitor_rect=launch_curtain.validate_monitor_rect(data.get('monitor_rect')),
                        fade_s=0.2 if data.get('fade_s') == 0.2 else 0.55,
                        max_wait_s=1.4,
                        preview_only=True,
                    )
                return await asyncio.get_running_loop().run_in_executor(
                    None, preview,
                )

            async def check_update(self, force=False):
                if not is_windows():
                    return {'platform': 'pc', 'available': False, 'current': config.version, 'latest': None,
                            'message': 'Update Linux manually with install_linux.sh'}
                from self_update import VerifiedUpdater
                result = await asyncio.get_running_loop().run_in_executor(None, lambda: VerifiedUpdater(config.root).check(bool(force)))
                return {**result, 'platform': 'pc'}

        self.plugin = PCPlugin()
        self.plugin._pc_backend = self
        self.loop = asyncio.new_event_loop()
        self.worker = threading.Thread(target=self.loop.run_forever, name='backend', daemon=True)
        self.worker.start()
        self.call('_main', [], internal=True)
        from public_customization import PublicCustomization
        from public_themes import PublicThemes
        from public_visuals import PublicVisuals
        self.customization = PublicCustomization(config.root, self.plugin._media, self.plugin._media_work_allowed, settings_lock=self.gate, sfw_hidden_fn=self.is_sfw_hidden)
        self.themes = PublicThemes(config.app / 'pc/assets/themes', config.root)
        self.visuals = PublicVisuals(config.root, self.plugin._media, self.plugin._media_work_allowed, sfw_hidden_fn=self.is_sfw_hidden)
        self.PUBLIC = self.PUBLIC | self.customization.METHODS | self.themes.METHODS | self.visuals.METHODS
        self.PUBLIC |= self.preferences.METHODS
        target = config.data / 'icons'
        target.mkdir(exist_ok=True)
        for file in (config.plugin / 'assets/icons').glob('*.svg'):
            shutil.copyfile(file, target / file.name)

    def is_sfw_hidden(self, appid):
        """Thread-safe, lock-hierarchy-safe fail-closed SFW check for visuals, media HTTP and notes."""
        from sfw import is_sfw_hidden_cached, valid_appid
        if not valid_appid(appid):
            return False
        aid = int(appid)
        settings_path = self.config.root / 'settings.json'
        try:
            saved = read_json(settings_path, raise_on_io_error=True)
            if not isinstance(saved, dict):
                raise ValueError('Malformed settings.json')
        except (OSError, ValueError, UnicodeDecodeError):
            cached = getattr(self.plugin, '_last_sfw_snapshot', None)
            if cached is not None:
                if cached[0] is not True:
                    return False
                saved = {'sfw_mode': True, 'sfw_hidden_appids': list(cached[1])}
            else:
                return True
        if saved.get('sfw_mode') is not True:
            return False
        about = read_json(self.config.data / 'about.json')
        return is_sfw_hidden_cached(aid, about, saved, require_verified=True)

    def desktop_achievement_icons(self, appid, urls):
        """Bounded raster proxy through the existing RPC bridge; never writes Steam or app files."""
        if type(appid) is not int or not 1 <= appid <= 0xffffffff:
            raise ValueError('Invalid AppID')
        if not isinstance(urls, list) or len(urls) > 16 or any(not isinstance(u, str) or len(u) > 1024 for u in urls):
            raise ValueError('Invalid icon batch')
        if not urls or self.is_sfw_hidden(appid):
            return {}

        def allowed(url):
            try:
                p = urllib.parse.urlsplit(url)
                host = (p.hostname or '').lower()
                return (p.scheme == 'https' and not p.username and not p.password and p.port in (None, 443)
                        and (host == 'steamcdn-a.akamaihd.net' or host == 'steamstatic.com' or host.endswith('.steamstatic.com'))
                        and not p.query and not p.fragment
                        and re.fullmatch(r'/(?:steamcommunity/public|community_assets)/images/apps/' + str(appid) + r'/[0-9a-fA-F]{40}\.(?:jpg|jpeg|png|webp)', p.path))
            except ValueError:
                return False

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        def load(url):
            with self._tidy_icon_gate:
                previous = self._tidy_icon_cache.get(url)
                if previous and (previous[1] or time.monotonic() - previous[0] < 60):
                    return url, previous[1]
            src = ''
            try:
                request = urllib.request.Request(url, headers={'User-Agent': 'Continue/desktop-tidy', 'Accept': 'image/png,image/jpeg,image/webp'})
                with self._tidy_icon_slots, urllib.request.build_opener(NoRedirect()).open(request, timeout=3) as response:
                    mime = response.headers.get('Content-Type', '').split(';')[0].lower()
                    payload = response.read(65537)
                    matches = ((mime == 'image/png' and payload.startswith(b'\x89PNG\r\n\x1a\n'))
                               or (mime == 'image/jpeg' and payload.startswith(b'\xff\xd8\xff'))
                               or (mime == 'image/webp' and payload.startswith(b'RIFF') and payload[8:12] == b'WEBP'))
                    if response.status == 200 and response.geturl() == url and len(payload) <= 65536 and matches:
                        src = 'data:' + mime + ';base64,' + base64.b64encode(payload).decode('ascii')
            except (OSError, ValueError):
                pass
            with self._tidy_icon_gate:
                self._tidy_icon_cache[url] = (time.monotonic(), src)
                while len(self._tidy_icon_cache) > 256:
                    self._tidy_icon_cache.pop(next(iter(self._tidy_icon_cache)))
            return url, src

        safe = list(dict.fromkeys(u for u in urls if allowed(u)))
        if not safe:
            return {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as workers:
            result = dict((url, src) for url, src in workers.map(load, safe) if src)
        return {} if self.is_sfw_hidden(appid) else result

    def call(self, method, args, internal=False):
        if not isinstance(args, list) or len(args) > 8 or (not internal and method not in self.PUBLIC):
            raise ValueError('Unknown public method or invalid arguments')
        if method == 'get_drive_filter':
            if args:
                raise ValueError('get_drive_filter takes no arguments')
            return self.drive_filter_data()
        if method == 'get_desktop_achievement_icons':
            if len(args) != 2:
                raise ValueError('AppID and icon batch are required')
            return self.desktop_achievement_icons(*args)
        if method in ('apply_pc_update', 'pc_update_status'):
            if args:
                raise ValueError('Update methods take no arguments')
            if method == 'apply_pc_update':
                return self.apply_pc_update()
            with self.update_gate:
                return {**self.update_status, 'last_result': self.last_update_result()}
        if hasattr(self, 'customization') and method in self.customization.METHODS:
            result = self.customization.call(method, args)
            json.dumps(result, allow_nan=False)
            return result
        if hasattr(self, 'preferences') and method in self.preferences.METHODS:
            result = self.preferences.call(method, args)
            json.dumps(result, allow_nan=False)
            return result
        if hasattr(self, 'visuals') and method in self.visuals.METHODS:
            result = self.visuals.call(method, args)
            json.dumps(result, allow_nan=False)
            return result
        if hasattr(self, 'themes') and method in self.themes.METHODS:
            with self.theme_gate:
                result = self.themes.call(method, args)
            json.dumps(result, allow_nan=False)
            return result
        # External metadata, reads, notes/layouts/links (each with its own file lock),
        # and background media must not hold the settings ordering lock across I/O or network timeouts.
        independent = {
            'refresh_tekken_wavu', 'get_about', 'get_hltb', 'get_protondb',
            'get_community_catalog', 'refresh_community_catalog',
            'check_update', 'refresh_media', 'set_media_context',
            'get_pc_media_status', 'media_job_status', 'get_resume_note',
            'get_resume_entry', 'set_resume_note', 'get_universal_facts',
            'get_universal_screenshot', 'get_card',
            'get_trophies', 'get_card_layout', 'set_card_layout',
            'reset_card_layout',
            'get_non_steam_link', 'set_non_steam_link',
            'get_custom_emu_roots', 'set_custom_emu_roots',
            'test_launch_curtain',
            'collect_save_request_bundle', 'get_settings',
            'poll_trophy_toasts', 'get_music_files', 'get_theme',
        }
        if method == 'get_card' and not args:
            raise ValueError('AppID is required')
        from contextlib import nullcontext
        with nullcontext() if method in independent else self.gate:
            future = asyncio.run_coroutine_threadsafe(getattr(self.plugin, method)(*args), self.loop)
            try:
                result = future.result(timeout=55)
                json.dumps(result, allow_nan=False)
                return result
            except concurrent.futures.TimeoutError:
                future.cancel()
                raise

    def drive_filter_data(self):
        """Read-only drive letters for the desktop library drive filter (shortcut appid -> drive, drive space).

        No paths leave this method. Cached for 30 s: shortcuts.vdf parsing and disk_usage are cheap but polled."""
        now = time.monotonic()
        cached = getattr(self, '_drive_filter_cache', None)
        if cached and now - cached[0] < 30:
            return cached[1]
        import non_steam_resolver
        import public_drives
        steam = Path(self.config.steam) if self.config.steam else None
        try:
            shortcuts = non_steam_resolver.list_shortcuts([steam / 'userdata']) if steam else []
        except Exception:
            shortcuts = []
        data = public_drives.get_drive_filter_data(steam, shortcuts)
        json.dumps(data, allow_nan=False)
        self._drive_filter_cache = (now, data)
        return data

    def last_update_result(self):
        """The helper writes after the restarted service's health handshake."""
        path = self.config.root / 'update-result.json'
        try:
            if path.is_symlink() or path.stat().st_size > 8192:
                return None
            result = read_json(path)
            if (not isinstance(result, dict) or type(result.get('ok')) is not bool
                    or type(result.get('restarted')) is not bool
                    or not isinstance(result.get('at'), (int, float))
                    or result['at'] < getattr(self, '_update_started_at', 0)):
                return None
            version = result.get('version')
            if version is not None and (not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+', version)):
                return None
            # A result is news only shortly after the update and only for the version that is running now: a later
            # manual reinstall must not keep showing an old "rolled back" or "updated" line forever.
            if time.time() - result['at'] > 86400 or (version and version != getattr(self.config, 'version', version)):
                return None
            outcome = ('updated' if result['ok'] else 'rolled_back') if result['restarted'] and version else 'failed'
            return {'outcome': outcome, 'version': version, 'at': result['at']}
        except (OSError, ValueError, TypeError):
            return None

    def apply_pc_update(self):
        """Explicit RPC only. Preparation is polled so a slow download cannot time out the UI."""
        with self.update_gate:
            if self.update_status.get('pending') or self.update_status.get('prepared'):
                return dict(self.update_status)
            if not is_windows() or self.stop_event is None:
                return {'ok': False, 'version': self.config.version, 'restarted': False, 'error': 'PC update unavailable'}
            self.update_status = {'ok': True, 'version': self.config.version, 'restarted': False, 'error': None, 'pending': True}
            self._update_started_at = time.time()

        def prepare():
            try:
                from self_update import VerifiedUpdater, download_verified_release
                updater = VerifiedUpdater(self.config.root)
                info = updater.check(force=True)
                if not info.get('available') or info.get('error') or not info.get('sha256_url'):
                    raise ValueError('No verified newer release')
                archive, checksum = download_verified_release(info, self.config.root / 'downloads')
                if self.stop_event.is_set():
                    raise ValueError('Service is stopping')
                updater.spawn_verified_helper(archive, checksum, wait_pid=os.getpid())
                with self.update_gate:
                    self.update_status = {'ok': True, 'version': info['latest'], 'restarted': False,
                                          'error': None, 'pending': False, 'prepared': True}
                # Give the bridge time to acknowledge preparation before exiting.
                timer = threading.Timer(2, self.stop_event.set)
                timer.daemon = True
                timer.start()
            except Exception as error:
                log.warning('Explicit PC update failed (%s)', type(error).__name__)
                with self.update_gate:
                    self.update_status = {'ok': False, 'version': self.config.version, 'restarted': False,
                                          'error': 'PC update could not be verified or prepared', 'pending': False}
        threading.Thread(target=prepare, name='explicit-update', daemon=True).start()
        with self.update_gate:
            return dict(self.update_status)

    def close(self):
        try:
            if hasattr(self, 'customization'):
                self.customization.close()
            if hasattr(self, 'visuals'):
                self.visuals.close()
            self.call('_unload', [], internal=True)
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.worker.join(3)
            if not self.worker.is_alive():
                self.loop.close()


SLOW_BRIDGE_METHODS = frozenset({
    'get_about', 'get_hltb', 'get_protondb', 'refresh_media', 'install_ytdlp',
    'check_update', 'apply_pc_update', 'refresh_tekken_wavu', 'refresh_community_catalog', 'music_search',
    'music_choose', 'sgdb_list', 'sgdb_image', 'collect_save_request_bundle',
    'preview_tester_report', 'export_profile', 'import_profile', 'import_scene_pack', 'remove_scene_pack',
    'lan_receive_profile', 'get_status', 'clear_media_cache',
})


class Session:
    def __init__(self, url, backend, pool, slow_pool=None):
        import ws_min
        self.ws = ws_min.create_connection(url, timeout=10, suppress_origin=True, enable_multithread=True)
        self.ws.settimeout(None)
        self.backend, self.pool = backend, pool
        self.slow_pool = slow_pool if slow_pool is not None else pool
        self.lock, self.seq, self.waiting = threading.Lock(), 0, {}
        self.alive = True
        self.context_revision = 0
        self.cleared, self.gone_contexts = 0, set()
        self.reader = threading.Thread(target=self.read_loop, name='cdp', daemon=True)
        self.reader.start()

    def send(self, method, params=None, timeout=30, wait=True):
        deadline=time.monotonic()+timeout
        expired=threading.Event()
        def abort():
            expired.set();self.alive=False
            self.ws.abort()
        watchdog=threading.Timer(timeout,abort);watchdog.daemon=True;watchdog.start()
        try:
            return self._send_until(method,params,deadline,wait,expired)
        finally:
            watchdog.cancel()

    def _send_until(self,method,params,deadline,wait,expired):
        if not self.lock.acquire(timeout=max(0,deadline-time.monotonic())):
            raise TimeoutError('CDP send lock deadline exceeded')
        try:
            self.seq += 1
            mid = self.seq
            future = concurrent.futures.Future() if wait else None
            if future:
                self.waiting[mid] = future
            try:
                self.ws.send(json.dumps({'id': mid, 'method': method, 'params': params or {}}))
                if expired.is_set():raise TimeoutError('CDP send deadline exceeded')
            except Exception:
                self.waiting.pop(mid, None)
                raise
        finally:
            self.lock.release()
        try:
            return future.result(timeout=max(0,deadline-time.monotonic())) if future else None
        finally:
            if future:
                with self.lock:
                    self.waiting.pop(mid, None)

    def evaluate(self, expression, timeout=30):
        answer = self.send('Runtime.evaluate', {'expression': expression, 'returnByValue': True, 'awaitPromise': True}, timeout)
        if answer.get('error') or (answer.get('result') or {}).get('exceptionDetails'):
            raise RuntimeError('Steam Runtime.evaluate failed')
        return ((answer.get('result') or {}).get('result') or {}).get('value')

    def read_loop(self):
        try:
            while self.alive:
                msg = json.loads(self.ws.recv())
                if 'id' in msg:
                    with self.lock:
                        future = self.waiting.pop(msg['id'], None)
                    if future and not future.done():
                        future.set_result(msg)
                elif msg.get('method') in ('Runtime.executionContextsCleared', 'Runtime.executionContextCreated', 'Runtime.executionContextDestroyed'):
                    self.context_revision += 1
                    if msg['method'] == 'Runtime.executionContextsCleared':
                        self.cleared += 1
                        self.gone_contexts = set()
                    elif msg['method'] == 'Runtime.executionContextDestroyed':
                        self.gone_contexts.add((msg.get('params') or {}).get('executionContextId'))
                elif self.backend is not None and self.pool is not None and msg.get('method') == 'Runtime.bindingCalled' and msg.get('params', {}).get('name') == '__ghBridge':
                    raw_payload = msg['params'].get('payload', '{}')
                    target_pool = self.pool
                    if not isinstance(raw_payload, str) or len(raw_payload) > 65536:
                        continue
                    try:
                        envelope = json.loads(raw_payload)
                    except (ValueError, RecursionError):
                        continue
                    if not isinstance(envelope, dict):
                        continue
                    method = envelope.get('method')
                    if self.slow_pool is not self.pool and isinstance(method, str) and method in SLOW_BRIDGE_METHODS:
                        target_pool = self.slow_pool
                    target_pool.submit(self.handle, raw_payload, msg['params'].get('executionContextId'), self.cleared)
        except Exception as error:
            log.info('CDP disconnected (%s)', type(error).__name__)
        finally:
            self.alive = False
            with self.lock:
                pending, self.waiting = self.waiting, {}
            for future in pending.values():
                if not future.done():
                    future.set_exception(ConnectionError('CDP closed'))

    def origin_alive(self, context_id, cleared):
        # An unrelated iframe or isolated world must not cost a live window its answer.
        return cleared == self.cleared and context_id not in self.gone_contexts

    def handle(self, payload, context_id, cleared):
        try:
            if len(payload) > 65536 or type(context_id) is not int or context_id <= 0 or not self.origin_alive(context_id, cleared):
                return
            request = json.loads(payload)
            mid = int(request['id'])
            generation = request.get('generation')
            if mid < 0 or mid > 2**53 or not isinstance(generation, str) or not re.fullmatch(r'[A-Za-z0-9-]{1,128}', generation):
                return
            try:
                value = self.backend.call(request.get('method'), request.get('args') or [])
                ok = True
            except Exception as error:
                log.warning('RPC %s failed (%s)', request.get('method'), type(error).__name__)
                value, ok = type(error).__name__ + ': request failed', False
            if not self.origin_alive(context_id, cleared):
                return
            self.send('Runtime.evaluate', {'contextId': context_id,
                       'expression': 'window.__ghPC && window.__ghPC.reply(%s,%s,%s,%s)' %
                       (mid, json.dumps(ok), json.dumps(value, ensure_ascii=False), json.dumps(generation))}, wait=False)
        except Exception:
            pass

    def close(self):
        self.alive = False
        import launch_curtain
        launch_curtain.dismiss(wait=True)
        self.ws.close()
        if threading.current_thread() is not self.reader:
            self.reader.join(2)


READY_JS = '!!((window.webpackChunksteamui || window.__continueVite?.ready) && window.SteamUIStore && window.appStore && window.appDetailsStore)'


def component_ready_js(prelude):
    # Use the very same module discovery and Focusable matcher as bootstrap.
    boot = prelude[:prelude.index('// the bridge to the service:')]
    return READY_JS + ' && (() => {try {\n' + boot + '\nreturn !!(window.SP_REACT && window.SP_JSX && __ghBoot.DFL.Focusable);\n} catch (_) {return false;} })()'


class ViteModules:
    """Hand Steam's ES modules to the bundle on clients that no longer have a webpack registry."""

    def __init__(self, config):
        self.ui = config.steam / 'steamui'
        self.cache = config.data / 'steam_vite_classes.json'
        self.classes = None
        self.retry_at = 0

    def __call__(self, session):
        import steam_vite
        if not session.evaluate(steam_vite.PENDING_JS):
            return True
        stamp = steam_vite.read_clstamp(self.ui)
        now = time.monotonic()
        if (self.classes is None or self.classes.get('clstamp') != stamp
                or (not self.classes.get('ok') and now >= self.retry_at)):
            self.classes = steam_vite.extract(self.ui, self.cache)
            self.retry_at = now + 30
            lost = steam_vite.missing(self.classes)
            if lost:
                log.warning('Steam build %s: class names not found: %s', stamp or 'unknown', ', '.join(lost)[:900])
        if session.evaluate(steam_vite.boot_js(self.classes), timeout=60) is not True:
            log.warning('Steam build %s: UI modules were not recognised', stamp or 'unknown')
            return False
        log.info('Steam UI modules ready (build %s)', stamp or 'unknown')
        return True


class InjectionRetry:
    def __init__(self):
        self.context = None
        self.failures = 0
        self.next_attempt = 0
        self.installed = False

    def tick(self, session, bundle, version, ready_js, now=None, prepare=None):
        now = time.monotonic() if now is None else now
        context = (session, getattr(session, 'context_revision', 0))
        if self.context != context:
            self.context, self.failures, self.next_attempt = context, 0, 0
            self.installed = False
        if now < self.next_attempt:
            return False
        if session.evaluate('window.__ghPC && window.__ghPC.ver') == version:
            self.installed = True
            self.failures, self.next_attempt = 0, 0
            return False
        self.installed = False
        try:
            if prepare is not None and not prepare(session):
                raise RuntimeError('Steam UI modules are not available')
            if not session.evaluate(ready_js):
                return False
            session.evaluate(bundle, timeout=60)
            if session.evaluate('window.__ghPC && window.__ghPC.ver') != version:
                raise RuntimeError('Bootstrap did not install its version marker')
        except RuntimeError:
            session.evaluate('if (window.__ghPC) window.__ghPC.ver = null')
            self.failures += 1
            delay = min(60, 3 * 2 ** min(self.failures - 1, 5))
            self.next_attempt = now + delay
            log.warning('Injection failed; retry in %s seconds', delay)
            return False
        self.failures, self.next_attempt = 0, 0
        self.installed = True
        return True


def shared_ctx_ws(config):
    from pc_cdp import loopback_open
    try:
        with loopback_open(config.cef + '/json', timeout=3) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            return None
        for target in json.loads(raw):
            if target.get('title') == 'SharedJSContext':
                url = target.get('webSocketDebuggerUrl', '')
                parsed = urllib.parse.urlsplit(url)
                if parsed.scheme == 'ws' and parsed.hostname in ('127.0.0.1', 'localhost') and parsed.port == config.cdp_port:
                    return url
    except Exception:
        pass
    return None


def serve(config, stop_event=None):
    config.root.mkdir(parents=True, exist_ok=True)
    instance_lock = ServiceLock(config.root)
    if not instance_lock.acquire():
        log.info('Another Continue service instance is already running')
        return 0
    try:
        return _serve_locked(config, stop_event)
    finally:
        instance_lock.close()


def _serve_locked(config, stop_event=None):
    mode = read_json(config.root / 'install.json').get('mode', 'full')
    if mode == 'owner-theme':
        from public_owner_theme import serve_theme
        return serve_theme(config, Session, shared_ctx_ws, write_json, stop_event)
    if mode != 'full':
        raise ValueError('Unknown installation mode')
    config.data.mkdir(exist_ok=True)
    stop_event = stop_event or threading.Event()
    for attempt in range(5):
        try:
            server = media_server(config.data, config.media_port, config.token, stop_event, config.version)
            break
        except OSError:
            log.error('Media port %s occupied; close the other Continue?/Continue instance', config.media_port)
            write_json(config.root/'service-error.json',{'error':'media_port_occupied','port':config.media_port,'at':time.time()})
            config.ready.unlink(missing_ok=True)
            if attempt==4:return 3
            if stop_event.wait(3):return 0
    (config.root/'service-error.json').unlink(missing_ok=True)
    backend, session, theme_injector = None, None, None
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=8, thread_name_prefix='bridge-fast')
    slow_pool = concurrent.futures.ThreadPoolExecutor(max_workers=6, thread_name_prefix='bridge-slow')
    worker = threading.Thread(target=server.serve_forever, name='media', daemon=True)
    worker.start()
    try:
        backend = Backend(config)
        server.backend = backend
        backend.stop_event = stop_event
        from resume_notes import ResumeNotes as _ResumeNotes
        server.notes = _ResumeNotes(str(config.data / 'resume_notes.json'))
        server.sfw_hidden_check = backend.is_sfw_hidden
        server.screenshot_provider = lambda appid: backend.call('get_universal_screenshot', [appid])
        from public_theme_cdp import ThemeInjector
        theme_injector = ThemeInjector(config, backend)
        bundle, version = build_bundle(config)
        ready_js = component_ready_js((config.app / 'pc/bp_prelude.js').read_text(encoding='utf-8'))
        injection = InjectionRetry()
        vite_modules = ViteModules(config)
        write_json(config.ready, {'pid': os.getpid(), 'version': config.version, 'at': time.time(), 'token': config.token,
                                 'nonce': os.environ.get('CONTINUE_UPDATE_NONCE', ''),
                                 'media_port': config.media_port, 'cdp_port': config.cdp_port})
        log.info('Ready version=%s media=%s', config.version, config.media_port)
        update_busy = threading.Event()

        def update_tick():
            try:
                from self_update import VerifiedUpdater
                VerifiedUpdater(config.root).check()
            except Exception as error:
                log.info('Update deferred (%s)', type(error).__name__)
            finally:
                update_busy.clear()

        # Background checks notify only. Installation requires apply_pc_update.
        next_update = time.monotonic() + 60 if is_windows() else float('inf')
        url_seen = None
        while not stop_event.is_set():
            if time.monotonic() >= next_update and not update_busy.is_set():
                next_update = time.monotonic() + 86400
                update_busy.set()
                threading.Thread(target=update_tick, name='update', daemon=True).start()
            try:
                url = shared_ctx_ws(config)
                if not url:
                    server.injection_state = 'waiting_steam'
                    if session:
                        session.close()
                    session = None
                else:
                    if session is None or not session.alive or url != url_seen:
                        if session:
                            session.close()
                        session = Session(url, backend, pool, slow_pool)
                        url_seen = url
                        session.send('Runtime.addBinding', {'name': '__ghBridge'})
                        session.send('Runtime.enable')
                    if injection.tick(session, bundle, version, ready_js, prepare=vite_modules):
                        write_json(config.root / 'injected.json', {'ver': version, 'at': time.time()})
                        log.info('Injected bundle %s', version)
                    server.injection_state = 'injected' if injection.installed else 'waiting_components'
            except Exception as error:
                server.injection_state = 'waiting_steam'
                log.info('Waiting for Steam (%s)', type(error).__name__)
                if session:
                    session.close()
                session = None
            stop_event.wait(3)
        return 0
    finally:
        stop_event.set()
        import launch_curtain
        launch_curtain.dismiss(wait=True)
        movie_restored = False
        if session:
            try:
                movie_restored = session.evaluate('window.__ghPC?.ver === %s ? window.__ghPC.unload() : false' % json.dumps(version), timeout=5) is True
            except Exception:
                pass
            session.close()
        if theme_injector:
            theme_injector.close()
        if backend:
            backend.close()
        if movie_restored:
            record = read_json(config.root / 'startup_movie.json')
            movie = config.steam / 'config/uioverrides/movies/continue_no_startup.webm'
            try:
                if record.get('created') is True and movie.is_file() and not movie.is_symlink() and hashlib.sha256(movie.read_bytes()).hexdigest() == record.get('sha256'):
                    movie.unlink()
                (config.root / 'startup_movie.json').unlink(missing_ok=True)
            except OSError:
                pass
        pool.shutdown(wait=True, cancel_futures=True)
        slow_pool.shutdown(wait=True, cancel_futures=True)
        server.shutdown()
        server.server_close()
        worker.join(3)
        if read_json(config.ready).get('pid') == os.getpid():
            config.ready.unlink(missing_ok=True)


def status(root):
    from pc_cdp import loopback_open
    root = Path(root)
    ready = read_json(root / 'service_ready.json')
    manifest = read_json(root / 'install.json')
    app = root / 'app'
    result = {'version': read_json(app / 'RELEASE.json').get('version'), 'service_alive': False,
              'cdp_answering': False, 'steam_running': None, 'last_log': str(root / 'logs/bp.log'),
              'cache_bytes': sum(p.stat().st_size for p in (root / 'data').rglob('*') if p.is_file()), 'hints': []}
    try:
        with loopback_open('http://127.0.0.1:%s/__continue_health' % int(ready.get('media_port', 8793)), timeout=2) as response:
            health = json.loads(response.read(8192))
        result['service_alive'] = health.get('service') == 'ContinueBigPicture' and health.get('pid') == ready.get('pid')
        if not result['service_alive']:
            result['hints'].append('Media port belongs to another instance/program')
    except Exception:
        result['hints'].append('Service is not answering; run setup.cmd to repair')
    try:
        with loopback_open('http://127.0.0.1:%s/json' % int(ready.get('cdp_port', 8080)), timeout=2) as response:
            targets = json.loads(response.read(2 * 1024 * 1024))
        result['cdp_answering'] = isinstance(targets, list) and any(t.get('title') == 'SharedJSContext' for t in targets)
        if not result['cdp_answering']:
            result['hints'].append('CDP port is occupied by another program or Steam has changed')
    except Exception:
        steam = Path(manifest.get('steam_path') or manifest.get('steam') or '.')
        flag = (steam / '.cef-enable-remote-debugging').is_file()
        if os.name == 'nt':
            import ctypes
            # Process discovery is read-only; status.ps1 supplies the human Steam hint.
        result['hints'].append('Steam is closed, or the debugging flag requires a Steam restart' if flag else 'Steam debugging flag is absent')
    return result


def stop_service(root):
    from pc_cdp import loopback_open
    ready = read_json(Path(root) / 'service_ready.json')
    if not ready.get('token'):
        return False
    request = urllib.request.Request('http://127.0.0.1:%s/__continue_stop' % int(ready['media_port']), data=b'',
                                     headers={'X-Continue-Token': ready['token']})
    try:
        with loopback_open(request, timeout=3) as response:
            return response.status == 204
    except Exception:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', nargs='?', default='run', choices=['run', 'stop', 'status', 'bundle'])
    parser.add_argument('--app', type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument('--root', type=Path)
    parser.add_argument('--steam', type=Path)
    parser.add_argument('--cdp-port', type=int, default=8080)
    parser.add_argument('--media-port', type=int, default=8793)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    root = args.root or default_root()
    if args.command == 'stop':
        return 0 if stop_service(root) else 1
    if args.command == 'status':
        if sys.stdout:
            print(json.dumps(status(root), ensure_ascii=False, indent=2))
        return 0
    config = Config(args.app, root, args.steam, args.cdp_port, args.media_port)
    setup_logging(config)
    if args.command == 'bundle':
        bundle, version = build_bundle(config)
        (config.root / 'bundle.js').write_text(bundle, encoding='utf-8', newline='\n')
        if sys.stdout:
            print(version, len(bundle))
        return 0
    return serve(config)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        log.exception('Service startup failed (%s)', type(error).__name__)
        if sys.stderr:
            print('Continue? startup failed: %s' % error, file=sys.stderr)
        raise SystemExit(1)
