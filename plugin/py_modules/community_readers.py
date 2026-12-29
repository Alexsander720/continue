"""Declarative community save readers. No definition is imported or executed.

All paths originate in a fixed root registry. Invalid definitions/saves fail closed.
Community values are observations, never automatically marked as proven fields.
"""
import base64
import codecs
import configparser
from contextlib import contextmanager
import json
import math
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
MAX_JSON_NODES = 65536
MAX_JSON_DEPTH = 64
MAX_REGEX_STEPS = 1_000_000
TREES = ('json', 'gvas', 'msgpack')
LANGS = {'en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'}
ROOTS = {'documents', 'appdata', 'localappdata', 'locallow', 'saved_games', 'linux_data', 'linux_config', 'proton', 'remote'}


class _WorkLimit(ValueError):
    """The entire observation must stop, including its remaining facts and candidate files."""


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('duplicate JSON key')
        obj[key] = value
    return obj


def _finite_number(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError('Nonfinite JSON number')
    return value


def _json_loads(text, *, max_nodes=None):
    # Constant-space preflight before json.loads builds a tree. Keys count too;
    # escaped quotes and brackets inside strings never change the nesting depth.
    limit = MAX_JSON_NODES if max_nodes is None else max_nodes
    depth = nodes = 0
    quoted = escaped = atom = False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
            continue
        if char == '"':
            quoted, atom = True, False
            nodes += 1
        elif char in '[{':
            depth += 1
            nodes += 1
            atom = False
        elif char in ']}':
            depth -= 1
            atom = False
        elif char in ' \r\n\t,:':
            atom = False
        elif not atom:
            nodes += 1
            atom = True
        if nodes > limit or depth > MAX_JSON_DEPTH:
            raise _WorkLimit('JSON node/depth limit')
    result = json.loads(text, parse_constant=_finite_number, parse_float=_finite_number,
                        object_pairs_hook=_unique_object)
    # The JSON decoder accepts lone escaped surrogates which cannot be
    # written to a UTF-8 card, catalog or terminal.
    if '\\u' in text:
        def check_strings(item):
            if isinstance(item, str):
                item.encode('utf-8')
            elif isinstance(item, list):
                for value in item:
                    check_strings(value)
            elif isinstance(item, dict):
                for key, value in item.items():
                    key.encode('utf-8')
                    check_strings(value)
        check_strings(result)
    return result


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
        not p or len(p) > 255 or p in ('.', '..') or p.endswith((' ', '.'))
        or re.search(r'[\\:*?"<>|\x00-\x1f\x7f]', p)
        or re.fullmatch(r'(?i:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³]) *', p.split('.')[0])
        for p in parts
    ):
        raise ValueError('unsafe relative path: use forward slashes and ordinary file names inside the selected root')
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
            # No FILE_SHARE_DELETE on parent dirs: parents cannot be renamed/replaced while pinned.
            # On the leaf file itself, allow FILE_SHARE_DELETE (7) and omit FILE_FLAG_OPEN_REPARSE_POINT
            # so OneDrive cloud-only placeholders hydrate cleanly and game saves aren't blocked.
            leaf_before = None
            for component in (*reversed(path.parents), path):
                leaf = component == path
                if leaf:
                    if not _unlinked(component):
                        raise ValueError('linked path')
                    leaf_before = os.lstat(component)
                    if not stat.S_ISREG(leaf_before.st_mode):
                        raise ValueError('nonregular or oversized file')
                handle = create(
                    str(component),
                    0x80000000 if leaf else 0,
                    7 if leaf else 3,
                    None,
                    3,
                    0x08000000 if leaf else (0x00200000 | 0x02000000),
                    None,
                )
                if handle == wintypes.HANDLE(-1).value:
                    raise OSError('cannot open guarded file')
                handles.append(handle)
                if not _unlinked(component):
                    raise ValueError('linked path')
            fd = msvcrt.open_osfhandle(handles[-1], os.O_RDONLY | os.O_BINARY)
            handles.pop()
            if leaf_before is not None:
                leaf_after = os.fstat(fd)
                if (leaf_after.st_dev, leaf_after.st_ino) != (leaf_before.st_dev, leaf_before.st_ino):
                    raise ValueError('linked path')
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
            for rel_vdf in ('steamapps/libraryfolders.vdf', 'config/libraryfolders.vdf'):
                try:
                    content, _ = _read_file(root / rel_vdf, 1024 * 1024)
                except (OSError, ValueError):
                    continue
                for value in re.findall(r'"path"\s+"([^"\r\n]{1,4096})"', content.decode('utf-8', 'strict'))[:64]:
                    path = _common.real_root(Path(value.replace('\\\\', '\\')))
                    try:
                        if path.is_absolute() and path not in result and _unlinked(path):
                            result.append(path)
                    except OSError:
                        continue   # an unplugged drive must not hide the libraries listed after it
                    if len(result) >= 64:
                        return result
        except (OSError, ValueError):
            continue
    return result[:64]


