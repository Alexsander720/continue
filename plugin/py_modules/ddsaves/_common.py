"""Shared parts of the readers. Standard library only: the Deck has no pip.

Every reader's read() returns
  {place, objective, chapter, progress{}, facts[{id,icon,label,value}], proven[], unproven[], observed_at}
and may add play_seconds, difficulty, source_path and save_picture.
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import stat
import struct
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
# MessagePack: numbers of a fixed size by their type byte, and how many bytes hold the size of the other values.
_MP_NUMBERS = {kind: (struct.Struct(">" + letter).unpack_from, struct.calcsize(letter))
               for kind, letter in zip(range(0xCA, 0xD4), "fdBHIQbhiq")}
_MP_SIZES = {0xC4: 1, 0xC5: 2, 0xC6: 4, 0xC7: 1, 0xC8: 2, 0xC9: 4, 0xD9: 1, 0xDA: 2, 0xDB: 4, 0xDC: 2, 0xDD: 4,
             0xDE: 2, 0xDF: 4}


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
    """Reject unrelated copies, NUL/traversal, denied ancestors and name-surrogate links."""
    if _has_nul(path):
        return True
    try:
        raw = Path(path)
    except (TypeError, ValueError):
        return True
    if ".." in raw.parts:
        return True
    if not _in_own_places(raw):
        return True
    return _linked_path(raw)


def read_prefix(path, size: int) -> bytes:
    p = Path(path)
    if _linked_path(p) or not p.is_file():
        raise OSError("linked or nonregular save path")
    if isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= MAX_SAVE_BYTES:
        raise ValueError("save exceeds size bound")
    from ddsaves._engines import _open_regular
    with _open_regular(p) as fd:
        if os.fstat(fd).st_size > MAX_SAVE_BYTES:
            raise ValueError("save exceeds size bound")
        chunks, total = [], 0
        while total < size:
            chunk = os.read(fd, min(size - total, 1024 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        return b"".join(chunks)


def read_text(path, encoding: str = "utf-8", errors: str = "strict") -> str:
    return read_bytes(path).decode(encoding, errors).replace("\r\n", "\n").replace("\r", "\n")


def newest(paths: Iterable[Path]) -> Optional[Path]:
    return max(_save_times(paths), key=lambda item: item[0], default=(None, None))[1]


def ranked_saves(paths: Iterable[Path]) -> List[Path]:
    """Eligible candidates, newest first, retaining the readers' discovery bounds."""
    def bounded():
        for count, path in enumerate(paths):
            if count >= 4096:
                raise ValueError("too many save candidates")
            yield path

    ranked = sorted(_save_times(bounded()), key=lambda item: item[0], reverse=True)
    return list(dict.fromkeys(path for _, path in ranked))


def _save_times(paths):
    # Cache parent ancestor link checks within a single call so scanning
    # a directory with dozens of save files does not lstat the same parents N times.
    checked_parents: Dict[Path, bool] = {}
    others = other_accounts()
    for p in paths:
        try:
            if not _in_own_places(p):
                continue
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
        yield mtime, p


def save_candidates(found):
    """Normalize explicit-file and ranked-directory discovery without mixing slots."""
    if found is None:
        return []
    return [found] if isinstance(found, Path) else found


def read_candidates(discover, read_one, path_or_dir=None, **kwargs):
    """Try each ranked slot once; an unreadable newest slot cannot hide an older one."""
    broken = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
              OverflowError, RecursionError)
    try:
        paths = save_candidates(discover(path_or_dir))
        last_card = None
        for path in paths:
            try:
                card = read_one(path, **kwargs)
            except broken:
                continue
            last_card = card
            if card and not card.get("reason") and any(card.get(key) for key in
                    ("progress", "facts", "place", "chapter", "objective")):
                return card
        return last_card if last_card is not None else read_one(path_or_dir, **kwargs)
    except broken:
        pass
    return empty("no readable save found")


MAX_PLAY_SECONDS = 36_000_000


def play_seconds(value):
    """Unknown for corrupt/outlier durations; never invent a replacement time."""
    if type(value) in (int, float) and 0 <= value <= MAX_PLAY_SECONDS:
        return value
    return None


def read_bytes(path) -> bytes:
    """Read a whole save after checking its size, before a buffer is allocated; links are refused."""
    p = Path(path)
    if _linked_path(p):
        raise OSError("read_bytes: links are refused")
    from ddsaves._engines import bounded_read_bytes
    return bounded_read_bytes(p, max_bytes=MAX_SAVE_BYTES)


