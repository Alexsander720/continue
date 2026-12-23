"""The SQLite database of a Hogwarts Legacy save whose chunks are compressed with Oodle Kraken.

Needs `ooz` (pip install pyooz); hogwarts_legacy.py imports this module only for such a save.
"""
from __future__ import annotations

from pathlib import Path
import struct

import ooz
from ddsaves._common import read_bytes

CHUNK_MAGIC = bytes.fromhex("c1832a9e")
SQLITE_HEADER = b"SQLite format 3\x00"
_MAX_CHUNK_BYTES = 16 * 1024 * 1024
_MAX_STREAM_BYTES = 64 * 1024 * 1024


def decompress_gvas_sqlite(sav_path: str | Path) -> bytes:
    data = read_bytes(Path(sav_path))
    data_len = len(data)
    pos = data.find(CHUNK_MAGIC)
    if pos == -1:
        # Check if already raw sqlite
        sql_pos = data.find(SQLITE_HEADER)
        if sql_pos != -1:
            return data[sql_pos:]
        raise ValueError("No compressed chunks or SQLite header found")

    full_stream = bytearray()
    while pos != -1 and pos + 48 <= data_len:
        tag, blk_sz, comp_sz, uncomp_sz = struct.unpack_from("<QQQQ", data, pos)
        c_sz, u_sz = struct.unpack_from("<QQ", data, pos + 32)
        if c_sz == 0 or pos + 48 + c_sz > data_len or comp_sz != c_sz or uncomp_sz != u_sz:
            # Skip false-positive magic inside surrounding bytes before stream starts;
            # once chunks have started, advance cleanly past this candidate.
            if not full_stream:
                pos = data.find(CHUNK_MAGIC, pos + 4)
                continue
            break
        if u_sz == 0 or u_sz > _MAX_CHUNK_BYTES or len(full_stream) + u_sz > _MAX_STREAM_BYTES:
            raise ValueError("Oodle chunk exceeds decompressed size limit")
        payload = data[pos + 48 : pos + 48 + c_sz]
        try:
            decomp = ooz.decompress(payload, u_sz)
        except (RuntimeError, ValueError, OSError, MemoryError, OverflowError):
            raise ValueError("Oodle chunk decompression failed") from None
        full_stream.extend(decomp)
        # Advance strictly past this chunk's compressed payload (never scan inside Oodle data)
        next_pos = pos + 48 + c_sz
        if next_pos + 4 <= data_len and data[next_pos : next_pos + 4] == CHUNK_MAGIC:
            pos = next_pos
        else:
            pos = data.find(CHUNK_MAGIC, next_pos)

    sql_pos = full_stream.find(SQLITE_HEADER)
    if sql_pos == -1:
        raise ValueError("SQLite header not found in decompressed stream")

    return bytes(full_stream[sql_pos:])
