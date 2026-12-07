"""Declarative community save readers. No definition is imported or executed.

All paths originate in a fixed root registry. Invalid definitions/saves fail closed.
Community values are observations, never automatically marked as proven fields.
"""
import configparser
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import time
import zlib

from ddsaves import _common
from reader_sandbox import validate_card

MAX_SPEC = 64 * 1024
MAX_SAVE = 16 * 1024 * 1024
MAX_REGEX_TEXT = 256 * 1024
LANGS = {'en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'}
ROOTS = {'documents', 'appdata', 'localappdata', 'saved_games', 'linux_data', 'linux_config', 'proton', 'remote'}


def app_id(value):
    if type(value) not in (str, int):
        raise ValueError('invalid appid')
    text = str(value)
    if not re.fullmatch(r'[1-9][0-9]{0,9}', text) or int(text) > 0xffffffff:
        raise ValueError('invalid appid')
    return text


def _parts(value):
    if not isinstance(value, str) or len(value) > 1024:
        raise ValueError('invalid relative path')
    parts = value.split('/')
    if len(parts) > 32 or any(
        not p or p in ('.', '..') or p.endswith((' ', '.'))
        or re.search(r'[\\:*?"<>|\x00-\x1f\x7f]', p)
        or re.fullmatch(r'(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?', p)
        for p in parts
    ):
        raise ValueError('unsafe relative path')
    return parts


_WIN_LINK_TAGS = frozenset(
    tag for tag in (
        getattr(stat, 'IO_REPARSE_TAG_SYMLINK', 0xA000000C),
        getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', 0xA0000003),
    ) if tag
)


def _stat_is_link(info):
    if stat.S_ISLNK(getattr(info, 'st_mode', 0)):
        return True
    tag = getattr(info, 'st_reparse_tag', 0)
    if tag:
        return bool(tag & 0x20000000) or (tag in _WIN_LINK_TAGS)
    return bool(getattr(info, 'st_file_attributes', 0) & 0x400)


def _unlinked(path):
    """Reject symlinks and NTFS junctions, including parents, while allowing OneDrive cloud placeholders."""
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        return False
    for component in (*reversed(path.parents), path):
        info = component.lstat()
        if _stat_is_link(info):
            return False
    return True


def _read_file(path, limit):
    """Open without following links; pin ancestors against replacement during reads."""
    path = Path(path)
    if not _unlinked(path):
        raise ValueError('linked path')
    handles = []
    fd = None
    try:
        if os.name == 'nt':
            import ctypes
            import msvcrt
            from ctypes import wintypes
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            create = kernel.CreateFileW
            create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                               wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
            create.restype = wintypes.HANDLE
            close = kernel.CloseHandle
            close.argtypes = [wintypes.HANDLE]
            # No FILE_SHARE_DELETE: parents cannot be renamed or replaced while pinned.
            for component in (*reversed(path.parents), path):
                leaf = component == path
                handle = create(str(component), 0x80000000 if leaf else 0, 3, None, 3,
                                0x00200000 | 0x02000000, None)
                if handle == wintypes.HANDLE(-1).value:
                    raise OSError('cannot open guarded file')
                handles.append(handle)
                if not _unlinked(component):
                    raise ValueError('linked path')
            fd = msvcrt.open_osfhandle(handles.pop(), os.O_RDONLY | os.O_BINARY)
        else:
            fd = os.open(path.anchor, os.O_RDONLY | os.O_DIRECTORY)
            for index, component in enumerate(path.parts[1:]):
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                if index < len(path.parts) - 2:
                    flags |= os.O_DIRECTORY
                child = os.open(component, flags, dir_fd=fd)
                os.close(fd)
                fd = child
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError('nonregular or oversized file')
        with os.fdopen(fd, 'rb') as stream:
            fd = None
            content = stream.read(limit + 1)
        if len(content) > limit:
            raise ValueError('oversized file')
        return content, info.st_mtime
    finally:
        if fd is not None:
            os.close(fd)
        for handle in reversed(handles):
            close(handle)


def _libraries():
    """Discover libraries without the legacy helper's unguarded VDF file reads."""
    result = []
    for root in _common.steam_roots()[:64]:
        try:
            if not _unlinked(root):
                continue
            if root not in result:
                result.append(root)
            content, _ = _read_file(root / 'steamapps/libraryfolders.vdf', 1024 * 1024)
            for value in re.findall(r'"path"\s+"([^"\r\n]{1,4096})"', content.decode('utf-8', 'strict'))[:64]:
                path = Path(value.replace('\\\\', '\\'))
                if path.is_absolute() and path not in result and _unlinked(path):
                    result.append(path)
                if len(result) >= 64:
                    return result
        except (OSError, ValueError):
            continue
    return result[:64]


