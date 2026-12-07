"""Universal Save Radar, Zero-Code Auto-Reader Discovery & Read-Only Save Backup ZIP.

Works offline for ANY Steam game using Steam's own ``remotecache.vdf`` metadata and
``userdata/<uid>/<appid>/remote/`` files — pure Python stdlib only, strictly read-only
on game saves and Steam directories, with Microsoft Name Surrogate (0x20000000)
symlink/junction guards and bounded memory/file caps.

Privacy contract:
- Never returns or logs OS usernames, SteamIDs, or absolute filesystem paths.
- Never stores raw save bytes in ``DATA/save_radar.json`` — only bounded scalar
  field snapshots (max 200 fields/game, max 256 games LRU) for cross-session diffing.
- Save Backup ZIPs are strictly read-only copies written atomically to Desktop/Downloads
  with a sanitized ``backup-manifest.json`` (relative names only).
"""
from __future__ import annotations

import base64
import configparser
import hashlib
import io
import json
import os
import re
import sqlite3
import stat
import sys
import tempfile
import threading
import time
import zipfile
import zlib
from pathlib import Path
from typing import Any, Optional

import community_readers
import profile_sync
import steam_local_facts
from ddsaves import _common
from ddsaves._engines import bounded_read_bytes
from non_steam_resolver import _is_unsafe_path
from sfw import valid_appid

_MAX_VDF_BYTES = 2 * 1024 * 1024
_MAX_SAVE_BYTES = 16 * 1024 * 1024
_MAX_STORE_BYTES = 2 * 1024 * 1024
_MAX_STORE_GAMES = 256
_MAX_FIELDS_PER_GAME = 200
_MAX_FLAT_KEYS = 10_000
_MAX_DISCOVERED = 8
_MAX_BACKUP_FILES = 64
_MAX_BACKUP_TOTAL_BYTES = 64 * 1024 * 1024
_MAX_VAL_CHARS = 96
_LOCK = threading.Lock()

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
_SAFE_ID_RE = re.compile(r"[^a-z0-9_]+")
_VDF_TOK_RE = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])')

_SKIP_EXTS = frozenset({
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico", ".dds",
    ".mp4", ".webm", ".mkv", ".wav", ".ogg", ".mp3", ".log", ".tmp",
    ".bak", ".old", ".lock", ".lck", ".vdf", ".exe", ".dll", ".so",
})
_SKIP_NAMES = frozenset({
    "steam_autocloud.vdf", "remotecache.vdf", "options.ini", "options.json",
    "settings.ini", "settings.json", "config.ini", "config.json", "video.cfg",
    "graphics.ini", "graphics.json", "audio.ini", "input.ini", "keybinds.json",
    "user_settings.json", "prefs.json", "preferences.json",
})
_NOISE_KEY_RE = re.compile(
    r"(?:steam|user_?id|account|token|secret|pass|email|guid|uuid|checksum|crc|hash|"
    r"timestamp|last_?save|save_?time|date|version|build|window|width|height|screen|"
    r"resolution|fullscreen|vsync|volume|audio|music|sfx|bright|gamma|fov|mouse|"
    r"sensitiv|invert|keybind|gamepad|lang|locale|camera|pos_?[xyz]|rot_?[xyz]|quat|"
    r"slot_?(?:index|id|num)|save_?slot_?(?:index|id|num))",
    re.I,
)
_PLACE_HINTS = ("zone", "area", "region", "location", "map", "room", "scene", "world", "place", "biome", "stage")
_CHAPTER_HINTS = ("chapter", "act", "episode", "mission_name", "arc")
_OBJ_HINTS = ("quest", "objective", "mission", "task", "goal")

_KNOWN_LABELS: dict[str, tuple[str, dict[str, str]]] = {
    "level":     ("level",  {"en": "Level",     "ru": "Уровень",    "uk": "Рівень",     "de": "Stufe",       "es": "Nivel",      "pt-br": "Nível",      "zh-cn": "等级"}),
    "chapter":   ("book",   {"en": "Chapter",   "ru": "Глава",      "uk": "Розділ",     "de": "Kapitel",     "es": "Capítulo",   "pt-br": "Capítulo",   "zh-cn": "章节"}),
    "act":       ("book",   {"en": "Act",       "ru": "Акт",        "uk": "Акт",        "de": "Akt",         "es": "Acto",       "pt-br": "Ato",        "zh-cn": "幕"}),
    "day":       ("clock",  {"en": "Day",       "ru": "День",       "uk": "День",       "de": "Tag",         "es": "Día",        "pt-br": "Dia",        "zh-cn": "天数"}),
    "gold":      ("gem",    {"en": "Gold",      "ru": "Золото",     "uk": "Золото",     "de": "Gold",        "es": "Oro",        "pt-br": "Ouro",       "zh-cn": "金币"}),
    "money":     ("gem",    {"en": "Money",     "ru": "Деньги",     "uk": "Гроші",      "de": "Geld",        "es": "Dinero",     "pt-br": "Dinheiro",   "zh-cn": "金钱"}),
    "coins":     ("gem",    {"en": "Coins",     "ru": "Монеты",     "uk": "Монети",     "de": "Münzen",      "es": "Monedas",    "pt-br": "Moedas",     "zh-cn": "硬币"}),
    "souls":     ("star",   {"en": "Souls",     "ru": "Души",       "uk": "Душі",       "de": "Seelen",      "es": "Almas",      "pt-br": "Almas",      "zh-cn": "灵魂"}),
    "xp":        ("trend",  {"en": "XP",        "ru": "Опыт",       "uk": "Досвід",     "de": "EP",          "es": "EXP",        "pt-br": "EXP",        "zh-cn": "经验"}),
    "kills":     ("sword",  {"en": "Kills",     "ru": "Убийства",   "uk": "Вбивства",   "de": "Kills",       "es": "Bajas",      "pt-br": "Abates",     "zh-cn": "击杀"}),
    "deaths":    ("skull",  {"en": "Deaths",    "ru": "Смертей",    "uk": "Смертей",    "de": "Tode",        "es": "Muertes",    "pt-br": "Mortes",     "zh-cn": "死亡次数"}),
    "health":    ("heart",  {"en": "Health",    "ru": "Здоровье",   "uk": "Здоров'я",   "de": "Gesundheit",  "es": "Salud",      "pt-br": "Saúde",      "zh-cn": "生命"}),
    "hp":        ("heart",  {"en": "HP",        "ru": "Здоровье",   "uk": "Здоров'я",   "de": "LP",          "es": "PS",         "pt-br": "PV",         "zh-cn": "生命值"}),
    "score":     ("star",   {"en": "Score",     "ru": "Счёт",       "uk": "Рахунок",    "de": "Punkte",      "es": "Puntuación", "pt-br": "Pontuação",  "zh-cn": "得分"}),
    "rank":      ("badge",  {"en": "Rank",      "ru": "Ранг",       "uk": "Ранг",       "de": "Rang",        "es": "Rango",      "pt-br": "Ranque",     "zh-cn": "段位"}),
    "floor":     ("flag",   {"en": "Floor",     "ru": "Этаж",       "uk": "Поверх",     "de": "Etage",       "es": "Piso",       "pt-br": "Andar",      "zh-cn": "层数"}),
    "wave":      ("flag",   {"en": "Wave",      "ru": "Волна",      "uk": "Хвиля",      "de": "Welle",       "es": "Oleada",     "pt-br": "Onda",       "zh-cn": "波次"}),
    "stars":     ("star",   {"en": "Stars",     "ru": "Звёзды",     "uk": "Зірки",      "de": "Sterne",      "es": "Estrellas",  "pt-br": "Estrelas",   "zh-cn": "星星"}),
    "gems":      ("gem",    {"en": "Gems",      "ru": "Кристаллы",  "uk": "Кристали",   "de": "Edelsteine",  "es": "Gemas",      "pt-br": "Gemas",      "zh-cn": "宝石"}),
    "stage":     ("flag",   {"en": "Stage",     "ru": "Этап",       "uk": "Етап",       "de": "Abschnitt",   "es": "Fase",       "pt-br": "Fase",       "zh-cn": "关卡"}),
    "area":      ("flag",   {"en": "Area",      "ru": "Локация",    "uk": "Локація",    "de": "Gebiet",      "es": "Zona",       "pt-br": "Área",       "zh-cn": "区域"}),
    "location":  ("flag",   {"en": "Location",  "ru": "Локация",    "uk": "Локація",    "de": "Ort",         "es": "Ubicación",  "pt-br": "Local",      "zh-cn": "位置"}),
    "quest":     ("scroll", {"en": "Quest",     "ru": "Задание",    "uk": "Завдання",   "de": "Quest",       "es": "Misión",     "pt-br": "Missão",     "zh-cn": "任务"}),
    "mission":   ("scroll", {"en": "Mission",   "ru": "Миссия",     "uk": "Місія",      "de": "Mission",     "es": "Misión",     "pt-br": "Missão",     "zh-cn": "任务"}),
    "objective": ("target", {"en": "Objective", "ru": "Цель",       "uk": "Ціль",       "de": "Ziel",        "es": "Objetivo",   "pt-br": "Objetivo",   "zh-cn": "目标"}),
}

