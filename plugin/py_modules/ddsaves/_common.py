"""Shared parts of the readers. Standard library only: the Deck has no pip.

Every reader's read() returns
  {place, objective, chapter, progress{}, facts[{id,icon,label,value}], proven[], unproven[], observed_at}
and may add play_seconds, difficulty, source_path and save_picture.
"""
from __future__ import annotations

import base64
import json
import os
import re
import stat
import struct
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
from typing import Any, Dict, FrozenSet, Iterable, List, Optional

DATA = Path(__file__).resolve().parent / "data"
LANGUAGES = ("ru", "en", "uk", "de", "es", "pt-br", "zh-cn")

MAX_SAVE_BYTES = 64 * 1024 * 1024
_MSGPACK_MAX_ITEMS = 1_000_000
_MSGPACK_MAX_DEPTH = 100


def lang() -> str:
    """The language of the card: the page reports Steam's own, English until then."""
    value = os.environ.get("CONTINUE_LANG", "en").strip().lower()
    return value if value in LANGUAGES else "en"


def select(value):
    """The text in the language of the card, else in English, else in Russian (some tables have only these two)."""
    if isinstance(value, str) or value is None:
        return value
    if not isinstance(value, dict):
        return None
    for code in dict.fromkeys((lang(), "en", "ru")):
        text = value.get(code)
        if isinstance(text, str) and text:
            return text
    return None


def localize(value):
    """Resolve display leaves without mutating cached source tables or provenance."""
    if isinstance(value, dict):
        if value.get("_i18n") == 1:
            return select(value)
        return {k: v if k.startswith("_source") else localize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [localize(v) for v in value]
    return value


_LABELS = None
_TABLE_CACHE: Dict[str, tuple] = {}
_MP_U16 = struct.Struct(">H").unpack_from
_MP_U32 = struct.Struct(">I").unpack_from
_MP_U64 = struct.Struct(">Q").unpack_from
_MP_I8 = struct.Struct(">b").unpack_from
_MP_I16 = struct.Struct(">h").unpack_from
_MP_I32 = struct.Struct(">i").unpack_from
_MP_I64 = struct.Struct(">q").unpack_from
_MP_F32 = struct.Struct(">f").unpack_from
_MP_F64 = struct.Struct(">d").unpack_from


def labels():
    global _LABELS
    if _LABELS is None:
        _LABELS = json.loads((DATA / "_labels.json").read_text(encoding="utf-8"))
    return _LABELS


def ui(key: str, **values) -> str:
    """Our interface text (not a game translation)."""
    return (select(labels()["ui"][key]) or "").format(**values)


def table(slug: str) -> Dict[str, Any]:
    """Names taken from the files of the game: ddsaves/data/<slug>.json."""
    if not isinstance(slug, str) or not slug:
        raise ValueError(f"table: invalid slug {slug!r}")
    if "\\" in slug or slug.startswith("/") or slug.startswith("\\"):
        raise ValueError(f"table: invalid slug {slug!r}")
    parts = slug.replace("\\", "/").split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"table: invalid slug {slug!r}")
    if any(re.fullmatch(r"[A-Za-z0-9_.\-]+", p) is None for p in parts):
        raise ValueError(f"table: invalid slug {slug!r}")
    target = (DATA / f"{slug}.json").resolve()
    try:
        target.relative_to(DATA.resolve())
    except ValueError:
        raise ValueError(f"table: invalid slug {slug!r}")
    st = target.stat()
    cache_key = str(target)
    cached = _TABLE_CACHE.get(cache_key)
    if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]
    parsed = json.loads(target.read_text(encoding="utf-8"))
    _TABLE_CACHE[cache_key] = (st.st_mtime_ns, st.st_size, parsed)
    return parsed


def empty(reason: str = "") -> Dict[str, Any]:
    return {"place": None, "objective": None, "chapter": None, "progress": {}, "facts": [],
            "unproven": [], "observed_at": None, "reason": reason}


_WIN_NAME_SURROGATE_BIT = 0x20000000
_WIN_LINK_TAGS = frozenset(
    tag for tag in (
        getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
        getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),
    ) if tag
)