def _roots(appid, kind):
    home = _common.deck_home()
    native = {'documents': 'Documents', 'appdata': 'AppData/Roaming', 'localappdata': 'AppData/Local',
              'saved_games': 'Saved Games', 'linux_data': '.local/share', 'linux_config': '.config'}
    if kind in native:
        paths = [home / native[kind]]
        if os.name == 'nt':
            if kind == 'documents':
                paths = _common.documents_dirs() + paths
            elif kind in ('appdata', 'localappdata'):
                value = os.environ.get('APPDATA' if kind == 'appdata' else 'LOCALAPPDATA')
                paths = [Path(value)] + paths if value else paths
            elif kind == 'saved_games' and os.environ.get('USERPROFILE'):
                paths = [Path(os.environ['USERPROFILE']) / 'Saved Games'] + paths
        if kind in ('documents', 'appdata', 'localappdata', 'saved_games'):
            paths += [p / 'steamapps/compatdata' / appid / 'pfx/drive_c/users/steamuser' / native[kind]
                      for p in _libraries()]
        return paths
    if kind == 'proton':
        return [p / 'steamapps/compatdata' / appid / 'pfx/drive_c/users/steamuser'
                for p in _libraries()]
    result = []
    for steam in _common.steam_roots()[:64]:
        users = steam / 'userdata'
        try:
            if not _unlinked(users):
                continue
            # Bounded discovery, numeric account directories only; no recursive glob.
            with os.scandir(users) as entries:
                for index, entry in enumerate(entries):
                    if index >= 1024:
                        break
                    if re.fullmatch(r'[0-9]{1,20}', entry.name):
                        result.append(users / entry.name / appid / 'remote')
        except OSError:
            continue
    return result


def _text(value):
    if isinstance(value, str):
        if len(value) > 512:
            raise ValueError('text too long')
        return value
    if (not isinstance(value, dict) or not value or 'en' not in value
            or set(value) - LANGS or not all(isinstance(x, str) and len(x) <= 512 for x in value.values())):
        raise ValueError('invalid language dictionary')
    return value.get(os.environ.get('CONTINUE_LANG', 'en').lower(), value['en'])