# Steam Cloud root id -> community_readers root token (when directly supported)
_STEAM_ROOT_TO_COMMUNITY: dict[int, str] = {
    0: "remote",
    2: "documents",
    3: "localappdata",
    4: "appdata",
    5: "saved_games",
    9: "saved_games",
    10: "linux_data",
    11: "linux_data",
}

_STEAM_ID_SEG_RE = re.compile(r"^[0-9]{7,20}$")
_NORM_NAME_RE = re.compile(r"[^a-z0-9]+")


def _mask_rel_path(rel: str, placeholder: str = "user") -> str:
    """Replace numeric SteamID64 / AccountID path segments so exports never leak user IDs."""
    parts = [placeholder if _STEAM_ID_SEG_RE.fullmatch(p) else p for p in rel.split("/") if p]
    return "/".join(parts)


def _norm_game_name(name: str) -> str:
    return _NORM_NAME_RE.sub("", str(name or "").lower())


def _steam_install_dirs(appid: str) -> list[Path]:
    """Resolve Steam GameInstall root (root=1) strictly read-only via appmanifest_<appid>.acf."""
    out: list[Path] = []
    acf_name = f"appmanifest_{appid}.acf"
    for lib in _common.steam_libraries()[:32]:
        sa = lib / "steamapps"
        acf = sa / acf_name
        if _is_unsafe_path(acf, lib) or not acf.is_file():
            continue
        try:
            raw = bounded_read_bytes(acf, max_bytes=256 * 1024).decode("utf-8", errors="replace")
        except Exception:
            continue
        m = re.search(r'"installdir"\s+"([^"\r\n]{1,256})"', raw)
        if not m:
            continue
        install_rel = _normalize_rel_path(m.group(1))
        if not install_rel:
            continue
        cand = sa / "common" / install_rel
        if not _is_unsafe_path(cand, lib) and cand.is_dir():
            out.append(cand)
    return out


def _clean_text(value: Any, limit: int = _MAX_VAL_CHARS) -> str:
    if not isinstance(value, str):
        return ""
    return _CTRL_RE.sub("", value).strip()[:limit]


def _normalize_rel_path(raw: str) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    s = raw.replace("\\", "/").strip().lstrip("/")
    if not s or len(s) > 512:
        return None
    parts = [p for p in s.split("/") if p]
    if not parts or len(parts) > 24:
        return None
    for part in parts:
        if part in (".", "..") or part.endswith((" ", ".")):
            return None
        if re.search(r'[\\:*?"<>|\x00-\x1f\x7f]', part):
            return None
        if re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", part):
            return None
    return "/".join(parts)


def _is_save_candidate_name(rel_path: str) -> bool:
    base = rel_path.rsplit("/", 1)[-1].lower()
    if not base or base in _SKIP_NAMES or base.startswith("."):
        return False
    ext = Path(base).suffix.lower()
    if ext in _SKIP_EXTS:
        return False
    return True


def _parse_vdf_dict(text: str) -> dict[str, Any]:
    """Minimal iterative Valve KeyValues parser (bounded, non-recursive)."""
    tokens: list[tuple[str, str]] = []
    for m in _VDF_TOK_RE.finditer(text):
        if m.group(1) is not None:
            raw = m.group(1).replace("\\\\", "\\").replace('\\"', '"')
            tokens.append(("str", raw))
        else:
            tokens.append(("brace", m.group(2)))
    root: dict[str, Any] = {}
    stack: list[dict[str, Any]] = [root]
    i = 0
    n = len(tokens)
    while i < n:
        kind, val = tokens[i]
        if kind == "brace":
            if val == "}" and len(stack) > 1:
                stack.pop()
            i += 1
            continue
        if i + 1 >= n:
            break
        nxt_kind, nxt_val = tokens[i + 1]
        if nxt_kind == "brace" and nxt_val == "{":
            if len(stack) < 12:
                child: dict[str, Any] = {}
                stack[-1][val] = child
                stack.append(child)
            i += 2
        elif nxt_kind == "str":
            stack[-1][val] = nxt_val
            i += 2
        else:
            i += 1
    return root