def _has_nul(path) -> bool:
    try:
        raw = os.fspath(path)
    except TypeError:
        return True
    if isinstance(raw, str):
        return "\x00" in raw
    if isinstance(raw, bytes):
        return b"\x00" in raw
    return True


def _stat_is_link(st) -> bool:
    if stat.S_ISLNK(getattr(st, "st_mode", 0)):
        return True
    # Reject all Microsoft Name Surrogate reparse tags (0x20000000 bit: symlinks,
    # NTFS junctions, WSL LX symlinks 0xA000001D), while allowing Windows OneDrive
    # cloud placeholders (0x9000xxxx, which do not set bit 0x20000000).
    tag = getattr(st, "st_reparse_tag", 0)
    if tag:
        return bool(tag & _WIN_NAME_SURROGATE_BIT) or (tag in _WIN_LINK_TAGS)
    # Synthetic tests without st_reparse_tag may mock st_file_attributes=0x400.
    return bool(getattr(st, "st_file_attributes", 0) & 0x400)


def _is_link_or_reparse(path: Path) -> bool:
    if _has_nul(path):
        return True
    try:
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            return True
        st = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    except (PermissionError, ValueError):
        return True
    except OSError:
        return False
    return _stat_is_link(st)


def _linked_path(path) -> bool:
    if _has_nul(path):
        return True
    try:
        p = Path(os.path.abspath(path))
    except (OSError, ValueError, TypeError):
        return True
    for part in (p, *p.parents):
        if _is_link_or_reparse(part):
            return True
    return False


def is_unsafe_path(path) -> bool:
    """Reject NUL bytes, parent traversal ('..'), access-denied ancestors, and symlink/name-surrogate links."""
    if _has_nul(path):
        return True
    try:
        raw = Path(path)
    except (TypeError, ValueError):
        return True
    if ".." in raw.parts:
        return True
    return _linked_path(raw)


def read_prefix(path, size: int) -> bytes:
    p = Path(path)
    if _linked_path(p) or not p.is_file():
        raise OSError("linked or nonregular save path")
    if isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= MAX_SAVE_BYTES:
        raise ValueError("save exceeds size bound")
    if p.stat().st_size > MAX_SAVE_BYTES:
        raise ValueError("save exceeds size bound")
    with p.open("rb") as stream:
        return stream.read(size)


def read_text(path, encoding: str = "utf-8", errors: str = "strict") -> str:
    return read_bytes(path).decode(encoding, errors).replace("\r\n", "\n").replace("\r", "\n")


def newest(paths: Iterable[Path]) -> Optional[Path]:
    best: Optional[Path] = None
    best_mtime: Optional[float] = None
    # Cache parent ancestor link checks within a single newest() call so scanning
    # a directory with dozens of save files does not lstat the same parents N times.
    checked_parents: Dict[Path, bool] = {}
    others = other_accounts()
    for p in paths:
        try:
            abs_p = Path(os.path.abspath(p))
            if not others.isdisjoint(abs_p.parts):
                continue
            parent = abs_p.parent
            parent_linked = checked_parents.get(parent)
            if parent_linked is None:
                parent_linked = _linked_path(parent)
                checked_parents[parent] = parent_linked
            if parent_linked:
                continue
            if abs_p.is_symlink() or (hasattr(abs_p, "is_junction") and abs_p.is_junction()):
                continue
            st = abs_p.lstat()
            if _stat_is_link(st):
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            if st.st_size > MAX_SAVE_BYTES:
                continue
            mtime = st.st_mtime
        except (OSError, ValueError):
            continue
        if best is None or mtime > best_mtime:
            best, best_mtime = p, mtime
    return best


def read_bytes(path) -> bytes:
    """Read a whole save after checking its size, before a buffer is allocated; links are refused."""
    p = Path(path)
    if _linked_path(p):
        raise OSError("read_bytes: links are refused")
    size = p.stat().st_size
    if size > MAX_SAVE_BYTES:
        raise ValueError("read_bytes: save larger than 64 MiB")
    with p.open("rb") as stream:
        if size <= 1024 * 1024:
            # Avoid allocating a 64 MiB BufferedReader buffer on small saves while still catching TOCTOU growth.
            data = stream.read(size + 1)
            if len(data) <= size:
                return data
            parts = [data]
            total = len(data)
        else:
            parts = []
            total = 0
        while total <= MAX_SAVE_BYTES:
            chunk = stream.read(min(1024 * 1024, MAX_SAVE_BYTES + 1 - total))
            if not chunk:
                break
            parts.append(chunk)
            total += len(chunk)
    if total > MAX_SAVE_BYTES:
        raise ValueError("read_bytes: save larger than 64 MiB")
    return b"".join(parts)


