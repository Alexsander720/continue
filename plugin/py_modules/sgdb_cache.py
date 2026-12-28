"""Read-through thumbnail disk budget; never follow links or recurse."""
import re
import stat
from pathlib import Path

DEFAULT_LIMIT_BYTES = 256 * 1024 * 1024
_THUMB = re.compile(r"[1-9][0-9]{0,18}\.(?:png|jpg)")


def _safe(path):
    for part in (path, *path.parents):
        st = part.lstat()
        if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & 0x400 or getattr(st, "st_reparse_tag", 0):
            raise ValueError("Linked thumbnail cache")
    return path


def prune(data_dir, limit=DEFAULT_LIMIT_BYTES, protected=()):
    """Evict oldest last-use mtimes. A protected batch may exceed a tiny test budget."""
    removed = freed = total = 0
    folder = Path(data_dir).absolute() / "sgdb"
    protected = set(protected)
    try:
        paths = list(_safe(folder).iterdir())
    except (OSError, ValueError):
        return {"removed": 0, "bytes": 0}
    entries = []
    for path in paths:
        if not _THUMB.fullmatch(path.name):
            continue
        try:
            st = _safe(path).stat()
            if stat.S_ISREG(st.st_mode):
                entries.append((st.st_mtime_ns, path.name, path, st.st_size))
                total += st.st_size
        except (OSError, ValueError):
            continue
    for _, _, path, size in sorted(entries):
        if total <= limit:
            break
        if path.name in protected:
            continue
        try:
            _safe(path).unlink()
            total -= size
            removed += 1
            freed += size
        except (OSError, ValueError):
            continue
    return {"removed": removed, "bytes": freed}
