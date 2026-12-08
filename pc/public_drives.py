"""Drive letters for the desktop Steam library drive filter (Windows).

Steam games: the frontend already knows their install folder (installFolderStore), so nothing is needed here.
Non-Steam shortcuts: Steam has no install folder for them, so we resolve the drive from the shortcut itself:
  1. an explicit game file path in the launch options (emulator ``-g "E:\\Games\\x.nsp"``);
  2. for script/launcher wrappers (pythonw, cmd, powershell, AutoHotkey...) a game-looking icon path, then the first
     game path mentioned in the first 8 KB of the wrapper script, then StartDir;
  3. otherwise the executable's own drive.
Plus label / free / total space for every drive that holds a Steam library or a resolved shortcut.

Read-only, bounded, never raises: a broken shortcuts.vdf or a missing drive just yields fewer entries.
"""
from __future__ import annotations

import os
import ntpath
import re
import shutil
import stat
import sys
from pathlib import Path
from typing import Any, Iterable, Optional

WRAPPER_EXES = frozenset({
    "python.exe", "pythonw.exe", "py.exe", "pyw.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
    "wscript.exe", "cscript.exe", "autohotkey.exe", "autohotkeyu64.exe", "autohotkey64.exe", "autohotkey32.exe",
})
GAME_FILE_EXTS = (
    ".nsp", ".nsz", ".xci", ".iso", ".chd", ".rvz", ".wbfs", ".gcm", ".bin", ".cue", ".cso",
    ".gba", ".nds", ".3ds", ".cia", ".wad", ".exe", ".bat", ".lnk",
)
SCRIPT_EXTS = (".py", ".pyw", ".ps1", ".bat", ".cmd", ".ahk")
DRIVE_PATH_RE = re.compile(r'([A-Za-z]:)[\\/]([^"\'\r\n<>|*?;]{1,220})')
GAME_HINT_RE = re.compile(
    r'(?:^|[\\/])(?:games|steamlibrary|emulators|roms|switch|pcsx2|rpcs3|dolphin|yuzu|ryujinx|xboxgames|gog|gog games|'
    r'epic games|ea games|ubisoft|heroic|lutris)(?:[\\/]|$)', re.I)
NOT_GAME_RE = re.compile(r'[\\/](?:windows|appdata|programdata)[\\/]', re.I)
SCRIPT_HEAD_BYTES = 8192
SCRIPT_MAX_BYTES = 1024 * 1024
MAX_DRIVES = 26


def norm_drive(path: Any) -> Optional[str]:
    s = str(path or "").strip().strip('"').strip("'")
    if len(s) >= 2 and s[1] == ":" and s[0].isascii() and s[0].isalpha():
        return s[0].upper() + ":"
    return None


def _game_paths(text: str) -> Iterable[tuple[str, str]]:
    # Quotes delimit paths with spaces. Bare paths end at whitespace, so a
    # preceding config/log path cannot swallow a later game argument's drive.
    for double, single, bare in re.findall(r'"([^"\r\n]*)"|\'([^\'\r\n]*)\'|([^"\'\s]+)', text or ""):
        for drv, rest in DRIVE_PATH_RE.findall(double or single or bare):
            full = (drv + "\\" + rest).rstrip(" .;,)")
            yield drv.upper(), full


def _looks_like_game(full: str) -> bool:
    if NOT_GAME_RE.search(full):
        return False
    low = full.lower()
    return bool(GAME_HINT_RE.search(full)) or low.endswith(GAME_FILE_EXTS)


def _safe_script_head(path: Path) -> str:
    """First 8 KB of a small regular file, or '' (no links, no huge files, no devices)."""
    try:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode) or st.st_size > SCRIPT_MAX_BYTES:
            return ""
        # Name-surrogate reparse points (symlinks, junctions) are refused; OneDrive placeholders stay readable.
        if getattr(st, "st_reparse_tag", 0) & 0x20000000:
            return ""
        with open(path, "rb") as fh:
            return fh.read(SCRIPT_HEAD_BYTES).decode("utf-8", errors="ignore")
    except (OSError, ValueError):
        return ""


