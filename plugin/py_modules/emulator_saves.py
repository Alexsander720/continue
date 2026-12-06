"""Bounded read-only save metadata readers for major emulators (EmuDeck & PC).

Supports:
  - RPCS3 (PS3): Sony PARAM.SFO binary parser (TITLE, SUB_TITLE, DETAIL, mtime)
  - shadPS4 (PS4): Sony PARAM.SFO binary parser under user/savedata/1/<CUSA*>/
  - PPSSPP (PSP): Sony PARAM.SFO binary parser under PSP/SAVEDATA/<GAMEID*>/
  - PCSX2 (PS2) / Dolphin / RetroArch: latest save / savestate timestamp

Privacy & security:
  - Strictly read-only, pure Python stdlib.
  - Bounded file sizes and directory scans, OneDrive-safe Name Surrogate
    reparse guards (0x20000000).
  - Never returns or logs filesystem paths or OS usernames.
"""
from __future__ import annotations

from collections import deque
import json
import os
import re
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Optional

from ddsaves._engines import bounded_read_bytes
from non_steam_resolver import _is_unsafe_path, normalize_title, title_id_matches, title_match_rank
from ui_i18n import date_text, t

_MAX_SFO_BYTES = 256 * 1024
_MAX_SFO_ENTRIES = 256
_MAX_DIR_SCAN = 256
_MAX_FIELD_CHARS = 180
_MAX_CUSTOM_ROOTS_BYTES = 64 * 1024
_MAX_CUSTOM_ROOTS = 16
_CUSTOM_ROOTS_LOCK = threading.RLock()
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")

_EMU_DISPLAY_NAMES = {
    "rpcs3": "RPCS3 (PS3)",
    "shadps4": "shadPS4 (PS4)",
    "ppsspp": "PPSSPP (PSP)",
    "pcsx2": "PCSX2 (PS2)",
    "dolphin": "Dolphin",
    "retroarch": "RetroArch",
    "custom": "Custom Emulator",
}


def _path_key(p: Path | str) -> str:
    return os.path.normcase(os.path.normpath(str(p)))


_NET_URI_RE = re.compile(r"^(?:smb|cifs|nfs|sftp|ftp|afp|davs?)://", re.IGNORECASE)
_ANY_URI_RE = re.compile(r"^(?:file|smb|cifs|nfs|sftp|ftp|afp|davs?)://", re.IGNORECASE)
_GVFS_SHARE_RE = re.compile(r"(?:^(?:smb-share|sftp|ftp|davs?|afp|nfs):|(?:^|:|,)(?:server|host|share)=)", re.IGNORECASE)
_KIO_FUSE_RE = re.compile(r"^kio-fuse-", re.IGNORECASE)
_WIN_ADMIN_SHARE_RE = re.compile(r"^(?:[a-z]\$|admin\$|ipc\$|print\$)$", re.IGNORECASE)
_BLOCK_DEV_RE = re.compile(r"^(?:mmcblk\d+p\d+|sd[a-z]\d*|nvme\d+n\d+p\d+|hd[a-z]\d*|vd[a-z]\d*)$", re.IGNORECASE)
_WIN_FORBIDDEN_SUBTREES = frozenset({
    "windows", "program files", "program files (x86)", "programdata",
    "system volume information", "$recycle.bin", "recovery", "perflogs",
})
_POSIX_FORBIDDEN_SUBTREES = frozenset({
    "proc", "sys", "dev", "etc", "usr", "bin", "sbin", "lib", "lib64", "boot", "root", "snap",
})
_POSIX_FORBIDDEN_VAR_SUBDIRS = frozenset({"log", "lib", "run", "cache", "spool", "db", "roothome"})
_HOME_SHARE_NAMES = frozenset({"home", "homes", "users"})


def _collapse_dot_segments(segs: list[str]) -> list[str]:
    """Lexically normalize '.' and '..' path segments without consulting the host OS filesystem."""
    out: list[str] = []
    for seg in segs:
        if not seg or seg == ".":
            continue
        if seg == "..":
            if out:
                out.pop()
            continue
        out.append(seg)
    return out


def _is_forbidden_unc_parts(parts: list[str]) -> bool:
    if len(parts) < 2 or parts[0] in (".", "..") or parts[1] in (".", ".."):
        return True
    rest = _collapse_dot_segments(parts[2:])
    norm = [parts[0], parts[1], *rest]
    if len(norm) < 3:
        return True  # reject bare \\SERVER or \\SERVER\Share root
    if _WIN_ADMIN_SHARE_RE.match(norm[1]):
        return True  # reject \\host\C$\..., \\host\ADMIN$\...
    host_low = norm[0].lower()
    if host_low in ("wsl.localhost", "wsl$"):
        return _is_forbidden_posix_parts([seg.lower() for seg in norm[2:]])
    share_low = norm[1].lower()
    if share_low in _HOME_SHARE_NAMES and len(norm) <= 3:
        return True  # reject \\SERVER\Users\<user>, \\SERVER\home\<user>, \\SERVER\homes\<user>
    sub0 = norm[2].lower()
    if sub0 in _WIN_FORBIDDEN_SUBTREES:
        return True
    if sub0 in _HOME_SHARE_NAMES and len(norm) <= 4:
        return True
    if share_low in ("mnt", "media", "run", "var") and _is_forbidden_posix_parts([seg.lower() for seg in norm[1:]]):
        return True
    if sub0 in ("mnt", "media", "run", "var") and _is_forbidden_posix_parts([seg.lower() for seg in norm[2:]]):
        return True
    return False