# What stands between thousands and before a fraction. The space never breaks the line.
_NUMBER_MARKS = {"ru": ("\u00a0", ","), "uk": ("\u00a0", ","), "de": (".", ","), "es": (".", ","), "pt-br": (".", ",")}


def num(v, language: Optional[str] = None, digits: int = 1) -> str:
    """12345 as people write it in the language of the card: 12 345, 12.345 or 12,345. A fraction keeps `digits` places at most."""
    thousands, point = _NUMBER_MARKS.get(language or lang(), (",", "."))
    text = f"{v:,.{digits}f}".rstrip("0").rstrip(".") if isinstance(v, float) else f"{v:,}"
    return text.translate({ord(","): thousands, ord("."): point})


def percent(v, language: Optional[str] = None) -> str:
    """60.5 -> "60.5%" or "60,5%". Never says 100% before everything is done."""
    return num(v if v >= 100 else min(round(float(v), 1), 99.9), language) + "%"


def calm(name: str) -> str:
    """"The TEMPLE of STYX" -> "The Temple of Styx": some games write names in capitals, a card does not shout.

    For the scripts that build name tables; a word that is not all capitals stays as the game has it.
    """
    return re.sub(r"[^\W\d_]{2,}", lambda m: m[0].capitalize() if m[0].isupper() else m[0], name)