def _wrapper_scripts(opts: str, startdir: str) -> list[Path]:
    found = [Path(full) for _drv, full in _game_paths(opts) if full.lower().endswith(SCRIPT_EXTS)]
    if not found and startdir:
        base = Path(startdir.strip().strip('"'))
        for quoted, bare in re.findall(r'"([^"]+)"|(\S+)', opts or ""):
            token = quoted or bare
            if token.lower().endswith(SCRIPT_EXTS) and not norm_drive(token):
                found.append(base / token)
    return found[:4]


def resolve_shortcut_drive(shortcut: dict[str, Any]) -> Optional[str]:
    exe = ntpath.expandvars(str(shortcut.get("exe") or "")).strip().strip('"')
    opts = ntpath.expandvars(str(shortcut.get("launch_options") or ""))
    startdir = ntpath.expandvars(str(shortcut.get("startdir") or "")).strip().strip('"')
    icon = ntpath.expandvars(str(shortcut.get("icon") or "")).strip().strip('"')
    exe_drive, dir_drive = norm_drive(exe), norm_drive(startdir)

    for drv, full in _game_paths(opts):
        low = full.lower()
        if low.endswith(GAME_FILE_EXTS) and not low.endswith(SCRIPT_EXTS) and not NOT_GAME_RE.search(full):
            return drv

    if os.path.basename(exe.replace("/", "\\").split("\\")[-1]).lower() in WRAPPER_EXES:
        if icon and "\\userdata\\" not in icon.lower() and _looks_like_game(icon):
            drive = norm_drive(icon)
            if drive:
                return drive
        for script in _wrapper_scripts(opts, startdir):
            for drv, full in _game_paths(_safe_script_head(script)):
                if _looks_like_game(full):
                    return drv
        if dir_drive:
            return dir_drive
        for drv, full in _game_paths(opts):
            if not NOT_GAME_RE.search(full):
                return drv
    # UNC executables have no letter bucket; keep them under All even when a
    # launcher supplies an unrelated local working directory.
    return None if exe.startswith(("\\\\", "//")) else exe_drive or dir_drive


def _volume_label(drive: str) -> str:
    if sys.platform != "win32":
        return ""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(261)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(drive + "\\", buf, len(buf), None, None, None, None, 0)
        return buf.value.strip()[:64] if ok else ""
    except Exception:
        return ""


def drive_usage(drive: str) -> Optional[dict[str, Any]]:
    root = drive + "\\"
    try:
        if not os.path.isdir(root):
            return None
        usage = shutil.disk_usage(root)
    except OSError:
        return None
    return {"drive": drive, "label": _volume_label(drive), "total": int(usage.total), "free": int(usage.free)}


def library_drives(steam_root: Optional[Path]) -> set[str]:
    drives: set[str] = set()
    if not steam_root:
        return drives
    for vdf in (Path(steam_root) / "steamapps" / "libraryfolders.vdf", Path(steam_root) / "config" / "libraryfolders.vdf"):
        try:
            if vdf.stat().st_size > SCRIPT_MAX_BYTES:
                continue
            text = vdf.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for match in re.finditer(r'"path"\s+"([A-Za-z]:)', text):
            drives.add(match.group(1).upper())
    root_drive = norm_drive(str(steam_root))
    if root_drive:
        drives.add(root_drive)
    return drives


def get_drive_filter_data(steam_root: Optional[Path] = None, shortcuts: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    """{"shortcuts": {"<appid>": "E:"}, "drives": {"E:": {drive,label,total,free}}} — empty off Windows."""
    if sys.platform != "win32" and shortcuts is None:
        return {"shortcuts": {}, "drives": {}}
    if shortcuts is None:
        try:
            import non_steam_resolver
            shortcuts = non_steam_resolver.list_shortcuts()
        except Exception:
            shortcuts = []
    mapping: dict[str, str] = {}
    seen = library_drives(steam_root)
    for entry in shortcuts or []:
        try:
            appid = int(entry.get("appid") or 0) & 0xFFFFFFFF
        except (TypeError, ValueError):
            continue
        drive = resolve_shortcut_drive(entry) if appid else None
        if drive:
            mapping[str(appid)] = drive
            seen.add(drive)
    drives: dict[str, dict[str, Any]] = {}
    for drive in sorted(seen)[:MAX_DRIVES]:
        info = drive_usage(drive)
        if info:
            drives[drive] = info
    return {"shortcuts": mapping, "drives": drives}
