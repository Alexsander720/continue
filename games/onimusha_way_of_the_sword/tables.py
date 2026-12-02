"""Header-only KPKA diagnosis. No extraction, name tables or decryption."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
from reader import checked_path


def parse_header(data: bytes, file_size: int) -> dict:
    if len(data) != 16 or file_size < 16:
        raise ValueError("truncated KPKA header")
    magic, major, minor, flags, count, fingerprint = struct.unpack("<4sBBHII", data)
    if magic != b"KPKA" or (major, minor) != (4, 2):
        raise ValueError("unsupported KPKA version")
    return {"version": [major, minor], "flags": flags, "entry_count": count,
            "fingerprint": fingerprint, "extraction_supported": False,
            "header_sha256": hashlib.sha256(data).hexdigest()}


def inspect_package(path) -> dict:
    path = checked_path(path)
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
        stream.seek(0)
        data = stream.read(min(16, info.st_size))
        after = os.fstat(stream.fileno())
        if (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) != expected:
            raise ValueError("package changed during inspection")
    return parse_header(data, info.st_size)


def generate(game_files):
    root = checked_path(game_files)
    packages = [root] if root.is_file() else [root / "re_chunk_000.pak",
                                            root / "re_chunk_000.pak.patch_001.pak"]
    for package in packages:
        info = inspect_package(package)
        if info["flags"]:
            raise ValueError("blocked: unsupported KPKA flags; possible encryption; extraction stopped")
    raise ValueError("blocked: localization layout has not been verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_files", type=Path)
    parser.add_argument("--inspect", action="store_true", help="read the fixed 16-byte header only")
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