def _resolve_root_dirs(root_id: int, appid: str, uid_dir: Path) -> list[Path]:
    """Resolve candidate base directories for a Steam Cloud root ID (Windows + Linux/Proton)."""
    out: list[Path] = []
    aid_int = int(appid)
    proton_users = _common.proton_user(aid_int) if root_id in (2, 3, 4, 5, 9, 12) else []
    if root_id == 0:
        out.append(uid_dir / appid / "remote")
    elif root_id == 1:  # GameInstall (steamapps/common/<installdir>)
        out.extend(_steam_install_dirs(appid))
    elif root_id == 2:  # WinMyDocuments
        out.extend(_common.documents_dirs())
        out.extend(p / "Documents" for p in proton_users)
        out.extend(p / "My Documents" for p in proton_users)
    elif root_id == 3:  # WinAppDataLocal
        la = os.environ.get("LOCALAPPDATA", "")
        if la:
            out.append(Path(la))
        out.extend(p / "AppData" / "Local" for p in proton_users)
    elif root_id == 4:  # WinAppDataRoaming
        ap = os.environ.get("APPDATA", "")
        if ap:
            out.append(Path(ap))
        out.extend(p / "AppData" / "Roaming" for p in proton_users)
    elif root_id in (5, 9):  # WinSavedGames (9 in real Steam Cloud; 5 kept for compat)
        if sys.platform == "win32":
            out.append(Path.home() / "Saved Games")
        out.extend(p / "Saved Games" for p in proton_users)
    elif root_id in (10, 11):  # LinuxHome / LinuxXdgDataHome
        xdg = os.environ.get("XDG_DATA_HOME", "")
        if xdg:
            out.append(Path(xdg))
        home = _common.deck_home()
        if root_id == 10:
            out.append(home)
        out.append(home / ".local" / "share")
    elif root_id == 12:  # WinAppDataLocalLow
        if sys.platform == "win32":
            out.append(Path.home() / "AppData" / "LocalLow")
        out.extend(p / "AppData" / "LocalLow" for p in proton_users)
    seen: set[str] = set()
    unique: list[Path] = []
    for d in out:
        try:
            key = os.path.normcase(os.path.abspath(str(d)))
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        if not _is_unsafe_path(d) and d.is_dir():
            unique.append(d)
    return unique


def _discover_local_fallback_by_name(appid: str, game_name: str, add_cb) -> None:
    """Strictly bounded read-only local save lookup by normalized game title (non-Cloud fallback)."""
    norm_target = _norm_game_name(game_name)
    if len(norm_target) < 4:
        return
    home = _common.deck_home() if os.name != "nt" else Path.home()
    roots: list[tuple[int, Path]] = []
    for d in _common.documents_dirs()[:2]:
        roots.append((2, d / "My Games"))
        roots.append((2, d))
    if sys.platform == "win32":
        roots.append((9, home / "Saved Games"))
        la = os.environ.get("LOCALAPPDATA", "")
        ap = os.environ.get("APPDATA", "")
        if la:
            roots.append((3, Path(la)))
        if ap:
            roots.append((4, Path(ap)))
        roots.append((12, home / "AppData" / "LocalLow"))
    else:
        roots.append((11, home / ".local" / "share"))

    matched_dirs: list[tuple[int, Path, Path]] = []
    for root_id, base in roots:
        if _is_unsafe_path(base) or not base.is_dir():
            continue
        try:
            with os.scandir(base) as it:
                for idx, entry in enumerate(it):
                    if idx >= 128 or len(matched_dirs) >= 4:
                        break
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    enorm = _norm_game_name(entry.name)
                    if enorm == norm_target or (len(enorm) >= 5 and len(norm_target) >= 6 and (enorm in norm_target or norm_target in enorm)):
                        matched_dirs.append((root_id, base, Path(entry.path)))
                    elif root_id == 12 and len(matched_dirs) < 4:
                        # LocalLow commonly nests <Publisher>/<GameName>
                        try:
                            with os.scandir(entry.path) as sub_it:
                                for sidx, sub in enumerate(sub_it):
                                    if sidx >= 24 or len(matched_dirs) >= 4:
                                        break
                                    if sub.is_dir(follow_symlinks=False) and _norm_game_name(sub.name) == norm_target:
                                        matched_dirs.append((root_id, base, Path(sub.path)))
                        except OSError:
                            pass
        except OSError:
            continue

    for root_id, base, match_dir in matched_dirs:
        scanned = 0
        try:
            for root_s, dirs, files in os.walk(match_dir, followlinks=False):
                rp = Path(root_s)
                if _is_unsafe_path(rp, base):
                    dirs[:] = []
                    continue
                rel_depth = len(rp.relative_to(match_dir).parts)
                if rel_depth >= 3:
                    dirs[:] = []
                else:
                    dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("logs", "cache", "crashes", "shadercache")][:12]
                for fn in files:
                    scanned += 1
                    if scanned > 48:
                        break
                    fp = rp / fn
                    try:
                        rel_raw = fp.relative_to(base).as_posix()
                    except ValueError:
                        continue
                    rel = _normalize_rel_path(rel_raw)
                    if rel:
                        add_cb(fp, rel, root_id)
                if scanned > 48:
                    break
        except OSError:
            continue


def discover_save_files(
    appid: Any,
    *,
    extra_userdata: Optional[list] = None,
    game_name: str = "",
) -> list[dict[str, Any]]:
    """Discover local save files for any Steam AppID via remotecache.vdf + remote/ + bounded local fallback.

    Returns internal candidate descriptors sorted newest-first. Callers must NEVER expose
    ``path`` to API responses or logs.
    """
    if isinstance(appid, bool) or not valid_appid(appid):
        return []
    aid = str(int(appid))
    found: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    def _add_candidate(path: Path, rel: str, root_id: int, vdf_ts: int = 0) -> None:
        if len(found) >= _MAX_BACKUP_FILES * 2:
            return
        if not _is_save_candidate_name(rel):
            return
        try:
            norm = os.path.normcase(os.path.abspath(str(path)))
        except OSError:
            return
        if norm in seen_paths:
            return
        if _is_unsafe_path(path):
            return
        try:
            st = path.lstat()
        except OSError:
            return
        if not stat.S_ISREG(st.st_mode) or st.st_size <= 0 or st.st_size > _MAX_SAVE_BYTES:
            return
        seen_paths.add(norm)
        mtime = int(st.st_mtime) if st.st_mtime > 0 else vdf_ts
        found.append({
            "path": path,
            "rel_path": rel,
            "root_id": root_id,
            "community_root": _STEAM_ROOT_TO_COMMUNITY.get(root_id),
            "mtime": mtime,
            "size": int(st.st_size),
        })

    ud_fn = getattr(steam_local_facts, "_resolve_userdata_dirs", None)
    if callable(ud_fn):
        ud_list = ud_fn(extra_userdata)
    else:
        ud_list = [Path(p) for p in (extra_userdata or []) if p] + list(getattr(steam_local_facts, "_steam_userdata_dirs", lambda: [])())
    for ud in ud_list:
        for uid_dir in steam_local_facts._uid_dirs(ud):
            app_dir = uid_dir / aid
            if _is_unsafe_path(app_dir, ud) or not app_dir.is_dir():
                continue
            rc_path = app_dir / "remotecache.vdf"
            if not _is_unsafe_path(rc_path, app_dir) and rc_path.is_file():
                try:
                    raw = bounded_read_bytes(rc_path, max_bytes=_MAX_VDF_BYTES)
                    parsed = _parse_vdf_dict(raw.decode("utf-8", errors="replace"))
                    top = parsed.get(aid) or (next(iter(parsed.values())) if len(parsed) == 1 else {})
                    if isinstance(top, dict):
                        for rel_raw, meta in top.items():
                            if not isinstance(meta, dict):
                                continue
                            rel = _normalize_rel_path(rel_raw)
                            if not rel:
                                continue
                            try:
                                root_id = int(meta.get("root", 0))
                            except (TypeError, ValueError):
                                root_id = 0
                            try:
                                vdf_ts = int(meta.get("localtime") or meta.get("time") or 0)
                            except (TypeError, ValueError):
                                vdf_ts = 0
                            for base in _resolve_root_dirs(root_id, aid, uid_dir):
                                cand = base.joinpath(*rel.split("/"))
                                _add_candidate(cand, rel, root_id, vdf_ts)
                except Exception:
                    pass

            # Fallback: scan userdata/<uid>/<appid>/remote directly
            rem_dir = app_dir / "remote"
            if not _is_unsafe_path(rem_dir, app_dir) and rem_dir.is_dir():
                scanned = 0
                try:
                    for root_s, dirs, files in os.walk(rem_dir, followlinks=False):
                        rp = Path(root_s)
                        if _is_unsafe_path(rp, rem_dir):
                            dirs[:] = []
                            continue
                        dirs[:] = [d for d in dirs if not d.startswith(".")][:16]
                        for fn in files:
                            scanned += 1
                            if scanned > 128:
                                break
                            fp = rp / fn
                            try:
                                rel_raw = fp.relative_to(rem_dir).as_posix()
                            except ValueError:
                                continue
                            rel = _normalize_rel_path(rel_raw)
                            if rel:
                                _add_candidate(fp, rel, 0)
                        if scanned > 128:
                            break
                except OSError:
                    pass

    if not found and game_name:
        _discover_local_fallback_by_name(aid, game_name, _add_candidate)

    found.sort(key=lambda item: (item["mtime"], item["size"]), reverse=True)
    return found