# What stands between thousands and before a fraction. The space never breaks the line.
_NUMBER_MARKS = {"ru": ("\u00a0", ","), "uk": ("\u00a0", ","), "de": (".", ","), "es": (".", ","), "pt-br": (".", ",")}


def num(v, language: Optional[str] = None, digits: int = 1) -> str:
    """12345 as people write it in the language of the card: 12 345, 12.345 or 12,345. A fraction keeps `digits` places at most."""
    if isinstance(v, float) and not math.isfinite(v):
        raise ValueError("invalid number")
    thousands, point = _NUMBER_MARKS.get(language or lang(), (",", "."))
    text = f"{v:,.{digits}f}".rstrip("0").rstrip(".") if isinstance(v, float) else f"{v:,}"
    return text.translate({ord(","): thousands, ord("."): point})


def percent(v, language: Optional[str] = None) -> str:
    """60.5 -> "60.5%" or "60,5%". Never says 100% before everything is done."""
    v = float(v)
    if not math.isfinite(v) or v < 0:
        raise ValueError("invalid percentage")
    return num(v if v >= 100 else min(round(float(v), 1), 99.9), language) + "%"


def listing(parts: Iterable[str]) -> str:
    """Chinese has a comma of its own for the parts of a list."""
    return ("、" if lang() == "zh-cn" else ", ").join(parts)


def calm(name: str) -> str:
    """"The TEMPLE of STYX" -> "The Temple of Styx": some games write names in capitals, a card does not shout.

    For the scripts that build name tables; a word that is not all capitals stays as the game has it.
    """
    return re.sub(r"[^\W\d_]{2,}", lambda m: m[0].capitalize() if m[0].isupper() else m[0], name)


def dur(sec) -> str:
    try:
        s = float(sec)
    except (TypeError, ValueError, OverflowError):
        return ""
    if play_seconds(s) is None or s < 60:
        return ""
    h, m = int(s // 3600), round((s % 3600) / 60)
    if m == 60:
        h, m = h + 1, 0
    return ui("hours_minutes", h=h, m=m) if h else ui("minutes", m=m)


def msgpack_unpack(b: bytes) -> Any:
    """A minimal MessagePack decoder in place of the msgpack package; an extension type is its bare bytes.

    A save has some hundred thousand values, so the numbers inside a list are read in one loop, without a call for each.
    """
    if not isinstance(b, (bytes, bytearray)):
        raise ValueError("msgpack: bytes expected")
    data, end, pos = bytes(b), len(b), 0
    float32 = _MP_NUMBERS[0xCA][0]

    def values(count: int, depth: int) -> list:
        nonlocal pos
        if depth > _MSGPACK_MAX_DEPTH:
            raise ValueError("msgpack: nested too deep")
        if count > 2 * _MSGPACK_MAX_ITEMS or count > end - pos:      # a value takes at least one byte
            raise ValueError("msgpack: invalid size of array or map")
        found = []
        add = found.append
        for _ in range(count):
            kind = data[pos]
            pos += 1
            if kind <= 0x7F:
                add(kind)
            elif kind == 0xCA:
                add(float32(data, pos)[0])
                pos += 4
            elif 0x90 <= kind <= 0x9F:
                add(values(kind & 15, depth + 1))
            elif kind <= 0x8F:
                add(pairs(kind & 15, depth + 1))
            elif kind <= 0xBF:
                add(piece(kind & 31).decode("utf-8", "replace"))
            elif kind >= 0xE0:
                add(kind - 0x100)
            elif kind in _MP_NUMBERS:
                unpack, size = _MP_NUMBERS[kind]
                add(unpack(data, pos)[0])
                pos += size
            elif kind == 0xC2 or kind == 0xC3:
                add(kind == 0xC3)
            elif kind == 0xC0:
                add(None)
            elif kind in _MP_SIZES:
                size = int.from_bytes(piece(_MP_SIZES[kind]), "big")
                if kind >= 0xDE:
                    add(pairs(size, depth + 1))
                elif kind >= 0xDC:
                    add(values(size, depth + 1))
                elif kind >= 0xD9:
                    add(piece(size).decode("utf-8", "replace"))
                else:
                    pos += kind >= 0xC7                              # an extension names its type first
                    add(piece(size))
            elif 0xD4 <= kind <= 0xD8:
                pos += 1
                add(piece(1 << kind - 0xD4))
            else:
                raise ValueError(f"msgpack: unknown type 0x{kind:02x}")
        return found

    def pairs(count: int, depth: int) -> dict:
        flat = values(2 * count, depth)
        keys = (json.dumps(key, default=repr) if isinstance(key, (list, dict)) else key for key in flat[::2])
        return dict(zip(keys, flat[1::2]))

    def piece(size: int) -> bytes:
        nonlocal pos
        start, pos = pos, pos + size
        if pos > end:
            raise ValueError("msgpack: data cut short")
        return data[start:pos]

    try:
        return values(1, 0)[0]
    except (IndexError, struct.error) as error:
        raise ValueError("msgpack: data cut short") from error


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


def finish(out: Dict[str, Any], path: Path, extra: Iterable[str] = ()) -> Dict[str, Any]:
    """The last step of every reader. `extra` names the facts the card says enough without: they are off until the player
    switches them on. What is left should fit into two lines on a Steam Deck, with one row of counters at most."""
    extra = set(extra)
    for item in out.get("facts") or []:
        if item.get("id") in extra:
            item["extra"] = True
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


_XDG_DEFAULTS = {"XDG_CONFIG_HOME": ".config", "XDG_DATA_HOME": ".local/share"}


def xdg_base(name: str) -> Path:
    """Canonical trusted XDG anchor; relative values are ignored per XDG rules."""
    fallback = deck_home() / _XDG_DEFAULTS[name]
    value = os.environ.get(name)
    path = Path(value) if value else fallback
    anchor = path if path.is_absolute() else fallback
    return real_root(anchor) if anchor.is_absolute() else anchor


def native_save_anchor(relative: str):
    """Resolve a literal native declaration, keeping its game path below the anchor."""
    head, _, tail = relative.partition("/")
    if head.startswith("$") and head[1:] in _XDG_DEFAULTS:
        return xdg_base(head[1:]), tail
    return deck_home(), relative


def native_save_dir(relative: str) -> Path:
    anchor, tail = native_save_anchor(relative)
    return anchor / tail


def steam_root_candidates(home: Path) -> List[Path]:
    """Native, Flatpak and Snap Steam roots, in the same order for PC and readers."""
    return [home / base / suffix
            for base in ("", ".var/app/com.valvesoftware.Steam", "snap/steam/common")
            for suffix in (".local/share/Steam", ".steam/steam")]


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
                  if h.is_dir() and any((p / "steamapps").is_dir() for p in steam_root_candidates(h))]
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
    """Steam registry/Program Files roots on Windows; native, Flatpak and Snap on Linux."""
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
            out += steam_root_candidates(eh)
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
        out += steam_root_candidates(deck_home())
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


