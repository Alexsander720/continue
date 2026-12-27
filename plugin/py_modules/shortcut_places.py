"""Where a game that was added to Steam by hand keeps its files.

The saves of a Steam game are in the Proton prefix of its appid, or in its folder under steamapps/common. A copy from
Epic, GOG, Heroic or Lutris has a prefix and a folder of its own. They are found through the shortcut itself and the
launcher's own settings; everything is only read. The paths stay inside the backend: no card, log or report has them.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from itertools import islice
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, unquote, urlsplit

import non_steam_resolver
from ddsaves import _common
from ddsaves._engines import bounded_read_bytes

MAX_SETTINGS = 8 * 1024 * 1024
_APP = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}")
_NOT_A_PLAYER = {"public", "default", "all users", "default user"}
Found = Tuple[Optional[Path], Optional[Path]]   # the prefix and the game's own folder


def _assigned(name: str, text: str) -> Optional[str]:
    """The value of NAME=… in the launch options."""
    match = re.search(r"(?:^|\s)" + name + r"=(?:\"([^\"]+)\"|'([^']+)'|(\S+))", text)
    return next((value for value in match.groups() if value), None) if match else None


def _path(value: Any, home: Path) -> Optional[Path]:
    """An absolute path from a settings file. Steam itself is often reached through the ~/.steam/steam link,
    so links are resolved here, once; below this point the readers accept none."""
    if not isinstance(value, str) or not 0 < len(value) <= 4096 or "\x00" in value:
        return None
    path = Path(re.sub(r"^(?:~|\$HOME|\$\{HOME\})(?=/|\\|$)", lambda _: str(home), value))
    try:
        return path.resolve() if path.is_absolute() else None
    except (OSError, RuntimeError):
        return None


def _json(path: Path) -> Any:
    try:
        return json.loads(bounded_read_bytes(path, max_bytes=MAX_SETTINGS).decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None


def _heroic(url: str, home: Path) -> Found:
    """heroic://launch?appName=…&runner=…, before 2.15 heroic://launch/<runner>/<appName>."""
    parts = urlsplit(url)
    app = (parse_qs(parts.query).get("appName") or [unquote(parts.path.rsplit("/", 1)[-1])])[0]
    if not _APP.fullmatch(app):
        return None, None
    bases = [home / ".config/heroic", home / ".var/app/com.heroicgameslauncher.hgl/config/heroic"]
    if os.name == "nt" and os.environ.get("APPDATA"):
        bases.insert(0, Path(os.environ["APPDATA"]) / "heroic")
    for base in bases:
        if not base.is_dir():
            continue
        folder = None
        epic = _json(base / "legendaryConfig/legendary/installed.json")
        if isinstance(epic, dict) and isinstance(epic.get(app), dict):
            folder = epic[app].get("install_path")
        gog = _json(base / "gog_store/installed.json")
        for row in (gog.get("installed") if isinstance(gog, dict) else None) or []:
            if isinstance(row, dict) and row.get("appName") == app:
                folder = folder or row.get("install_path")
        game = _json(base / "GamesConfig" / f"{app}.json")
        game = game.get(app) if isinstance(game, dict) else None
        if folder is None and not isinstance(game, dict):
            continue   # the other Heroic, native or Flatpak, has this game
        prefix = game.get("winePrefix") if isinstance(game, dict) else None
        if not prefix:   # a game that follows the defaults does not repeat them
            defaults = _json(base / "config.json")
            defaults = defaults.get("defaultSettings") if isinstance(defaults, dict) else None
            prefix = (defaults or {}).get("winePrefix") or str(home / "Games/Heroic/Prefixes/shared")
        return _path(prefix, home), _path(folder, home)
    return None, None


def _yaml_value(text: str, section: str, key: str) -> Optional[str]:
    """One plain value from `section:` of a Lutris game file; the rest of YAML is not needed here."""
    block = re.search(rf"(?m)^{section}:[ \t]*\n((?:[ \t]+.*\n?|\n)*)", text)
    match = re.search(rf"(?m)^[ \t]+{key}:[ \t]+(.+?)[ \t]*$", block.group(1)) if block else None
    if not match:
        return None
    value = match.group(1)
    return value[1:-1].replace("''", "'") if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"" else value


