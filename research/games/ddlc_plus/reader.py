"""Conservative DDLC+ container diagnostics; no progress field is proven.

Only snapshot copies are inspected. This does not deserialize BinaryFormatter
objects, execute game code, decode encrypted assets, or infer story progress.
"""
from __future__ import annotations

import json
import math
import os
import stat
import struct
import tempfile
import sys
import zlib
from collections import Counter
from pathlib import Path

def _is_reparse_link(info):
    tag = getattr(info, "st_reparse_tag", 0)
    if tag:
        return bool(tag & 0x20000000) or tag in (0xA000000C, 0xA0000003)
    return bool(getattr(info, "st_file_attributes", 0) & 0x400)

try:
    from ddsaves._common import deck_home, proton_user
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "plugin/py_modules"))
    from ddsaves._common import deck_home, proton_user

APPID = 1388880
MAX_BYTES = 64 * 1024 * 1024
SAVE_SUBDIR = Path("Team Salvato") / "Doki Doki Literature Club Plus"
SAVE_NAMES = (
    "save_lifecycle.sav", "save_persistent.sav", "save_launcher.sav",
    "save_lifecycle_launcher.sav", "save_text.sav",
    *("save_" + str(slot) + ".sav" for slot in range(54)),
)
_NRBF_TAIL = struct.pack("<iii", -1, 1, 0)
_PRIMITIVE_WIDTHS = {1: 1, 2: 1, 6: 8, 7: 2, 8: 4, 9: 8, 10: 1,
                     11: 4, 12: 8, 13: 8, 14: 2, 15: 4, 16: 8}


def guarded_path(path) -> Path:
    """Reject symlinks and Windows name surrogates, including ancestors."""
    raw = Path(path)
    if ".." in raw.parts:
        raise OSError("parent traversal is unsupported")
    candidate = Path(os.path.abspath(raw))
    for part in (candidate, *candidate.parents):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or _is_reparse_link(info):
            raise OSError("linked input is unsupported")
    return candidate