def _unwrap_compressed(data: bytes) -> bytes:
    """Transparently decompress bounded gzip/zlib streams (zip-bomb safe, max _MAX_SAVE_BYTES)."""
    if data.startswith(b"\x1f\x8b"):
        try:
            dc = zlib.decompressobj(16 + zlib.MAX_WBITS)
            out = dc.decompress(data, _MAX_SAVE_BYTES + 1)
            if len(out) <= _MAX_SAVE_BYTES and not dc.unconsumed_tail and out:
                return out
        except zlib.error:
            return data
    if len(data) >= 6 and data[0] == 0x78 and data[1] in (0x01, 0x5E, 0x9C, 0xDA):
        try:
            dc = zlib.decompressobj()
            out = dc.decompress(data, _MAX_SAVE_BYTES + 1)
            if len(out) <= _MAX_SAVE_BYTES and not dc.unconsumed_tail and out:
                return out
        except zlib.error:
            return data
    return data


def _decode_text_bytes(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16", errors="replace").lstrip("\ufeff")
        except UnicodeError:
            pass
    return data.decode("utf-8-sig", errors="replace").lstrip("\ufeff")


def _try_base64_json(data: bytes) -> Optional[bytes]:
    if len(data) < 12 or len(data) > 2 * 1024 * 1024:
        return None
    stripped = data.strip()
    if not stripped.startswith((b"eyJ", b"W3s", b"eyB")):
        return None
    try:
        dec = base64.b64decode(stripped, validate=True)
    except Exception:
        return None
    if dec.lstrip().startswith((b"{", b"[")):
        return dec
    return None


def detect_save_format(path: Path, data: bytes) -> str:
    raw = _unwrap_compressed(data)
    if raw.startswith(b"GVAS"):
        return "gvas"
    if raw.startswith(b"SQLite format 3\x00"):
        return "sqlite"
    if raw.startswith(b"PK\x03\x04"):
        return "zip"
    if _try_base64_json(raw) is not None:
        return "json"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        txt = _decode_text_bytes(raw).lstrip()
        if txt.startswith(("{", "[")):
            return "json"
        if txt.startswith("<"):
            return "xml"
        if re.match(r"^\[[^\]\r\n]{1,120}\]\r?\n", txt) or re.match(r"^[A-Za-z_][A-Za-z0-9_.-]{0,48}\s*=", txt):
            return "ini"
    stripped = raw.lstrip(b"\xef\xbb\xbf \t\r\n")
    ext = path.suffix.lower()
    if stripped.startswith((b"{", b"[")) and ext != ".ini":
        return "json"
    if stripped.startswith(b"<"):
        return "xml"
    if ext in (".ini", ".cfg", ".conf") or re.match(rb"^\[[^\]\r\n]{1,120}\]\r?\n", stripped):
        return "ini"
    if ext in (".txt", ".sav", ".dat") and re.match(rb"^[A-Za-z_][A-Za-z0-9_.-]{0,48}\s*=\s*[^\r\n]{1,120}\r?\n", stripped):
        return "ini"
    if ext == ".json":
        return "json"
    if ext == ".xml":
        return "xml"
    return "binary"


def _flatten_mapping(obj: Any, prefix: str = "", out: Optional[dict[str, Any]] = None, depth: int = 0) -> dict[str, Any]:
    if out is None:
        out = {}
    if depth > 10 or len(out) >= _MAX_FLAT_KEYS:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            ks = _clean_text(str(k), 64)
            if not ks:
                continue
            key = f"{prefix}.{ks}" if prefix else ks
            if isinstance(v, (dict, list)):
                _flatten_mapping(v, key, out, depth + 1)
            elif isinstance(v, bool):
                out[key] = v
            elif isinstance(v, (int, float)) and abs(float(v)) < 1e12:
                out[key] = v
            elif isinstance(v, str):
                sv = _clean_text(v)
                if sv:
                    out[key] = sv
            if len(out) >= _MAX_FLAT_KEYS:
                return out
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:32]):
            key = f"{prefix}.{i}" if prefix else str(i)
            if isinstance(v, (dict, list)):
                _flatten_mapping(v, key, out, depth + 1)
            elif isinstance(v, (bool, int, float)):
                out[key] = v
            elif isinstance(v, str):
                sv = _clean_text(v)
                if sv:
                    out[key] = sv
            if len(out) >= _MAX_FLAT_KEYS:
                return out
    return out


def _extract_ini(data: bytes) -> dict[str, Any]:
    text = _decode_text_bytes(data)
    cp = configparser.RawConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read_string(text)
    except configparser.MissingSectionHeaderError:
        cp.read_string("[root]\n" + text)
    out: dict[str, Any] = {}
    for sec in cp.sections():
        for k, v in cp.items(sec):
            val_s = _clean_text(v.strip().strip('"'))
            if not val_s:
                continue
            fk = f"{sec}.{k}"
            if re.fullmatch(r"-?\d{1,11}", val_s):
                out[fk] = int(val_s)
            elif re.fullmatch(r"-?\d{1,9}\.\d{1,6}", val_s):
                out[fk] = float(val_s)
            else:
                out[fk] = val_s
            if len(out) >= _MAX_FLAT_KEYS:
                return out
    return out