def _schema(spec):
    if not isinstance(spec, dict) or set(spec) - {'version', 'format', 'root', 'path', 'place', 'objective', 'facts'}:
        raise ValueError('invalid definition')
    if type(spec.get('version')) is not int or spec['version'] != 1 or spec.get('format') not in ('json', 'ini', 'xml', 'regex', 'gvas', 'sqlite'):
        raise ValueError('unsupported definition')
    if spec.get('root') not in ROOTS:
        raise ValueError('unknown root')
    parts = _parts(spec.get('path'))
    if spec['root'] == 'proton' and parts[0] not in ('AppData', 'Documents', 'Saved Games'):
        raise ValueError('proton user data only')
    facts = spec.get('facts', [])
    if not isinstance(facts, list) or len(facts) > 32:
        raise ValueError('too many facts')
    ids = set()
    for field, fact in [(spec.get('place'), False), (spec.get('objective'), False)] + [(f, True) for f in facts]:
        if field is None and not fact:
            continue
        allowed = {'path', 'pattern', 'map', 'prefix', 'suffix'} | ({'id', 'label'} if fact else set())
        if not isinstance(field, dict) or set(field) - allowed:
            raise ValueError('invalid field')
        if fact:
            ident = field.get('id')
            if not isinstance(ident, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', ident) or ident in ids:
                raise ValueError('invalid fact id')
            ids.add(ident)
            _text(field.get('label'))
        for key in ('prefix', 'suffix'):
            _text(field.get(key, ''))
        mapping = field.get('map', {})
        if not isinstance(mapping, dict) or len(mapping) > 256:
            raise ValueError('invalid map')
        for key, value in mapping.items():
            if not isinstance(key, str) or len(key) > 512:
                raise ValueError('invalid map key')
            _text(value)
        if spec['format'] == 'regex':
            if 'path' in field:
                raise ValueError('regex uses pattern')
            _regex_graph(field.get('pattern'))
        else:
            path = field.get('path')
            separator = '/' if spec['format'] == 'xml' else '.'
            if ('pattern' in field or not isinstance(path, str) or len(path) > 256
                    or not 1 <= len(path.split(separator)) <= 32
                    or any(not re.fullmatch(r'[A-Za-z0-9_:-]+', p) for p in path.split(separator))):
                raise ValueError('invalid extraction path')
            if spec['format'] in ('ini', 'sqlite') and len(path.split('.')) != 2:
                raise ValueError('ini/sqlite needs section.key or table.column')
            if spec['format'] == 'sqlite' and any(not re.fullmatch(r'[A-Za-z0-9_]+', p) for p in path.split('.')):
                raise ValueError('invalid sqlite identifier')
    return parts


def _regex_graph(pattern):
    """Compile a small regex subset to a Thompson NFA, without backtracking.

    Single-character atoms, one capture, ^/$ and atom */+/? are supported.
    Reject alternation, backreferences, lookaround, nested/quantified groups,
    counted repetition and lazy/possessive modifiers. Runtime O(text * pattern).
    """
    if not isinstance(pattern, str) or not 1 <= len(pattern) <= 128:
        raise ValueError('invalid pattern')
    edges = [[]]
    current = 0
    group = 0
    inside = False
    i = 0

    def node():
        edges.append([])
        return len(edges) - 1

    while i < len(pattern):
        c = pattern[i]
        if c in '()^$':
            if c == '(':
                if group or inside:
                    raise ValueError('one unnested capture required')
                inside = True
                group += 1
            if c == ')':
                if not inside:
                    raise ValueError('unmatched group')
                inside = False
            nxt = node()
            edges[current].append((c, None, nxt))
            current = nxt
            i += 1
            continue
        if c in '|*+?{}]':
            raise ValueError('unsupported regex syntax')
        start = i
        if c == '\\':
            i += 1
            if i >= len(pattern) or (pattern[i].isalnum() and pattern[i] not in 'dDsSwWntfr'):
                raise ValueError('unsupported escape')
        elif c == '[':
            i += 1
            if i < len(pattern) and pattern[i] == '^':
                i += 1
            while i < len(pattern) and pattern[i] != ']':
                if pattern[i] == '\\':
                    i += 1
                    if i >= len(pattern) or (pattern[i].isalnum() and pattern[i] not in 'dDsSwWntfr'):
                        raise ValueError('unsupported class escape')
                i += 1
            if i >= len(pattern):
                raise ValueError('unclosed class')
        i += 1
        matcher = re.compile(pattern[start:i])  # exactly one character, never a group or repetition
        quantifier = pattern[i] if i < len(pattern) and pattern[i] in '*+?' else ''
        if quantifier:
            i += 1
        nxt = node()
        if quantifier in ('*', '?'):
            edges[current].append(('', None, nxt))
        edges[current].append(('char', matcher, nxt))
        if quantifier in ('*', '+'):
            edges[nxt].append(('char', matcher, nxt))
        current = nxt
    if inside or group != 1:
        raise ValueError('one complete capture required')
    return edges, current


def _regex(pattern, text):
    edges, end = _regex_graph(pattern)
    # Ordered Thompson threads retain greedy capture priority when two paths
    # reach the same state. Deduplicating by start offset loses that priority.
    active = []
    best = None
    for pos in range(len(text) + 1):
        if best is None:
            active.append((0, (pos, None, None)))
        queue = [('state', state, value) for state, value in reversed(active)]
        seen, following = set(), []
        while queue:
            action, target, value = queue.pop()
            begin, left, right = value
            if action == 'state':
                if target in seen:
                    continue
                seen.add(target)
                if target == end:
                    best = value
                    break  # Only higher-priority greedy threads can improve this match.
                ordered = sorted(edges[target], key=lambda edge: edge[0] != 'char')
                queue.extend(('edge', edge, value) for edge in reversed(ordered))
            else:
                kind, matcher, dest = target
                if kind == 'char':
                    if pos < len(text) and matcher.fullmatch(text[pos]):
                        following.append((dest, value))
                elif not ((kind == '^' and pos != 0) or (kind == '$' and pos != len(text))):
                    capture = (begin, pos if kind == '(' else left, pos if kind == ')' else right)
                    queue.append(('state', dest, capture))
        active = following
        if best is not None and not active:
            break
    return text[best[1]:best[2]] if best is not None else None


def _xml(text):
    # Expat is independent of ElementTree on Decky's reduced Python runtime.
    from xml.parsers import expat
    parser = expat.ParserCreate()
    values, stack, chunks = {}, [], []

    def reject(*args):
        raise ValueError('XML declarations/entities forbidden')

    def start(tag, attrs):
        if len(stack) >= 64 or len(values) >= 65536:
            raise ValueError('XML bounds')
        stack.append(tag)
        chunks.append([])

    def end(tag):
        values.setdefault('/'.join(stack), ''.join(chunks.pop()))
        stack.pop()

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = lambda value: chunks[-1].append(value) if chunks else None
    parser.StartDoctypeDeclHandler = reject
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    try:
        parser.Parse(text, True)
    except expat.ExpatError as error:
        raise ValueError('malformed XML') from error
    return values


def _decompress_bounded(content, limit):
    if content.startswith(b'\x1f\x8b'):
        dc = zlib.decompressobj(16 + zlib.MAX_WBITS)
        out = dc.decompress(content, limit + 1)
        if len(out) > limit or dc.unconsumed_tail:
            raise ValueError('decompressed save too large')
        return out
    if len(content) >= 6 and content[0] == 0x78 and content[1] in (0x01, 0x5E, 0x9C, 0xDA):
        try:
            dc = zlib.decompressobj()
            out = dc.decompress(content, limit + 1)
            if len(out) <= limit and not dc.unconsumed_tail and out:
                return out
        except zlib.error:
            pass
    return content


def _decode_text(content):
    if content.startswith((b'\xff\xfe', b'\xfe\xff')):
        return content.decode('utf-16', 'strict').lstrip('\ufeff')
    return content.decode('utf-8-sig', 'strict')


def _read_sqlite_fields(content, paths):
    values = {}
    if not content.startswith(b'SQLite format 3\x00'):
        raise ValueError('not a sqlite database')
    fd, tmp_name = tempfile.mkstemp(prefix='continue-cr-', suffix='.sqlite')
    try:
        with os.fdopen(fd, 'wb') as fh:
            fh.write(content)
        conn = sqlite3.connect(f'file:{tmp_name}?mode=ro', uri=True, timeout=1.0)
        try:
            cur = conn.cursor()
            for p in paths:
                tbl, col = p.split('.')
                if not (re.fullmatch(r'[A-Za-z0-9_]+', tbl) and re.fullmatch(r'[A-Za-z0-9_]+', col)):
                    continue
                try:
                    row = cur.execute(f'SELECT "{col}" FROM "{tbl}" LIMIT 1').fetchone()
                except sqlite3.Error:
                    continue
                if row and row[0] is not None and not isinstance(row[0], bytes):
                    values[p] = row[0]
        finally:
            conn.close()
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
    return values


def _card(spec, content, source, observed):
    fmt = spec['format']
    if fmt != 'sqlite':
        content = _decompress_bounded(content, MAX_SAVE)
    if fmt == 'gvas':
        from ddsaves import gvas
        parsed = gvas.unwrap((gvas.read(content) or {}).get('props') or {})
        text = ''
    elif fmt == 'sqlite':
        req_paths = [
            f.get('path') for f in ([spec.get('place'), spec.get('objective')] + list(spec.get('facts', [])))
            if isinstance(f, dict) and isinstance(f.get('path'), str)
        ]
        parsed = _read_sqlite_fields(content, req_paths)
        text = ''
    else:
        text = _decode_text(content)
        if fmt == 'regex' and len(content) > MAX_REGEX_TEXT:
            raise ValueError('regex text too large')
        if fmt == 'json':
            parsed = json.loads(text)
        elif fmt == 'ini':
            parsed = configparser.ConfigParser(interpolation=None, strict=True)
            try:
                parsed.read_string(text)
            except configparser.MissingSectionHeaderError:
                parsed.read_string('[root]\n' + text)
        elif fmt == 'xml':
            parsed = _xml(text)

    def value(field):
        if field is None:
            return None
        path = field.get('path', '')
        try:
            if fmt == 'regex':
                raw = _regex(field['pattern'], text)
            elif fmt == 'ini':
                section, key = path.split('.')
                raw = parsed.get(section, key, fallback=None)
            elif fmt in ('xml', 'sqlite'):
                raw = parsed.get(path)
            else:
                raw = parsed
                for part in path.split('.'):
                    raw = raw[int(part)] if isinstance(raw, list) and part.isascii() and part.isdigit() else raw[part]
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        if raw is None or type(raw) not in (str, int, float, bool):
            return None
        if type(raw) is float and (raw != raw or abs(raw) >= 1e18):
            return None
        raw = str(raw)
        if len(raw) > 512:
            return None
        if 'map' in field:
            if raw not in field['map']:
                return None  # unmapped enums are unknown, not invented labels
            raw = _text(field['map'][raw])
        return _text(field.get('prefix', '')) + raw + _text(field.get('suffix', ''))

    facts = []
    for field in spec.get('facts', []):
        result = value(field)
        if result is not None:
            facts.append({'id': field['id'], 'label': _text(field['label']), 'value': result})
    place, objective = value(spec.get('place')), value(spec.get('objective'))
    if not facts and not place and not objective:
        return None
    return validate_card({'place': place, 'objective': objective, 'facts': facts,
                          'source_path': str(source), 'observed_at': observed,
                          'progress': {}, 'proven': [], 'unproven': []})


def read(appid, data_dir):
    """Return a validated raw save card or None; never run definition-supplied code."""
    try:
        appid = app_id(appid)
        definition = Path(data_dir) / 'community_readers' / (appid + '.json')
        content, _ = _read_file(definition, MAX_SPEC)
        spec = json.loads(content.decode('utf-8-sig'))
        parts = _schema(spec)
        for root in _roots(appid, spec['root']):
            path = root.joinpath(*parts)
            try:
                content, observed = _read_file(path, MAX_REGEX_TEXT if spec['format'] == 'regex' else MAX_SAVE)
                result = _card(spec, content, path, observed)
                if result:
                    return result
            except (OSError, ValueError, RecursionError, configparser.Error):
                continue
    except (OSError, ValueError, TypeError, RecursionError, configparser.Error, re.error):
        pass
    return None


def import_reader_spec(data_dir, appid, spec):
    """Validate and atomically install a Community JSON Reader spec into DATA/community_readers/<appid>.json."""
    import tempfile
    aid = app_id(appid)
    if not isinstance(spec, dict):
        raise ValueError('invalid spec')
    _schema(spec)
    encoded = json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=False).encode('utf-8')
    if len(encoded) > MAX_SPEC:
        raise ValueError('spec too large')
    root = Path(os.path.abspath(os.fspath(data_dir)))
    if not _unlinked(root):
        raise ValueError('unsafe data dir')
    target_dir = root / 'community_readers'
    target_dir.mkdir(parents=True, exist_ok=True)
    if not _unlinked(target_dir):
        raise ValueError('unsafe community_readers dir')
    dest = target_dir / (aid + '.json')
    if dest.exists() and not _unlinked(dest):
        raise ValueError('unsafe destination file')
    fd, tmp_name = tempfile.mkstemp(prefix=f'.cr_{aid}_', suffix='.tmp', dir=str(target_dir))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, 'wb') as fh:
            fh.write(encoded)
            fh.flush()
            os.fsync(fh.fileno())
        last_err = None
        for attempt in range(8):
            try:
                os.replace(str(tmp), str(dest))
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
    return {
        'ok': True,
        'appid': int(aid),
        'format': spec['format'],
        'facts_count': len(spec.get('facts') or []),
    }


def import_reader_from_downloads(data_dir, appid, *, search_dirs=None):
    """Find and install '<appid>.json' from Downloads/Desktop after strict schema + symlink validation."""
    aid = app_id(appid)
    if search_dirs is not None:
        dirs = [Path(d) for d in search_dirs]
    else:
        import profile_sync
        dirs = list(profile_sync._exchange_dirs())
    fname = aid + '.json'
    candidates = []
    for folder in dirs:
        try:
            cand = Path(os.path.abspath(os.fspath(folder))) / fname
            if not _unlinked(cand) or not cand.is_file():
                continue
            candidates.append((cand.stat().st_mtime, cand))
        except OSError:
            continue
    candidates.sort(key=lambda item: -item[0])
    for _mtime, cand in candidates[:8]:
        try:
            content, _obs = _read_file(cand, MAX_SPEC)
            spec = json.loads(content.decode('utf-8-sig'))
            return import_reader_spec(data_dir, aid, spec)
        except (OSError, ValueError, TypeError, UnicodeDecodeError):
            continue
    return {'ok': False, 'error': 'not_found'}