def _roots(appid, kind):
    home = _common.deck_home()
    native = {'documents': 'Documents', 'appdata': 'AppData/Roaming', 'localappdata': 'AppData/Local',
              'locallow': 'AppData/LocalLow', 'saved_games': 'Saved Games',
              'linux_data': '.local/share', 'linux_config': '.config'}
    own = [Path(p) for p in (_common.current_places() or {}).get('users', [])]
    if own and kind not in ('linux_data', 'linux_config'):   # a copy that is not from Steam, in its own prefix
        return [] if kind == 'remote' else [user / native.get(kind, '') for user in own]
    if kind in native:
        paths = [home / native[kind]]
        if kind == 'linux_data' and os.environ.get('XDG_DATA_HOME'):
            xp = Path(os.environ['XDG_DATA_HOME'])
            if xp.is_absolute() and xp not in paths:
                paths = [xp] + paths
        elif kind == 'linux_config' and os.environ.get('XDG_CONFIG_HOME'):
            xp = Path(os.environ['XDG_CONFIG_HOME'])
            if xp.is_absolute() and xp not in paths:
                paths = [xp] + paths
        if os.name == 'nt':
            if kind == 'documents':
                paths = _common.documents_dirs() + paths
            elif kind in ('appdata', 'localappdata'):
                value = os.environ.get('APPDATA' if kind == 'appdata' else 'LOCALAPPDATA')
                paths = [Path(value)] + paths if value else paths
            elif kind == 'locallow':
                if os.environ.get('USERPROFILE'):
                    paths = [Path(os.environ['USERPROFILE']) / 'AppData/LocalLow'] + paths
                elif os.environ.get('LOCALAPPDATA'):
                    paths = [Path(os.environ['LOCALAPPDATA']).parent / 'LocalLow'] + paths
            elif kind == 'saved_games' and os.environ.get('USERPROFILE'):
                paths = [Path(os.environ['USERPROFILE']) / 'Saved Games'] + paths
        if kind in ('documents', 'appdata', 'localappdata', 'locallow', 'saved_games'):
            paths += [p / 'steamapps/compatdata' / appid / 'pfx/drive_c/users/steamuser' / native[kind]
                      for p in _libraries()]
        return paths
    if kind == 'proton':
        return [p / 'steamapps/compatdata' / appid / 'pfx/drive_c/users/steamuser'
                for p in _libraries()]
    import steam_account
    result = []
    for steam in _common.steam_roots()[:64]:
        users = steam / 'userdata'
        try:
            if not _unlinked(users):
                continue
            for user in steam_account.uid_dirs(users):
                result.append(user / appid / 'remote')
        except OSError:
            continue
    return result


def _text(value, *, required=False, language=None):
    if isinstance(value, str):
        if len(value) > 512:
            raise ValueError('text too long')
        if required and not value.strip():
            raise ValueError('empty text')
        return value
    if (not isinstance(value, dict) or not value or 'en' not in value
            or set(value) - LANGS or not all(isinstance(x, str) and len(x) <= 512 and
                                             (not required or x.strip()) for x in value.values())):
        raise ValueError('use text or a language dictionary with en and optional ru, uk, de, es, pt-br, zh-cn')
    return value.get(language or _common.lang(), value['en'])


def _validate_slot_pattern(value):
    if value is None:
        return None
    if not isinstance(value, str) or not 2 <= len(value) <= 128 or value.count('*') != 1:
        raise ValueError('invalid slot_pattern')
    if value.endswith((' ', '.')) or not re.fullmatch(r'[A-Za-z0-9_.*-]+', value):
        raise ValueError('invalid slot_pattern')
    prefix, suffix = value.split('*', 1)
    if not prefix and not suffix:
        raise ValueError('invalid slot_pattern')
    for sample in (value.replace('*', ''), value.replace('*', '0')):
        if re.fullmatch(r'(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?', sample):
            raise ValueError('invalid slot_pattern')
    return value


def _path_parts(path, fmt='json'):
    separator = '/' if fmt == 'xml' else '.'
    parts = path.split(separator) if isinstance(path, str) else []
    if (not isinstance(path, str) or len(path) > 256 or not 1 <= len(parts) <= 32
            or any(
                not (
                    re.fullmatch(r'@[A-Za-z0-9_:-]+', p)
                    if (fmt == 'xml' and idx > 0 and idx == len(parts) - 1 and p.startswith('@'))
                    else re.fullmatch(r'[A-Za-z0-9_:-]+', p)
                )
                for idx, p in enumerate(parts)
            )):
        raise ValueError('invalid extraction path')
    return parts


def _count_rule(rule, fmt):
    """``true`` counts every entry; an object narrows it down by key prefix and by one value inside the entry."""
    if fmt not in TREES:
        raise ValueError('count needs json, gvas or msgpack')
    if rule is True:
        return
    if not isinstance(rule, dict) or not rule or set(rule) - {'key_prefix', 'field', 'is'}:
        raise ValueError('invalid count')
    prefix = rule.get('key_prefix', 'x')
    if not isinstance(prefix, str) or not 1 <= len(prefix) <= 128:
        raise ValueError('invalid count key_prefix')
    if 'field' in rule:
        _path_parts(rule['field'])
        if 'is' not in rule:
            raise ValueError('count field needs is')
    if 'is' in rule and (type(rule['is']) not in (str, int, float, bool) or len(str(rule['is'])) > 128
                         or (type(rule['is']) is float and not math.isfinite(rule['is']))):
        raise ValueError('invalid count is')