def _extract_xml(data: bytes) -> dict[str, Any]:
    try:
        import pyexpat as _expat
    except ImportError:
        try:
            from xml.parsers import expat as _expat
        except ImportError:
            return {}
    out: dict[str, Any] = {}
    stack: list[str] = []
    text_buf: list[str] = []

    def _reject(*_args: Any) -> None:
        raise ValueError("XML declarations/entities forbidden")

    def _start(name: str, attrs: dict[str, str]) -> None:
        if len(stack) >= 12 or len(out) >= _MAX_FLAT_KEYS:
            stack.append("")
            text_buf.append("")
            return
        stack.append(name)
        text_buf.append("")
        prefix = ".".join(s for s in stack if s)
        for ak, av in attrs.items():
            if len(out) >= _MAX_FLAT_KEYS:
                break
            sv = _clean_text(av)
            if sv:
                out[f"{prefix}.@{ak}"] = int(sv) if re.fullmatch(r"-?\d{1,11}", sv) else sv

    def _char(chunk: str) -> None:
        if text_buf and len(text_buf[-1]) < _MAX_VAL_CHARS:
            text_buf[-1] += chunk

    def _end(_name: str) -> None:
        if not stack:
            return
        prefix = ".".join(s for s in stack if s)
        txt = _clean_text(text_buf.pop())
        stack.pop()
        if prefix and txt and len(out) < _MAX_FLAT_KEYS:
            out[prefix] = int(txt) if re.fullmatch(r"-?\d{1,11}", txt) else txt

    parser = _expat.ParserCreate()
    parser.StartElementHandler = _start
    parser.CharacterDataHandler = _char
    parser.EndElementHandler = _end
    parser.StartDoctypeDeclHandler = _reject
    parser.EntityDeclHandler = _reject
    parser.ExternalEntityRefHandler = _reject
    parser.Parse(data, True)
    return out


def _extract_sqlite(data: bytes) -> dict[str, Any]:
    out: dict[str, Any] = {}
    fd, tmp_name = tempfile.mkstemp(prefix="continue-radar-", suffix=".sqlite")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        conn = sqlite3.connect(f"file:{tmp_name}?mode=ro", uri=True, timeout=1.0)
        try:
            cur = conn.cursor()
            tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()[:24]]
            for tbl in tables:
                if not re.fullmatch(r"[A-Za-z0-9_]+", str(tbl)):
                    continue
                try:
                    cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{tbl}")').fetchall()[:32]]
                    rows = cur.execute(f'SELECT * FROM "{tbl}" LIMIT 3').fetchall()
                except sqlite3.Error:
                    continue
                for ri, row in enumerate(rows):
                    for col, val in zip(cols, row):
                        if val is None or isinstance(val, bytes):
                            continue
                        key = f"{tbl}.{col}" if ri == 0 else f"{tbl}[{ri}].{col}"
                        if isinstance(val, (int, float)):
                            out[key] = val
                        elif isinstance(val, str):
                            sv = _clean_text(val)
                            if sv:
                                out[key] = sv
                        if len(out) >= _MAX_FLAT_KEYS:
                            return out
        finally:
            conn.close()
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
    return out


def _extract_gvas(data: bytes) -> dict[str, Any]:
    try:
        from ddsaves import gvas
        parsed = gvas.read(data)
        if not isinstance(parsed, dict):
            return {}
        props = parsed.get("props")
        if props is None:
            props = parsed.get("properties") or parsed
        return _flatten_mapping(gvas.unwrap(props))
    except Exception:
        return {}


def _extract_zip_container(data: bytes) -> dict[str, Any]:
    """Read-only bounded extraction from ZIP-packaged save containers (e.g. .zip/.sav)."""
    out: dict[str, Any] = {}
    total_read = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            members = [
                info for info in zf.infolist()[:32]
                if not info.is_dir() and 0 < info.file_size <= _MAX_SAVE_BYTES
                and Path(info.filename).suffix.lower() in (".json", ".xml", ".ini", ".cfg")
                and ".backup." not in info.filename.lower()
            ]
            for info in members[:8]:
                if total_read + info.file_size > _MAX_SAVE_BYTES or len(out) >= _MAX_FLAT_KEYS:
                    break
                inner = zf.read(info)
                total_read += len(inner)
                sub_fmt, sub_fields = extract_fields(Path(info.filename), inner)
                if sub_fmt != "binary" and sub_fields:
                    stem = _SAFE_ID_RE.sub("_", Path(info.filename).stem.lower()).strip("_") or "save"
                    for k, v in sub_fields.items():
                        out[f"{stem}.{k}"] = v
                        if len(out) >= _MAX_FLAT_KEYS:
                            break
    except Exception:
        pass
    return out


def extract_fields(path: Path, data: bytes) -> tuple[str, dict[str, Any]]:
    raw = _unwrap_compressed(data)
    fmt = detect_save_format(path, raw)
    try:
        if fmt == "json":
            b64 = _try_base64_json(raw)
            txt = _decode_text_bytes(b64 if b64 is not None else raw)
            return fmt, _flatten_mapping(json.loads(txt))
        if fmt == "ini":
            return fmt, _extract_ini(raw)
        if fmt == "xml":
            return fmt, _extract_xml(_decode_text_bytes(raw).encode("utf-8"))
        if fmt == "sqlite":
            return fmt, _extract_sqlite(raw)
        if fmt == "gvas":
            return fmt, _extract_gvas(raw)
        if fmt == "zip":
            return fmt, _extract_zip_container(raw)
    except Exception:
        pass
    return fmt, {}


def _is_interesting_field(key: str, val: Any) -> bool:
    if not key or len(key) > 120 or _NOISE_KEY_RE.search(key):
        return False
    if isinstance(val, bool):
        return False
    if isinstance(val, (int, float)):
        # Exclude likely Unix timestamps (10-digit epoch seconds)
        if 1_400_000_000 <= float(val) <= 2_500_000_000:
            return False
        return -1_000_000 <= float(val) <= 100_000_000
    if isinstance(val, str):
        if len(val) < 2 or len(val) > 64:
            return False
        if "/" in val or "\\" in val or "://" in val or "@" in val:
            return False
        if re.fullmatch(r"[0-9a-fA-F-]{16,}", val):
            return False
        return True
    return False


def _filter_interesting(fields: dict[str, Any]) -> dict[str, Any]:
    scored: list[tuple[int, str, Any]] = []
    for k, v in fields.items():
        if not _is_interesting_field(k, v):
            continue
        leaf = k.rsplit(".", 1)[-1].lower()
        score = 1
        if any(h in leaf for h in _KNOWN_LABELS):
            score += 5
        if any(h in leaf for h in _PLACE_HINTS + _CHAPTER_HINTS + _OBJ_HINTS):
            score += 4
        if isinstance(v, (int, float)):
            score += 2
        scored.append((score, k, v))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return {k: v for _, k, v in scored[:_MAX_FIELDS_PER_GAME]}


