"""Read-only, bounded source-file snapshots for the official dialog generator."""
import os
from pathlib import Path
import stat
from ddsaves._engines import bounded_read_bytes, SaveFormatError

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

LIMIT = 64 * 1024 * 1024


def checked_directory(path):
    path = Path(path)
    if ".." in path.parts:
        raise SaveFormatError("parent traversal")
    path = Path(os.path.abspath(path))
    for part in [*reversed(path.parents), path]:
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or _is_reparse_link(info):
            raise SaveFormatError("linked directory")
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise SaveFormatError("expected directory")
    return path


def snapshot(path):
    return bounded_read_bytes(path, max_bytes=LIMIT)