def _identity(info):
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_nlink", 1) > 1:
        raise ValueError("expected a single-link regular file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def bounded_bytes(path) -> bytes:
    candidate = guarded_path(path)
    info = candidate.stat()
    identity = _identity(info)
    if info.st_size > MAX_BYTES:
        raise ValueError("input exceeds the size limit")
    with candidate.open("rb") as stream:
        if _identity(os.fstat(stream.fileno())) != identity:
            raise ValueError("input changed before snapshot")
        result = stream.read(info.st_size)
        if _identity(os.fstat(stream.fileno())) != identity or len(result) != info.st_size:
            raise ValueError("input changed during snapshot")
    return result


def snapshot(path) -> bytes:
    """Copy bounded bytes before interpreting any save structure."""
    raw = bounded_bytes(path)
    with tempfile.TemporaryDirectory(prefix="continue-ddlc-plus-") as temporary:
        copied = Path(temporary) / "snapshot.sav"
        with copied.open("xb") as stream:
            stream.write(raw)
        return bounded_bytes(copied)


def entropy(raw: bytes) -> float:
    sample = raw[:204800]
    if not sample:
        return 0.0
    return -sum((count / len(sample)) * math.log2(count / len(sample))
                for count in Counter(sample).values())


def unpack_container(raw: bytes) -> tuple[str, bytes]:
    if len(raw) > MAX_BYTES:
        raise ValueError("input exceeds the size limit")
    if raw.startswith(bytes((31, 139))):
        # Bound each decompressor call before allocation. No unlimited flush,
        # MAX+1 output, or object deserialization. Truncated streams fail closed.
        remaining = raw
        chunks = []
        used = 0
        members = 0
        while remaining:
            members += 1
            if members > 128 or used >= MAX_BYTES:
                raise ValueError("gzip member or expansion limit exceeded")
            decoder = zlib.decompressobj(31)
            chunk = decoder.decompress(remaining, MAX_BYTES - used)
            if not decoder.eof:
                raise ValueError("truncated or oversized expanded input")
            chunks.append(chunk)
            used += len(chunk)
            remaining = decoder.unused_data.lstrip(bytes((0,)))
        return "gzip_nrbf", b"".join(chunks)
    return "nrbf", raw


class _Records:
    """Walk the small NRBF subset observed here without instantiating objects."""

    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.budget = 100_000

    def take(self, n):
        if n < 0 or self.pos + n > len(self.data):
            raise ValueError("invalid record extent")
        self.pos += n
        return self.data[self.pos - n:self.pos]

    def byte(self):
        return self.take(1)[0]

    def integer(self):
        return struct.unpack("<i", self.take(4))[0]

    def count(self, limit):
        n = self.integer()
        if not 0 <= n <= limit:
            raise ValueError("invalid record count")
        return n

    def string(self, limit=1 << 20):
        n = 0
        for shift in range(0, 35, 7):
            part = self.byte()
            n |= (part & 127) << shift
            if part < 128:
                if n > limit or (shift and part == 0):
                    raise ValueError("invalid string length")
                return self.take(n).decode("utf-8")
        raise ValueError("invalid length prefix")

    def primitive_kind(self):
        kind = self.byte()
        if kind not in _PRIMITIVE_WIDTHS:
            raise ValueError("unsupported primitive")
        return kind

    def type_info(self, kind):
        if kind in (0, 7):
            return self.primitive_kind()
        if kind in (3, 4):
            name = self.string(4096)
            if kind == 4:
                self.integer()
            return name
        if kind not in (1, 2, 5, 6):
            raise ValueError("unsupported member type")

    def primitive_array(self, kind, count):
        self.budget -= count
        if self.budget < 0:
            raise ValueError("primitive array limit")
        self.take(count * _PRIMITIVE_WIDTHS[kind])

    def object_id(self, depth):
        identifier = self.integer()
        if (not identifier or identifier in self.objects
                or (depth == 0 and not self.objects and identifier != 1)):
            raise ValueError("unexpected object identifier")
        self.objects.add(identifier)
        return identifier

    def record(self, depth=0):
        self.budget -= 1
        if depth > 32 or self.budget < 0:
            raise ValueError("record limit")
        tag = self.byte()
        while tag == 12:  # BinaryLibrary
            self.budget -= 1
            if self.budget < 0:
                raise ValueError("library limit")
            self.integer()
            self.string(4096)
            tag = self.byte()
        if tag in (1, 4, 5):
            obj = self.object_id(depth)
            if tag == 1:
                meta = self.integer()
                if meta not in self.classes:
                    raise ValueError("unknown class")
                name, fields = self.classes[meta]
            else:
                name = self.string(4096)
                n = self.count(128)
                keys = [self.string(1024) for _ in range(n)]
                kinds = self.take(n)
                fields = [(key, k, self.type_info(k)) for key, k in zip(keys, kinds)]
                if tag == 5:
                    self.integer()
                self.classes[obj] = name, fields
            self.budget -= len(fields)
            if self.budget < 0:
                raise ValueError("field limit")
            scalar = None
            for key, kind, info in fields:
                if kind == 0:
                    v = self.take(_PRIMITIVE_WIDTHS[info])
                    if (len(fields) == 1 and info == 8 and
                            key == ("value__" if name == _APP else "m_value")):
                        scalar = int.from_bytes(v, "little", signed=True)
                else:
                    self.record(depth + 1)
            if depth == 0:
                self.root_fields = fields
            return name, scalar
        if tag == 6:
            self.object_id(depth)
            self.string()
            return "String", None
        if tag == 7:
            self.object_id(depth)
            if self.byte() != 0 or self.integer() != 1:
                raise ValueError("unsupported array shape")
            n = self.count(65536)
            kind = self.byte()
            info = self.type_info(kind)
            if kind == 0:  # Primitive values are packed without record tags.
                self.primitive_array(info, n)
            else:
                for _ in range(n):
                    self.record(depth + 1)
            return "Array", None
        if tag in (16, 17):
            self.object_id(depth)
            for _ in range(self.count(65536)):
                self.record(depth + 1)
            return "Array", None
        if tag == 15:
            self.object_id(depth)
            n = self.count(65536)
            kind = self.primitive_kind()
            self.primitive_array(kind, n)
            return "PrimitiveArray", kind
        if tag == 9:
            self.references.add(self.integer())
            return "Reference", None
        if tag == 10:
            return "Null", None
        if tag == 8:
            self.take(_PRIMITIVE_WIDTHS[self.primitive_kind()])
            return "Primitive", None
        raise ValueError("unsupported record")

    def message(self):
        if self.take(17) != b"\0" + struct.pack("<i", 1) + _NRBF_TAIL:
            raise ValueError("expected NRBF stream")
        self.objects = set()
        self.references = set()
        self.classes = {}
        self.root_fields = []
        root = self.record()
        fields = self.root_fields
        while self.pos < len(self.data) and self.data[self.pos] != 11:
            self.record()
        if self.byte() != 11 or not self.references <= self.objects:
            raise ValueError("incomplete message")
        self.root_fields = fields
        return root

    def expect(self, name):
        actual, value = self.message()
        if actual != name:
            raise ValueError("unexpected message type")
        if name in (_INT, _APP) and value is None:
            raise ValueError("invalid boxed integer")
        if name == "System.Int64" and self.root_fields != [("m_value", 0, 9)]:
            raise ValueError("invalid boxed long")
        return value

    def section(self, key):
        # BinaryWriter strings are interleaved with the NRBF messages.
        obj = json.loads(self.string())
        if (not isinstance(obj, dict) or set(obj) != {key}
                or not isinstance(obj[key], list)
                or not all(isinstance(entry, dict) for entry in obj[key])):
            raise ValueError("unexpected JSON section")


_INT = "System.Int32"
_APP = "RenpyLauncher.LauncherAppId"
_VALUE = "SimpleExpressionEngine.DataValue"
_DICT = "System.Collections.Generic.Dictionary`2[["
_UNLOCK = "UnlockSystem+UnlockProgress"


def _launcher(stream):
    count = stream.expect(_INT)
    if count != 13:
        raise ValueError("unknown application layout")
    seen = set()
    for _ in range(count):
        app = stream.expect(_APP)
        if app not in range(1, 14) or app in seen:
            raise ValueError("unexpected application")
        seen.add(app)
        if app == 6:
            stream.section("Entries")
        elif app == 10:
            stream.section("Mails")
            if any(stream.take(8)):
                raise ValueError("unknown mail suffix")
        elif app in (7, 8, 12):
            stream.expect("System.Int64")
            if app == 7:
                stream.expect("String")
    stream.expect(_INT)
    name, _ = stream.message()
    unlock_fields = [("Completed", 0, 1), ("CompletionTime", 0, 9),
                     ("Progress", 7, 1), ("LastProgress", 0, 11)]
    if (not name.startswith(_DICT + "System.UInt32,") or "],[" + _UNLOCK + "," not in name
            or (_UNLOCK, unlock_fields) not in stream.classes.values()):
        raise ValueError("unknown unlock schema")
    stream.expect(_INT)
    stream.expect(_INT)
    if stream.expect("PrimitiveArray") != 15:
        raise ValueError("expected UInt32 array")
    for _ in range(3):
        stream.expect("String")
    return {"schema": "launcher", "version": 3, "application_count": count,
            "json_sections": ["Entries", "Mails"], "unlock_schema": True}


def _schema(payload, *, compressed=False):
    if payload[17] != 4:  # SystemClassWithMembersAndTypes
        return {}
    # Read the complete class name before allowing a header-only fallback.
    probe = _Records(payload)
    probe.take(22)  # stream header, record tag and object ID
    if probe.string(4096) != _INT:
        return {}
    stream = _Records(payload)
    version = stream.expect(_INT)
    if compressed:
        # Slot saves may share the boxed version but use a different layout.
        return {}
    if version == 3:
        result = _launcher(stream)
    elif version == 1:
        stream.expect(_VALUE)
        fields = stream.root_fields
        if (len(fields) != 2 or fields[0] != ("type", 4, "SimpleExpressionEngine.DataType")
                or fields[1][:2] != ("value", 3)
                or not fields[1][2].startswith(_DICT + "System.String,")
                or "],[" + _VALUE + "," not in fields[1][2]):
            raise ValueError("unexpected persistent schema")
        result = {"schema": "persistent", "version": 1, "root_type": _VALUE,
                  "value_type": "dictionary"}
    else:
        raise ValueError("unknown save version")
    if stream.pos != len(payload):
        raise ValueError("trailing records")
    return result


def inspect_container(raw: bytes) -> dict:
    container, payload = unpack_container(raw)
    if (len(payload) < 18 or payload[0] != 0 or
            struct.unpack_from("<i", payload, 1)[0] <= 0 or
            payload[5:17] != _NRBF_TAIL):
        raise ValueError("unsupported save container")
    try:
        details = _schema(payload, compressed=container == "gzip_nrbf")
    except RecursionError as error:
        raise ValueError("excessive nesting") from error
    return {"container": container, "stored_bytes": len(raw),
            "expanded_bytes": len(payload), **details,
            "prefix_entropy_bits_per_byte": round(entropy(raw), 6)}


def candidate_directories() -> list[Path]:
    directories = []
    explicit = os.environ.get("CONTINUE_DDLC_PLUS_SAVE_DIR")
    if explicit:
        directories.append(Path(explicit))
    profile = os.environ.get("USERPROFILE")
    if profile:
        directories.append(Path(profile) / "AppData/LocalLow" / SAVE_SUBDIR)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        directories.append(Path(local).parent / "LocalLow" / SAVE_SUBDIR)
    directories.extend(user / "AppData/LocalLow" / SAVE_SUBDIR
                       for user in proton_user(APPID))
    # A conventional native Linux fallback; no native shipped build was tested.
    directories.append(deck_home() / ".config/unity3d" / SAVE_SUBDIR)
    return directories


def discover(path_or_dir=None) -> Path | None:
    directories = [Path(path_or_dir)] if path_or_dir is not None else candidate_directories()
    candidates = []
    for directory in directories:
        try:
            root = guarded_path(directory)
            if root.is_file():
                if path_or_dir is not None:
                    return root
                continue
            for name in SAVE_NAMES:
                try:
                    candidate = guarded_path(root / name)
                    if candidate.is_file() and candidate.stat().st_size <= MAX_BYTES:
                        candidates.append(candidate)
                except (OSError, ValueError):
                    continue
        except (OSError, ValueError):
            continue
    # Explicit files still report corruption through read(); directory discovery
    # chooses the newest readable envelope, never a corrupt shadowing sibling.
    eligible = []
    for candidate in candidates:
        try:
            eligible.append((candidate.stat().st_mtime_ns, str(candidate), candidate))
        except OSError:
            continue
    for _, _, candidate in sorted(eligible, reverse=True):
        try:
            inspect_container(snapshot(candidate))
            return candidate
        except (OSError, ValueError, EOFError, OverflowError, zlib.error):
            continue
    return None


def read(path_or_dir=None) -> dict:
    out = {"place": None, "chapter": None, "objective": None, "progress": {},
           "facts": [], "proven": [], "unproven": [], "fact_sources": {},
           "status": "blocked", "reason": "awaiting_sequential_saves_and_name_tables"}
    try:
        source = discover(path_or_dir)
        if source is None:
            out["reason"] = "save_not_found"
            return out
        raw = snapshot(source)
        if source.name == "save_text.sav" and not raw:
            out["reason"] = "empty_text_file"
        else:
            out["diagnostics"] = inspect_container(raw)
    except (OSError, ValueError, EOFError, OverflowError, TypeError, RecursionError, zlib.error):
        out["reason"] = "unsupported_or_corrupt_save"
    return out
