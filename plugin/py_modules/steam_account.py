"""Which Steam account is signed in on this device.

Several people can share a Deck or a PC, each with their own Steam account. A card shows the progress of the one who is
signed in, so whatever reads Steam's files or picks a save asks here first. Only account numbers are used, and only to
name the folders to read or to skip: the names in Steam's list are not kept, and nothing here is stored or sent.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, Optional, Set

_FIRST_STEAMID64 = 0x0110000100000000   # plus the account number, which is also the name of its folder in userdata
_MAX_BYTES = 1024 * 1024
_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])')


def _number(value) -> int:
    return int(value) if isinstance(value, str) and re.fullmatch(r"[0-9]{1,18}", value) else 0


def _logins(steam_root: Path) -> Dict[int, tuple]:
    """{account: how strongly Steam's own list of sign-ins says that this one is signed in now}."""
    path = steam_root / "config" / "loginusers.vdf"
    try:
        if path.is_symlink() or path.stat().st_size > _MAX_BYTES:
            return {}
        text = path.read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        return {}
    fields: Dict[int, Dict[str, str]] = {}
    path_keys, key = [], None
    for quoted, brace in _TOKEN.findall(text):
        if brace:
            if brace == "{":
                path_keys.append((key or "").lower())
            elif path_keys:
                path_keys.pop()
            key = None
        elif key is None:
            key = quoted
        else:
            if len(path_keys) == 2 and path_keys[0] == "users":
                fields.setdefault(_number(path_keys[1]) - _FIRST_STEAMID64, {})[key.lower()] = quoted
            key = None
    # Steam used to mark the account with MostRecent. Since December 2026 it does not, but it still notes the time of
    # every sign-in, automatic ones included, so the latest is the one that is signed in.
    return {account: (row.get("mostrecent") == "1", _number(row.get("timestamp")), row.get("autologin") == "1")
            for account, row in fields.items() if 0 < account < 2 ** 32}


def _running_account() -> int:
    """The account of the running Steam client; only Windows tells it."""
    if os.name != "nt":
        return 0
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess") as key:
            value = winreg.QueryValueEx(key, "ActiveUser")[0]
    except (ImportError, OSError):
        return 0
    return value if isinstance(value, int) else 0


def signed_in(steam_root: Path) -> Optional[int]:
    """The account whose data this Steam installation shows, or None when Steam does not say."""
    steam_root = Path(steam_root)
    logins = _logins(steam_root)
    running = _running_account()
    if running and (running in logins or (steam_root / "userdata" / str(running)).is_dir()):
        return running
    if logins:
        best = max(logins.values())
        candidates = [account for account, score in logins.items() if score == best]
        if len(candidates) == 1:
            return candidates[0]
    return None


def _known(steam_root: Path) -> Set[int]:
    known = set(_logins(steam_root))
    try:
        known.update(_number(entry.name) for entry in (steam_root / "userdata").iterdir())
    except OSError:
        pass
    return {account for account in known if 0 < account < 2 ** 32}


def uid_dirs(userdata: Path):
    """Only the active player's directory; a sole local account is a safe fallback."""
    userdata = Path(userdata)
    account = signed_in(userdata.parent)
    if account is None:
        known = _known(userdata.parent)
        if len(known) != 1:
            return
        account = next(iter(known))
    folder = userdata / str(account)
    try:
        from ddsaves._common import is_unsafe_path
        if not is_unsafe_path(folder) and folder.is_dir():
            yield folder
    except OSError:
        return


def others(steam_roots: Iterable[Path]) -> FrozenSet[str]:
    """Names of the folders that belong to the other accounts of this device, in both spellings games use.

    With ambiguous identity on a shared device every known account is excluded."""
    mine: Set[int] = set()
    known: Set[int] = set()
    for root in steam_roots:
        known |= _known(Path(root))
        account = signed_in(root)
        if account is not None:
            mine.add(account)
    if not mine and len(known) == 1:
        return frozenset()
    return frozenset(name for account in known - mine
                     for name in (str(account), str(account + _FIRST_STEAMID64)))


def tag(steam_roots: Iterable[Path]) -> str:
    """A short name for what is remembered about the signed-in player, so two players never share it.

    Empty on a device with one account. It is a digest, so the account number itself is not written anywhere."""
    mine: Optional[int] = None
    known: Set[int] = set()
    for root in steam_roots:
        known |= _known(Path(root))
        account = signed_in(root)
        if account is not None:
            mine = account if mine is None else mine
    if mine is None and len(known) > 1:
        return "identity_unknown"   # session_delta rejects this, so no shared baseline can be read or written
    if len(known) < 2:
        return ""
    return hashlib.sha256(f"continue:{mine}".encode()).hexdigest()[:12]