def _is_forbidden_posix_parts(rel: list[str]) -> bool:
    rel = _collapse_dot_segments([seg.lower() for seg in rel])
    if not rel:
        return True
    first = rel[0]
    if first in _POSIX_FORBIDDEN_SUBTREES:
        return True
    if first == "var" and (len(rel) == 1 or rel[1] in _POSIX_FORBIDDEN_VAR_SUBDIRS):
        return True
    if first == "var" and len(rel) >= 2 and rel[1] in _HOME_SHARE_NAMES and len(rel) <= 3:
        return True  # reject /var/home and Bazzite/Fedora Atomic /var/home/<user>
    if first == "var" and len(rel) >= 2 and rel[1] == "mnt":
        return _is_forbidden_posix_parts(rel[1:])  # reject /var/mnt, /var/mnt/<disk>, and OS/home roots inside it
    if first in _HOME_SHARE_NAMES and len(rel) <= 2:
        return True
    if first == "tmp" and len(rel) <= 1:
        return True
    if first == "mnt":
        if len(rel) <= 2:
            return True  # reject /mnt, /mnt/c, /mnt/usb
        if rel[2] in _WIN_FORBIDDEN_SUBTREES or (rel[2] in _HOME_SHARE_NAMES and len(rel) <= 4):
            return True
    if first == "media":
        if len(rel) <= 2:
            return True  # reject /media, /media/<user>, /media/<disk>
        if _BLOCK_DEV_RE.match(rel[1]):
            if rel[2] in _WIN_FORBIDDEN_SUBTREES or (rel[2] in _HOME_SHARE_NAMES and len(rel) <= 4):
                return True
        else:
            if len(rel) <= 3:
                return True  # reject /media/<user>/<disk>
            if rel[3] in _WIN_FORBIDDEN_SUBTREES or (rel[3] in _HOME_SHARE_NAMES and len(rel) <= 5):
                return True
    if first == "run":
        if len(rel) == 1:
            return True
        if rel[1] == "media":
            # Reject /run/media, /run/media/mmcblk0p1, /run/media/<user>, and bare udisks2 /run/media/<user>/<disk>
            if len(rel) <= 3:
                return True
            if _BLOCK_DEV_RE.match(rel[2]):
                if rel[3] in _WIN_FORBIDDEN_SUBTREES or (rel[3] in _HOME_SHARE_NAMES and len(rel) <= 5):
                    return True
            else:
                if len(rel) <= 4:
                    return True
                if rel[4] in _WIN_FORBIDDEN_SUBTREES or (rel[4] in _HOME_SHARE_NAMES and len(rel) <= 6):
                    return True
        elif rel[1] == "user":
            if len(rel) <= 3:
                return True
            if rel[3] == "gvfs":
                after = rel[4:]
                if len(after) <= 1:
                    return True
                if re.search(r"(?:^|[,:])share=(?:home|homes|users)(?:,|$)", after[0], re.IGNORECASE) and len(after) <= 2:
                    return True
                if after[1] in _POSIX_FORBIDDEN_SUBTREES:
                    return True
                if after[1] in _HOME_SHARE_NAMES and len(after) <= 3:
                    return True
            elif _KIO_FUSE_RE.match(rel[3]):
                after = rel[4:]
                if len(after) <= 3:
                    return True
                if after[2] in _POSIX_FORBIDDEN_SUBTREES:
                    return True
                if after[2] in _HOME_SHARE_NAMES and len(after) <= 4:
                    return True
        else:
            return True
    if _GVFS_SHARE_RE.search(rel[-1]):
        return True
    return False


def _is_forbidden_custom_root(p: Path | str) -> bool:
    """Reject filesystem/drive roots, OS system trees, bare user homes, admin shares, and bare mount roots."""
    raw = str(p).strip()
    if not raw:
        return True
    raw_norm = re.sub(r"^(?:\\\\|//)[?.][\\/]UNC[\\/]", r"\\\\", raw, flags=re.IGNORECASE)
    if raw_norm == raw:
        raw_norm = re.sub(r"^(?:\\\\|//)[?.][\\/]", "", raw)
    if _ANY_URI_RE.match(raw_norm):
        return True
    if raw_norm.startswith("\\\\") or raw_norm.startswith("//"):
        parts = [seg for seg in re.split(r"[\\/]+", raw_norm) if seg]
        if _is_forbidden_unc_parts(parts):
            return True
    elif re.match(r"^Volume\{[^}]+\}(?:[\\/]|$)", raw_norm, flags=re.IGNORECASE):
        parts = [seg for seg in re.split(r"[\\/]+", raw_norm) if seg]
        rel = _collapse_dot_segments(parts[1:])
        if not rel:
            return True
        sub0 = rel[0].lower()
        if sub0 in _WIN_FORBIDDEN_SUBTREES or (sub0 in _HOME_SHARE_NAMES and len(rel) <= 2):
            return True
    elif re.match(r"^[A-Za-z]:(?:[\\/]|$)", raw_norm):
        parts = [seg.lower() for seg in re.split(r"[\\/]+", raw_norm) if seg]
        rel = _collapse_dot_segments(parts[1:])
        if not rel:
            return True
        if rel[0] in _WIN_FORBIDDEN_SUBTREES:
            return True
        if rel[0] in _HOME_SHARE_NAMES and len(rel) <= 2:
            return True
    elif raw_norm.startswith("/") or (raw_norm.startswith("\\") and not raw_norm.startswith("\\\\")):
        rel = [seg.lower() for seg in re.split(r"[\\/]+", raw_norm) if seg]
        if _is_forbidden_posix_parts(rel):
            return True
    try:
        rp = Path(raw).resolve(strict=False)
        if rp.parent == rp:
            return True
        rp_str = re.sub(r"^(?:\\\\|//)[?.][\\/]UNC[\\/]", r"\\\\", str(rp), flags=re.IGNORECASE)
        if rp_str == str(rp):
            rp_str = re.sub(r"^(?:\\\\|//)[?.][\\/]", "", str(rp))
        if rp_str.startswith("\\\\") or rp_str.startswith("//"):
            rparts = [seg for seg in re.split(r"[\\/]+", rp_str) if seg]
            if _is_forbidden_unc_parts(rparts):
                return True
        elif re.match(r"^Volume\{[^}]+\}(?:[\\/]|$)", rp_str, flags=re.IGNORECASE):
            rparts = [seg for seg in re.split(r"[\\/]+", rp_str) if seg]
            rrel = _collapse_dot_segments(rparts[1:])
            if not rrel:
                return True
            rsub0 = rrel[0].lower()
            if rsub0 in _WIN_FORBIDDEN_SUBTREES or (rsub0 in _HOME_SHARE_NAMES and len(rrel) <= 2):
                return True
        elif re.match(r"^[A-Za-z]:(?:[\\/]|$)", rp_str):
            rparts = [seg.lower() for seg in re.split(r"[\\/]+", rp_str) if seg]
            rrel = _collapse_dot_segments(rparts[1:])
            if not rrel or rrel[0] in _WIN_FORBIDDEN_SUBTREES or (rrel[0] in _HOME_SHARE_NAMES and len(rrel) <= 2):
                return True
        elif rp_str.startswith("/"):
            rrel = [seg.lower() for seg in rp_str.split("/") if seg]
            if _is_forbidden_posix_parts(rrel):
                return True
    except OSError:
        return True
    return False


