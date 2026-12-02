"""Read-only, bounded source-file snapshots for the official dialog generator."""
import os
from pathlib import Path
import stat
from ddsaves._engines import bounded_read_bytes, SaveFormatError

LIMIT = 64 * 1024 * 1024


def checked_directory(path):
    path = Path(path)
    if ".." in path.parts:
        raise SaveFormatError("parent traversal")
    path = Path(os.path.abspath(path))
    for part in [*reversed(path.parents), path]:
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise SaveFormatError("linked directory")
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise SaveFormatError("expected directory")
    return path


def snapshot(path):
    return bounded_read_bytes(path, max_bytes=LIMIT)