def dur(sec) -> str:
    try:
        s = float(sec)
    except (TypeError, ValueError):
        return ""
    if s < 60:
        return ""
    h, m = int(s // 3600), round((s % 3600) / 60)
    if m == 60:
        h, m = h + 1, 0
    return ui("hours_minutes", h=h, m=m) if h else ui("minutes", m=m)


def aes_ecb_decrypt(key: bytes, data: bytes) -> Optional[bytes]:
    """AES-ECB: `cryptography` where it exists (PC), else the openssl of the system (Deck). PKCS7 padding comes off here."""
    if not data or len(data) % 16 != 0:
        return None
    out: Optional[bytes] = None
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        d = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
        out = d.update(data) + d.finalize()
    except Exception:
        out = None
    if out is None:
        bits = len(key) * 8
        env = {**os.environ, "LD_LIBRARY_PATH": "/usr/lib:/usr/lib64:/lib:/lib64"}  # Decky puts its own libraries in front
        options = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
        try:
            r = subprocess.run(["openssl", "enc", "-d", f"-aes-{bits}-ecb", "-K", key.hex(), "-nosalt", "-nopad"],
                               input=data, capture_output=True, timeout=20, env=env, **options)
        except (OSError, subprocess.SubprocessError):
            return None
        if r.returncode != 0:
            return None
        out = r.stdout
    pad = out[-1] if out else 0
    return out[:-pad] if 0 < pad <= 16 else out


def msgpack_unpack(b: bytes) -> Any:
    """A minimal MessagePack decoder in place of the msgpack package; extension types are skipped."""
    if not isinstance(b, (bytes, bytearray)):
        raise ValueError("msgpack: bytes expected")
    data = bytes(b)
    data_len = len(data)
    pos = 0
    max_depth = _MSGPACK_MAX_DEPTH
    max_items = _MSGPACK_MAX_ITEMS
    max_save = MAX_SAVE_BYTES
    u16, u32, u64 = _MP_U16, _MP_U32, _MP_U64
    i8, i16, i32, i64 = _MP_I8, _MP_I16, _MP_I32, _MP_I64
    f32, f64 = _MP_F32, _MP_F64

    def _read_map(n: int, d: int):
        nonlocal pos
        if d > max_depth:
            raise ValueError("msgpack: nested too deep")
        out = {}
        for _ in range(n):
            if pos >= data_len:
                raise ValueError("msgpack: data cut short")
            tk = data[pos]
            if 0xA0 <= tk <= 0xBF:
                ln = tk & 0x1F
                end = pos + 1 + ln
                if end > data_len:
                    raise ValueError("msgpack: data cut short")
                k = data[pos + 1:end].decode("utf-8", "replace")
                pos = end
            elif tk == 0xD9:
                if pos + 1 >= data_len:
                    raise ValueError("msgpack: data cut short")
                ln = data[pos + 1]
                end = pos + 2 + ln
                if end > data_len:
                    raise ValueError("msgpack: invalid size of str")
                k = data[pos + 2:end].decode("utf-8", "replace")
                pos = end
            else:
                k = obj(d)
                if type(k) is list or type(k) is dict:
                    k = json.dumps(k)
            if pos >= data_len:
                raise ValueError("msgpack: data cut short")
            tv = data[pos]
            if tv <= 0x7F:
                pos += 1
                out[k] = tv
            elif tv == 0xC3:
                pos += 1
                out[k] = True
            elif tv == 0xC2:
                pos += 1
                out[k] = False
            elif tv == 0xC0:
                pos += 1
                out[k] = None
            elif tv >= 0xE0:
                pos += 1
                out[k] = tv - 0x100
            elif 0xA0 <= tv <= 0xBF:
                ln = tv & 0x1F
                end = pos + 1 + ln
                if end > data_len:
                    raise ValueError("msgpack: data cut short")
                out[k] = data[pos + 1:end].decode("utf-8", "replace")
                pos = end
            elif tv == 0xD9:
                if pos + 1 >= data_len:
                    raise ValueError("msgpack: data cut short")
                ln = data[pos + 1]
                end = pos + 2 + ln
                if end > data_len:
                    raise ValueError("msgpack: invalid size of str")
                out[k] = data[pos + 2:end].decode("utf-8", "replace")
                pos = end
            else:
                out[k] = obj(d)
        return out

    def obj(depth: int = 0):
        nonlocal pos
        if depth > max_depth:
            raise ValueError("msgpack: nested too deep")
        if pos >= data_len:
            raise ValueError("msgpack: data cut short")
        t = data[pos]
        pos += 1
        if t <= 0x7F:
            return t
        if t >= 0xE0:
            return t - 0x100
        if 0xA0 <= t <= 0xBF:
            n = t & 0x1F
            end = pos + n
            if end > data_len:
                raise ValueError("msgpack: data cut short")
            s = data[pos:end].decode("utf-8", "replace")
            pos = end
            return s
        if 0x80 <= t <= 0x8F:
            return _read_map(t & 0x0F, depth + 1)
        if 0x90 <= t <= 0x9F:
            d = depth + 1
            return [obj(d) for _ in range(t & 0x0F)]
        if t == 0xC0:
            return None
        if t == 0xC2:
            return False
        if t == 0xC3:
            return True
        if t == 0xD9:
            if pos >= data_len:
                raise ValueError("msgpack: data cut short")
            n = data[pos]
            pos += 1
            end = pos + n
            if n > max_save or end > data_len:
                raise ValueError("msgpack: invalid size of str")
            s = data[pos:end].decode("utf-8", "replace")
            pos = end
            return s
        if t == 0xDA:
            if pos + 2 > data_len:
                raise ValueError("msgpack: data cut short")
            n = u16(data, pos)[0]
            pos += 2
            end = pos + n
            if n > max_save or end > data_len:
                raise ValueError("msgpack: invalid size of str")
            s = data[pos:end].decode("utf-8", "replace")
            pos = end
            return s
        if t == 0xDB:
            if pos + 4 > data_len:
                raise ValueError("msgpack: data cut short")
            n = u32(data, pos)[0]
            pos += 4
            end = pos + n
            if n > max_save or end > data_len:
                raise ValueError("msgpack: invalid size of str")
            s = data[pos:end].decode("utf-8", "replace")
            pos = end
            return s
        if t == 0xCA:
            if pos + 4 > data_len:
                raise ValueError("msgpack: data cut short")
            v = f32(data, pos)[0]
            pos += 4
            return v
        if t == 0xCB:
            if pos + 8 > data_len:
                raise ValueError("msgpack: data cut short")
            v = f64(data, pos)[0]
            pos += 8
            return v
        if t == 0xCC:
            if pos >= data_len:
                raise ValueError("msgpack: data cut short")
            v = data[pos]
            pos += 1
            return v
        if t == 0xCD:
            if pos + 2 > data_len:
                raise ValueError("msgpack: data cut short")
            v = u16(data, pos)[0]
            pos += 2
            return v
        if t == 0xCE:
            if pos + 4 > data_len:
                raise ValueError("msgpack: data cut short")
            v = u32(data, pos)[0]
            pos += 4
            return v
        if t == 0xCF:
            if pos + 8 > data_len:
                raise ValueError("msgpack: data cut short")
            v = u64(data, pos)[0]
            pos += 8
            return v
        if t == 0xD0:
            if pos >= data_len:
                raise ValueError("msgpack: data cut short")
            v = i8(data, pos)[0]
            pos += 1
            return v
        if t == 0xD1:
            if pos + 2 > data_len:
                raise ValueError("msgpack: data cut short")
            v = i16(data, pos)[0]
            pos += 2
            return v
        if t == 0xD2:
            if pos + 4 > data_len:
                raise ValueError("msgpack: data cut short")
            v = i32(data, pos)[0]
            pos += 4
            return v
        if t == 0xD3:
            if pos + 8 > data_len:
                raise ValueError("msgpack: data cut short")
            v = i64(data, pos)[0]
            pos += 8
            return v
        if t in (0xDC, 0xDD):
            if t == 0xDC:
                if pos + 2 > data_len:
                    raise ValueError("msgpack: data cut short")
                n = u16(data, pos)[0]
                pos += 2
            else:
                if pos + 4 > data_len:
                    raise ValueError("msgpack: data cut short")
                n = u32(data, pos)[0]
                pos += 4
            if n > max_items or n > data_len - pos:
                raise ValueError("msgpack: invalid size of array")
            d = depth + 1
            return [obj(d) for _ in range(n)]
        if t in (0xDE, 0xDF):
            if t == 0xDE:
                if pos + 2 > data_len:
                    raise ValueError("msgpack: data cut short")
                n = u16(data, pos)[0]
                pos += 2
            else:
                if pos + 4 > data_len:
                    raise ValueError("msgpack: data cut short")
                n = u32(data, pos)[0]
                pos += 4
            if n > max_items or n > data_len - pos:
                raise ValueError("msgpack: invalid size of map")
            return _read_map(n, depth + 1)
        if t in (0xC4, 0xC5, 0xC6):
            sz = 1 << (t - 0xC4)
            if pos + sz > data_len:
                raise ValueError("msgpack: data cut short")
            n = data[pos] if sz == 1 else (u16(data, pos)[0] if sz == 2 else u32(data, pos)[0])
            pos += sz
            end = pos + n
            if n > max_save or end > data_len:
                raise ValueError("msgpack: invalid size of bin")
            v = data[pos:end]
            pos = end
            return v
        if t in (0xC7, 0xC8, 0xC9):
            sz = 1 << (t - 0xC7)
            if pos + sz + 1 > data_len:
                raise ValueError("msgpack: data cut short")
            n = data[pos] if sz == 1 else (u16(data, pos)[0] if sz == 2 else u32(data, pos)[0])
            pos += sz + 1
            end = pos + n
            if n > max_save or end > data_len:
                raise ValueError("msgpack: invalid size of ext")
            v = data[pos:end]
            pos = end
            return v
        if 0xD4 <= t <= 0xD8:
            sz = 1 << (t - 0xD4)
            if pos + 1 + sz > data_len:
                raise ValueError("msgpack: data cut short")
            pos += 1
            v = data[pos:pos + sz]
            pos += sz
            return v
        raise ValueError(f"msgpack: unknown type 0x{t:02x}")

    try:
        return obj()
    except (IndexError, struct.error) as e:
        raise ValueError(f"msgpack: data cut short ({e})")


def dotnet_b64_string(raw: bytes) -> bytes:
    """One string wrapped by BinaryFormatter (22 bytes of header, a 7-bit length), decoded from base64."""
    i, n, shift = 22, 0, 0
    while True:
        c = raw[i]
        i += 1
        n |= (c & 0x7F) << shift
        shift += 7
        if not c & 0x80:
            break
    return base64.b64decode(raw[i:i + n])


def fact(icon: str, label: str, value, *, id: Optional[str] = None) -> Dict[str, str]:
    """Stable fact ID and our translated label; legacy callers keep their RU label."""
    data = labels()
    key = id or data["legacy"].get(label)
    if key is None:
        # Private dynamic labels retain their exact text and a deterministic ID.
        import hashlib
        key = "label_" + hashlib.sha256(label.encode("utf-8")).hexdigest()[:12]
    # Some games use the same field ID with different UI nouns (e.g. gold/G).
    label_key = data["legacy"].get(label) or key
    name = select(data["labels"].get(label_key)) or label
    return {"id": key, "icon": icon, "label": name, "value": str(value)}


def finish(out: Dict[str, Any], path: Path) -> Dict[str, Any]:
    out.setdefault("objective", None)
    out.setdefault("chapter", None)
    out.setdefault("unproven", [])
    try:
        out["observed_at"] = path.stat().st_mtime
    except OSError:
        out["observed_at"] = None
    out["source_path"] = str(path)
    return out


def real_root(path: Path) -> Path:
    """The path behind system links, for folders that Steam and the system name: the home folder and Steam libraries.

    On Bazzite and other Fedora Atomic systems /home and /mnt are links, and a microSD card is often reached through one.
    Readers accept no links below these folders, so the folders themselves have to be the real ones."""
    if os.name == "nt":
        return path
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return path


def deck_home() -> Path:
    explicit = os.environ.get("CONTINUE_HOME")
    if explicit:   # set by reader_sandbox for its child, and by tests
        return Path(explicit)
    return real_root(_find_home())


def _find_home() -> Path:
    """Home of the player: Decky may run the backend as root (HOME=/root) while the saves belong to deck.

    Desktop Linux (non-Deck): Decky still runs the backend as root, but the Steam user is not
    ``deck``. Try the home supplied by Decky, the invoking sudo user, the single ``/home/*``
    account that owns a Steam installation, then ``$HOME``."""
    if Path("/home/deck").is_dir():
        return Path("/home/deck")
    decky_home = os.environ.get("DECKY_USER_HOME")
    if decky_home:
        candidate = Path(decky_home)
        if candidate.is_absolute() and candidate.is_dir():
            return candidate
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user and sudo_user not in (".", "..", "root") and not re.search(r"[/\\:\x00]", sudo_user):
        candidate = Path("/home", sudo_user)
        if candidate.is_dir():
            return candidate
    try:
        owners = [h for h in Path("/home").iterdir()
                  if h.is_dir() and ((h / ".steam/steam/steamapps").is_dir() or (h / ".local/share/Steam/steamapps").is_dir())]
    except OSError:
        owners = []
    if len(owners) == 1:
        return owners[0]
    return Path(os.environ.get("HOME") or "/home/deck")


def _uniq(paths: Iterable[Path]) -> List[Path]:
    seen, out = set(), []
    for p in paths:
        try:
            key = str(p.resolve()).lower() if os.name == "nt" else str(p.resolve())
        except OSError:
            key = str(p)
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


_STEAM_ROOTS_CACHE: Optional[tuple] = None


def _steam_env_key() -> tuple:
    return (
        os.name,
        os.environ.get("CONTINUE_HOME"),
        os.environ.get("DECKY_USER_HOME"),
        os.environ.get("SUDO_USER"),
        os.environ.get("HOME"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("SystemDrive"),
    )


def steam_roots() -> List[Path]:
    """Where Steam is installed: SteamPath of the registry and Program Files on Windows, ~/.local/share/Steam on Linux."""
    global _STEAM_ROOTS_CACHE
    env_key = _steam_env_key()
    now = time.monotonic()
    if _STEAM_ROOTS_CACHE is not None and _STEAM_ROOTS_CACHE[0] == env_key and (now - _STEAM_ROOTS_CACHE[1]) < 30.0:
        return list(_STEAM_ROOTS_CACHE[2])
    out: List[Path] = []
    if os.name == "nt":
        explicit = os.environ.get("CONTINUE_HOME")
        if explicit:
            eh = Path(explicit)
            out += [eh / ".local/share/Steam", eh / ".steam/steam"]
        try:
            import winreg
            for hive, key, name in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        out.append(Path(winreg.QueryValueEx(k, name)[0]))
                except OSError:
                    pass
        except ImportError:
            pass
        # the registry gives the path in lower case; of two equal ones the one from Program Files stays
        pf86 = os.environ.get("ProgramFiles(x86)") or os.path.join(os.environ.get("SystemDrive", "C:") + os.sep, "Program Files (x86)")
        out.insert(0, Path(pf86) / "Steam")
    else:
        h = deck_home()
        out += [h / ".local/share/Steam", h / ".steam/steam"]
    result = _uniq(real_root(p) for p in out if (p / "steamapps").is_dir())
    if result:
        _STEAM_ROOTS_CACHE = (env_key, now, tuple(result))
    return result


LIBRARIES_ENV = "CONTINUE_LIBRARIES"
_LIBS: Optional[List[Path]] = None
_LIBS_AT: float = 0.0
_LIBS_ENV_KEY: Optional[tuple] = None


def steam_libraries() -> List[Path]:
    """Every Steam library (a folder with steamapps): the main one and those in libraryfolders.vdf, that is other disks of
    a PC, the microSD card and external disks of a Deck (/run/media/...). Kept for 60 seconds; an empty answer is not."""
    global _LIBS, _LIBS_AT, _LIBS_ENV_KEY
    given = os.environ.get(LIBRARIES_ENV)
    if given:   # the sandbox child: Steam's own list may name a library through a link that is not in the sandbox
        return [Path(p) for p in json.loads(given)]
    env_key = _steam_env_key()
    now = time.monotonic()
    if _LIBS and _LIBS_ENV_KEY == env_key and (now - _LIBS_AT) < 60.0:
        return list(_LIBS)
    libs: List[Path] = list(steam_roots())
    for root in list(libs):
        for rel_vdf in ("steamapps/libraryfolders.vdf", "config/libraryfolders.vdf"):
            vdf = root / rel_vdf
            try:
                text = vdf.read_text(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                continue
            for p in re.findall(r'"path"\s+"([^"\n]+)"', text):
                libs.append(Path(p.replace("\\\\", "\\")))
    if os.name != "nt":   # an SD card that is not in the vdf yet: Steam writes it late
        libs += [p.parent for p in Path("/run/media").glob("*/steamapps")]
        libs += [p.parent for p in Path("/run/media").glob("*/*/steamapps")]
    result = _uniq(real_root(p) for p in libs if (p / "steamapps").is_dir())
    if result:
        _LIBS = result
        _LIBS_AT = now
        _LIBS_ENV_KEY = env_key
    return list(result)


_OWN = threading.local()
OWN_PLACES_ENV = "CONTINUE_OWN_PLACES"


@contextmanager
def own_places(places):
    """Read a card from the places of a copy that is not from Steam (shortcut_places.find): in its own Proton or Wine
    prefix instead of the one of the Steam game, and in its own folder."""
    previous = getattr(_OWN, "places", None)
    _OWN.places = places
    try:
        yield
    finally:
        _OWN.places = previous


def current_places() -> Optional[dict]:
    places = getattr(_OWN, "places", None)
    if places is None:   # the sandbox child gets them with its environment
        try:
            places = json.loads(os.environ.get(OWN_PLACES_ENV) or "null")
        except ValueError:
            return None
    return places if isinstance(places, dict) else None


def _own(kind: str) -> List[Path]:
    rows = (current_places() or {}).get(kind)
    return [Path(p) for p in rows if isinstance(p, str)] if isinstance(rows, list) else []


def game_dirs(installdir: str) -> List[Path]:
    """Folders of an installed game (steamapps/common/<installdir>) in every library."""
    if not isinstance(installdir, str) or not installdir or installdir in (".", ".."):
        raise ValueError(f"game_dirs: invalid installdir {installdir!r}")
    if "\\" in installdir or Path(installdir).is_absolute() or PureWindowsPath(installdir).drive or ".." in installdir.split("/"):
        raise ValueError(f"game_dirs: invalid installdir {installdir!r}")
    steam = [] if _own("users") else [lib / "steamapps/common" / installdir for lib in steam_libraries()]
    return [d for d in _own("folders") + steam if d.is_dir()]


OTHER_ACCOUNTS_ENV = "CONTINUE_OTHER_ACCOUNTS"


def other_accounts() -> FrozenSet[str]:
    """Names of the folders that belong to the other Steam accounts of this device (steam_account.others)."""
    given = os.environ.get(OTHER_ACCOUNTS_ENV)
    if given is not None:   # the sandbox child cannot see Steam's list of accounts
        return frozenset(given.split(","))
    import steam_account
    return steam_account.others(steam_roots())


def own_saves(paths: Iterable[Path]) -> List[Path]:
    """Without the saves of another person who plays on this device with their own Steam account.

    newest() does the same; a reader that picks the save by itself passes its list through this."""
    others = other_accounts()
    return [p for p in paths if others.isdisjoint(Path(p).parts)]


def steam_userdata(appid: int, sub: str = "") -> List[Path]:
    """userdata/<account>/<appid>[/sub] of every Steam installation: saves of the Steam Cloud."""
    if isinstance(appid, bool) or not isinstance(appid, int):
        raise ValueError(f"steam_userdata: invalid appid {appid!r}")
    if not 0 < appid < 2 ** 32:
        raise ValueError(f"steam_userdata: invalid appid {appid!r}")
    if not isinstance(sub, str):
        raise ValueError(f"steam_userdata: invalid sub {sub!r}")
    safe_parts: List[str] = []
    if sub:
        if "\\" in sub or sub.startswith("/"):
            raise ValueError(f"steam_userdata: invalid sub {sub!r}")
        parts = sub.replace("\\", "/").split("/")
        if any(p in ("", ".", "..") for p in parts):
            raise ValueError(f"steam_userdata: invalid sub {sub!r}")
        if any(re.fullmatch(r"[A-Za-z0-9_.\-]+", p) is None for p in parts):
            raise ValueError(f"steam_userdata: invalid sub {sub!r}")
        safe_parts = parts
    out: List[Path] = []
    if _own("users"):
        return out   # Steam Cloud belongs to the Steam copy
    for root in steam_roots():
        for u in (root / "userdata").glob("*"):
            p = u / str(appid)
            for part in safe_parts:
                p = p / part
            if p.is_dir() or p.is_file():
                out.append(p)
    return own_saves(out)


def proton_user(appid: int) -> List[Path]:
    """The steamuser folders of the Proton prefix (Deck and Linux). A prefix lies in the library of its game, so a game on
    the microSD card has it there: every library is searched."""
    own = _own("users")
    if own:
        return own
    h = deck_home()
    sub = f"steamapps/compatdata/{appid}/pfx/drive_c/users/steamuser"
    out = [lib / sub for lib in steam_libraries()]
    out += [h / ".local/share/Steam" / sub, h / ".steam/steam" / sub]
    return _uniq(out)


_DOCS_CACHE: Optional[tuple] = None


def documents_dirs() -> List[Path]:
    r"""The real Documents folder of Windows (User Shell Folders -> Personal in the registry). With OneDrive it is not
    %USERPROFILE%\Documents, and the saves are where the registry says."""
    global _DOCS_CACHE
    env_key = (
        os.name,
        os.environ.get("USERPROFILE"),
        os.environ.get("OneDrive"),
        os.environ.get("OneDriveConsumer"),
    )
    now = time.monotonic()
    if _DOCS_CACHE is not None and _DOCS_CACHE[0] == env_key and (now - _DOCS_CACHE[1]) < 30.0:
        return list(_DOCS_CACHE[2])
    out: List[Path] = []
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                out.append(Path(os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])))
        except OSError:
            pass
    if os.environ.get("USERPROFILE"):
        out.append(Path(os.environ["USERPROFILE"]) / "Documents")
    seen, uniq = set(), []
    for p in out:
        if str(p).lower() not in seen:
            seen.add(str(p).lower())
            uniq.append(p)
    if uniq:
        _DOCS_CACHE = (env_key, now, tuple(uniq))
    return uniq