def _lutris(game_id: str, home: Path) -> Found:
    flatpak = home / ".var/app/net.lutris.Lutris"
    for data, config in ((home / ".local/share/lutris", home / ".config/lutris"),
                         (flatpak / "data/lutris", flatpak / "config/lutris")):
        database = data / "pga.db"
        if not database.is_file():
            continue
        try:
            connection = sqlite3.connect(f"file:{quote(database.as_posix())}?mode=ro&immutable=1", uri=True, timeout=1)
            try:
                row = connection.execute("SELECT configpath, directory FROM games WHERE id = ?", (int(game_id),)).fetchone()
            finally:
                connection.close()
        except sqlite3.Error:
            continue
        if not row or not _APP.fullmatch(str(row[0] or "")):
            continue
        for folder in (config, data):
            try:
                text = bounded_read_bytes(folder / "games" / f"{row[0]}.yml", max_bytes=MAX_SETTINGS).decode("utf-8").replace("\r", "")
            except (OSError, ValueError):
                continue
            exe = _yaml_value(text, "game", "exe") or ""
            prefix = _yaml_value(text, "game", "prefix")
            if exe and not Path(exe).is_absolute():   # then it is counted from the prefix or the game's folder
                exe = f"{prefix or row[1] or ''}/{exe}"
            if not prefix and "/drive_c/" in exe:   # Lutris also takes the prefix the game stands in
                prefix = exe.split("/drive_c/", 1)[0]
            return _path(prefix, home), _path(os.path.dirname(exe), home) or _path(row[1], home)
    return None, None


def _exe_folder(exe: str, home: Path) -> Optional[Path]:
    """The folder of the program the shortcut starts, unless it says nothing about the game."""
    exe = exe.strip()
    match = re.match(r'"([^"]+)"', exe)
    path = _path(match.group(1) if match else exe, home)
    if path is None or not path.is_file():
        return None
    folder = path.parent
    parts = [part.lower() for part in folder.parts]
    if any(pair == ("steamapps", "common") for pair in zip(parts, parts[1:])):
        return None   # the Steam copy of the game, started another way
    if os.name != "nt" and parts[1:2] and parts[1] in ("usr", "bin", "sbin", "opt", "app", "etc", "var", "nix") \
            and parts[1:3] != ["var", "home"] and parts[1:3] != ["var", "mnt"]:
        return None   # a launcher or a script interpreter
    return None if len(parts) < 3 or folder == home or folder in home.parents else folder


def _player_folders(prefix: Optional[Path]) -> List[Path]:
    """The Windows user folders of a Proton prefix (pfx/drive_c) or of a plain Wine one (drive_c)."""
    if prefix is None:
        return []
    for root in (prefix / "pfx", prefix):   # umu makes pfx a link to the prefix itself: then the second is the real one
        users = root / "drive_c/users"
        try:
            if _common.is_unsafe_path(users) or not users.is_dir():
                continue
            found = [p for p in sorted(islice(users.iterdir(), 64))
                     if p.name.lower() not in _NOT_A_PLAYER and not _common.is_unsafe_path(p) and p.is_dir()]
        except OSError:
            continue
        found.sort(key=lambda p: p.name != "steamuser")
        if found:
            return found[:4]
    return []


def find(appid: int, userdata_dirs: Optional[List[Path]] = None) -> Optional[Dict[str, List[str]]]:
    """{"users": Windows user folders of the copy's own prefix, "folders": its own folder}, or None for neither."""
    try:
        entry = next((e for e in non_steam_resolver.list_shortcuts(userdata_dirs)
                      if appid in (e["appid"], e["computed_appid"])), None)
        if entry is None:
            return None
        home = _common.deck_home()
        options, exe = entry["launch_options"], entry["exe"]
        launch = f"{exe} {options}"
        folder = None
        prefixes = [_path(_assigned("STEAM_COMPAT_DATA_PATH", options), home), _path(_assigned("WINEPREFIX", options), home)]
        if url := re.search(r"heroic://launch[^\s\"']*", launch):
            prefix, folder = _heroic(url.group(0), home)
            prefixes.append(prefix)
        elif game := re.search(r"lutris:rungameid/([0-9]{1,9})\b", launch):
            prefix, folder = _lutris(game.group(1), home)
            prefixes.append(prefix)
        else:
            folder = _exe_folder(exe, home)
        explicit_prefix = any(p is not None for p in prefixes)
        if not explicit_prefix:
            prefixes += [_path(str(lib / "steamapps/compatdata" / str(appid)), home) for lib in _common.steam_libraries()]
        users = next((found for found in map(_player_folders, prefixes) if found), [])
        folders = [folder] if folder is not None and folder.is_dir() else []
        if not users and not folders and not explicit_prefix:
            return None
        return {"users": [str(p) for p in users], "folders": [str(p) for p in folders]}
    except (OSError, ValueError, KeyError, TypeError):
        return None