def _classify_field(key: str, val: Any) -> tuple[str, str, dict[str, str]]:
    """Return (role, icon, 7-lang label dict) for a discovered field."""
    raw_leaf = key.rsplit(".", 1)[-1]
    split_camel = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw_leaf)
    leaf = _SAFE_ID_RE.sub("_", split_camel.lower()).strip("_") or "field"
    if isinstance(val, str):
        if any(h in leaf for h in _PLACE_HINTS):
            return "place", "flag", _KNOWN_LABELS["location"][1]
        if any(h in leaf for h in _CHAPTER_HINTS):
            return "chapter", "book", _KNOWN_LABELS["chapter"][1]
        if any(h in leaf for h in _OBJ_HINTS):
            return "objective", "target", _KNOWN_LABELS["objective"][1]
    for token, (icon, labels) in _KNOWN_LABELS.items():
        if leaf == token or leaf.endswith("_" + token) or leaf.startswith(token + "_"):
            return "fact", icon, labels
    pretty = " ".join(w.capitalize() for w in leaf.split("_") if w)[:32] or "Progress"
    return "fact", "star", {code: pretty for code in community_readers.LANGS}


def _load_store(data_dir: Path) -> dict[str, dict[str, Any]]:
    path = data_dir / "save_radar.json"
    if _is_unsafe_path(path, data_dir):
        return {}
    try:
        raw = bounded_read_bytes(path, max_bytes=_MAX_STORE_BYTES)
        parsed = json.loads(raw.decode("utf-8-sig"))
    except Exception:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(int(k)): v for k, v in parsed.items() if valid_appid(k) and isinstance(v, dict)}


