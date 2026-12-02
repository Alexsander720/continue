"""Validate open Remastered TTARCH2; name generation remains blocked.

Encrypted Lua stopped source analysis before localization was verified.
No names are guessed from printable byte runs; no game text is emitted.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import struct
import zlib

from reader import MAX_BYTES, guarded_path, read_bounded


class Blocked(ValueError):
    pass


def unpack_archive(data):
    """Observed NCTT / ZCTT wrappers only; encrypted variants are rejected."""
    if not isinstance(data, bytes) or len(data) > MAX_BYTES:
        raise ValueError("archive_size_limit")
    if data[:4] in (b"ECTT", b"eCTT"):
        raise Blocked("encrypted_archive")
    if len(data) < 12:
        raise ValueError("truncated_archive")
    if data[:4] == b"NCTT":
        size = struct.unpack_from("<Q", data, 4)[0]
        if size != len(data) - 12:
            raise ValueError("archive_length_mismatch")
        return data[12:]
    if data[:4] != b"ZCTT":
        raise ValueError("unsupported_archive")
    chunk_size, count = struct.unpack_from("<II", data, 4)
    if chunk_size != 65536 or not 0 < count <= MAX_BYTES // chunk_size:
        raise ValueError("decompressed_size_limit")
    header_end = 12 + (count + 1) * 8
    if header_end > len(data):
        raise ValueError("truncated_chunk_index")
    offsets = struct.unpack_from("<" + "Q" * (count + 1), data, 12)
    if offsets[0] != header_end or offsets[-1] != len(data):
        raise ValueError("invalid_chunk_boundaries")
    output = bytearray()
    for start, end in zip(offsets, offsets[1:]):
        if not header_end <= start < end <= len(data):
            raise ValueError("invalid_chunk_offset")
        decoder = zlib.decompressobj(-15)
        chunk = decoder.decompress(data[start:end], chunk_size)
        if len(chunk) != chunk_size or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise ValueError("invalid_compressed_chunk")
        output.extend(chunk)
    return bytes(output)


def archive_entries(payload):
    """Directory records include source ranges, never save facts."""
    if len(payload) > MAX_BYTES or len(payload) < 12 or payload[:4] != b"4ATT":
        raise ValueError("unsupported_archive_directory")
    names_size, count = struct.unpack_from("<II", payload, 4)
    names_start = 12 + count * 28
    data_start = names_start + names_size
    if count > MAX_BYTES // 28 or not names_size or data_start > len(payload):
        raise ValueError("invalid_directory_bounds")
    entries = {}
    for index in range(count):
        record = 12 + index * 28
        key, offset, size, reserved, page, name_offset = struct.unpack_from("<QQIIHH", payload, record)
        name_start = names_start + page * 65536 + name_offset
        if not names_start <= name_start < data_start:
            raise ValueError("invalid_name_offset")
        name_end = payload.find(b"\0", name_start, data_start)
        if name_end < 0 or name_end - name_start > 4096:
            raise ValueError("unterminated_name")
        name = payload[name_start:name_end].decode("utf-8")
        if not name or name in entries or reserved or data_start + offset + size > len(payload):
            raise ValueError("invalid_archive_entry")
        entries[name] = {"hash": key, "offset": data_start + offset,
                         "size": size, "record_offset": record}
    return entries


def inspect_archive(path):
    data = read_bounded(path)
    payload = unpack_archive(data)
    entries = archive_entries(payload)
    return {"size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "payload_size_bytes": len(payload), "entry_count": len(entries)}


def generate(game_files, language="en", output=None):
    if language not in ("en", "ru", "uk", "de", "fr", "es", "it"):
        raise ValueError("unsupported_language")
    source = guarded_path(game_files)
    archive = source / "Archives" / "Fables_pc_Menu_ar_data.ttarch2"
    inspect_archive(archive)
    raise Blocked("encrypted_control_scripts; localization_schema_and_save_mapping_unverified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_files", type=Path)
    parser.add_argument("--language", default="en")
    parser.add_argument("--output", type=Path, help="Reserved; blocked generation creates no file")
    args = parser.parse_args()
    try:
        generate(args.game_files, args.language, args.output)
    except (OSError, ValueError, TypeError, RuntimeError, OverflowError, zlib.error) as error:
        parser.exit(2, "blocked: " + str(error) + "\n")


if __name__ == "__main__":
    main()
