"""Diagnose TEKKEN 8 packages and refuse encrypted localization inputs.

TEKKEN 8 internal project name: Polaris.
Observed packages: pakchunk0-Windows.pak (UE4 pak v11, Oodle, unencrypted) and
pakchunk0-Windows.utoc / global.utoc (IoStore TOC v5, unencrypted).
No decryption, external executables, or extracted game text are included.
Localization schema is unverified; this blueprint cannot yet emit name tables.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct

from reader import checked_path

FOOTER_BYTES = 221
MAGIC = 0x5A6F12E1
MAX_INDEX_BYTES = 64 * 1024 * 1024


def parse_footer(data: bytes, file_size: int) -> dict:
    """Parse the observed UE4 pak v11 221-byte footer."""
    if len(data) != FOOTER_BYTES or file_size < FOOTER_BYTES:
        raise ValueError("truncated footer")
    if data[16] not in (0, 1):
        raise ValueError("invalid index encryption flag")
    magic, version, offset, size = struct.unpack_from("<IIqq", data, 17)
    if magic != MAGIC or version != 11:
        raise ValueError("unsupported package footer")
    if offset < 0 or size <= 0 or size > MAX_INDEX_BYTES or offset + size > file_size - FOOTER_BYTES:
        raise ValueError("invalid index bounds")
    methods = []
    for start in range(61, 221, 32):
        raw = data[start:start + 32]
        name, separator, padding = raw.partition(b"\0")
        if not separator or any(padding):
            raise ValueError("invalid compression method field")
        if name:
            methods.append(name.decode("ascii"))
    return {"pak_version": version, "encrypted_index": bool(data[16]),
            "index_offset": offset, "index_size": size, "package_size": file_size,
            "footer_offset": file_size - FOOTER_BYTES,
            "footer_sha256": hashlib.sha256(data).hexdigest(),
            "compression_methods": methods}


def parse_utoc(data: bytes, file_size: int) -> dict:
    """Inspect only the installed IOStore v5 fixed 144-byte header."""
    if len(data) != 144 or file_size < 144 or data[:16] != b"-==--==--==--==-":
        raise ValueError("truncated or unsupported IoStore header")
    if data[16] != 5 or any(data[17:20]):
        raise ValueError("unsupported IoStore version")
    header_size = struct.unpack_from("<I", data, 20)[0]
    directory_size = struct.unpack_from("<I", data, 48)[0]
    flags = data[80]
    if (header_size != 144 or flags & ~15 or directory_size > MAX_INDEX_BYTES
            or directory_size > file_size - header_size):
        raise ValueError("unsupported IoStore bounds or flags")
    return {"toc_version": data[16], "container_flags": flags,
            "encrypted": bool(flags & 2), "directory_index_size": directory_size,
            "header_sha256": hashlib.sha256(data).hexdigest()}


def inspect_package(path) -> dict:
    path = checked_path(path)
    is_utoc = path.suffix.casefold() == ".utoc"
    read_size = 144 if is_utoc else FOOTER_BYTES
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("nonregular package")
    checked_path(path)
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        expected = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        if (not stat.S_ISREG(opened.st_mode)
                or (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns) != expected):
            raise ValueError("package changed before inspection")
        stream.seek(0 if is_utoc else max(0, info.st_size - FOOTER_BYTES))
        data = stream.read(min(read_size, info.st_size))
        after = os.fstat(stream.fileno())
        if (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) != expected:
            raise ValueError("package changed during inspection")
    return parse_utoc(data, info.st_size) if is_utoc else parse_footer(data, info.st_size)


def generate(game_files) -> dict:
    """No output until unencrypted official localization is verified."""
    root = checked_path(game_files)
    packages = [root] if root.is_file() else [
        root / "Polaris/Content/Paks/pakchunk0-Windows.pak",
        root / "Polaris/Content/Paks/pakchunk0-Windows.utoc",
        root / "Polaris/Content/Paks/global.utoc",
    ]
    for package in packages:
        info = inspect_package(package)
        if info.get("encrypted_index") or info.get("encrypted"):
            raise ValueError("blocked: encrypted package index or container; extraction stopped")
    raise ValueError("blocked: unencrypted localization layout has not been verified")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_files", type=Path)
    parser.add_argument("--inspect", action="store_true",
                        help="read only the observed pak footer or IoStore header")
    args = parser.parse_args()
    try:
        if args.inspect:
            print(json.dumps(inspect_package(args.game_files), indent=2))
        else:
            generate(args.game_files)
    except (OSError, ValueError, UnicodeError, struct.error) as error:
        parser.exit(1, str(error) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
