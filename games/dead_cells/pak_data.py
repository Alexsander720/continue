"""Bounded read-only Dead Cells PAK v1 and gettext MO data parsing.

The PAK index format was checked against the installed ModTools/PAKTool.exe.
The multi-gigabyte container is streamed; only the bounded index and selected
localization members enter memory. No extraction paths come from archive names.
"""
import hashlib
import os
import struct
from ddsaves._engines import _open_regular
from safe_data import LIMIT, SaveFormatError


def exact(fd, count):
    if not 0 <= count <= LIMIT:
        raise SaveFormatError('PAK read size limit')
    output = bytearray()
    while len(output) < count:
        chunk = os.read(fd, min(65536, count-len(output)))
        if not chunk:
            raise SaveFormatError('truncated PAK')
        output.extend(chunk)
    return bytes(output)


def pak_index(raw, file_size):
    if len(raw) > LIMIT or len(raw) < 16 or raw[:3] != b'PAK' or raw[3] not in (0, 1):
        raise SaveFormatError('unsupported PAK header')
    header_size, data_size = struct.unpack_from('<ii', raw, 4)
    if len(raw) != header_size or file_size != header_size+data_size or raw[-4:] != b'DATA':
        raise SaveFormatError('PAK size or marker mismatch')
    position = 12 + (64 if raw[3] == 1 else 0)
    result, seen, nodes = {}, set(), 0

    def take(size):
        nonlocal position
        if size < 0 or position+size > len(raw)-4:
            raise SaveFormatError('truncated PAK index')
        value = raw[position:position+size]
        position += size
        return value

    def entry(parent='', depth=0):
        nonlocal nodes
        nodes += 1
        if depth > 64 or nodes > 100_000:
            raise SaveFormatError('PAK index complexity limit')
        length = take(1)[0]
        name = take(length).decode('utf8')
        flag = take(1)[0]
        if flag not in (0, 1):
            raise SaveFormatError('unsupported PAK entry flag')
        if not name and nodes != 1:
            raise SaveFormatError('empty PAK member')
        if name in ('.', '..') or '/' in name or '\\' in name or '\0' in name or ':' in name:
            raise SaveFormatError('unsafe PAK member name')
        full = (parent + '/' + name).strip('/')
        if full in seen:
            raise SaveFormatError('duplicate PAK member')
        seen.add(full)
        if flag:
            count = struct.unpack('<i', take(4))[0]
            if not 0 <= count <= 100_000:
                raise SaveFormatError('PAK entry count limit')
            for _ in range(count):
                entry(full, depth+1)
        else:
            offset, size, checksum = struct.unpack('<iiI', take(12))
            if offset < 0 or size < 0 or offset+size > data_size:
                raise SaveFormatError('PAK member bounds')
            result[full] = (header_size+offset, size, checksum)
    entry()
    if position != len(raw)-4:
        raise SaveFormatError('trailing PAK index bytes')
    return result


def selected_members(path, members):
    """Return a source digest and bounded member snapshots, never unpack files."""
    with _open_regular(path) as fd:
        before = os.fstat(fd)
        prefix = exact(fd, 12)
        if prefix[:3] != b'PAK' or prefix[3] not in (0, 1):
            raise SaveFormatError('unsupported PAK')
        header_size = struct.unpack_from('<i', prefix, 4)[0]
        if not 16 <= header_size <= LIMIT:
            raise SaveFormatError('PAK header size limit')
        raw = prefix + exact(fd, header_size-12)
        index = pak_index(raw, before.st_size)
        digest = hashlib.sha256()
        digest.update(raw)
        while True:
            chunk = os.read(fd, 1024*1024)
            if not chunk:
                break
            digest.update(chunk)
        copied = {}
        for name in members:
            if name not in index:
                continue
            offset, size, checksum = index[name]
            if size > LIMIT:
                raise SaveFormatError('PAK member size limit')
            os.lseek(fd, offset, os.SEEK_SET)
            copied[name] = exact(fd, size)
        after = os.fstat(fd)
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise SaveFormatError('PAK changed during snapshot')
    return digest.hexdigest(), copied


def mo_strings(raw):
    if len(raw) > LIMIT or len(raw) < 28:
        raise SaveFormatError('MO size limit')
    if raw[:4] == b'\xde\x12\x04\x95':
        endian = '<'
    elif raw[:4] == b'\x95\x04\x12\xde':
        endian = '>'
    else:
        raise SaveFormatError('invalid MO magic')
    _, revision, count, original, translated, _, _ = struct.unpack_from(endian+'7I', raw)
    if revision != 0 or count > 100_000:
        raise SaveFormatError('unsupported MO revision/count')
    if any(offset < 28 or offset+count*8 > len(raw) for offset in (original, translated)):
        raise SaveFormatError('MO index bounds')

    def string(table, index):
        size, offset = struct.unpack_from(endian+'2I', raw, table+index*8)
        if size > 1024*1024 or offset+size >= len(raw) or raw[offset+size] != 0:
            raise SaveFormatError('MO string bounds')
        return raw[offset:offset+size].decode('utf8')
    result = {}
    for i in range(count):
        key, value = string(original, i), string(translated, i)
        # Empty key is gettext metadata, never a visible localized name.
        if key:
            if key in result:
                raise SaveFormatError('duplicate MO key')
            result[key] = value
    return result