def _safe_network_parts_label(parts: list[str]) -> str:
    """Privacy-safe label for [host, share, *rest] from UNC, file://host/..., or smb://... URIs."""
    if not parts:
        return "network-share"
    if parts[0].lower() in ("wsl.localhost", "wsl$"):
        if len(parts) < 3:
            return "root"
        rest_wsl = _collapse_dot_segments(parts[2:])
        return safe_root_label("/" + "/".join(rest_wsl)) if rest_wsl else "root"
    if len(parts) < 2 or parts[0] in (".", "..") or parts[1] in (".", ".."):
        return "network-share"
    rest = _collapse_dot_segments(parts[2:])
    norm = [parts[0], parts[1], *rest]
    if len(norm) < 3:
        return "network-share"
    if norm[1].lower() in _HOME_SHARE_NAMES and len(norm) <= 3:
        return "network-share"
    if norm[2].lower() in _HOME_SHARE_NAMES and len(norm) <= 4:
        return "network-share"
    # Delegate share+subpath (and subpath) to POSIX label rules so /mnt/c/Users/<user> etc. never leak usernames
    for sub in (norm[1:], norm[2:]):
        if sub and sub[0].lower() in ("mnt", "media", "run", "var", "home", "homes", "users"):
            delegated = safe_root_label("/" + "/".join(sub))
            if delegated in ("user-home", "media", "root", "network-share"):
                return "network-share"
    tail = norm[-1]
    if _GVFS_SHARE_RE.search(tail):
        return "network-share"
    return tail


def safe_root_label(p: Path | str) -> str:
    """Return a privacy-safe basename for a root folder, never exposing full/UNC/URI/gvfs/kio-fuse/username paths."""
    from urllib.parse import unquote
    raw = str(p).strip()
    if _ANY_URI_RE.match(raw):
        raw = unquote(re.sub(r"[?#].*$", "", raw))
    low = raw.lower()
    m_local_file = re.match(r"^file://(?:\[::1\]|localhost|127\.0\.0\.1)?(?::\d+)?/(.*)$", raw, flags=re.IGNORECASE)
    if m_local_file:
        rest = m_local_file.group(1)
        raw = rest if re.match(r"^[A-Za-z]:(?:[\\/]|$)", rest) else ("/" + rest.lstrip("/"))
    elif low.startswith("file://"):
        rest = raw[7:]
        parts = [seg for seg in re.split(r"[\\/]+", rest) if seg]
        return _safe_network_parts_label(parts)
    elif _NET_URI_RE.match(raw):
        rest = _NET_URI_RE.sub("", raw)
        parts = [seg for seg in re.split(r"[\\/]+", rest) if seg]
        return _safe_network_parts_label(parts)
    # Normalize Windows extended-length prefixes (\\?\UNC\..., \\.\UNC\..., \\?\C:\...)
    raw_norm = re.sub(r"^(?:\\\\|//)[?.][\\/]UNC[\\/]", r"\\\\", raw, flags=re.IGNORECASE)
    if raw_norm == raw:
        raw_norm = re.sub(r"^(?:\\\\|//)[?.][\\/]", "", raw)
    if raw_norm.startswith("\\\\") or raw_norm.startswith("//"):
        parts = [seg for seg in re.split(r"[\\/]+", raw_norm) if seg]
        return _safe_network_parts_label(parts)
    if re.match(r"^Volume\{[^}]+\}(?:[\\/]|$)", raw_norm, flags=re.IGNORECASE):
        parts = [seg for seg in re.split(r"[\\/]+", raw_norm) if seg]
        rel = _collapse_dot_segments(parts[1:])
        if not rel:
            return "volume"
        if rel[0].lower() in _HOME_SHARE_NAMES and len(rel) <= 2:
            return "user-home"
        return rel[-1]
    if re.match(r"^[A-Za-z]:(?:[\\/]|$)", raw_norm):
        parts = [seg for seg in re.split(r"[\\/]+", raw_norm) if seg]
        rel = _collapse_dot_segments(parts[1:])
        if not rel:
            return parts[0].upper()
        if rel[0].lower() in _HOME_SHARE_NAMES and len(rel) == 2:
            return "user-home"
        return rel[-1]
    segs = _collapse_dot_segments([seg for seg in re.split(r"[\\/]+", raw_norm) if seg])
    if not segs:
        return "root"
    for idx, seg in enumerate(segs):
        if seg.lower() == "gvfs":
            after = segs[idx + 1:]  # [mount_token, *rest]
            if len(after) <= 1:
                return "network-share"
            if re.search(r"(?:^|[,:])share=(?:home|homes|users)(?:,|$)", after[0], re.IGNORECASE) and len(after) <= 2:
                return "network-share"
            if after[1].lower() in _HOME_SHARE_NAMES and len(after) <= 3:
                return "network-share"
            if after[1].lower() in ("mnt", "media", "run", "var") and safe_root_label("/" + "/".join(after[1:])) in ("user-home", "media", "root", "network-share"):
                return "network-share"
            return after[-1]
        if _KIO_FUSE_RE.match(seg):
            after = segs[idx + 1:]  # [proto, host, share, *subs]
            if len(after) <= 3:
                return "network-share"
            if after[2].lower() in _HOME_SHARE_NAMES and len(after) <= 4:
                return "network-share"
            if after[2].lower() in ("mnt", "media", "run", "var") and safe_root_label("/" + "/".join(after[2:])) in ("user-home", "media", "root", "network-share"):
                return "network-share"
            return after[-1]
    if len(segs) == 2 and segs[0].lower() in _HOME_SHARE_NAMES:
        return "user-home"
    if len(segs) == 3 and segs[0].lower() == "var" and segs[1].lower() in _HOME_SHARE_NAMES:
        return "user-home"
    if len(segs) == 5 and segs[0].lower() == "var" and segs[1].lower() == "mnt" and segs[3].lower() in _HOME_SHARE_NAMES:
        return "user-home"
    if len(segs) == 4 and segs[0].lower() == "mnt" and segs[2].lower() in _HOME_SHARE_NAMES:
        return "user-home"
    if len(segs) == 2 and segs[0].lower() == "media" and not _BLOCK_DEV_RE.match(segs[1]):
        return "media"
    if len(segs) == 3 and segs[0].lower() == "run" and segs[1].lower() == "media" and not _BLOCK_DEV_RE.match(segs[2]):
        return "media"
    if len(segs) == 4 and segs[0].lower() == "media" and _BLOCK_DEV_RE.match(segs[1]) and segs[2].lower() in _HOME_SHARE_NAMES:
        return "user-home"
    if len(segs) == 5 and segs[0].lower() == "run" and segs[1].lower() == "media" and _BLOCK_DEV_RE.match(segs[2]) and segs[3].lower() in _HOME_SHARE_NAMES:
        return "user-home"
    if len(segs) == 5 and segs[0].lower() == "media" and segs[3].lower() in _HOME_SHARE_NAMES:
        return "user-home"
    if len(segs) == 6 and segs[0].lower() == "run" and segs[1].lower() == "media" and segs[4].lower() in _HOME_SHARE_NAMES:
        return "user-home"
    tail = segs[-1]
    if _GVFS_SHARE_RE.search(tail):
        return "network-share"
    return tail