def _credit(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or not value.isprintable():
        raise ValueError('invalid name or author')


def _schema(spec):
    if not isinstance(spec, dict) or set(spec) - {
        'version', 'format', 'root', 'path', 'place', 'objective', 'facts',
        'slot_pattern', 'account_dir_wildcard', 'name', 'author',
    }:
        raise ValueError('invalid definition')
    for key, limit in (('name', 120), ('author', 60)):
        if key in spec:
            _credit(spec[key], limit)
    if type(spec.get('version')) is not int or spec['version'] != 1 or spec.get('format') not in (
        'json', 'ini', 'xml', 'regex', 'gvas', 'sqlite', 'msgpack'
    ):
        raise ValueError('unsupported definition')
    if not isinstance(spec.get('root'), str) or spec['root'] not in ROOTS:
        raise ValueError('unknown root')
    parts = _parts(spec.get('path'))
    if spec['root'] == 'proton' and parts[0] not in ('AppData', 'Documents', 'Saved Games'):
        raise ValueError('proton user data only')
    if 'slot_pattern' in spec:
        _validate_slot_pattern(spec['slot_pattern'])
    if 'account_dir_wildcard' in spec and type(spec['account_dir_wildcard']) is not bool:
        raise ValueError('invalid account_dir_wildcard')
    if (parts.count('YOUR_STEAM_ID') != int(spec.get('account_dir_wildcard', False))
            or parts[-1] == 'YOUR_STEAM_ID'):
        raise ValueError('use exactly one YOUR_STEAM_ID folder with account_dir_wildcard set to true')
    facts = spec.get('facts', [])
    if not isinstance(facts, list) or len(facts) > 32:
        raise ValueError('too many facts')
    ids = set()
    fields = [(k, spec[k], False) for k in ('place', 'objective') if spec.get(k) is not None]
    fields.extend((f'facts[{i}]', f, True) for i, f in enumerate(facts))
    if not fields:
        raise ValueError('define a place, objective or at least one fact')
    for location, field, fact in fields:
        try:
            _validate_field(field, fact, spec['format'], ids)
        except ValueError as exc:
            raise ValueError(f'{location}: {exc}') from exc
    return parts


def _validate_field(field, fact, fmt, ids):
    allowed = {'path', 'pattern', 'map', 'prefix', 'suffix'} | ({'id', 'label', 'count', 'extra'} if fact else set())
    if not isinstance(field, dict) or set(field) - allowed:
        raise ValueError('invalid field')
    if fact:
        ident = field.get('id')
        if not isinstance(ident, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', ident) or ident in ids:
            raise ValueError('use a unique fact id starting with a lowercase letter, followed by lowercase letters, digits or _')
        ids.add(ident)
        try:
            _text(field.get('label'), required=True)
        except ValueError as exc:
            raise ValueError(f'label: {exc}') from exc
        if type(field.get('extra', False)) is not bool:
            raise ValueError('invalid extra')
    for key in ('prefix', 'suffix'):
        _text(field.get(key, ''))
    mapping = field.get('map', {})
    if not isinstance(mapping, dict) or len(mapping) > 256 or ('map' in field and not mapping):
        raise ValueError('invalid map')
    for key, value in mapping.items():
        if not isinstance(key, str) or len(key) > 512:
            raise ValueError('invalid map key')
        _text(value, required=True)
    if fmt == 'regex':
        if 'path' in field or 'count' in field:
            raise ValueError('regex uses pattern')
        try:
            _regex_graph(field.get('pattern'))
        except (re.error, ValueError) as exc:
            raise ValueError(f'invalid regex pattern: {exc}') from exc
    else:
        path = field.get('path')
        if 'pattern' in field:
            raise ValueError('only regex uses pattern')
        if 'count' in field:
            _count_rule(field['count'], fmt)
        if not ('count' in field and path == '$'):   # the whole document can only be counted
            _path_parts(path, fmt)
        if fmt in ('ini', 'sqlite') and len(path.split('.')) != 2:
            raise ValueError('ini/sqlite needs section.key or table.column')
        if fmt == 'sqlite' and any(not re.fullmatch(r'[A-Za-z0-9_]+', p) for p in path.split('.')):
            raise ValueError('invalid sqlite identifier')


def check_shared(spec):
    """A definition for everyone: valid, small enough, and says which game it is for and who made it."""
    _schema(spec)
    if 'name' not in spec or 'author' not in spec:
        raise ValueError('a shared definition needs name and author')
    if len(json.dumps(spec, ensure_ascii=False).encode('utf-8')) > MAX_SPEC:
        raise ValueError('definition too large')


def _regex_graph(pattern):
    """Compile a small regex subset to a Thompson NFA, without backtracking.

    Single-character atoms, one capture, ^/$ and atom */+/? are supported.
    Reject alternation, backreferences, lookaround, nested/quantified groups,
    counted repetition and lazy/possessive modifiers. Runtime O(text * pattern).
    """
    if not isinstance(pattern, str) or not 1 <= len(pattern) <= 128:
        raise ValueError('use 1 to 128 characters and one capture')
    edges = [[]]
    current = 0
    capture_start = None
    inside = False
    i = 0

    def node():
        edges.append([])
        return len(edges) - 1

    while i < len(pattern):
        c = pattern[i]
        if c in '()^$':
            if c == '(':
                if capture_start is not None:
                    raise ValueError('one unnested capture required')
                inside = True
                capture_start = i + 1
            if c == ')':
                if not inside:
                    raise ValueError('unmatched group')
                if i == capture_start:
                    raise ValueError('empty capture')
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
    if inside or capture_start is None:
        raise ValueError('one complete capture required')
    return edges, current


def _regex(pattern, text, budget=None):
    if budget is None:
        budget = [MAX_REGEX_STEPS]
    edges, end = _regex_graph(pattern)
    # Ordered Thompson threads retain greedy capture priority when two paths
    # reach the same state. Deduplicating by start offset loses that priority.
    active = []
    best = None
    for pos in range(len(text) + 1):
        budget[0] -= 1
        if budget[0] < 0:
            raise _WorkLimit('regex work limit')
        if best is None:
            active.append((0, (pos, None, None)))
        queue = [('state', state, value) for state, value in reversed(active)]
        seen, following = set(), []
        while queue:
            budget[0] -= 1
            if budget[0] < 0:
                raise _WorkLimit('regex work limit')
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


def _decode_xml(raw):
    # Expat treats str input as already decoded. Choose the codec once,
    # even when a legacy document also happens to be valid UTF-8.
    signature = None
    for prefix, codec in (
        (codecs.BOM_UTF32_LE, 'utf-32-le'), (codecs.BOM_UTF32_BE, 'utf-32-be'),
        (codecs.BOM_UTF16_LE, 'utf-16-le'), (codecs.BOM_UTF16_BE, 'utf-16-be'),
        (codecs.BOM_UTF8, 'utf-8'),
    ):
        if raw.startswith(prefix):
            signature = codec
            raw = raw[len(prefix):]
            break
    if signature is None and raw.startswith((b'<\x00', b'\x00<')):
        signature = 'utf-16-le' if raw[0] else 'utf-16-be'

    if signature:
        text = raw.decode(signature)
        header = text
    else:
        # Without a Unicode signature the declaration itself is ASCII.
        end = raw.find(b'?>') if raw.startswith(b'<?xml') and raw[5:6].isspace() else -1
        header = raw[:end].decode('ascii') if end >= 0 else ''
    match = re.match(r"""<\?xml\s[^?]*?\bencoding\s*=\s*['"]([A-Za-z][\w.-]*)['"]""", header)
    if match and len(match[1]) > 64:
        raise ValueError('unsupported XML encoding')
    declared = codecs.lookup(match[1]).name if match else None
    if signature:
        family = signature.removesuffix('-le').removesuffix('-be')
        if declared and declared not in (signature, family):
            raise ValueError('contradictory XML encoding')
        return text
    codec = declared or 'utf-8'
    # Exclude Python transformation codecs such as unicode_escape.
    if not re.fullmatch(r'utf-8|ascii|iso8859-[0-9]+|cp125[0-8]|shift_jis|gbk|gb18030|'
                        r'big5|euc_jp|euc_kr|koi8-[ru]', codec):
        raise ValueError('unsupported XML encoding')
    return raw.decode(codec)


def _xml(data, *, duplicate_paths=None):
    # Expat is independent of ElementTree on Decky's reduced Python runtime.
    import pyexpat as expat

    def _run_parse(payload):
        parser = expat.ParserCreate()
        values, stack, chunks = {}, [], []
        nodes = path_size = 0

        def keep_first(path, value):
            if path in values and duplicate_paths is not None:
                duplicate_paths.add(path)
            values.setdefault(path, value)

        def reject(*args):
            raise ValueError('XML declarations/entities forbidden')

        def start(tag, attrs):
            nonlocal nodes, path_size
            nodes += 1 + len(attrs)
            path_size += len(tag) + 1
            if len(stack) >= 64 or nodes > 65536 or path_size > 1024:
                raise ValueError('XML bounds')
            stack.append(tag)
            chunks.append([])
            if attrs:
                prefix = '/'.join(stack)
                for ak, av in attrs.items():
                    if len(ak) > 1024:
                        raise ValueError('XML bounds')
                    av_s = av.strip()
                    if av_s:
                        keep_first(f'{prefix}/@{ak}', av_s)

        def end(tag):
            nonlocal path_size
            path_size -= len(tag) + 1
            txt = ''.join(chunks.pop()).strip()
            if txt:
                keep_first('/'.join(stack), txt)
            stack.pop()

        parser.StartElementHandler = start
        parser.EndElementHandler = end
        parser.CharacterDataHandler = lambda value: chunks[-1].append(value) if chunks else None
        parser.StartDoctypeDeclHandler = reject
        parser.EntityDeclHandler = reject
        parser.ExternalEntityRefHandler = reject
        parser.Parse(payload, True)
        return values

    try:
        return _run_parse(_decode_xml(data) if isinstance(data, (bytes, bytearray)) else data)
    except (expat.ExpatError, UnicodeDecodeError, LookupError) as error:
        raise ValueError('malformed XML') from error


def _decompress_bounded(content, limit):
    if len(content) > limit:
        raise ValueError('save too large')
    if content.startswith(b'\x1f\x8b'):
        kind, bits = 'gzip', 16 + zlib.MAX_WBITS
    elif len(content) >= 2 and content[0] == 0x78 and content[1] in (0x01, 0x5E, 0x9C, 0xDA):
        kind, bits = 'zlib', zlib.MAX_WBITS
    else:
        return content
    try:
        dc = zlib.decompressobj(bits)
        out = dc.decompress(content, limit + 1)
    except zlib.error as exc:
        if content.startswith(b'x^'):  # Also a valid prefix of plain text.
            return content
        raise ValueError(f'corrupt {kind} save') from exc
    if len(out) > limit or dc.unconsumed_tail:
        raise ValueError('decompressed save too large')
    if not dc.eof or dc.unused_data:
        raise ValueError(f'truncated or trailing data in {kind} save')
    return out


def _decode_text(content):
    if content.startswith((b'\xff\xfe\x00\x00', b'\x00\x00\xfe\xff')):
        return content.decode('utf-32', 'strict')
    if content.startswith((b'\xff\xfe', b'\xfe\xff')):
        return content.decode('utf-16', 'strict').lstrip('\ufeff')
    return content.decode('utf-8-sig', 'strict')


def _decode_json_bytes(content):
    stripped = content.removeprefix(b'\xef\xbb\xbf').strip()
    if 12 <= len(stripped) <= 2 * 1024 * 1024 and stripped.startswith((b'eyJ', b'W3s', b'eyB')):
        try:
            dec = base64.b64decode(stripped, validate=True)
            if dec.lstrip().startswith((b'{', b'[')):
                return _json_loads(_decode_text(dec))
        except _WorkLimit:
            raise
        except (ValueError, UnicodeDecodeError):
            pass
    try:
        return _json_loads(_decode_text(content))
    except _WorkLimit:
        raise
    except (ValueError, UnicodeDecodeError):
        if 16 <= len(content) <= 4 * 1024 * 1024 and not stripped.startswith((b'[', b'{', b'"')):
            idx = content[:128].find(b'{')
            if idx > 0:
                tail = content[idx:].rstrip(b'\x00 \t\r\n')
                if tail.endswith(b'}'):
                    return _json_loads(tail.decode('utf-8', 'strict'))
        raise


def _sqlite_fingerprint(paths):
    result = {}
    for suffix, path in paths.items():
        try:
            info = path.lstat()
        except FileNotFoundError:
            result[suffix] = None
            continue
        if _stat_is_link(info) or not stat.S_ISREG(info.st_mode):
            raise ValueError('unsafe SQLite file')
        result[suffix] = (info.st_mtime_ns, info.st_size, info.st_ino)
    return result


def _copy_sqlite(source, db):
    # The caller's format probe predates these stats. Read the main file
    # again in the same window as both sidecars, including on a retry.
    paths = {suffix: source.with_name(source.name + suffix) for suffix in ('', '-wal', '-journal')}
    for _ in range(2):
        before = _sqlite_fingerprint(paths)
        try:
            for suffix, path in paths.items():
                target = db.with_name(db.name + suffix)
                if suffix and (not before[suffix] or not before[suffix][1]):
                    target.unlink(missing_ok=True)  # discard a previous attempt's sidecar
                    continue
                data, _mtime = _read_file(path, MAX_SAVE)
                if before[suffix] is None or len(data) != before[suffix][1]:
                    raise ValueError('incomplete SQLite snapshot')
                if not suffix and not data.startswith(b'SQLite format 3\x00'):
                    raise ValueError('invalid SQLite database')
                # Multi-database rollback can reference a super-journal by
                # absolute path. Never let recovery follow it outside the copy.
                if suffix == '-journal' and data.endswith(b'\xd9\xd5\x05\xf9\x20\xa1\x63\xd7'):
                    raise ValueError('unsupported SQLite super-journal')
                target.write_bytes(data)
        except (OSError, ValueError):
            if before == _sqlite_fingerprint(paths):
                raise
            continue
        if before == _sqlite_fingerprint(paths):
            return
    raise ValueError('unstable SQLite snapshot')


@contextmanager
def _sqlite_snapshot(content, source_path=None):
    """Only SQLite's private copy may ever have a journal or shared memory."""
    if not content.startswith(b'SQLite format 3\x00') or len(content) > MAX_SAVE:
        raise ValueError('invalid SQLite database')
    with tempfile.TemporaryDirectory(prefix='continue-cr-') as folder:
        db = Path(folder) / 'save.sqlite'
        if source_path is None:
            db.write_bytes(content)
        else:
            _copy_sqlite(Path(source_path).absolute(), db)
        # Hot rollback requires write access to the private database. WAL
        # needs shared memory, but can keep the database itself read-only.
        mode = 'ro&immutable=1'
        if db.with_name('save.sqlite-journal').exists():
            mode = 'rw'
        elif db.with_name('save.sqlite-wal').exists():
            mode = 'ro'
        uri = db.as_uri() + '?mode=' + mode
        try:
            conn = sqlite3.connect(uri, uri=True, timeout=0.5)
            try:
                if hasattr(conn, 'setlimit'):
                    conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
                    conn.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 65536)
                deadline = time.monotonic() + 0.5
                conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
                conn.execute('PRAGMA trusted_schema = OFF')
                conn.execute('PRAGMA query_only = ON')
                yield conn
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise ValueError('invalid or over-budget SQLite snapshot') from exc


# Only ordinary stored tables. Views and virtual tables have no root page.
_SQLITE_TABLES = "SELECT name FROM sqlite_master WHERE type='table' AND rootpage > 0"


def _read_sqlite_fields(content, paths, source_path=None):
    values = {}
    with _sqlite_snapshot(content, source_path) as conn:
        for p in paths:
            if not re.fullmatch(r'[A-Za-z0-9_]+\.[A-Za-z0-9_]+', p):
                continue
            tbl, col = p.split('.')
            if not conn.execute(_SQLITE_TABLES + ' AND name = ? COLLATE NOCASE', (tbl,)).fetchone():
                continue
            try:
                row = conn.execute(f'SELECT "{tbl}"."{col}" FROM "{tbl}" LIMIT 1').fetchone()
            except sqlite3.OperationalError as exc:
                if 'no such column' in str(exc):
                    continue
                raise
            if row and row[0] is not None and not isinstance(row[0], bytes):
                values[p] = row[0]
    return values


def _msgpack(content):
    """Preflight one complete document before the shared streaming decoder allocates lists.

    Its per-container ceilings alone don't limit the sum of all nested arrays.
    Container map keys also trigger recursive JSON conversions in that decoder.
    """
    pos, remaining = 0, MAX_JSON_NODES

    def take(size):
        nonlocal pos
        start, pos = pos, pos + size
        if pos > len(content):
            raise ValueError('truncated MessagePack save')
        return content[start:pos]

    def scan(count, depth, mapping=False):
        nonlocal remaining
        remaining -= count
        if remaining < 0 or depth > MAX_JSON_DEPTH:
            raise _WorkLimit('MessagePack node/depth limit')
        # Compare decoded keys locally to each map. The same integer or
        # string can have several wire representations.
        seen = set() if mapping else None

        def remember(value):
            if value in seen:
                raise ValueError('duplicate MessagePack map key')
            seen.add(value)

        for index in range(count):
            tag = take(1)[0]
            key = mapping and index % 2 == 0
            if tag <= 0x7f or tag >= 0xe0:
                if key:
                    remember(tag if tag <= 0x7f else tag - 256)
                continue
            if tag in _common._MP_NUMBERS:
                unpack, size = _common._MP_NUMBERS[tag]
                raw = take(size)
                if tag in (0xca, 0xcb) and (key or not math.isfinite(unpack(raw, 0)[0])):
                    raise ValueError('invalid MessagePack number')
                if key:
                    remember(unpack(raw, 0)[0])
                continue
            if tag in _common._MP_SIZES:
                size = int.from_bytes(take(_common._MP_SIZES[tag]), 'big')
            elif 0xa0 <= tag <= 0xbf:
                size = tag & 31
            elif 0x80 <= tag <= 0x9f:
                size = tag & 15
            elif 0xd4 <= tag <= 0xd8:
                size = 1 << (tag - 0xd4)
            elif tag in (0xc0, 0xc2, 0xc3) and not key:
                continue
            else:
                raise ValueError('invalid MessagePack type or key')
            if 0xa0 <= tag <= 0xbf or 0xd9 <= tag <= 0xdb:
                text = take(size).decode('utf-8')
                if key:
                    remember(text)
            elif 0xc4 <= tag <= 0xc6:
                binary = take(size)
                if key:
                    remember(bytes(binary))
            elif key:
                raise ValueError('unsupported MessagePack map key')
            elif 0x80 <= tag <= 0x8f or tag in (0xde, 0xdf):
                scan(2 * size, depth + 1, True)
            elif 0x90 <= tag <= 0x9f or tag in (0xdc, 0xdd):
                scan(size, depth + 1)
            else:
                take(size + 1)  # extension type and payload

    scan(1, 0)
    if pos != len(content):
        raise ValueError('trailing MessagePack data')
    parsed = _common.msgpack_unpack(content)
    if not isinstance(parsed, (dict, list)):
        raise ValueError('invalid msgpack root')
    return parsed


def _gvas(content):
    from ddsaves import gvas
    doc = gvas.read(content)
    if not isinstance(doc, dict) or not isinstance(doc.get('props'), dict):
        raise ValueError('missing or invalid properties mapping')
    return gvas.unwrap(doc['props'])


def _walk(node, parts, resolved=None):
    """Follow a dotted path; -1 is the last entry of a list.

    A key that has dots of its own is tried after the plain reading of the path.
    """
    if not parts:
        return node
    head = parts[0]
    index = int(head) if re.fullmatch(r'-?[0-9]{1,9}', head) else None
    if isinstance(node, list) and index is not None:
        result = _walk(node[index], parts[1:], resolved)
        if resolved is not None:
            resolved.insert(0, str(index if index >= 0 else len(node) + index))
        return result
    if not isinstance(node, dict):
        raise KeyError(head)
    for size in range(1, len(parts) + 1):
        key = '.'.join(parts[:size])
        if key not in node:
            if size > 1 or index is None or index not in node:
                continue
            key = index
        try:
            result = _walk(node[key], parts[size:], resolved)
            if resolved is not None:
                resolved.insert(0, str(key))
            return result
        except (KeyError, IndexError):
            continue
    raise KeyError(head)


def _same(value, wanted):
    if type(value) in (int, float) and type(wanted) in (int, float):
        return value == wanted
    return type(value) in (str, int, float, bool) and _plain(value) == _plain(wanted)


def _plain(value):
    return str(value).lower() if type(value) is bool else str(value)


def _count(node, rule, *, warnings=None, ident=None):
    """How many entries of a list or an object match; None when there is nothing to count in."""
    if isinstance(node, dict):
        entries = node.items()
    elif isinstance(node, list):
        entries = ((None, item) for item in node)
    else:
        return None
    if rule is True:
        return len(node)
    prefix, field = rule.get('key_prefix'), rule.get('field')
    total = 0
    checked = found = False
    parts = field.split('.') if field else None
    for key, item in entries:
        if prefix is not None and not (isinstance(key, str) and key.startswith(prefix)):
            continue
        if 'is' in rule:
            checked = True
            try:
                value = _walk(item, parts) if parts else item
                found = True
                if not _same(value, rule['is']):
                    continue
            except (KeyError, IndexError):
                continue
        total += 1
    if warnings is not None and field and checked and not found:
        warnings.append(f'facts.{ident}.count.field did not resolve {field} in any candidate entry. Check the path.')
    return total


class _LinearConfigParser(configparser.RawConfigParser):
    # The stdlib pattern combines a lazy option with whitespace repetition,
    # retrying that whitespace at every position when a delimiter is absent.
    OPTCRE = re.compile(r'(?P<option>[^=:]*)(?P<vi>[=:])(?P<value>.*)$')


def _ini(content):
    text = _decode_text(content)
    if text.count('\n') + text.count('\r') - text.count('\r\n') > 65536:
        raise _WorkLimit('INI line limit')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if '\0' in text or any(len(line) > 4096 for line in text.split('\n')):
        raise ValueError('invalid or oversized INI line')
    parsed = _LinearConfigParser(interpolation=None, strict=True)
    parsed.optionxform = str
    try:
        parsed.read_string(text)
    except configparser.MissingSectionHeaderError:
        parsed.read_string('[root]\n' + text)
    return parsed


def _ini_value(raw):
    if raw is not None:
        raw = raw.strip()
        if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
            raw = raw[1:-1].strip()
    return raw or None


def _card(spec, content, source, observed, budget=None, *, language=None, warnings=None):
    if budget is None:
        budget = [MAX_REGEX_STEPS]
    fmt = spec['format']
    payload = _decompress_bounded(content, MAX_REGEX_TEXT if fmt == 'regex' else MAX_SAVE)
    if fmt == 'gvas':
        parsed = _gvas(payload)
    elif fmt == 'msgpack':
        parsed = _msgpack(payload)
    elif fmt == 'sqlite':
        req_paths = [
            f.get('path') for f in ([spec.get('place'), spec.get('objective')] + list(spec.get('facts', [])))
            if isinstance(f, dict) and isinstance(f.get('path'), str)
        ]
        parsed = _read_sqlite_fields(payload, req_paths, source_path=source if payload is content else None)
    elif fmt == 'json':
        parsed = _decode_json_bytes(payload)
    elif fmt == 'xml':
        parsed = _xml(payload)
    elif fmt == 'ini':
        parsed = _ini(payload)
    else:
        text = _decode_text(payload)

    def value(field):
        if field is None:
            return None
        path = field.get('path', '')
        try:
            if fmt == 'regex':
                raw = _regex(field['pattern'], text, budget)
            elif fmt == 'ini':
                section, key = path.split('.')
                raw = parsed.get(section, key, fallback=None)
                if raw is None and parsed.has_section(section):
                    key_l = key.lower()
                    for opt in parsed.options(section):
                        if opt.lower() == key_l:
                            raw = parsed.get(section, opt, fallback=None)
                            break
                raw = _ini_value(raw)
            elif fmt in ('xml', 'sqlite'):
                raw = parsed.get(path)
            else:
                raw = parsed if path == '$' else _walk(parsed, path.split('.'))
                if 'count' in field:
                    raw = _count(raw, field['count'], warnings=warnings, ident=field.get('id'))
        except _WorkLimit:
            raise
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        if raw is None or type(raw) not in (str, int, float, bool):
            return None
        if type(raw) is float and (raw != raw or abs(raw) >= 1e18):
            return None
        plain, raw = _plain(raw), str(raw)
        if len(raw) > 512:
            return None
        if 'map' in field:
            key = raw if raw in field['map'] else plain   # JSON true is "true" in a map, as in the save itself
            if key not in field['map']:
                return None  # unmapped enums are unknown, not invented labels
            raw = _text(field['map'][key], language=language)
        elif re.fullmatch(r'-?[1-9][0-9]{4,17}', raw):   # shorter ones stay: 2077 may be a year
            raw = _common.num(int(raw), language=language)
        if not raw.strip():
            return None
        return _text(field.get('prefix', ''), language=language) + raw + _text(field.get('suffix', ''), language=language)

    facts = []
    for field in spec.get('facts', []):
        result = value(field)
        if result is not None:
            facts.append({'id': field['id'], 'label': _text(field['label'], language=language), 'value': result,
                          **({'extra': True} if field.get('extra') else {})})
    place, objective = value(spec.get('place')), value(spec.get('objective'))
    if not facts and not place and not objective:
        return None
    return validate_card({'place': place, 'objective': objective, 'facts': facts,
                          'source_path': str(source), 'observed_at': observed,
                          'progress': {}, 'proven': [], 'unproven': []})


def _expand_account_dirs(root, parts, wildcard):
    if not wildcard or 'YOUR_STEAM_ID' not in parts:
        return [root.joinpath(*parts)]
    idx = parts.index('YOUR_STEAM_ID')
    before, after = parts[:idx], parts[idx + 1:]
    parent = root.joinpath(*before) if before else root
    try:
        if not _unlinked(parent) or not parent.is_dir():
            return []
        dirs = []
        others = _common.other_accounts()
        with os.scandir(parent) as it:
            for count, entry in enumerate(it):
                if count >= 64:
                    break
                if not re.fullmatch(r'[0-9]{1,20}', entry.name) or entry.name in others:
                    continue
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    cand_dir = parent / entry.name
                    if not _unlinked(cand_dir):
                        continue
                    mtime = entry.stat(follow_symlinks=False).st_mtime
                except OSError:
                    continue
                dirs.append((mtime, cand_dir.joinpath(*after) if after else cand_dir))
        dirs.sort(key=lambda item: item[0], reverse=True)
        return [p for _, p in dirs[:16]]
    except OSError:
        return []


def _expand_slot_files(target_path, slot_pattern):
    if not slot_pattern:
        return [target_path]
    parent = target_path.parent
    prefix, suffix = slot_pattern.split('*', 1)
    icase = os.name == 'nt'
    pfx = prefix.lower() if icase else prefix
    sfx = suffix.lower() if icase else suffix
    min_len = len(prefix) + len(suffix)
    matches = []
    try:
        if _unlinked(parent) and parent.is_dir():
            with os.scandir(parent) as it:
                for count, entry in enumerate(it):
                    if count >= 256:
                        break
                    name = entry.name
                    cmp_name = name.lower() if icase else name
                    if len(name) < min_len or not (cmp_name.startswith(pfx) and cmp_name.endswith(sfx)):
                        continue
                    try:
                        if not entry.is_file(follow_symlinks=False):
                            continue
                        cand = parent / name
                        if not _unlinked(cand):
                            continue
                        mtime = entry.stat(follow_symlinks=False).st_mtime
                    except OSError:
                        continue
                    matches.append((mtime, cand))
    except OSError:
        pass
    matches.sort(key=lambda item: item[0], reverse=True)
    ordered = [p for _, p in matches[:4]]
    if target_path not in ordered:
        ordered.append(target_path)
    return ordered


def _definition(appid, data_dir):
    """(definition, where it came from). The player's own file wins, even over a newer one from the shared list."""
    try:
        content, _ = _read_file(Path(data_dir) / 'community_readers' / (appid + '.json'), MAX_SPEC)
        return _json_loads(content.decode('utf-8-sig')), 'file'
    except FileNotFoundError:
        import community_catalog
        return community_catalog.entry(appid, data_dir), 'list'


def about(appid, data_dir):
    """Who made the community definition in use for this game and where it came from; None when there is none."""
    try:
        spec, origin = _definition(app_id(appid), data_dir)
        _schema(spec)
        return {'source': origin, 'author': spec.get('author')}
    except (OSError, ValueError, TypeError, RecursionError, re.error):
        return None


def has_reader(appid, data_dir):
    """An installed, schema-valid definition establishes support without a save."""
    return about(appid, data_dir) is not None


def read(appid, data_dir):
    """Return a validated raw save card or None; never run definition-supplied code."""
    try:
        appid = app_id(appid)
        spec, _ = _definition(appid, data_dir)
        parts = _schema(spec)
        acct_wc = bool(spec.get('account_dir_wildcard'))
        slot_pat = spec.get('slot_pattern')
        limit = MAX_REGEX_TEXT if spec['format'] == 'regex' else MAX_SAVE
        budget = [MAX_REGEX_STEPS]
        for root in _roots(appid, spec['root']):
            for target_path in _expand_account_dirs(root, parts, acct_wc):
                for path in _expand_slot_files(target_path, slot_pat):
                    try:
                        content, observed = _read_file(path, limit)
                        result = _card(spec, content, path, observed, budget)
                        if result:
                            return result
                    except _WorkLimit:
                        return None
                    except (OSError, ValueError, TypeError, zlib.error, RecursionError, configparser.Error):
                        continue
    except (OSError, ValueError, TypeError, zlib.error, RecursionError, configparser.Error, re.error):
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
    """Find and install 'continue-reader-<appid>.json' or '<appid>.json' from Downloads/Desktop after strict validation."""
    aid = app_id(appid)
    if search_dirs is not None:
        dirs = [Path(d) for d in search_dirs]
    else:
        import profile_sync
        dirs = [Path(p) for _label, p in profile_sync.default_exchange_dirs()]
    fnames = (f'continue-reader-{aid}.json', aid + '.json')
    candidates = []
    for folder in dirs:
        for fname in fnames:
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
            spec = _json_loads(content.decode('utf-8-sig'))
            return import_reader_spec(data_dir, aid, spec)
        except (OSError, ValueError, TypeError, UnicodeDecodeError):
            continue
    return {'ok': False, 'error': 'not_found'}