def _save_store(data_dir: Path, store: dict[str, dict[str, Any]]) -> None:
    if _is_unsafe_path(data_dir):
        return
    data_dir.mkdir(parents=True, exist_ok=True)
    dest = data_dir / "save_radar.json"
    if _is_unsafe_path(dest, data_dir):
        return
    if len(store) > _MAX_STORE_GAMES:
        ordered = sorted(store.items(), key=lambda kv: float(kv[1].get("updated_at") or 0), reverse=True)
        store = dict(ordered[:_MAX_STORE_GAMES])
    payload = json.dumps(store, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if len(payload) > _MAX_STORE_BYTES:
        return
    profile_sync._atomic_write_bytes(dest, payload)


def _diff_fields(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    """Prove fields that changed meaningfully between two save snapshots."""
    lang_code = _common.lang()
    proven: list[tuple[int, dict[str, Any]]] = []
    for k, v_after in after.items():
        if k not in before:
            continue
        v_before = before[k]
        if type(v_before) is not type(v_after):
            if not (isinstance(v_before, (int, float)) and isinstance(v_after, (int, float))):
                continue
        if v_before == v_after:
            continue
        role, icon, labels = _classify_field(k, v_after)
        score = 2
        if role in ("place", "chapter", "objective"):
            score += 6
        if any(tok in k.lower() for tok in _KNOWN_LABELS):
            score += 5
        if isinstance(v_before, (int, float)) and isinstance(v_after, (int, float)) and v_after > v_before:
            score += 3
        proven.append((score, {
            "key": k,
            "role": role,
            "icon": icon,
            "labels": labels,
            "label": labels.get(lang_code) or labels["en"],
            "before": v_before,
            "after": v_after,
        }))
    proven.sort(key=lambda item: (-item[0], item[1]["key"]))
    return [item[1] for item in proven[:_MAX_DISCOVERED]]


def observe_save_radar(
    data_dir: Path | str,
    appid: Any,
    *,
    extra_userdata: Optional[list] = None,
    last_played_ts: Optional[int] = None,
    now: Optional[float] = None,
    game_name: str = "",
) -> dict[str, Any]:
    """Scan local Steam saves for ``appid`` (read-only), update field baseline, return safe summary.

    Never raises; never exposes paths, SteamIDs, or usernames.
    """
    try:
        if isinstance(appid, bool) or not valid_appid(appid):
            return {}
        aid = str(int(appid))
        candidates = discover_save_files(aid, extra_userdata=extra_userdata, game_name=game_name)
        if not candidates:
            return {}

        ts_now = float(now if now is not None else time.time())
        newest = candidates[0]
        last_saved_ts = int(newest["mtime"])
        result: dict[str, Any] = {
            "save_files_count": len(candidates),
            "last_saved_ts": last_saved_ts,
            "last_saved_text": steam_local_facts.format_relative_time(last_saved_ts, now=ts_now) if last_saved_ts > 0 else "",
            "backup_ready": True,
            "save_files_preview": [
                {
                    "name": _mask_rel_path(c["rel_path"]).rsplit("/", 1)[-1][:64],
                    "root": c.get("community_root") or f"root{c['root_id']}",
                    "size": int(c["size"]),
                    "mtime": int(c["mtime"]),
                }
                for c in candidates[:6]
            ],
        }
        if (
            isinstance(last_played_ts, int)
            and not isinstance(last_played_ts, bool)
            and last_played_ts > last_saved_ts + 900
            and (ts_now - last_played_ts) < 30 * 86400
        ):
            result["unsaved_play_minutes"] = min(24 * 60, (last_played_ts - last_saved_ts) // 60)

        # Inspect top candidates (up to 6) to pick open-format newest + optional older slot for instant diff
        open_slots: list[tuple[dict[str, Any], str, dict[str, Any]]] = []
        chosen_fmt = ""
        for cand in candidates[:6]:
            try:
                raw = bounded_read_bytes(cand["path"], max_bytes=_MAX_SAVE_BYTES)
            except Exception:
                continue
            fmt, fields = extract_fields(cand["path"], raw)
            if not chosen_fmt:
                chosen_fmt = fmt
            if fmt != "binary" and fields:
                filtered = _filter_interesting(fields)
                if filtered:
                    open_slots.append((cand, fmt, filtered))
                    if len(open_slots) >= 4:
                        break

        chosen = open_slots[0][0] if open_slots else newest
        if open_slots:
            chosen_fmt = open_slots[0][1]
        chosen_fields = open_slots[0][2] if open_slots else {}

        # Instant multi-slot diff: if 2+ open-format slots of same format exist with distinct timestamps,
        # compare oldest vs newest immediately so user gets Auto-Reader on first open without waiting!
        instant_diff: list[dict[str, Any]] = []
        if len(open_slots) >= 2:
            same_fmt = [s for s in open_slots if s[1] == chosen_fmt]
            if len(same_fmt) >= 2:
                older_cand, _, older_fields = same_fmt[-1]
                if older_cand["rel_path"] != chosen["rel_path"] or older_cand["mtime"] != chosen["mtime"]:
                    instant_diff = _diff_fields(older_fields, chosen_fields)

        result["save_format"] = chosen_fmt
        root = Path(data_dir)
        # Attach last backup info (even for binary saves!)
        with _LOCK:
            _existing_store = _load_store(root)
            _existing_entry = _existing_store.get(aid) if isinstance(_existing_store.get(aid), dict) else {}
            _lb = _existing_entry.get("last_backup") if isinstance(_existing_entry.get("last_backup"), dict) else None
            if _lb and isinstance(_lb.get("ts"), int) and _lb["ts"] > 0:
                result["last_backup_ts"] = _lb["ts"]
                result["last_backup_text"] = steam_local_facts.format_relative_time(_lb["ts"], now=ts_now)
                result["last_backup_files"] = int(_lb.get("file_count") or 0)
                if _lb.get("sha256_short"):
                    result["last_backup_sha"] = str(_lb["sha256_short"])

        if chosen_fmt in ("json", "ini", "xml", "sqlite", "gvas", "zip") and chosen_fields:
            sig = f"{chosen['rel_path']}:{chosen['mtime']}:{chosen['size']}"
            with _LOCK:
                store = _load_store(root)
                entry = store.get(aid) or {}
                prev_sig = entry.get("sig")
                prev_fields = entry.get("fields") if isinstance(entry.get("fields"), dict) else None
                discovered = entry.get("discovered") if isinstance(entry.get("discovered"), list) else []
                prev_backup = entry.get("last_backup")

                if prev_fields is None:
                    discovered = instant_diff
                    entry = {
                        "sig": sig,
                        "format": chosen_fmt,
                        "community_root": chosen.get("community_root"),
                        "rel_path": chosen["rel_path"],
                        "fields": chosen_fields,
                        "discovered": discovered,
                        "snapshots": 2 if discovered else 1,
                        "updated_at": ts_now,
                    }
                    if prev_backup:
                        entry["last_backup"] = prev_backup
                    store[aid] = entry
                    _save_store(root, store)
                elif prev_sig != sig:
                    new_diff = _diff_fields(prev_fields, chosen_fields) or instant_diff
                    if new_diff:
                        discovered = new_diff
                    entry = {
                        "sig": sig,
                        "format": chosen_fmt,
                        "community_root": chosen.get("community_root"),
                        "rel_path": chosen["rel_path"],
                        "fields": chosen_fields,
                        "discovered": discovered,
                        "snapshots": int(entry.get("snapshots") or 1) + 1,
                        "updated_at": ts_now,
                    }
                    if prev_backup:
                        entry["last_backup"] = prev_backup
                    store[aid] = entry
                    _save_store(root, store)
                elif not discovered and instant_diff:
                    discovered = instant_diff
                    entry["discovered"] = discovered
                    entry["snapshots"] = max(2, int(entry.get("snapshots") or 1))
                    entry["updated_at"] = ts_now
                    store[aid] = entry
                    _save_store(root, store)

                lang_code = _common.lang()
                can_compile = bool(
                    discovered
                    and entry.get("format") in ("json", "ini", "xml", "gvas", "sqlite")
                    and entry.get("community_root") in community_readers.ROOTS
                    and entry.get("rel_path")
                )
                result["snapshots"] = int(entry.get("snapshots") or 1)
                result["auto_reader_ready"] = can_compile
                result["discovered_count"] = len(discovered)
                result["instant_multi_slot"] = bool(instant_diff)
                if discovered:
                    result["discovered_preview"] = [
                        {
                            "key": d.get("key", ""),
                            "role": d.get("role", "fact"),
                            "label": (d.get("labels") or {}).get(lang_code) or d.get("label") or d.get("key", ""),
                            "before": d.get("before"),
                            "after": d.get("after"),
                        }
                        for d in discovered[:8]
                        if isinstance(d, dict)
                    ]
        return result
    except Exception:
        return {}


def _valid_cr_path(fmt: str, raw_key: str) -> Optional[str]:
    if fmt == "xml":
        if "@" in raw_key:
            return None
        parts = raw_key.split(".")
        if not 1 <= len(parts) <= 32 or any(not re.fullmatch(r"[A-Za-z0-9_:-]+", p) for p in parts):
            return None
        return "/".join(parts)
    if fmt in ("ini", "sqlite"):
        parts = raw_key.split(".")
        pat = r"[A-Za-z0-9_]+" if fmt == "sqlite" else r"[A-Za-z0-9_:-]+"
        if len(parts) != 2 or any(not re.fullmatch(pat, p) for p in parts):
            return None
        return raw_key
    parts = raw_key.split(".")
    if not 1 <= len(parts) <= 32 or any(not re.fullmatch(r"[A-Za-z0-9_:-]+", p) for p in parts):
        return None
    return raw_key


def build_auto_reader_spec(
    data_dir: Path | str,
    appid: Any,
    *,
    game_name: str = "",
    selected_keys: Optional[list[str]] = None,
    for_share: bool = False,
) -> Optional[dict[str, Any]]:
    """Build a schema-valid 7-language Community JSON Reader spec from proven Save Radar fields."""
    if isinstance(appid, bool) or not valid_appid(appid):
        return None
    aid = str(int(appid))
    store = _load_store(Path(data_dir))
    entry = store.get(aid)
    if not isinstance(entry, dict):
        return None
    fmt = entry.get("format")
    croot = entry.get("community_root")
    rel = _normalize_rel_path(str(entry.get("rel_path") or ""))
    discovered = entry.get("discovered")
    if fmt not in ("json", "ini", "xml", "gvas", "sqlite") or croot not in community_readers.ROOTS or not rel or not isinstance(discovered, list) or not discovered:
        return None
    if for_share:
        rel = _mask_rel_path(rel, placeholder="YOUR_STEAM_ID")

    allow_set = {str(k) for k in selected_keys} if isinstance(selected_keys, (list, tuple, set)) and len(selected_keys) > 0 else None

    spec: dict[str, Any] = {
        "version": 1,
        "format": fmt,
        "root": croot,
        "path": rel,
        "facts": [],
    }
    used_ids: set[str] = set()
    for d in discovered[:_MAX_DISCOVERED]:
        if not isinstance(d, dict) or not isinstance(d.get("key"), str):
            continue
        if allow_set is not None and d["key"] not in allow_set:
            continue
        cr_path = _valid_cr_path(fmt, d["key"])
        if not cr_path:
            continue
        role = d.get("role", "fact")
        if role == "place" and "place" not in spec:
            spec["place"] = {"path": cr_path}
            continue
        if role == "objective" and "objective" not in spec:
            spec["objective"] = {"path": cr_path}
            continue
        fid = _SAFE_ID_RE.sub("_", d["key"].rsplit(".", 1)[-1].lower()).strip("_") or "stat"
        if not fid[0].isalpha():
            fid = "f_" + fid
        fid = fid[:48]
        if fid in used_ids:
            fid = f"{fid}_{len(used_ids) + 1}"
        used_ids.add(fid)
        labels = d.get("labels") if isinstance(d.get("labels"), dict) else {}
        clean_labels = {
            code: _clean_text(str(labels.get(code) or labels.get("en") or fid), 40) or fid
            for code in community_readers.LANGS
        }
        spec["facts"].append({
            "id": fid,
            "label": clean_labels,
            "path": cr_path,
        })
        if len(spec["facts"]) >= 6:
            break

    if not spec["facts"] and "place" not in spec and "objective" not in spec:
        return None
    try:
        community_readers._schema(spec)
    except ValueError:
        return None
    return spec


def approve_auto_reader(
    data_dir: Path | str,
    appid: Any,
    *,
    game_name: str = "",
    selected_keys: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Compile and install the auto-discovered Community JSON Reader for ``appid``."""
    spec = build_auto_reader_spec(data_dir, appid, game_name=game_name, selected_keys=selected_keys, for_share=False)
    if not spec:
        return {"ok": False, "error": "no_discovered_fields"}
    try:
        res = community_readers.import_reader_spec(Path(data_dir), int(appid), spec)
        if isinstance(res, dict) and res.get("ok"):
            return {
                "ok": True,
                "appid": int(appid),
                "facts_count": len(spec.get("facts") or []),
                "has_place": "place" in spec,
            }
        return {"ok": False, "error": str((res or {}).get("error") or "import_failed")}
    except Exception:
        return {"ok": False, "error": "import_failed"}


def _pick_export_dir(export_dir: Optional[Path] = None) -> Optional[tuple[Path, str]]:
    if export_dir is not None:
        p = Path(export_dir)
        if profile_sync._check_safe_dir(p):
            return p, p.name or "export"
        return None
    for label, cand in profile_sync.default_exchange_dirs():
        if profile_sync._check_safe_dir(cand):
            return cand, label
    return None


def export_auto_reader_file(
    data_dir: Path | str,
    appid: Any,
    *,
    game_name: str = "",
    selected_keys: Optional[list[str]] = None,
    export_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Write a shareable sanitized ``continue-reader-<appid>.json`` to Desktop/Downloads."""
    spec = build_auto_reader_spec(data_dir, appid, game_name=game_name, selected_keys=selected_keys, for_share=True)
    if not spec:
        return {"ok": False, "error": "no_discovered_fields"}
    dest_info = _pick_export_dir(export_dir)
    if not dest_info:
        return {"ok": False, "error": "no_export_dir"}
    out_dir, loc_label = dest_info
    fname = f"continue-reader-{int(appid)}.json"
    dest = out_dir / fname
    payload = (json.dumps(spec, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    try:
        profile_sync._atomic_write_bytes(dest, payload)
        return {"ok": True, "filename": fname, "location": loc_label, "facts_count": len(spec.get("facts") or [])}
    except Exception:
        return {"ok": False, "error": "write_error"}


def export_save_backup(
    data_dir: Path | str,
    appid: Any,
    *,
    extra_userdata: Optional[list] = None,
    export_dir: Optional[Path] = None,
    now: Optional[float] = None,
    game_name: str = "",
) -> dict[str, Any]:
    """Create a strictly read-only timestamped Save Backup ZIP on Desktop/Downloads.

    Never writes to game folders. Zero SteamIDs, usernames, or absolute paths in ZIP or response.
    """
    if isinstance(appid, bool) or not valid_appid(appid):
        return {"ok": False, "error": "invalid_appid"}
    aid = str(int(appid))
    candidates = discover_save_files(aid, extra_userdata=extra_userdata, game_name=game_name)
    if not candidates:
        return {"ok": False, "error": "no_saves_found"}
    dest_info = _pick_export_dir(export_dir)
    if not dest_info:
        return {"ok": False, "error": "no_export_dir"}
    out_dir, loc_label = dest_info
    ts = time.localtime(now if now is not None else time.time())
    fname = f"continue-save-backup-{aid}-{time.strftime('%Y%m%d-%H%M%S', ts)}.zip"
    dest = out_dir / fname

    files_meta: list[dict[str, Any]] = []
    entries: list[tuple[str, bytes]] = []
    used_arc: set[str] = set()
    total_bytes = 0
    for cand in candidates[:_MAX_BACKUP_FILES]:
        if total_bytes >= _MAX_BACKUP_TOTAL_BYTES:
            break
        try:
            raw = bounded_read_bytes(cand["path"], max_bytes=min(_MAX_SAVE_BYTES, _MAX_BACKUP_TOTAL_BYTES - total_bytes))
        except Exception:
            continue
        root_tag = cand.get("community_root") or f"root{cand['root_id']}"
        safe_rel = _mask_rel_path(cand["rel_path"], placeholder="user")
        arc_name = f"saves/{root_tag}/{safe_rel}"
        if arc_name in used_arc:
            arc_name = f"saves/{root_tag}/{len(used_arc)}_{safe_rel}"
        used_arc.add(arc_name)
        entries.append((arc_name, raw))
        total_bytes += len(raw)
        files_meta.append({
            "root": root_tag,
            "rel_path": safe_rel,
            "size": len(raw),
            "mtime": int(cand["mtime"]),
        })

    if not entries:
        return {"ok": False, "error": "no_saves_found"}

    manifest = {
        "schema_version": 1,
        "appid": int(aid),
        "created_at": int(now if now is not None else time.time()),
        "file_count": len(entries),
        "total_bytes": total_bytes,
        "files": files_meta,
    }
    try:
        safe_dest = profile_sync._check_safe_path(dest)
        fd, tmp_name = tempfile.mkstemp(prefix=".continue-backup-", suffix=".tmp", dir=str(safe_dest.parent))
        os.close(fd)
        try:
            with zipfile.ZipFile(tmp_name, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("backup-manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
                for arc_name, raw in entries:
                    zf.writestr(arc_name, raw)
            digest = hashlib.sha256(Path(tmp_name).read_bytes()).hexdigest()
            os.replace(tmp_name, str(safe_dest))
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        try:
            root = Path(data_dir)
            ts_bk = int(now if now is not None else time.time())
            with _LOCK:
                store = _load_store(root)
                entry = store.get(aid) if isinstance(store.get(aid), dict) else {}
                entry["last_backup"] = {
                    "ts": ts_bk,
                    "filename": fname,
                    "file_count": len(entries),
                    "total_bytes": total_bytes,
                    "sha256_short": digest[:12],
                }
                entry["updated_at"] = max(float(entry.get("updated_at") or 0.0), float(ts_bk))
                store[aid] = entry
                _save_store(root, store)
        except Exception:
            pass
        return {
            "ok": True,
            "appid": int(aid),
            "filename": fname,
            "location": loc_label,
            "file_count": len(entries),
            "total_bytes": total_bytes,
            "sha256": digest,
        }
    except Exception:
        return {"ok": False, "error": "write_error"}