def _emu_display_name(emulator: str) -> str:
    if emulator == "custom":
        return t("emu_custom_name")
    return _EMU_DISPLAY_NAMES.get(emulator, emulator.upper())


def _clean_text(raw: Any, limit: int = _MAX_FIELD_CHARS) -> str:
    if not isinstance(raw, str):
        return ""
    s = raw.replace("\r\n", " ").replace("\n", " · ").replace("\r", " ")
    s = _CTRL_RE.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ·")
    return s[:limit]


def parse_param_sfo(data: bytes) -> dict[str, Any]:
    """Parse Sony PARAM.SFO binary metadata (PS3/PS4/PSP). Never raises on corrupt input."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 20 or len(data) > _MAX_SFO_BYTES:
        return {}
    if data[:4] != b"\x00PSF":
        return {}
    try:
        _version, key_table_start, data_table_start, entry_count = struct.unpack_from("<IIII", data, 4)
    except struct.error:
        return {}
    if entry_count == 0 or entry_count > _MAX_SFO_ENTRIES:
        return {}
    n = len(data)
    if key_table_start >= n or data_table_start > n:
        return {}
    if 20 + entry_count * 16 > n:
        return {}

    out: dict[str, Any] = {}
    for i in range(entry_count):
        off = 20 + i * 16
        k_off, d_fmt, d_len, d_max, d_off = struct.unpack_from("<HHIII", data, off)
        k_pos = key_table_start + k_off
        if k_pos >= n:
            continue
        k_end = data.find(b"\x00", k_pos)
        if k_end == -1 or k_end - k_pos > 128:
            continue
        key = bytes(data[k_pos:k_end]).decode("ascii", errors="ignore").strip()
        if not key:
            continue
        v_pos = data_table_start + d_off
        span = min(d_len, d_max) if d_len > 0 else d_max
        if v_pos > n or v_pos + span > n:
            continue
        raw_val = bytes(data[v_pos:v_pos + span])
        if d_fmt in (0x0204, 0x0004):  # UTF-8 string (NUL-terminated or fixed)
            text = raw_val.split(b"\x00", 1)[0].decode("utf-8", errors="replace")
            out[key] = _clean_text(text)
        elif d_fmt == 0x0404 and len(raw_val) >= 4:  # uint32 LE
            out[key] = struct.unpack_from("<I", raw_val, 0)[0]
    return out


def _home_dir() -> Path:
    try:
        from ddsaves._common import deck_home
        return deck_home()
    except Exception:
        return Path.home()


def load_custom_emu_roots(data_dir: Optional[Path | str], *, raise_on_io_error: bool = False) -> list[Path]:
    """Read optional user-configured custom emulator save folders from DATA/custom_emu_roots.json."""
    if data_dir is None:
        return []
    with _CUSTOM_ROOTS_LOCK:
        root = Path(data_dir)
        cfg = root / "custom_emu_roots.json"
        if _is_unsafe_path(cfg, root):
            if raise_on_io_error:
                raise ValueError("Unsafe config path")
            return []
        raw_bytes: Optional[bytes] = None
        last_err: Optional[OSError] = None
        for attempt in range(5):
            try:
                raw_bytes = bounded_read_bytes(cfg, max_bytes=_MAX_CUSTOM_ROOTS_BYTES)
                last_err = None
                break
            except FileNotFoundError:
                return []
            except PermissionError as exc:
                last_err = exc
                time.sleep(0.01 * (attempt + 1))
            except OSError:
                if raise_on_io_error:
                    raise
                return []
            except ValueError:
                if raise_on_io_error:
                    raise
                return []
        if last_err is not None:
            if raise_on_io_error:
                raise last_err
            return []
        if raw_bytes is None:
            return []
        if not raw_bytes.strip():
            if raise_on_io_error:
                raise ValueError("Malformed empty custom roots store")
            return []
        try:
            raw = json.loads(raw_bytes.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            if raise_on_io_error:
                raise
            return []
        entries = raw.get("roots") if isinstance(raw, dict) else raw
        if not isinstance(entries, list):
            if raise_on_io_error:
                raise ValueError("Expected JSON list in custom_emu_roots.json")
            return []
        out: list[Path] = []
        seen: set[str] = set()
        for item in entries[:_MAX_CUSTOM_ROOTS]:
            cand_str = ""
            if isinstance(item, str) and item.strip() and "\x00" not in item:
                cand_str = item.strip()
            elif isinstance(item, dict) and isinstance(item.get("path"), str) and item["path"].strip() and "\x00" not in item["path"]:
                cand_str = item["path"].strip()
            if not cand_str:
                continue
            p = Path(cand_str)
            if _is_forbidden_custom_root(p):
                continue
            key = _path_key(p)
            if key not in seen:
                seen.add(key)
                out.append(p)
        return out


def save_custom_emu_roots(data_dir: Path | str, roots: Any, *, append: bool = False) -> dict[str, Any]:
    """Validate and atomically persist user-configured custom emulator save roots."""
    if not isinstance(roots, list):
        raise ValueError("roots must be a list")
    if len(roots) > 64:
        raise ValueError("Custom root limit reached")
    root = Path(data_dir)
    if _is_unsafe_path(root):
        raise ValueError("Unsafe data directory")
    root.mkdir(parents=True, exist_ok=True)
    dest = root / "custom_emu_roots.json"
    if _is_unsafe_path(dest, root):
        raise ValueError("Unsafe config path")
    clean: list[str] = []
    seen: set[str] = set()
    for item in roots:
        if not isinstance(item, str):
            raise ValueError("Invalid path entry")
        if "\x00" in item or "\n" in item or "\r" in item or len(item) > 400:
            raise ValueError("Invalid path entry")
        s = _CTRL_RE.sub("", item).strip()
        if not s:
            continue
        p = Path(s)
        if ".." in p.parts or not p.is_absolute() or _is_unsafe_path(p) or not p.is_dir():
            raise ValueError("Path must be an existing absolute non-symlink directory")
        if _is_forbidden_custom_root(p):
            raise ValueError("System or root directories are not allowed")
        key = _path_key(p)
        if key not in seen:
            seen.add(key)
            clean.append(str(p))
    if len(clean) > _MAX_CUSTOM_ROOTS:
        raise ValueError("Custom root limit reached")
    with _CUSTOM_ROOTS_LOCK:
        final = list(clean)
        if append:
            existing = [
                str(p)
                for p in load_custom_emu_roots(root, raise_on_io_error=True)
                if not _is_unsafe_path(p) and p.is_dir()
            ]
            merged: list[str] = []
            mseen: set[str] = set()
            for entry in existing:
                ek = _path_key(entry)
                if ek not in mseen and len(merged) < _MAX_CUSTOM_ROOTS:
                    mseen.add(ek)
                    merged.append(entry)
            for entry in clean:
                ek = _path_key(entry)
                if ek in mseen:
                    continue
                if len(merged) >= _MAX_CUSTOM_ROOTS:
                    raise ValueError("Custom root limit reached")
                mseen.add(ek)
                merged.append(entry)
            final = merged
        payload = json.dumps({"roots": final}, ensure_ascii=False, indent=2).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(prefix=".custom_emu_roots.", suffix=".tmp", dir=str(root))
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            last_err: Optional[OSError] = None
            for attempt in range(5):
                try:
                    os.replace(str(tmp), str(dest))
                    last_err = None
                    break
                except PermissionError as exc:
                    last_err = exc
                    time.sleep(0.015 * (attempt + 1))
            if last_err is not None:
                raise last_err
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
    return {"ok": True, "count": len(final), "names": [safe_root_label(x) for x in final]}


def _emu_save_roots(
    emulator: str,
    roots_override: Optional[dict[str, list[Path]]] = None,
    *,
    data_dir: Optional[Path | str] = None,
) -> list[Path]:
    if roots_override and emulator in roots_override:
        out_ov: list[Path] = []
        seen_ov: set[str] = set()
        for p in roots_override[emulator]:
            po = Path(p)
            key = _path_key(po)
            if key not in seen_ov:
                seen_ov.add(key)
                out_ov.append(po)
        return out_ov
    env_key = f"CONTINUE_EMU_{emulator.upper()}_DIR"
    explicit = os.environ.get(env_key)
    candidates: list[Path] = []
    if explicit:
        if emulator == "custom":
            for part in explicit.split(os.pathsep):
                if part.strip():
                    candidates.append(Path(part.strip()))
        else:
            candidates.append(Path(explicit))
    if emulator == "custom":
        candidates.extend(load_custom_emu_roots(data_dir))

    home = _home_dir()
    appdata = Path(os.environ.get("APPDATA", "")) if os.environ.get("APPDATA") else None
    localapp = Path(os.environ.get("LOCALAPPDATA", "")) if os.environ.get("LOCALAPPDATA") else None
    docs = home / "Documents"

    if emulator == "rpcs3":
        if sys.platform == "win32":
            if appdata:
                candidates.append(appdata / "rpcs3" / "dev_hdd0" / "home" / "00000001" / "savedata")
            if localapp:
                candidates.append(localapp / "rpcs3" / "dev_hdd0" / "home" / "00000001" / "savedata")
        candidates.extend([
            home / ".config" / "rpcs3" / "dev_hdd0" / "home" / "00000001" / "savedata",
            home / ".var" / "app" / "net.rpcs3.RPCS3" / "config" / "rpcs3" / "dev_hdd0" / "home" / "00000001" / "savedata",
            home / "Emulation" / "saves" / "rpcs3",
        ])
    elif emulator == "shadps4":
        if sys.platform == "win32" and appdata:
            candidates.append(appdata / "shadPS4" / "savedata" / "1")
            candidates.append(appdata / "shadPS4" / "user" / "savedata" / "1")
        candidates.extend([
            home / ".local" / "share" / "shadPS4" / "savedata" / "1",
            home / ".local" / "share" / "shadPS4" / "user" / "savedata" / "1",
            home / "Emulation" / "saves" / "shadps4",
        ])
    elif emulator == "ppsspp":
        if sys.platform == "win32":
            candidates.append(docs / "PPSSPP" / "PSP" / "SAVEDATA")
            if appdata:
                candidates.append(appdata / "PPSSPP" / "PSP" / "SAVEDATA")
        candidates.extend([
            home / ".config" / "ppsspp" / "PSP" / "SAVEDATA",
            home / ".var" / "app" / "org.ppsspp.PPSSPP" / "config" / "ppsspp" / "PSP" / "SAVEDATA",
            home / "Emulation" / "saves" / "ppsspp" / "saves",
        ])
    elif emulator == "pcsx2":
        if sys.platform == "win32":
            candidates.append(docs / "PCSX2" / "sstates")
            if appdata:
                candidates.append(appdata / "PCSX2" / "sstates")
        candidates.extend([
            home / ".config" / "PCSX2" / "sstates",
            home / ".var" / "app" / "net.pcsx2.PCSX2" / "config" / "PCSX2" / "sstates",
            home / "Emulation" / "saves" / "pcsx2" / "states",
        ])
    elif emulator == "dolphin":
        dolphin_subs = (
            Path("StateSaves"),
            Path("GC"),
            Path("Wii") / "title" / "00010000",
            Path("Wii") / "title" / "00010001",
            Path("Wii"),
        )
        if sys.platform == "win32":
            for base_doc in (docs, home / "OneDrive" / "Documents"):
                for sub in dolphin_subs:
                    candidates.append(base_doc / "Dolphin Emulator" / sub)
            if appdata:
                for sub in dolphin_subs:
                    candidates.append(appdata / "Dolphin Emulator" / sub)
            if localapp:
                for sub in dolphin_subs:
                    candidates.append(localapp / "Dolphin Emulator" / sub)
        for sub in dolphin_subs:
            candidates.append(home / ".local" / "share" / "dolphin-emu" / sub)
            candidates.append(home / ".var" / "app" / "org.DolphinEmu.dolphin-emu" / "data" / "dolphin-emu" / sub)
        for sub in (
            Path("states"),
            Path("GC"),
            Path("Wii") / "title" / "00010000",
            Path("Wii") / "title" / "00010001",
            Path("Wii"),
        ):
            candidates.append(home / "Emulation" / "saves" / "dolphin" / sub)
    elif emulator == "retroarch":
        if sys.platform == "win32" and appdata:
            candidates.extend([appdata / "RetroArch" / "states", appdata / "RetroArch" / "saves"])
        candidates.extend([
            home / ".config" / "retroarch" / "states",
            home / ".config" / "retroarch" / "saves",
            home / "Emulation" / "saves" / "retroarch" / "states",
            home / "Emulation" / "saves" / "retroarch" / "saves",
        ])

    out: list[Path] = []
    seen: set[str] = set()
    for p in candidates:
        key = _path_key(p)
        if key not in seen and not _is_unsafe_path(p) and p.is_dir():
            seen.add(key)
            out.append(p)
    return out


def _match_rank(folder_name: str, sfo_title: str, title_id: Optional[str], display_name: str) -> int:
    if title_id_matches(folder_name, title_id):
        return 3
    return max(
        title_match_rank(sfo_title, display_name),
        title_match_rank(folder_name, display_name),
    )


def _matches_game(folder_name: str, sfo_title: str, title_id: Optional[str], display_name: str) -> bool:
    return _match_rank(folder_name, sfo_title, title_id, display_name) > 0


def _read_sfo_emulator(
    emulator: str,
    roots: list[Path],
    title_id: Optional[str],
    display_name: str,
) -> Optional[dict[str, Any]]:
    matched: list[tuple[int, float, dict[str, Any]]] = []
    seen_sfo: set[str] = set()
    for root in roots:
        if _is_unsafe_path(root) or not root.is_dir():
            continue
        try:
            entries = sorted(root.iterdir(), key=lambda p: p.name)[:_MAX_DIR_SCAN]
        except OSError:
            continue
        for entry in entries:
            if _is_unsafe_path(entry, root) or not entry.is_dir():
                continue
            # Support direct <slot>/PARAM.SFO (RPCS3/PPSSPP) and nested <CUSA>/<slot>/sce_sys/param.sfo (shadPS4)
            sfo_candidates: list[tuple[Path, str]] = []
            for name in ("PARAM.SFO", "param.sfo"):
                direct = entry / name
                if not _is_unsafe_path(direct, root) and direct.is_file():
                    sfo_candidates.append((direct, entry.name))
            if not sfo_candidates and emulator == "shadps4":
                try:
                    sub_entries = sorted(entry.iterdir(), key=lambda p: p.name)[:64]
                except OSError:
                    sub_entries = []
                for sub in sub_entries:
                    if _is_unsafe_path(sub, root) or not sub.is_dir():
                        continue
                    for rel in (Path("sce_sys/param.sfo"), Path("sce_sys/PARAM.SFO"), Path("param.sfo"), Path("PARAM.SFO")):
                        cand = sub / rel
                        if not _is_unsafe_path(cand, root) and cand.is_file():
                            sfo_candidates.append((cand, entry.name))
                            break

            for sfo_path, folder_key in sfo_candidates:
                fkey = _path_key(sfo_path)
                if fkey in seen_sfo:
                    continue
                seen_sfo.add(fkey)
                try:
                    raw = bounded_read_bytes(sfo_path, max_bytes=_MAX_SFO_BYTES)
                    mtime = sfo_path.stat().st_mtime
                except (OSError, ValueError):
                    continue
                sfo = parse_param_sfo(raw)
                if not sfo:
                    continue
                sfo_title = str(sfo.get("TITLE") or sfo.get("SAVEDATA_TITLE") or "")
                rank = _match_rank(folder_key, sfo_title, title_id, display_name)
                if rank <= 0:
                    continue
                matched.append((rank, mtime, sfo))

    if not matched:
        return None
    best_rank = max(r for r, _, _ in matched)
    top_matches = [(mt, sfo) for r, mt, sfo in matched if r == best_rank]
    matched_slots = len(top_matches)
    mtime, sfo = max(top_matches, key=lambda item: item[0])
    sub_title = _clean_text(sfo.get("SUB_TITLE") or sfo.get("SAVEDATA_TITLE") or "")
    detail = _clean_text(sfo.get("DETAIL") or "")
    game_title = _clean_text(sfo.get("TITLE") or "")
    place = sub_title or game_title
    emu_label = _emu_display_name(emulator)
    facts: list[dict[str, Any]] = [
        {"id": "emulator", "label": t("emu_platform_label"), "value": emu_label},
    ]
    if matched_slots > 0:
        facts.append({"id": "save_slots", "label": t("emu_save_slots_label"), "value": str(matched_slots)})
    if detail and detail != place:
        facts.append({"id": "save_detail", "label": t("emu_save_detail_label"), "value": detail[:120]})
    return {
        "save": {
            "place": place,
            "observed_at": float(mtime),
            "progress": {"emulator": emulator, "slot_count": matched_slots},
            "unproven": [],
        },
        "facts": facts,
        "sub": emu_label,
        "detail": t("saved_on", date=date_text(mtime)),
        "shot": None,
    }


_WII_SYSTEM_EXTS = frozenset({".tmd", ".tik", ".app", ".cert"})
_ROM_OR_ARCHIVE_EXTS = frozenset({
    ".iso", ".chd", ".rvz", ".cso", ".cue", ".bin", ".gcm", ".wbfs", ".wad", ".3ds", ".cia", ".pbp",
    ".sfc", ".smc", ".nes", ".gba", ".gbc", ".gb", ".nds", ".n64", ".z64", ".v64", ".md", ".gen",
    ".sms", ".pce", ".img", ".mdf", ".nrg", ".tar", ".zip", ".7z", ".rar", ".gz", ".xz", ".bz2",
})
_NON_SAVE_DIR_EXTS = frozenset({
    ".iso", ".chd", ".rvz", ".cso", ".cue", ".gcm", ".wbfs", ".wad", ".3ds", ".cia", ".pbp",
    ".sfc", ".smc", ".nes", ".gba", ".gbc", ".gb", ".nds", ".n64", ".z64", ".v64", ".md", ".gen",
    ".sms", ".pce", ".img", ".mdf", ".nrg",
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico", ".svg", ".dds", ".tga",
    ".ini", ".cfg", ".conf", ".txt", ".log", ".nfo", ".rtf", ".pdf", ".html", ".htm", ".url",
    ".mp3", ".mp4", ".mkv", ".avi", ".webm", ".wav", ".ogg", ".flac", ".m4a",
    ".zip", ".7z", ".rar", ".tar", ".gz", ".xz", ".bz2", ".exe", ".dll", ".so", ".sh", ".bat",
})
_SAVE_FILE_EXTS = frozenset({
    ".srm", ".sav", ".save", ".sram", ".rtc", ".mcr", ".mcd", ".gci",
    ".ps2", ".p2s", ".vmc", ".vmp", ".eep", ".fla", ".sra", ".dsv",
    ".raw", ".ram", ".nv", ".brm", ".mem", ".fs", ".mpk", ".bup",
    ".sgm", ".zst", ".frz", ".oops", ".autosave", ".bsv",
})
_SAVE_FILE_EXT_RE = re.compile(
    r"\.(?:state\d*|s\d{1,2}|st\d{1,2}|ss\d{1,2}|zs\d|fc\d|sav\d)\Z",
    re.IGNORECASE,
)
_SAVE_SECONDARY_EXT_RE = re.compile(
    r"\.(?:state\d*|sav\d?|save|srm|sram|rtc|mcr|mcd|gci|ps2|p2s|vmc|vmp|eep|fla|sra|dsv|raw|s\d{1,2}|st\d{1,2}|ss\d{1,2}|sgm|zst)\Z",
    re.IGNORECASE,
)


def _is_save_file_candidate(entry: Path) -> bool:
    """Allow only save/savestate files (exclude thumbnails like .state.png, ROMs, and .iso.zst images)."""
    ext = entry.suffix.lower()
    if not ext:
        return False
    if ext == ".zst":
        return Path(entry.stem).suffix.lower() not in _ROM_OR_ARCHIVE_EXTS
    if ext in _SAVE_FILE_EXTS or _SAVE_FILE_EXT_RE.fullmatch(ext):
        return True
    if ext in (".auto", ".bak"):
        stem_path = Path(entry.stem)
        if stem_path.suffix.lower() == ".zst" and Path(stem_path.stem).suffix.lower() in _ROM_OR_ARCHIVE_EXTS:
            return False
        return bool(_SAVE_SECONDARY_EXT_RE.search(entry.stem))
    return False


def _is_title_dir_non_save(sub: Path) -> bool:
    """Reject ROM images, artwork, configs, media, and compressed disk images inside TitleID folders."""
    ext = sub.suffix.lower()
    if ext in _NON_SAVE_DIR_EXTS:
        return True
    if ext == ".zst" and Path(sub.stem).suffix.lower() in _ROM_OR_ARCHIVE_EXTS:
        return True
    if ext in (".auto", ".bak"):
        stem_path = Path(sub.stem)
        if stem_path.suffix.lower() == ".zst" and Path(stem_path.stem).suffix.lower() in _ROM_OR_ARCHIVE_EXTS:
            return True
        if stem_path.suffix.lower() in _NON_SAVE_DIR_EXTS:
            return True
    return False


def _is_wii_nand_title_dir(emulator: str, entry: Path) -> bool:
    if emulator != "dolphin":
        return False
    parts_low = [p.lower() for p in entry.parts]
    if len(parts_low) >= 2 and parts_low[-2] in ("00010000", "00010001", "00010004"):
        return True
    if len(parts_low) >= 3 and parts_low[-3] == "title" and re.fullmatch(r"[0-9a-f]{8}", parts_low[-2]):
        return True
    return False


def _read_timestamp_emulator(
    emulator: str,
    roots: list[Path],
    title_id: Optional[str],
    display_name: str,
) -> Optional[dict[str, Any]]:
    """Bounded timestamp & slot-count reader for PCSX2 / Dolphin / RetroArch / Custom."""
    matches: list[tuple[int, float]] = []
    seen_files: set[str] = set()

    for root in roots:
        if _is_unsafe_path(root) or not root.is_dir():
            continue
        queue: deque[tuple[Path, int]] = deque([(root, 0)])
        scanned = 0
        while queue and scanned < _MAX_DIR_SCAN:
            cur, depth = queue.popleft()
            if depth > 4:
                continue
            try:
                entries = sorted(cur.iterdir(), key=lambda p: p.name)[:_MAX_DIR_SCAN]
            except OSError:
                continue
            for entry in entries:
                scanned += 1
                if scanned > _MAX_DIR_SCAN:
                    break
                if _is_unsafe_path(entry, root):
                    continue
                if entry.is_dir():
                    if title_id_matches(entry.name, title_id, is_file=False):
                        if _is_wii_nand_title_dir(emulator, entry):
                            wii_data = entry / "data"
                            if _is_unsafe_path(wii_data, root) or not wii_data.is_dir():
                                continue
                            sub_queue: deque[tuple[Path, int]] = deque([(wii_data, 0)])
                        else:
                            sub_queue = deque([(entry, 0)])
                        sub_seen = 0
                        while sub_queue and sub_seen < 64:
                            scur, sdepth = sub_queue.popleft()
                            if sdepth > 3:
                                continue
                            try:
                                children = sorted(scur.iterdir(), key=lambda p: p.name)[:64]
                            except OSError:
                                continue
                            for sub in children:
                                sub_seen += 1
                                if sub_seen > 64:
                                    break
                                if _is_unsafe_path(sub, root):
                                    continue
                                if sub.is_dir():
                                    if emulator == "dolphin" and sub.name.lower() == "content":
                                        continue
                                    sub_queue.append((sub, sdepth + 1))
                                elif sub.is_file():
                                    if emulator == "dolphin" and sub.suffix.lower() in _WII_SYSTEM_EXTS:
                                        continue
                                    if _is_title_dir_non_save(sub):
                                        continue
                                    fkey = _path_key(sub)
                                    if fkey in seen_files:
                                        continue
                                    try:
                                        st = sub.stat()
                                    except OSError:
                                        continue
                                    seen_files.add(fkey)
                                    matches.append((3, st.st_mtime))
                    else:
                        queue.append((entry, depth + 1))
                elif entry.is_file():
                    if not _is_save_file_candidate(entry):
                        continue
                    rank = 0
                    if title_id_matches(entry.name, title_id, is_file=True):
                        rank = 3
                    else:
                        stem = (
                            _SAVE_SECONDARY_EXT_RE.sub("", entry.stem)
                            if entry.suffix.lower() in (".auto", ".bak")
                            else entry.stem
                        )
                        rank = title_match_rank(stem, display_name)
                    if rank > 0:
                        fkey = _path_key(entry)
                        if fkey in seen_files:
                            continue
                        try:
                            st = entry.stat()
                        except OSError:
                            continue
                        seen_files.add(fkey)
                        matches.append((rank, st.st_mtime))

    if not matches:
        return None
    best_rank = max(r for r, _ in matches)
    top_mtimes = [mt for r, mt in matches if r == best_rank]
    slot_count = len(top_mtimes)
    best_mtime = max(top_mtimes)
    emu_label = _emu_display_name(emulator)
    facts: list[dict[str, Any]] = [
        {"id": "emulator", "label": t("emu_platform_label"), "value": emu_label},
        {"id": "save_slots", "label": t("emu_save_slots_label"), "value": str(slot_count)},
    ]
    return {
        "save": {
            "place": "",
            "observed_at": float(best_mtime),
            "progress": {"emulator": emulator, "slot_count": slot_count},
            "unproven": [],
        },
        "facts": facts,
        "sub": emu_label,
        "detail": t("saved_on", date=date_text(best_mtime)),
        "shot": None,
    }


def read_emulator_save(
    emulator: str,
    title_id: Optional[str] = None,
    display_name: str = "",
    *,
    roots_override: Optional[dict[str, list[Path]]] = None,
    data_dir: Optional[Path | str] = None,
) -> Optional[dict[str, Any]]:
    """Read local save metadata for a detected emulator shortcut. Never raises."""
    if not emulator or not isinstance(emulator, str):
        return None
    emu = emulator.strip().lower()
    try:
        roots = _emu_save_roots(emu, roots_override=roots_override, data_dir=data_dir)
        if not roots:
            return None
        if emu in ("rpcs3", "shadps4", "ppsspp"):
            return _read_sfo_emulator(emu, roots, title_id, display_name)
        return _read_timestamp_emulator(emu, roots, title_id, display_name)
    except Exception:
        return None