def _in_own_places(path) -> bool:
    """An explicit copy context, including an empty one, never inherits native saves."""
    if current_places() is None:
        return True
    target = Path(os.path.abspath(path))
    return any(target.is_relative_to(Path(os.path.abspath(root))) for root in _own("users") + _own("folders"))


def game_dirs(installdir: str) -> List[Path]:
    """Folders of an installed game (steamapps/common/<installdir>) in every library."""
    if not isinstance(installdir, str) or not installdir or installdir in (".", ".."):
        raise ValueError(f"game_dirs: invalid installdir {installdir!r}")
    if "\\" in installdir or Path(installdir).is_absolute() or PureWindowsPath(installdir).drive or ".." in installdir.split("/"):
        raise ValueError(f"game_dirs: invalid installdir {installdir!r}")
    steam = [] if current_places() is not None else [lib / "steamapps/common" / installdir for lib in steam_libraries()]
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
    return [p for p in paths if _in_own_places(p) and others.isdisjoint(Path(p).parts)]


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
    if current_places() is not None:
        return out   # Steam Cloud belongs to the Steam copy
    import steam_account
    for root in steam_roots():
        for u in steam_account.uid_dirs(root / "userdata"):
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
    if current_places() is not None:
        return own
    h = deck_home()
    sub = f"steamapps/compatdata/{appid}/pfx/drive_c/users/steamuser"
    out = [lib / sub for lib in steam_libraries()]
    out += [real_root(root) / sub for root in steam_root_candidates(h)]
    return _uniq(out)


_DOCS_CACHE: Optional[tuple] = None


def documents_dirs() -> List[Path]:
    r"""The real Documents folder of Windows (User Shell Folders -> Personal in the registry). With OneDrive it is not
    %USERPROFILE%\Documents, and the saves are where the registry says."""
    if current_places() is not None:
        return [user / "Documents" for user in _own("users")]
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
