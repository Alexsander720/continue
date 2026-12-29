"""Read-only superliminal research. Diagnostics only, no gameplay facts."""
import math
import os
from pathlib import Path
import stat
import struct

if __package__:
    from .tables import VERSIONS, WIDTHS
else:
    from tables import VERSIONS, WIDTHS

APPID = 1049410
MAX_BYTES = 16 * 1024
OVERRIDE = "CONTINUE_SUPERLIMINAL_SAVE_DIR"
WINDOWS_ENV = "USERPROFILE"
WINDOWS_SUBDIR = Path("AppData/LocalLow/PillowCastle/SuperliminalSteam/Clouds")
PROTON_SUBDIR = Path("AppData/LocalLow/PillowCastle/SuperliminalSteam/Clouds")
SAVE_NAMES = tuple(VERSIONS)
MAX_ITEMS = 128
MAX_STRING = 127


class _Cursor:
    def __init__(self, raw):
        self.data = bytes(byte ^ 0x81 for byte in raw)
        self.pos = 0

    def take(self, size):
        end = self.pos + size
        if size < 0 or end > len(self.data):
            raise ValueError("truncated record")
        start, self.pos = self.pos, end
        return self.data[start:end]

    def word(self):
        return int.from_bytes(self.take(4), "little")

    def expect(self, expected):
        if self.word() != expected:
            raise ValueError("unsupported header, count or index")

    def string(self):
        size = self.take(1)[0]
        if not 1 <= size <= MAX_STRING:
            raise ValueError("unsupported string size")
        value = self.take(size).decode("ascii")
        if not value.isprintable() or value.strip() != value:
            raise ValueError("invalid identifier")
        return value

    def flags(self, size):
        data = self.take(size)
        if any(x > 1 for x in data):
            raise ValueError("non-binary flag")
        return tuple(data)


def decode(name, raw):
    """Decode a private stream. Raw identifiers never enter read() results."""
    if name not in VERSIONS or not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("unsupported stream")
    src = _Cursor(raw)
    src.expect(VERSIONS[name])
    result = {"version": VERSIONS[name]}
    if name == "Avocado":
        result["identifier"] = src.string()
        result["flag"], = src.flags(1)
        vector = struct.unpack("<10f", src.take(40))
        if not all(math.isfinite(x) for x in vector):
            raise ValueError("nonfinite component")
        result["components"] = vector
    elif name == "DrPierceARealDr":
        src.expect(len(WIDTHS))
        groups = {}
        for key, width in WIDTHS.items():
            if src.string() != key:
                raise ValueError("unknown or misplaced group")
            src.expect(width)
            groups[key] = src.flags(width)
        result["groups"] = groups
        src.expect(0)
        result["reserved"] = 0
        result["flag"], = src.flags(1)
    elif name == "ExitSignPerson":
        result["number"] = src.word()
        result["identifier"] = src.string()
        result["flag"], = src.flags(1)
    elif name == "LoagieSonic":
        src.expect(0)
        src.expect(0)
        src.expect(3)
        result["reserved"] = (0, 0)
        result["entries"] = {}
        for index in range(3):
            src.expect(index)
            result["entries"][index] = src.string()
    elif name == "SaturdayBeans":
        count = src.word()
        if count > MAX_ITEMS:
            raise ValueError("item limit")
        entries = tuple(src.string() for _ in range(count))
        if len(set(entries)) != count:
            raise ValueError("duplicate identifier")
        result["entries"] = entries
    if src.pos != len(raw):
        raise ValueError("trailing data")
    return result


def inspect_bytes(name, raw):
    decoded = decode(name, raw)
    info = {"stored_bytes": len(raw), "version": decoded["version"]}
    if "groups" in decoded:
        info["arrays"] = {key: {"width": len(flags), "set_bits": sum(flags)}
                          for key, flags in decoded["groups"].items()}
    if "entries" in decoded:
        info["entry_count"] = len(decoded["entries"])
    if "components" in decoded:
        info["components"] = len(decoded["components"])
    return info


def _checked(path):
    raw = Path(path)
    if ".." in raw.parts or any(":" in part for part in raw.parts if part != raw.anchor):
        raise ValueError("unsafe path")
    absolute = Path(os.path.abspath(raw))
    for part in (*reversed(absolute.parents), absolute):
        info = part.lstat()
        tag = getattr(info, "st_reparse_tag", 0)
        if (stat.S_ISLNK(info.st_mode)
                or (bool(tag & 0x20000000) if tag else bool(getattr(info, "st_file_attributes", 0) & 0x400))):
            raise ValueError("linked input")
    return absolute, info


def _identity(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not 0 < info.st_size <= MAX_BYTES):
        raise ValueError("unsafe file or size")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def snapshot(path):
    """Read one bounded in-memory copy, checking both the handle and path."""
    path, info = _checked(path)
    expected = _identity(info)
    with path.open("rb") as stream:
        if _identity(os.fstat(stream.fileno())) != expected:
            raise ValueError("changed before read")
        data = stream.read(info.st_size + 1)
        if len(data) != info.st_size or _identity(os.fstat(stream.fileno())) != expected:
            raise ValueError("changed during read")
    if _identity(_checked(path)[1]) != expected:
        raise ValueError("replaced after read")
    return data


def candidate_directories():
    override = os.environ.get(OVERRIDE)
    if override:
        return [Path(override)]
    roots = []
    local = os.environ.get(WINDOWS_ENV)
    if local:
        roots.append(Path(local) / WINDOWS_SUBDIR)
    try:
        from ddsaves._common import proton_user
        roots.extend(user / PROTON_SUBDIR for user in proton_user(APPID))
    except (ImportError, OSError, ValueError):
        pass
    if os.name == "posix":
        config = os.environ.get("XDG_CONFIG_HOME")
        base = Path(config) if config else Path.home() / ".config"
        roots.append(base / "unity3d/PillowCastle/SuperliminalSteam/Clouds")
    return list(dict.fromkeys(roots))


def _files(root):
    files = []
    for name in SAVE_NAMES:
        try:
            path, info = _checked(root / name)
        except FileNotFoundError:
            continue
        _identity(info)
        files.append(path)
    return files


def discover(path_or_dir=None):
    """Select a single directory. Never combine accounts or use mtime as order."""
    roots = candidate_directories() if path_or_dir is None else [path_or_dir]
    for supplied in roots[:32]:
        try:
            root, info = _checked(supplied)
        except FileNotFoundError:
            continue
        if stat.S_ISREG(info.st_mode) and path_or_dir is not None and root.name in SAVE_NAMES:
            _identity(info)
            return [root]
        if stat.S_ISDIR(info.st_mode):
            files = _files(root)
            if files:
                return files
    return []


def read(path_or_dir=None):
    card = {"place": None, "chapter": None, "objective": None, "progress": {},
            "facts": [], "proven": [], "unproven": [], "fact_sources": {},
            "status": "blocked", "diagnostics": {}}
    try:
        card["diagnostics"] = {path.name: inspect_bytes(path.name, snapshot(path))
                               for path in discover(path_or_dir)}
    except (OSError, ValueError, TypeError, OverflowError):
        card["reason"] = "unsafe_or_unsupported_input"
    return card
