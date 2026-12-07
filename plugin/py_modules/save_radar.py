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
import copy
import hashlib
import io
import json
import math
import os
import re
import sqlite3
import stat
import struct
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
_OBSERVE_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_MAX_OBSERVE_CACHE = 128

_FALLBACK_SAVE_EXTS = frozenset({
    ".sav", ".save", ".dat", ".json", ".xml", ".ini", ".cfg", ".db", ".sqlite", ".sqlite3",
    ".bin", ".slot", ".sl2", ".ess", ".fos", ".rpgsave", ".mpk", ".msgpack", ".gvas", ".jkr", ".zip",
})
_FALLBACK_VENDOR_SKIP = frozenset({
    "steam", "microsoft", "google", "mozilla", "brave", "opera", "discord", "nvidia", "amd",
    "intel", "apple", "adobe", "windows", "packages", "temp", "cache", "crashdumps",
    "programdata", "onedrive", "vscode", "git", "python", "node", "npm", "pip", "uv",
    "anthropic", "openai", "chromium", "edge", "firefox", "chrome", "telemetry",
})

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
    r"slot_?(?:index|id|num)|save_?slot_?(?:index|id|num)|"
    r"comptransform|subsystemrecord|componentrecord|statemachine|(?:^|\.)(?:data|rotation|translation|scale3d)\.\d+$)",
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

# Steam Cloud ERemoteStorageFileRoot -> community_readers root token (when directly supported)
_STEAM_ROOT_TO_COMMUNITY: dict[int, str] = {
    0: "remote",
    2: "documents",
    3: "localappdata",
    4: "appdata",
    9: "saved_games",
    11: "documents",
    12: "locallow",
    15: "linux_data",
    16: "linux_config",
}

_STEAM_ID_SEG_RE = re.compile(r"^[0-9]{7,20}$")
_STEAM64_INLINE_RE = re.compile(r"7656119\d{10}")
_STEAM_ANY_ID_RE = re.compile(r"7656119\d{10}|(?<![A-Za-z0-9])[0-9]{17,20}(?![A-Za-z0-9])")
_STEAM3_INLINE_RE = re.compile(
    r"(?<![A-Za-z0-9])(user|steam|account|profile|uid|id)([_-])([1-9][0-9]{6,9})(?![0-9])",
    re.IGNORECASE,
)
_STEAM3_PURE_STEM_RE = re.compile(r"^([1-9][0-9]{6,9})((?:\.[A-Za-z0-9]{1,8}){1,2})$")
_MAX_PAK_INDEX_BYTES = 32 * 1024 * 1024
_MAX_PAK_FILES_SCAN = 8
_MAX_PAK_LOCRES_ENTRIES = 1024
_MAX_PAK_DIR_PREFIX = 512
_STALE_SAVE_DAYS = 180
_MONOTONIC_STAT_TOKENS = ("level", "chapter", "act", "day", "stage", "floor", "rank", "xp", "souls")
_NORM_NAME_RE = re.compile(r"[^a-z0-9]+")

_SESSION_DIFF_PREFIX: dict[str, str] = {
    "en": "Since last session: ",
    "ru": "С прошлой сессии: ",
    "uk": "З минулої сесії: ",
    "de": "Seit letzter Sitzung: ",
    "es": "Desde la última sesión: ",
    "pt-br": "Desde a última sessão: ",
    "zh-cn": "自上次游玩以来：",
}

_WHERE_PREFIX: dict[str, str] = {
    "en": "Where you left off",
    "ru": "Где ты остановился",
    "uk": "Де ти зупинився",
    "de": "Wo du aufgehört hast",
    "es": "Dónde lo dejaste",
    "pt-br": "Onde você parou",
    "zh-cn": "上次进度",
}

_STALE_RECAP_TPL: dict[str, str] = {
    "en": "Long break ({age}) — last checkpoint: {where}",
    "ru": "Давно не заходил ({age}) — последняя точка: {where}",
    "uk": "Давно не заходив ({age}) — остання точка: {where}",
    "de": "Lange Pause ({age}) — letzter Stand: {where}",
    "es": "Larga pausa ({age}) — último punto: {where}",
    "pt-br": "Pausa longa ({age}) — último ponto: {where}",
    "zh-cn": "阔别已久（{age}）— 上次存档点：{where}",
}
_STALE_RECAP_FALLBACK_TPL: dict[str, str] = {
    "en": "Long break ({age}) — review your last checkpoint before jumping back in",
    "ru": "Давно не заходил ({age}) — проверь последнюю точку перед возвращением",
    "uk": "Давно не заходив ({age}) — перевір останню точку перед поверненням",
    "de": "Lange Pause ({age}) — prüfe deinen letzten Stand vor dem Weiterspielen",
    "es": "Larga pausa ({age}) — revisa tu último punto antes de continuar",
    "pt-br": "Pausa longa ({age}) — revise seu último ponto antes de voltar",
    "zh-cn": "阔别已久（{age}）— 继续前先回顾上次存档点",
}

_LOC_SUFFIX_RE = re.compile(r"(?:_CH[0-9]+|_Bridge)\Z", re.IGNORECASE)
_TECH_PREFIX_RE = re.compile(r"^(?:Map|Loc|Area|Level|Zone|Stage|Region)_([A-Za-z].+)$")
_CHAPTER_TAG_RE = re.compile(r"(?:^|[._/])Ch(?:apter)?0*([1-9][0-9]?)(?:[A-Za-z]?(?:[._/]|$))", re.IGNORECASE)
_UNSAVED_GAP_MIN_SEC = 15 * 60
_UNSAVED_GAP_MAX_SEC = 6 * 3600

_GAME_LOC_LOCK = threading.Lock()
_GAME_LOC_INDEX: Optional[dict[str, Path]] = None
_GAME_LOC_CACHE: dict[str, dict[str, Any]] = {}


def _load_game_loc_table(appid: str) -> dict[str, Any]:
    """Lazy-load proven localization mappings from bundled ddsaves/data/*.json for ``appid`` (read-only)."""
    global _GAME_LOC_INDEX
    if not appid or not appid.isdigit():
        return {}
    with _GAME_LOC_LOCK:
        if appid in _GAME_LOC_CACHE:
            return _GAME_LOC_CACHE[appid]
        if _GAME_LOC_INDEX is None:
            idx: dict[str, Path] = {}
            data_dir = Path(__file__).resolve().parent / "ddsaves" / "data"
            if data_dir.is_dir():
                for fp in sorted(data_dir.glob("*.json")):
                    if fp.name.startswith("_"):
                        continue
                    try:
                        head = fp.read_bytes()[:4096].decode("utf-8", errors="ignore")
                        m = re.search(r'"appid"\s*:\s*([0-9]+)', head)
                        if m:
                            idx[m.group(1)] = fp
                    except OSError:
                        continue
            _GAME_LOC_INDEX = idx
        table_path = _GAME_LOC_INDEX.get(appid)
    if table_path is None:
        with _GAME_LOC_LOCK:
            _GAME_LOC_CACHE[appid] = {}
        return {}
    merged: dict[str, Any] = {}
    try:
        raw = json.loads(bounded_read_bytes(table_path, max_bytes=2 * 1024 * 1024).decode("utf-8"))
        if isinstance(raw, dict):
            for sec in ("locations", "areas", "places", "regions", "zones", "maps", "chapters", "missions", "endings"):
                block = raw.get(sec)
                if isinstance(block, dict):
                    for k, v in block.items():
                        if isinstance(k, str) and k and (isinstance(v, (str, dict))) and k not in merged:
                            merged[k] = v
    except Exception:
        merged = {}
    with _GAME_LOC_LOCK:
        _GAME_LOC_CACHE[appid] = merged
    return merged


def _pick_table_i18n(leaf: Any, lang_code: str) -> Optional[str]:
    if isinstance(leaf, str) and leaf.strip():
        return leaf.strip()
    if isinstance(leaf, dict):
        # Strictly prefer requested language, then verified English (never leak Russian into non-RU languages)
        for code in dict.fromkeys((lang_code, "en")):
            val = leaf.get(code)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return None


_UE_LOCALE_CANDIDATES: dict[str, tuple[str, ...]] = {
    "en": ("en", "en-US", "en-GB"),
    "ru": ("ru", "ru-RU"),
    "uk": ("uk", "uk-UA"),
    "de": ("de", "de-DE"),
    "es": ("es", "es-ES", "es-419", "es-MX"),
    "pt-br": ("pt-BR", "pt-br", "pt"),
    "zh-cn": ("zh-Hans", "zh-Hans-CN", "zh-CN"),
}
_LOCRES_MAGIC = bytes.fromhex("0e147475674a03fc4a15909dc3377f1b")
_MAX_LOCRES_BYTES = 8 * 1024 * 1024
_MAX_LOCRES_ENTRIES = 120_000
_UE_LOCRES_CACHE: dict[tuple[str, str], dict[str, str]] = {}
_PAK_LOCRES_INDEX_CACHE: dict[tuple[str, int, int], tuple[tuple[str, ...], tuple[tuple[str, str, int], ...]]] = {}
_LOCRES_PREFIX_RE = re.compile(r"^(?:Str_Loc_(?:Dark|Fog)_|Str_Loc_|Loc_|Map_|Area_|Region_|Zone_|Chapter_)(.+)$")


def _parse_ue_locres(data: bytes) -> dict[str, str]:
    """Bounded read-only stdlib parser for Unreal Engine 4/5 binary .locres (v1-v3)."""
    if len(data) < 29 or data[:16] != _LOCRES_MAGIC:
        return {}
    version = data[16]
    if version not in (1, 2, 3):
        return {}
    pos = 17
    n_bytes = len(data)

    def _u32() -> int:
        nonlocal pos
        if pos + 4 > n_bytes:
            raise ValueError("eof")
        val = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        return val

    def _i64() -> int:
        nonlocal pos
        if pos + 8 > n_bytes:
            raise ValueError("eof")
        val = struct.unpack_from("<q", data, pos)[0]
        pos += 8
        return val

    def _fstring() -> str:
        nonlocal pos
        if pos + 4 > n_bytes:
            raise ValueError("eof")
        sz = struct.unpack_from("<i", data, pos)[0]
        pos += 4
        if sz == 0:
            return ""
        byte_len = (-sz * 2) if sz < 0 else sz
        if byte_len <= 0 or byte_len > 262_144 or pos + byte_len > n_bytes:
            raise ValueError("bad fstring")
        raw = data[pos:pos + byte_len]
        pos += byte_len
        if sz < 0:
            if not raw.endswith(b"\x00\x00"):
                raise ValueError("unterminated utf16")
            return raw[:-2].decode("utf-16-le", errors="replace")
        if not raw.endswith(b"\x00"):
            raise ValueError("unterminated utf8")
        return raw[:-1].decode("utf-8", errors="replace")

    try:
        string_offset = _i64()
        if string_offset < 0 or string_offset >= n_bytes:
            return {}
        if version >= 2:
            _u32()  # total localized entry count
        ns_count = _u32()
        if ns_count > 8192:
            return {}
        refs: list[tuple[str, int]] = []
        total_keys = 0
        for _ in range(ns_count):
            if version >= 2:
                _u32()  # namespace hash
            _fstring()  # namespace name
            key_count = _u32()
            total_keys += key_count
            if total_keys > _MAX_LOCRES_ENTRIES:
                return {}
            for _ in range(key_count):
                if version >= 2:
                    _u32()  # key hash
                k = _fstring()
                _u32()  # source string hash
                idx = _u32()
                if k:
                    refs.append((k, idx))
        pos = string_offset
        str_count = _u32()
        if str_count > _MAX_LOCRES_ENTRIES:
            return {}
        strings: list[str] = []
        for _ in range(str_count):
            strings.append(_fstring())
            if version >= 2:
                _u32()  # ref count
        out: dict[str, str] = {}
        for k, idx in refs:
            if 0 <= idx < len(strings):
                val = _clean_text(strings[idx], 96)
                if not val:
                    continue
                if k not in out:
                    out[k] = val
                m_pref = _LOCRES_PREFIX_RE.match(k)
                if m_pref:
                    short_k = m_pref.group(1)
                    if short_k and len(short_k) >= 2 and not short_k.isdigit() and short_k not in out:
                        out[short_k] = val
        return out
    except Exception:
        return {}


def _read_pak_ue_locres(
    pak_path: Path,
    install_dir: Path,
    locale_lower: dict[str, int],
    *,
    max_entries: int = 4,
    deadline: Optional[float] = None,
) -> tuple[dict[str, str], bool]:
    """Read plaintext/Zlib (and optional Oodle) .locres entries from an unencrypted UE4/UE5 PAK v10/v11 (strictly read-only)."""
    if _is_unsafe_path(pak_path, install_dir) or not pak_path.is_file():
        return {}, False

    from ddsaves._engines import _open_regular

    def _read_fstring(buf: bytes, pos: int) -> tuple[str, int]:
        if pos + 4 > len(buf):
            raise ValueError("truncated fstring")
        (sz,) = struct.unpack_from("<i", buf, pos)
        pos += 4
        if sz == 0:
            return "", pos
        if abs(sz) > 4096:
            raise ValueError("oversized pak path")
        if sz < 0:
            nbytes = (-sz) * 2
            if pos + nbytes > len(buf):
                raise ValueError("truncated utf16 fstring")
            raw = buf[pos : pos + nbytes]
            pos += nbytes
            if not raw.endswith(b"\x00\x00"):
                raise ValueError("unterminated utf16 fstring")
            return raw[:-2].decode("utf-16-le", errors="replace"), pos
        if pos + sz > len(buf):
            raise ValueError("truncated utf8 fstring")
        raw = buf[pos : pos + sz]
        pos += sz
        if not raw.endswith(b"\x00"):
            raise ValueError("unterminated utf8 fstring")
        return raw[:-1].decode("utf-8", errors="replace"), pos

    def _skip_fstring(buf: bytes, pos: int) -> int:
        if pos + 4 > len(buf):
            raise ValueError("truncated fstring")
        (sz,) = struct.unpack_from("<i", buf, pos)
        pos += 4
        if sz == 0:
            return pos
        if abs(sz) > 4096:
            raise ValueError("oversized pak path")
        nbytes = (-sz) * 2 if sz < 0 else sz
        if pos + nbytes > len(buf):
            raise ValueError("truncated fstring")
        return pos + nbytes

    def _read_at(fd: int, pos_off: int, count: int) -> bytes:
        os.lseek(fd, pos_off, os.SEEK_SET)
        buf = bytearray()
        while len(buf) < count:
            chunk = os.read(fd, count - len(buf))
            if not chunk:
                break
            buf.extend(chunk)
        return bytes(buf)

    def _decode_entry_off(enc_buf: bytes, loc: int, fsize: int) -> Optional[int]:
        if loc < 0 or loc + 8 > len(enc_buf):
            return None
        epos = loc
        (bits,) = struct.unpack_from("<I", enc_buf, epos)
        epos += 4
        # Reject encrypted FPakEntry bit (bit 22)
        if bits & (1 << 22):
            return None
        # UE5 FPakFile::DecodePakEntry: (bits & 0x3F) == 0x3F adds explicit uint32 compression block size before offset
        if (bits & 0x3F) == 0x3F:
            if epos + 4 > len(enc_buf):
                return None
            epos += 4
        if bits & 0x80000000:
            if epos + 4 > len(enc_buf):
                return None
            (eoff,) = struct.unpack_from("<I", enc_buf, epos)
        else:
            if epos + 8 > len(enc_buf):
                return None
            (eoff,) = struct.unpack_from("<Q", enc_buf, epos)
        if eoff + 53 > fsize:
            return None
        return eoff

    def _store_pak_cache(ckey: tuple[str, int, int], val: tuple[tuple[str, ...], tuple[tuple[str, str, int], ...]]) -> None:
        with _GAME_LOC_LOCK:
            if len(_PAK_LOCRES_INDEX_CACHE) >= 32:
                _PAK_LOCRES_INDEX_CACHE.clear()
            _PAK_LOCRES_INDEX_CACHE[ckey] = val

    merged: dict[str, str] = {}
    saw_game_locres = False
    norm_pak = os.path.normcase(os.path.abspath(str(pak_path)))
    try:
        with _open_regular(pak_path) as fd:
            st_pak = os.fstat(fd)
            file_size = int(st_pak.st_size)
            pak_cache_key = (norm_pak, int(st_pak.st_mtime_ns), file_size)
            if file_size < 221:
                _store_pak_cache(pak_cache_key, ((), ()))
                return {}, False
            with _GAME_LOC_LOCK:
                cached_idx = _PAK_LOCRES_INDEX_CACHE.get(pak_cache_key)
            if cached_idx is not None:
                methods, all_loc_entries = cached_idx
                if not all_loc_entries:
                    return {}, False
            else:
                if deadline is not None and time.monotonic() > deadline:
                    return {}, False
                footer = _read_at(fd, file_size - 221, 221)
                if len(footer) != 221 or footer[16] != 0:
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                magic, version, offset, size = struct.unpack_from("<IIQQ", footer, 17)
                if magic != 0x5A6F12E1 or version not in (10, 11):
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                if size <= 0 or size > _MAX_PAK_INDEX_BYTES or offset + size > file_size:
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                methods = tuple(
                    footer[61 + i * 32 : 93 + i * 32].split(b"\x00", 1)[0].decode("ascii", errors="ignore")
                    for i in range(5)
                )
                index_data = _read_at(fd, offset, size)
                if len(index_data) != size or hashlib.sha1(index_data).digest() != footer[41:61]:
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False

                pos = 0
                mount, pos = _read_fstring(index_data, pos)
                mount = mount.removeprefix("../../../")
                if pos + 16 > len(index_data):
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                pos += 12  # entry_count (4) + path_hash_seed (8)
                (has_path_hash,) = struct.unpack_from("<I", index_data, pos)
                pos += 4
                if has_path_hash:
                    pos += 36
                if pos + 4 > len(index_data):
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                (has_full_dir,) = struct.unpack_from("<I", index_data, pos)
                pos += 4
                if not has_full_dir or pos + 40 > len(index_data):
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                full_offset, full_size = struct.unpack_from("<QQ", index_data, pos)
                pos += 16
                full_hash = index_data[pos : pos + 20]
                pos += 20
                (enc_len,) = struct.unpack_from("<I", index_data, pos)
                pos += 4
                if enc_len > _MAX_PAK_INDEX_BYTES or pos + enc_len > len(index_data):
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                encoded = index_data[pos : pos + enc_len]
                if full_size <= 0 or full_size > _MAX_PAK_INDEX_BYTES or full_offset + full_size > file_size:
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                if deadline is not None and time.monotonic() > deadline:
                    return {}, False
                directory_data = _read_at(fd, full_offset, full_size)
                if len(directory_data) != full_size or hashlib.sha1(directory_data).digest() != full_hash:
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False

                dpos = 0
                if dpos + 4 > len(directory_data):
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                (dir_count,) = struct.unpack_from("<I", directory_data, dpos)
                dpos += 4
                if dir_count > 500_000:
                    _store_pak_cache(pak_cache_key, ((), ()))
                    return {}, False
                loc_entries_list: list[tuple[str, str, int]] = []
                total_files = 0
                for _ in range(dir_count):
                    dirname, dpos = _read_fstring(directory_data, dpos)
                    if dpos + 4 > len(directory_data):
                        _store_pak_cache(pak_cache_key, ((), ()))
                        return {}, False
                    (fcount,) = struct.unpack_from("<I", directory_data, dpos)
                    dpos += 4
                    total_files += fcount
                    if fcount > 500_000 or total_files > 500_000:
                        _store_pak_cache(pak_cache_key, ((), ()))
                        return {}, False
                    full_dir_prefix = (mount + dirname).replace("\\", "/")
                    if full_dir_prefix and not full_dir_prefix.endswith("/"):
                        full_dir_prefix += "/"
                    low_dir = "/" + full_dir_prefix.lstrip("/").lower()
                    if (
                        len(full_dir_prefix) > _MAX_PAK_DIR_PREFIX
                        or "/localization/" not in low_dir
                        or "/engine/" in low_dir
                        or "/plugins/" in low_dir
                    ):
                        for _ in range(fcount):
                            dpos = _skip_fstring(directory_data, dpos) + 4
                            if dpos > len(directory_data):
                                _store_pak_cache(pak_cache_key, ((), ()))
                                return {}, False
                        continue
                    for _ in range(fcount):
                        fname, dpos = _read_fstring(directory_data, dpos)
                        if dpos + 4 > len(directory_data):
                            _store_pak_cache(pak_cache_key, ((), ()))
                            return {}, False
                        (location,) = struct.unpack_from("<i", directory_data, dpos)
                        dpos += 4
                        if location < 0 or len(fname) > 256 or not fname.lower().endswith(".locres"):
                            continue
                        if len(loc_entries_list) >= _MAX_PAK_LOCRES_ENTRIES:
                            continue
                        entry_off = _decode_entry_off(encoded, location, file_size)
                        if entry_off is not None:
                            loc_entries_list.append((full_dir_prefix + fname, fname.lower(), entry_off))
                all_loc_entries = tuple(loc_entries_list)
                _store_pak_cache(pak_cache_key, (methods, all_loc_entries))
                if not all_loc_entries:
                    return {}, False

            matches: list[tuple[int, int, str, int]] = []
            for rel_mem, fname_low, entry_off in all_loc_entries:
                parts = [p for p in rel_mem.split("/") if p]
                if len(parts) < 2:
                    continue
                prio = locale_lower.get(parts[-2].lower())
                if prio is None:
                    continue
                cat_prio = 0 if fname_low == "game.locres" else 1
                matches.append((cat_prio, prio, rel_mem, entry_off))

            if not matches:
                return {}, False
            matches.sort(key=lambda item: (item[0], item[1], item[2]))
            ooz_mod = None
            ooz_checked = False
            read_count = 0
            for cat_prio, _, _, entry_off in matches:
                if read_count >= max_entries:
                    break
                if deadline is not None and time.monotonic() > deadline:
                    break
                if entry_off + 53 > file_size:
                    continue
                hdr = _read_at(fd, entry_off, 53)
                if len(hdr) != 53:
                    continue
                _, comp_sz, uncomp_sz, meth = struct.unpack_from("<QQQI", hdr, 0)
                expected_hash = hdr[28:48]
                if uncomp_sz <= 0 or uncomp_sz > _MAX_LOCRES_BYTES or comp_sz > _MAX_LOCRES_BYTES * 2:
                    continue
                if meth:
                    if meth < 1 or meth > len(methods):
                        continue
                    mname = methods[meth - 1]
                    if mname not in ("Zlib", "Oodle"):
                        continue
                    cnt_raw = _read_at(fd, entry_off + 48, 4)
                    if len(cnt_raw) != 4:
                        continue
                    (blk_cnt,) = struct.unpack("<I", cnt_raw)
                    if blk_cnt <= 0 or blk_cnt > 256:
                        continue
                    blk_raw = _read_at(fd, entry_off + 52, blk_cnt * 16 + 5)
                    if len(blk_raw) != blk_cnt * 16 + 5:
                        continue
                    blocks = [struct.unpack_from("<QQ", blk_raw, i * 16) for i in range(blk_cnt)]
                    flags = blk_raw[blk_cnt * 16]
                    (block_size,) = struct.unpack_from("<I", blk_raw, blk_cnt * 16 + 1)
                    if flags & 1 or block_size <= 0:
                        continue
                    if mname == "Oodle":
                        if not ooz_checked:
                            ooz_checked = True
                            try:
                                import ooz as _ooz  # optional accelerator when present on user's PC
                                ooz_mod = _ooz
                            except Exception:
                                ooz_mod = None
                        if ooz_mod is None:
                            continue
                    chunks: list[bytes] = []
                    sha = hashlib.sha1()
                    total_in = 0
                    total_out = 0
                    prev_bend = 0
                    max_in = min(comp_sz, _MAX_LOCRES_BYTES * 2) if comp_sz > 0 else (_MAX_LOCRES_BYTES * 2)
                    bad_member = False
                    for bidx, (bstart, bend) in enumerate(blocks):
                        blen = bend - bstart
                        if (
                            bstart < prev_bend
                            or bend <= bstart
                            or entry_off + bend > file_size
                            or blen > _MAX_LOCRES_BYTES
                            or total_in + blen > max_in
                        ):
                            bad_member = True
                            break
                        prev_bend = bend
                        total_in += blen
                        comp_chunk = _read_at(fd, entry_off + bstart, blen)
                        if len(comp_chunk) != blen:
                            bad_member = True
                            break
                        sha.update(comp_chunk)
                        want = min(block_size, uncomp_sz - bidx * block_size)
                        if want <= 0 or total_out + want > _MAX_LOCRES_BYTES:
                            bad_member = True
                            break
                        try:
                            if mname == "Zlib":
                                dc = zlib.decompressobj()
                                dec = dc.decompress(comp_chunk, want + 1)
                                if not dc.eof or dc.unused_data or len(dec) > want:
                                    bad_member = True
                                    break
                            else:
                                dec = ooz_mod.decompress(comp_chunk, want)
                                if not isinstance(dec, (bytes, bytearray)) or len(dec) != want:
                                    bad_member = True
                                    break
                                dec = bytes(dec)
                        except Exception:
                            bad_member = True
                            break
                        chunks.append(dec)
                        total_out += len(dec)
                    if bad_member:
                        continue
                    raw_loc = b"".join(chunks)
                    actual_sha = sha.digest()
                else:
                    flags = hdr[48]
                    if flags & 1 or entry_off + 53 + comp_sz > file_size:
                        continue
                    raw_loc = _read_at(fd, entry_off + 53, comp_sz)
                    actual_sha = hashlib.sha1(raw_loc).digest()
                if len(raw_loc) != uncomp_sz or actual_sha != expected_hash:
                    continue
                read_count += 1
                if cat_prio == 0:
                    saw_game_locres = True
                parsed = _parse_ue_locres(raw_loc)
                for pk, pv in parsed.items():
                    if pk not in merged:
                        merged[pk] = pv
    except Exception:
        return merged, saw_game_locres
    return merged, saw_game_locres


def _load_installed_ue_locres(appid: str, lang_code: str, *, deadline: Optional[float] = None) -> dict[str, str]:
    """Read official UE4/UE5 Localization/*/<lang>/*.locres (loose or inside unencrypted .pak) strictly read-only."""
    if not appid or not appid.isdigit():
        return {}
    key = (appid, lang_code)
    with _GAME_LOC_LOCK:
        cached = _UE_LOCRES_CACHE.get(key)
    if cached is not None:
        return cached
    budget_end = deadline if deadline is not None else (time.monotonic() + 0.4)
    if time.monotonic() > budget_end:
        return {}
    locale_names = _UE_LOCALE_CANDIDATES.get(lang_code, ("en",))
    locale_lower = {loc.lower(): idx for idx, loc in enumerate(locale_names)}
    merged: dict[str, str] = {}
    scanned_files = 0
    timed_out = False
    for install_dir in _steam_install_dirs(appid)[:2]:
        if time.monotonic() > budget_end:
            timed_out = True
            break
        loc_roots: list[Path] = []
        pak_roots: list[Path] = []
        direct = install_dir / "Content" / "Localization"
        if not _is_unsafe_path(direct, install_dir) and direct.is_dir():
            loc_roots.append(direct)
        direct_paks = install_dir / "Content" / "Paks"
        if not _is_unsafe_path(direct_paks, install_dir) and direct_paks.is_dir():
            pak_roots.append(direct_paks)
        try:
            with os.scandir(install_dir) as it:
                for idx, entry in enumerate(it):
                    if idx >= 32 or (len(loc_roots) >= 4 and len(pak_roots) >= 4):
                        break
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    sub_loc = Path(entry.path) / "Content" / "Localization"
                    if len(loc_roots) < 4 and not _is_unsafe_path(sub_loc, install_dir) and sub_loc.is_dir():
                        loc_roots.append(sub_loc)
                    sub_paks = Path(entry.path) / "Content" / "Paks"
                    if len(pak_roots) < 4 and not _is_unsafe_path(sub_paks, install_dir) and sub_paks.is_dir():
                        pak_roots.append(sub_paks)
        except OSError:
            pass
        for lroot in loc_roots:
            try:
                with os.scandir(lroot) as cat_it:
                    for cidx, cat in enumerate(cat_it):
                        if cidx >= 16 or scanned_files >= 4:
                            break
                        if not cat.is_dir(follow_symlinks=False):
                            continue
                        cat_path = Path(cat.path)
                        if _is_unsafe_path(cat_path, install_dir):
                            continue
                        # Find matching UE locale subdirectory (case-insensitive)
                        matched_lang_dirs: list[tuple[int, Path]] = []
                        try:
                            with os.scandir(cat_path) as ld_it:
                                for lentry in ld_it:
                                    if not lentry.is_dir(follow_symlinks=False):
                                        continue
                                    prio = locale_lower.get(lentry.name.lower())
                                    if prio is not None:
                                        matched_lang_dirs.append((prio, Path(lentry.path)))
                        except OSError:
                            continue
                        matched_lang_dirs.sort(key=lambda item: item[0])
                        for _, ldir in matched_lang_dirs[:1]:
                            if _is_unsafe_path(ldir, install_dir):
                                continue
                            try:
                                for lf in sorted(ldir.iterdir()):
                                    if scanned_files >= 4:
                                        break
                                    if lf.suffix.lower() != ".locres" or _is_unsafe_path(lf, install_dir):
                                        continue
                                    scanned_files += 1
                                    try:
                                        raw = bounded_read_bytes(lf, max_bytes=_MAX_LOCRES_BYTES)
                                    except Exception:
                                        continue
                                    parsed = _parse_ue_locres(raw)
                                    for pk, pv in parsed.items():
                                        if pk not in merged:
                                            merged[pk] = pv
                            except OSError:
                                continue
            except OSError:
                continue
        if not merged and pak_roots:
            pak_files: list[Path] = []
            for proot in pak_roots:
                try:
                    with os.scandir(proot) as pit:
                        for pidx, pentry in enumerate(pit):
                            if pidx >= 256 or len(pak_files) >= 64:
                                break
                            pname_low = pentry.name.lower()
                            if not pname_low.endswith(".pak") or "crashreport" in pname_low:
                                continue
                            pf = Path(pentry.path)
                            if not _is_unsafe_path(pf, install_dir) and pf.is_file():
                                pak_files.append(pf)
                except OSError:
                    continue
            # Prefer patch paks (*_P.pak) first, then main paks (shortest name first) BEFORE slicing cap
            pak_files.sort(key=lambda p: (0 if p.stem.lower().endswith("_p") else 1, len(p.name), p.name.lower()))
            saw_game_any = False
            for pf in pak_files[:_MAX_PAK_FILES_SCAN]:
                if time.monotonic() > budget_end:
                    timed_out = True
                    break
                parsed, saw_game = _read_pak_ue_locres(pf, install_dir, locale_lower, max_entries=4, deadline=budget_end)
                if saw_game:
                    saw_game_any = True
                for pk, pv in parsed.items():
                    if pk not in merged:
                        merged[pk] = pv
                if (saw_game_any and len(merged) >= 500) or len(merged) >= 4000:
                    break
    if not timed_out:
        with _GAME_LOC_LOCK:
            if len(_UE_LOCRES_CACHE) >= 256:
                _UE_LOCRES_CACHE.clear()
            _UE_LOCRES_CACHE[key] = merged
    return merged


def _key_tokens(key: str) -> tuple[set[str], set[str]]:
    """Split leaf and full dotted key into lowercase word tokens (prevents 'act' matching 'character')."""
    raw = str(key or "")
    leaf_raw = raw.rsplit(".", 1)[-1]
    leaf_split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", leaf_raw)
    leaf_toks = {t for t in _SAFE_ID_RE.sub("_", leaf_split.lower()).split("_") if t}
    full_split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw)
    full_toks = {t for t in _SAFE_ID_RE.sub("_", full_split.lower()).split("_") if t}
    return leaf_toks, full_toks


def _humanize_value(
    raw: Any,
    *,
    appid: str = "",
    lang_code: str = "en",
    max_len: int = 36,
    loc_deadline: Optional[float] = None,
) -> str:
    """Resolve raw save tokens from official installed UE .locres or bundled game tables, else human-readable spacing."""
    if isinstance(raw, (bool, int, float)):
        return _clean_text(str(raw), max_len)
    s = _clean_text(str(raw), 64)
    if not s:
        return ""
    if len(s) < 2 or s.isdigit():
        return s[:max_len]
    trimmed = _LOC_SUFFIX_RE.sub("", s)
    if appid:
        # 1. Exact requested-language lookup in SHA-256-verified bundled ddsaves/data/*.json (zero disk I/O)
        loc_map = _load_game_loc_table(appid)
        table_hit = None
        if loc_map:
            table_hit = loc_map.get(s)
            if table_hit is None and trimmed != s:
                table_hit = loc_map.get(trimmed)
            if isinstance(table_hit, dict):
                exact_val = table_hit.get(lang_code)
                if isinstance(exact_val, str) and exact_val.strip():
                    return exact_val.strip()[:max_len]
            elif isinstance(table_hit, str) and table_hit.strip():
                return table_hit.strip()[:max_len]
        # 2. Universal read-only UE4/UE5 .locres lookup (loose or inside unencrypted .pak) for requested language
        ue_loc = _load_installed_ue_locres(appid, lang_code, deadline=loc_deadline)
        if ue_loc:
            hit_ue = ue_loc.get(s) or (ue_loc.get(trimmed) if trimmed != s else None)
            if hit_ue:
                return hit_ue[:max_len]
        # 3. English fallback (bundled table first, then installed UE .locres)
        if table_hit is not None:
            resolved = _pick_table_i18n(table_hit, lang_code)
            if resolved:
                return resolved[:max_len]
        if lang_code != "en":
            ue_en = _load_installed_ue_locres(appid, "en", deadline=loc_deadline)
            if ue_en:
                hit_en = ue_en.get(s) or (ue_en.get(trimmed) if trimmed != s else None)
                if hit_en:
                    return hit_en[:max_len]
    m_pref = _TECH_PREFIX_RE.match(s)
    if m_pref:
        s = m_pref.group(1)
    # Replace underscores in identifier-like tokens and split CamelCase words
    if "_" in s and " " not in s and not s.startswith(("http:", "https:")):
        s = re.sub(r"_+", " ", s).strip()
    if re.search(r"[a-z][A-Z]|[A-Z]{2,}[a-z]|[A-Za-z][0-9]{1,2}(?:\b|$)", s) and "::" not in s and "." not in s:
        s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
        s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
        s = re.sub(r"([A-Za-z])([0-9]+)\b", r"\1 \2", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:max_len]

_CLOUD_CONFLICT_TEXT: dict[str, dict[str, str]] = {
    "local_newer": {
        "en": "Steam Cloud conflict: local save is newer — back up before launching",
        "ru": "Конфликт Steam Cloud: локальный сейв новее облака — сделай бэкап до запуска",
        "uk": "Конфлікт Steam Cloud: локальне збереження новіше за хмару — зроби бекап до запуску",
        "de": "Steam-Cloud-Konflikt: lokaler Spielstand ist neuer — vor dem Start sichern",
        "es": "Conflicto de Steam Cloud: el guardado local es más reciente — haz copia antes de jugar",
        "pt-br": "Conflito do Steam Cloud: o save local é mais recente — faça backup antes de abrir",
        "zh-cn": "Steam 云冲突：本地存档更新于云端 — 启动前请先备份",
    },
    "cloud_newer": {
        "en": "Steam Cloud conflict: cloud save is newer than local — check before launching",
        "ru": "Конфликт Steam Cloud: в облаке сейв новее локального — проверь до запуска",
        "uk": "Конфлікт Steam Cloud: у хмарі збереження новіше за локальне — перевір до запуску",
        "de": "Steam-Cloud-Konflikt: Cloud-Spielstand ist neuer als lokal — vor dem Start prüfen",
        "es": "Conflicto de Steam Cloud: el guardado en la nube es más reciente — revísalo antes de jugar",
        "pt-br": "Conflito do Steam Cloud: o save na nuvem é mais recente — verifique antes de abrir",
        "zh-cn": "Steam 云冲突：云端存档更新于本地 — 启动前请先检查",
    },
    "conflict": {
        "en": "Steam Cloud conflict detected — back up local saves before launching",
        "ru": "Обнаружен конфликт Steam Cloud — сделай бэкап локальных сейвов до запуска",
        "uk": "Виявлено конфлікт Steam Cloud — зроби бекап локальних збережень до запуску",
        "de": "Steam-Cloud-Konflikt erkannt — lokale Spielstände vor dem Start sichern",
        "es": "Conflicto de Steam Cloud detectado — haz copia local antes de jugar",
        "pt-br": "Conflito do Steam Cloud detectado — faça backup local antes de abrir",
        "zh-cn": "检测到 Steam 云冲突 — 启动前请先备份本地存档",
    },
}


def _format_playtime_delta(delta_min: int, lang_code: str) -> str:
    m = max(0, int(delta_min))
    if m <= 0:
        return ""
    h, rem = divmod(m, 60)
    units: dict[str, tuple[str, str]] = {
        "en": ("h", "m"),
        "ru": ("ч", "мин"),
        "uk": ("год", "хв"),
        "de": ("Std.", "Min."),
        "es": ("h", "min"),
        "pt-br": ("h", "min"),
        "zh-cn": ("小时", "分钟"),
    }
    uh, um = units.get(lang_code, ("h", "m"))
    if lang_code == "zh-cn":
        return f"+{h}{uh}{rem}{um}" if (h and rem) else (f"+{h}{uh}" if h else f"+{rem}{um}")
    if h and rem:
        return f"+{h} {uh} {rem} {um}" if lang_code in ("ru", "uk", "de") else f"+{h}{uh} {rem}{um}"
    if h:
        return f"+{h} {uh}" if lang_code in ("ru", "uk", "de") else f"+{h}{uh}"
    return f"+{rem} {um}" if lang_code in ("ru", "uk", "de", "es", "pt-br") else f"+{rem}{um}"


def _local_steam_uids(extra_userdata: Optional[list] = None) -> set[str]:
    """Collect local Steam3 AccountID directory names (strictly read-only) so filenames never leak them."""
    out: set[str] = set()
    try:
        ud_fn = getattr(steam_local_facts, "_resolve_userdata_dirs", None)
        if callable(ud_fn):
            ud_list = ud_fn(extra_userdata)
        else:
            ud_list = [Path(p) for p in (extra_userdata or []) if p] + list(getattr(steam_local_facts, "_steam_userdata_dirs", lambda: [])())
        for ud in ud_list[:8]:
            for uid_dir in steam_local_facts._uid_dirs(ud):
                if uid_dir.name.isdigit() and len(uid_dir.name) >= 5:
                    out.add(uid_dir.name)
    except Exception:
        pass
    return out


def _is_plausible_yyyymmdd(digits: str) -> bool:
    if len(digits) != 8 or not digits.isdigit():
        return False
    y, m, d = int(digits[:4]), int(digits[4:6]), int(digits[6:8])
    return 1990 <= y <= 2099 and 1 <= m <= 12 and 1 <= d <= 31


def _is_plausible_epoch_sec(digits: str) -> bool:
    if len(digits) != 10 or not digits.isdigit():
        return False
    return 1_400_000_000 <= int(digits) <= 2_500_000_000


def _mask_rel_path(rel: str, placeholder: str = "user", known_uids: Optional[set[str]] = None) -> str:
    """Replace numeric SteamID64 / AccountID path segments and embedded IDs in filenames so exports never leak user IDs."""
    uid_tokens: list[str] = []
    if known_uids:
        for u in sorted(known_uids, key=len, reverse=True):
            us = str(u).strip()
            if us.isdigit() and len(us) >= 5:
                uid_tokens.append(us)
                try:
                    ui = int(us)
                    if 0 < ui < 0x100000000:
                        uid_tokens.append(str(0x0110000100000000 + ui))
                except ValueError:
                    pass
    parts = []
    for p in rel.split("/"):
        if not p:
            continue
        if _STEAM_ID_SEG_RE.fullmatch(p):
            parts.append(placeholder)
        else:
            cleaned = _STEAM_ANY_ID_RE.sub(placeholder, p)
            for tok in uid_tokens:
                if tok in cleaned:
                    cleaned = re.sub(rf"(?<!\d){re.escape(tok)}(?!\d)", placeholder, cleaned)
            cleaned = _STEAM3_INLINE_RE.sub(
                lambda m: m.group(0) if _is_plausible_yyyymmdd(m.group(3)) else f"{m.group(1)}{m.group(2)}{placeholder}",
                cleaned,
            )
            m_pure = _STEAM3_PURE_STEM_RE.match(cleaned)
            if m_pure and not _is_plausible_yyyymmdd(m_pure.group(1)) and not _is_plausible_epoch_sec(m_pure.group(1)):
                cleaned = f"{placeholder}{m_pure.group(2)}"
            parts.append(cleaned)
    return "/".join(parts)


def _is_safe_number(val: Any) -> bool:
    """Range-check int/float without overflowing float() on arbitrarily large Python integers."""
    if isinstance(val, bool):
        return False
    if isinstance(val, int):
        return -1_000_000_000_000 < val < 1_000_000_000_000
    if isinstance(val, float):
        return math.isfinite(val) and abs(val) < 1e12
    return False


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
    """Resolve candidate base directories for Valve ERemoteStorageFileRoot (Windows + Linux/Proton)."""
    out: list[Path] = []
    aid_int = int(appid)
    proton_users = _common.proton_user(aid_int) if root_id in (2, 3, 4, 9, 10, 11, 12) else []
    if root_id == 0:  # Default
        out.append(uid_dir / appid / "remote")
    elif root_id == 1:  # GameInstall (steamapps/common/<installdir>)
        out.extend(_steam_install_dirs(appid))
    elif root_id in (2, 11):  # WinMyDocuments / SteamCloudDocuments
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
    elif root_id == 5:  # SteamUserBaseStorage (userdata/<uid>/<appid>)
        out.append(uid_dir / appid)
    elif root_id == 9:  # WinSavedGames
        if sys.platform == "win32":
            out.append(Path.home() / "Saved Games")
        out.extend(p / "Saved Games" for p in proton_users)
    elif root_id == 10:  # WinProgramData
        pd = os.environ.get("ProgramData") or os.environ.get("PROGRAMDATA") or ""
        if pd:
            out.append(Path(pd))
        for p in proton_users:
            # p = .../pfx/drive_c/users/steamuser -> drive_c/ProgramData
            if len(p.parents) >= 2:
                out.append(p.parents[1] / "ProgramData")
    elif root_id == 12:  # WinAppDataLocalLow
        if sys.platform == "win32":
            out.append(Path.home() / "AppData" / "LocalLow")
        out.extend(p / "AppData" / "LocalLow" for p in proton_users)
    elif root_id == 14:  # LinuxHome
        out.append(_common.deck_home())
    elif root_id == 15:  # LinuxXdgDataHome
        xdg = os.environ.get("XDG_DATA_HOME", "")
        if xdg:
            out.append(Path(xdg))
        out.append(_common.deck_home() / ".local" / "share")
    elif root_id == 16:  # LinuxXdgConfigHome
        xdg_cfg = os.environ.get("XDG_CONFIG_HOME", "")
        if xdg_cfg:
            out.append(Path(xdg_cfg))
        out.append(_common.deck_home() / ".config")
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
    """Strictly bounded read-only local save lookup in dedicated game-save folders only (exact title match).

    Never scans raw Documents, AppData, or LocalAppData roots, never matches vendor/browser folders,
    and accepts only explicit save-like file extensions so unrelated app files (cookies, caches,
    tokens) can never be read or backed up.
    """
    norm_target = _norm_game_name(game_name)
    if len(norm_target) < 4 or norm_target in _FALLBACK_VENDOR_SKIP:
        return
    home = _common.deck_home() if os.name != "nt" else Path.home()
    # Tuples: (root_id, community_rel_base, scan_parent, allow_publisher_nesting)
    roots: list[tuple[int, Path, Path, bool]] = []
    for d in _common.documents_dirs()[:2]:
        roots.append((2, d, d / "My Games", False))
    if sys.platform == "win32":
        sg = home / "Saved Games"
        roots.append((9, sg, sg, False))
        ll = home / "AppData" / "LocalLow"
        roots.append((12, ll, ll, True))
    else:
        xdg = home / ".local" / "share"
        roots.append((15, xdg, xdg, False))
        # Also inspect Proton compatdata prefix on Linux / Steam Deck across all Steam libraries (internal + SD card)
        if appid.isdigit():
            for p_user in _common.proton_user(int(appid))[:16]:
                p_doc = p_user / "Documents"
                roots.append((2, p_doc, p_doc / "My Games", False))
                p_sg = p_user / "Saved Games"
                roots.append((9, p_sg, p_sg, False))
                p_ll = p_user / "AppData" / "LocalLow"
                roots.append((12, p_ll, p_ll, True))

    matched_dirs: list[tuple[int, Path, Path]] = []
    for root_id, rel_base, scan_parent, allow_pub in roots:
        if _is_unsafe_path(scan_parent) or not scan_parent.is_dir():
            continue
        try:
            with os.scandir(scan_parent) as it:
                for idx, entry in enumerate(it):
                    if idx >= 128 or len(matched_dirs) >= 4:
                        break
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    enorm = _norm_game_name(entry.name)
                    if not enorm or enorm in _FALLBACK_VENDOR_SKIP:
                        continue
                    if enorm == norm_target:
                        matched_dirs.append((root_id, rel_base, Path(entry.path)))
                    elif allow_pub and len(matched_dirs) < 4:
                        # LocalLow commonly nests <Publisher>/<GameName>
                        try:
                            with os.scandir(entry.path) as sub_it:
                                for sidx, sub in enumerate(sub_it):
                                    if sidx >= 24 or len(matched_dirs) >= 4:
                                        break
                                    if not sub.is_dir(follow_symlinks=False):
                                        continue
                                    snorm = _norm_game_name(sub.name)
                                    if snorm and snorm not in _FALLBACK_VENDOR_SKIP and snorm == norm_target:
                                        matched_dirs.append((root_id, rel_base, Path(sub.path)))
                        except OSError:
                            pass
        except OSError:
            continue

    for root_id, rel_base, match_dir in matched_dirs:
        scanned = 0
        try:
            for root_s, dirs, files in os.walk(match_dir, followlinks=False):
                rp = Path(root_s)
                if _is_unsafe_path(rp, rel_base):
                    dirs[:] = []
                    continue
                rel_depth = len(rp.relative_to(match_dir).parts)
                if rel_depth >= 3:
                    dirs[:] = []
                else:
                    dirs[:] = [
                        d for d in dirs
                        if not d.startswith(".") and d.lower() not in ("logs", "cache", "crashes", "shadercache", "webcache")
                    ][:12]
                for fn in files:
                    scanned += 1
                    if scanned > 48:
                        break
                    if Path(fn).suffix.lower() not in _FALLBACK_SAVE_EXTS:
                        continue
                    fp = rp / fn
                    try:
                        rel_raw = fp.relative_to(rel_base).as_posix()
                    except ValueError:
                        continue
                    rel = _normalize_rel_path(rel_raw)
                    if rel:
                        add_cb(fp, rel, root_id)
                if scanned > 48:
                    break
        except OSError:
            continue


def _infer_slot_pattern(rel_paths: list[str], chosen_rel: str) -> Optional[str]:
    """Infer a safe single-star slot filename glob (e.g. 'SaveSlot*.sav') when sibling numbered slots exist."""
    if not chosen_rel or len(rel_paths) < 2:
        return None
    parts = chosen_rel.rsplit("/", 1)
    chosen_dir = parts[0] if len(parts) == 2 else ""
    chosen_name = parts[-1]
    siblings = []
    for rp in rel_paths:
        p = rp.rsplit("/", 1)
        d = p[0] if len(p) == 2 else ""
        fn = p[-1]
        if d == chosen_dir and fn != chosen_name:
            siblings.append(fn)
    if not siblings:
        return None
    for sib in siblings:
        # Common prefix + differing digit run + common suffix
        i = 0
        lim = min(len(chosen_name), len(sib))
        while i < lim and chosen_name[i] == sib[i]:
            i += 1
        j = 0
        while j < (lim - i) and chosen_name[len(chosen_name) - 1 - j] == sib[len(sib) - 1 - j]:
            j += 1
        mid_a = chosen_name[i:len(chosen_name) - j if j else len(chosen_name)]
        mid_b = sib[i:len(sib) - j if j else len(sib)]
        # Extend mid back/forward across adjacent digits so SaveSlot10 vs SaveSlot19 becomes SaveSlot*.sav
        while i > 0 and chosen_name[i - 1].isdigit():
            i -= 1
            mid_a = chosen_name[i:len(chosen_name) - j if j else len(chosen_name)]
            mid_b = sib[i:len(sib) - j if j else len(sib)]
        while j > 0 and chosen_name[len(chosen_name) - j].isdigit():
            j -= 1
            mid_a = chosen_name[i:len(chosen_name) - j if j else len(chosen_name)]
            mid_b = sib[i:len(sib) - j if j else len(sib)]
        if mid_a and mid_b and mid_a.isdigit() and mid_b.isdigit():
            prefix = chosen_name[:i]
            suffix = chosen_name[len(chosen_name) - j:] if j else ""
            # Require at least 2 ASCII letters in prefix so '1.json'/'2.json' never becomes broad '*.json'
            if len(re.findall(r"[A-Za-z]", prefix)) < 2:
                continue
            cand = f"{prefix}*{suffix}"
            # Never emit a slot pattern containing a 7+ digit numeric run or SteamID
            if re.search(r"[0-9]{7,}", cand) or _STEAM_ANY_ID_RE.search(cand):
                continue
            try:
                community_readers._validate_slot_pattern(cand)
                return cand
            except ValueError:
                continue
    return None


def _discover_emulator_saves(
    shortcut_info: dict[str, Any],
    data_dir: Optional[Path | str],
    game_name: str,
    add_cb,
) -> None:
    """Strictly bounded read-only save discovery for emulators (RPCS3/shadPS4/PPSSPP/PCSX2/Dolphin/RetroArch/custom)."""
    emu = str(shortcut_info.get("emulator") or "").strip().lower()
    if not emu:
        return
    try:
        import emulator_saves
        from non_steam_resolver import title_id_matches, title_match_rank
    except Exception:
        return
    title_id = shortcut_info.get("title_id")
    disp = str(shortcut_info.get("display_name") or game_name or "")
    roots = emulator_saves._emu_save_roots(emu, data_dir=data_dir)
    matched_dirs: list[tuple[Path, Path]] = []
    matched_files: list[tuple[Path, Path]] = []
    for root in roots[:8]:
        if _is_unsafe_path(root) or not root.is_dir():
            continue
        try:
            with os.scandir(root) as it:
                for idx, entry in enumerate(it):
                    if idx >= 256 or (len(matched_dirs) + len(matched_files)) >= 12:
                        break
                    ep = Path(entry.path)
                    if _is_unsafe_path(ep, root):
                        continue
                    en = entry.name
                    if entry.is_dir(follow_symlinks=False):
                        hit = bool(title_id and title_id_matches(en, title_id)) or title_match_rank(en, disp) > 0
                        if hit:
                            matched_dirs.append((root, ep))
                    elif entry.is_file(follow_symlinks=False):
                        hit = bool(title_id and title_id_matches(en, title_id)) or title_match_rank(Path(en).stem, disp) > 0
                        if hit:
                            matched_files.append((root, ep))
        except OSError:
            continue

    for root, fp in matched_files[:24]:
        try:
            rel = _normalize_rel_path(fp.relative_to(root).as_posix())
        except ValueError:
            rel = None
        if rel:
            add_cb(fp, rel, 90, emu_tag=f"emu_{emu}")

    for root, mdir in matched_dirs[:6]:
        scanned = 0
        try:
            for root_s, dirs, files in os.walk(mdir, followlinks=False):
                rp = Path(root_s)
                if _is_unsafe_path(rp, root):
                    dirs[:] = []
                    continue
                if len(rp.relative_to(mdir).parts) >= 3:
                    dirs[:] = []
                else:
                    dirs[:] = [d for d in dirs if not d.startswith(".")][:12]
                for fn in files:
                    scanned += 1
                    if scanned > 48:
                        break
                    fp = rp / fn
                    try:
                        rel = _normalize_rel_path(fp.relative_to(root).as_posix())
                    except ValueError:
                        continue
                    if rel:
                        add_cb(fp, rel, 90, emu_tag=f"emu_{emu}")
                if scanned > 48:
                    break
        except OSError:
            continue


def discover_save_files(
    appid: Any,
    *,
    extra_userdata: Optional[list] = None,
    game_name: str = "",
    shortcut_info: Optional[dict[str, Any]] = None,
    data_dir: Optional[Path | str] = None,
) -> list[dict[str, Any]]:
    """Discover local save files for any Steam/Non-Steam/Emulator AppID via remotecache.vdf + remote/ + bounded fallbacks.

    Returns internal candidate descriptors sorted newest-first. Callers must NEVER expose
    ``path`` to API responses or logs.
    """
    if isinstance(appid, bool) or not valid_appid(appid):
        return []
    aid = str(int(appid))
    found: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    def _add_candidate(
        path: Path,
        rel: str,
        root_id: int,
        vdf_ts: int = 0,
        emu_tag: Optional[str] = None,
        vdf_meta: Optional[dict[str, Any]] = None,
    ) -> None:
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
        croot = _STEAM_ROOT_TO_COMMUNITY.get(root_id)
        rel_eff = rel
        if root_id == 14 and rel.startswith(".local/share/"):
            stripped = rel[len(".local/share/"):]
            if stripped:
                croot = "linux_data"
                rel_eff = stripped
        elif root_id == 14 and rel.startswith(".config/"):
            stripped = rel[len(".config/"):]
            if stripped:
                croot = "linux_config"
                rel_eff = stripped
        item: dict[str, Any] = {
            "path": path,
            "rel_path": rel_eff,
            "root_id": root_id,
            "community_root": croot,
            "root_label": emu_tag or croot or f"root{root_id}",
            "mtime": mtime,
            "mtime_ns": int(st.st_mtime_ns),
            "size": int(st.st_size),
        }
        if vdf_meta:
            item["vdf"] = vdf_meta
        if current_uid[0]:
            item["_uid"] = current_uid[0]
        found.append(item)

    current_uid = [""]
    ud_fn = getattr(steam_local_facts, "_resolve_userdata_dirs", None)
    if callable(ud_fn):
        ud_list = ud_fn(extra_userdata)
    else:
        ud_list = [Path(p) for p in (extra_userdata or []) if p] + list(getattr(steam_local_facts, "_steam_userdata_dirs", lambda: [])())
    for ud in ud_list:
        for uid_dir in steam_local_facts._uid_dirs(ud):
            current_uid[0] = uid_dir.name if uid_dir.name.isdigit() and len(uid_dir.name) >= 5 else ""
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
                                vdf_localtime = int(meta.get("localtime") or 0)
                            except (TypeError, ValueError):
                                vdf_localtime = 0
                            try:
                                vdf_remotetime = int(meta.get("remotetime") or meta.get("time") or 0)
                            except (TypeError, ValueError):
                                vdf_remotetime = 0
                            try:
                                vdf_size = int(meta.get("size") or 0)
                            except (TypeError, ValueError):
                                vdf_size = 0
                            try:
                                vdf_syncstate = int(meta.get("syncstate") or 0)
                            except (TypeError, ValueError):
                                vdf_syncstate = 0
                            vdf_sha_raw = str(meta.get("sha") or "").strip().lower()
                            vdf_sha = vdf_sha_raw if re.fullmatch(r"[0-9a-f]{40}", vdf_sha_raw) else ""
                            vdf_ts = vdf_localtime or vdf_remotetime
                            vdf_meta = {
                                "localtime": vdf_localtime,
                                "remotetime": vdf_remotetime,
                                "size": vdf_size,
                                "syncstate": vdf_syncstate,
                                "sha": vdf_sha,
                            }
                            matched_local = False
                            for base in _resolve_root_dirs(root_id, aid, uid_dir):
                                cand = base.joinpath(*rel.split("/"))
                                before_n = len(found)
                                _add_candidate(cand, rel, root_id, vdf_ts, vdf_meta=vdf_meta)
                                if len(found) > before_n:
                                    matched_local = True
                            if not matched_local and vdf_syncstate == 2 and _has_real_cloud_copy(vdf_meta) and _is_save_candidate_name(rel):
                                # Cloud lists a real non-empty newer file pending download that isn't on disk yet
                                found.append({
                                    "path": None,
                                    "rel_path": rel,
                                    "root_id": root_id,
                                    "community_root": _STEAM_ROOT_TO_COMMUNITY.get(root_id),
                                    "root_label": _STEAM_ROOT_TO_COMMUNITY.get(root_id) or f"root{root_id}",
                                    "mtime": 0,
                                    "mtime_ns": 0,
                                    "size": 0,
                                    "missing_local": True,
                                    "vdf": vdf_meta,
                                })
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

    if not found and isinstance(shortcut_info, dict) and shortcut_info.get("emulator"):
        _discover_emulator_saves(shortcut_info, data_dir, game_name, _add_candidate)
    if not found and game_name:
        _discover_local_fallback_by_name(aid, game_name, _add_candidate)

    found.sort(key=lambda item: (item["mtime"], item["size"]), reverse=True)
    return found


def _has_real_cloud_copy(vdf: dict[str, Any]) -> bool:
    """Return True only when remotecache.vdf describes an actual uploaded cloud object (not a size=0/zero-sha stub)."""
    v_sz = int(vdf.get("size") or 0)
    v_rem = int(vdf.get("remotetime") or 0)
    v_sha = str(vdf.get("sha") or "")
    return v_sz > 0 and v_rem > 0 and bool(v_sha.strip("0"))


def _read_stable_bytes(
    path: Path,
    *,
    max_bytes: int = _MAX_SAVE_BYTES,
    expected_size: Optional[int] = None,
    retries: int = 1,
) -> Optional[tuple[bytes, os.stat_result]]:
    """Read ``path`` and verify (ino, mtime_ns, size) did not change mid-read (guards against active game writes)."""
    for attempt in range(max(1, retries)):
        try:
            st1 = path.lstat()
            if not stat.S_ISREG(st1.st_mode) or st1.st_size <= 0 or st1.st_size > max_bytes:
                return None
            if expected_size is not None and expected_size > 0 and st1.st_size != expected_size:
                if attempt + 1 < retries:
                    time.sleep(0.05)
                    continue
                return None
            raw = bounded_read_bytes(path, max_bytes=max_bytes)
            st2 = path.lstat()
            if (
                len(raw) == st1.st_size
                and st2.st_ino == st1.st_ino
                and st2.st_mtime_ns == st1.st_mtime_ns
                and st2.st_size == st1.st_size
            ):
                return raw, st1
        except (OSError, ValueError):
            if attempt + 1 < retries:
                time.sleep(0.05)
                continue
            return None
        except Exception:
            return None
        if attempt + 1 < retries:
            time.sleep(0.05)
    return None


def _unwrap_compressed(data: bytes) -> bytes:
    """Transparently decompress bounded gzip/zlib streams (zip-bomb safe, rejects truncated streams via dc.eof)."""
    if data.startswith(b"\x1f\x8b"):
        try:
            dc = zlib.decompressobj(16 + zlib.MAX_WBITS)
            out = dc.decompress(data, _MAX_SAVE_BYTES + 1)
            if dc.eof and len(out) <= _MAX_SAVE_BYTES and not dc.unconsumed_tail and out:
                return out
            return b""
        except zlib.error:
            return b""
    if len(data) >= 6 and data[0] == 0x78 and data[1] in (0x01, 0x5E, 0x9C, 0xDA):
        try:
            dc = zlib.decompressobj()
            out = dc.decompress(data, _MAX_SAVE_BYTES + 1)
            if dc.eof and len(out) <= _MAX_SAVE_BYTES and not dc.unconsumed_tail and out:
                return out
            return b""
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


def _try_prefixed_json(data: bytes) -> Optional[dict[str, Any]]:
    """Detect small binary-header-prefixed UTF-8 JSON objects (e.g. 4-64 byte CRC/len header + JSON)."""
    if len(data) < 16 or len(data) > 4 * 1024 * 1024:
        return None
    head = data[:128]
    idx = head.find(b"{")
    if idx <= 0:
        return None
    tail = data[idx:].rstrip(b"\x00 \t\r\n")
    if not tail.endswith(b"}"):
        return None
    try:
        parsed = json.loads(tail.decode("utf-8", errors="strict"))
    except Exception:
        return None
    if isinstance(parsed, dict) and len(parsed) >= 2:
        return parsed
    return None


def _try_msgpack(path: Path, data: bytes) -> Optional[dict[str, Any]]:
    """Bounded MessagePack map extraction (e.g. .mp/.mpack/.msgpack or map-headed saves)."""
    if len(data) < 6 or len(data) > 4 * 1024 * 1024:
        return None
    ext = path.suffix.lower()
    first = data[0]
    is_mp_map = (0x81 <= first <= 0x8F) or first in (0xDE, 0xDF)
    if not is_mp_map and ext not in (".mp", ".mpack", ".msgpack"):
        return None
    try:
        unpacked = _common.msgpack_unpack(data)
    except Exception:
        return None
    if isinstance(unpacked, dict) and len(unpacked) >= 2 and sum(isinstance(k, str) for k in unpacked) >= 2:
        return unpacked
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
    if _try_prefixed_json(raw) is not None:
        return "json"
    if _try_msgpack(path, raw) is not None:
        return "msgpack"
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
            elif _is_safe_number(v):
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
            elif isinstance(v, bool):
                out[key] = v
            elif _is_safe_number(v):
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
    cp = configparser.RawConfigParser(interpolation=None, strict=True)
    cp.optionxform = str
    try:
        cp.read_string(text)
    except configparser.MissingSectionHeaderError:
        cp.read_string("[root]\n" + text)
    out: dict[str, Any] = {}
    for sec in cp.sections():
        for k, v in cp.items(sec):
            raw_v = v.strip()
            if len(raw_v) >= 2 and raw_v[0] == '"' and raw_v[-1] == '"':
                raw_v = raw_v[1:-1].strip()
            val_s = _clean_text(raw_v)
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


def _extract_xml(data: bytes | str) -> dict[str, Any]:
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
                out.setdefault(f"{prefix}.@{ak}", int(sv) if re.fullmatch(r"-?\d{1,11}", sv) else sv)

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
            out.setdefault(prefix, int(txt) if re.fullmatch(r"-?\d{1,11}", txt) else txt)

    parser = _expat.ParserCreate()
    parser.StartElementHandler = _start
    parser.CharacterDataHandler = _char
    parser.EndElementHandler = _end
    parser.StartDoctypeDeclHandler = _reject
    parser.EntityDeclHandler = _reject
    parser.ExternalEntityRefHandler = _reject
    parser.Parse(data, True)
    return out


def _extract_sqlite(data: bytes, source_path: Optional[Path] = None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    tmp_dir = tempfile.mkdtemp(prefix="continue-radar-")
    tmp_db = Path(tmp_dir) / "save.sqlite"
    try:
        tmp_db.write_bytes(data)
        has_wal = False
        if source_path is not None:
            sp = Path(source_path)
            wal_sidecar = sp.with_name(sp.name + "-wal")
            try:
                if not _is_unsafe_path(wal_sidecar) and wal_sidecar.is_file():
                    sc_bytes = bounded_read_bytes(wal_sidecar, max_bytes=_MAX_SAVE_BYTES)
                    if sc_bytes:
                        (Path(tmp_dir) / "save.sqlite-wal").write_bytes(sc_bytes)
                        has_wal = True
            except Exception:
                pass
        uri = f"{tmp_db.as_uri()}?mode=ro" if not has_wal else tmp_db.as_posix()
        conn = sqlite3.connect(uri, uri=(not has_wal), timeout=0.5)
        try:
            if hasattr(conn, "setlimit"):
                conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
                conn.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 65536)
            deadline = time.monotonic() + 0.5
            conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 1000)
            try:
                conn.execute("PRAGMA trusted_schema = OFF")
                conn.execute("PRAGMA query_only = ON")
            except sqlite3.Error:
                pass
            cur = conn.cursor()
            tables = [
                r[0]
                for r in cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' LIMIT 24"
                ).fetchall()
            ]
            for tbl in tables:
                if time.monotonic() > deadline:
                    break
                if not re.fullmatch(r"[A-Za-z0-9_]+", str(tbl)):
                    continue
                try:
                    # Use PRAGMA table_xinfo to skip VIRTUAL/STORED generated columns (hidden != 0),
                    # and query each column independently so a large thumbnail BLOB (>64 KiB) never
                    # aborts extraction of sibling scalar progress columns under SQLITE_LIMIT_LENGTH.
                    xinfo = cur.execute(f'PRAGMA table_xinfo("{tbl}")').fetchall()[:256]
                    cols = [
                        r[1] for r in xinfo
                        if len(r) >= 7 and r[6] == 0 and re.fullmatch(r"[A-Za-z0-9_]+", str(r[1]))
                    ][:32]
                except sqlite3.Error:
                    continue
                for col in cols:
                    if time.monotonic() > deadline:
                        break
                    for ri in range(3):
                        if time.monotonic() > deadline:
                            break
                        try:
                            # Python sqlite3 pre-steps the next row inside fetchone(); LIMIT 1 OFFSET ri
                            # isolates each row so an oversized BLOB in row 1/2 never aborts row 0.
                            row = cur.execute(f'SELECT "{col}" FROM "{tbl}" LIMIT 1 OFFSET {ri}').fetchone()
                        except sqlite3.Error:
                            continue
                        if row is None:
                            break
                        val = row[0]
                        if val is None or isinstance(val, bytes):
                            continue
                        key = f"{tbl}.{col}" if ri == 0 else f"{tbl}[{ri}].{col}"
                        if _is_safe_number(val):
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
        for fn in ("save.sqlite-wal", "save.sqlite-shm", "save.sqlite-journal", "save.sqlite"):
            try:
                (Path(tmp_dir) / fn).unlink(missing_ok=True)
            except OSError:
                pass
        try:
            os.rmdir(tmp_dir)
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


def _extract_zip_container(data: bytes, _zip_depth: int = 0) -> dict[str, Any]:
    """Read-only bounded extraction from ZIP-packaged save containers (max depth 1 — no zip-in-zip)."""
    if _zip_depth >= 1:
        return {}
    out: dict[str, Any] = {}
    total_read = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            members = [
                info for info in zf.infolist()[:32]
                if not info.is_dir() and 0 < info.file_size <= _MAX_SAVE_BYTES
                and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                and Path(info.filename).suffix.lower() in (".json", ".xml", ".ini", ".cfg")
                and ".backup." not in info.filename.lower()
            ]
            for info in members[:8]:
                rem = _MAX_SAVE_BYTES - total_read
                if rem <= 0 or len(out) >= _MAX_FLAT_KEYS:
                    break
                with zf.open(info, "r") as mf:
                    inner = mf.read(rem + 1)
                if len(inner) > rem:
                    break
                total_read += len(inner)
                safe_name = Path(info.filename).name or "save"
                sub_fmt, sub_fields = extract_fields(Path(safe_name), inner, _zip_depth=_zip_depth + 1)
                if sub_fmt not in ("binary", "zip", "sqlite") and sub_fields:
                    stem = _SAFE_ID_RE.sub("_", Path(safe_name).stem.lower()).strip("_") or "save"
                    for k, v in sub_fields.items():
                        out[f"{stem}.{k}"] = v
                        if len(out) >= _MAX_FLAT_KEYS:
                            break
    except Exception:
        pass
    return out


def extract_fields(path: Path, data: bytes, _zip_depth: int = 0) -> tuple[str, dict[str, Any]]:
    raw = _unwrap_compressed(data)
    fmt = detect_save_format(path, raw)
    try:
        if fmt == "json":
            b64 = _try_base64_json(raw)
            if b64 is not None:
                return fmt, _flatten_mapping(json.loads(_decode_text_bytes(b64)))
            try:
                return fmt, _flatten_mapping(json.loads(_decode_text_bytes(raw)))
            except Exception:
                pref = _try_prefixed_json(raw)
                if pref is not None:
                    return fmt, _flatten_mapping(pref)
                raise
        if fmt == "ini":
            return fmt, _extract_ini(raw)
        if fmt == "xml":
            is_utf16_like = raw.startswith((b"\xff\xfe", b"\xfe\xff", b"<\x00", b"\x00<"))
            strict_utf8 = False
            if not is_utf16_like:
                try:
                    raw.decode("utf-8-sig")
                    strict_utf8 = True
                except UnicodeDecodeError:
                    strict_utf8 = False
            if is_utf16_like or not strict_utf8:
                try:
                    return fmt, _extract_xml(raw)
                except Exception:
                    pass
            return fmt, _extract_xml(_decode_text_bytes(raw))
        if fmt == "sqlite":
            if _zip_depth >= 1:
                return "binary", {}
            return fmt, _extract_sqlite(raw, source_path=(None if raw is not data else path))
        if fmt == "gvas":
            return fmt, _extract_gvas(raw)
        if fmt == "msgpack":
            mp = _try_msgpack(path, raw)
            if mp is not None:
                return fmt, _flatten_mapping(mp)
        if fmt == "zip":
            if _zip_depth >= 1:
                return "binary", {}
            return fmt, _extract_zip_container(raw, _zip_depth=_zip_depth)
    except Exception:
        pass
    return fmt, {}


def _is_interesting_field(key: str, val: Any) -> bool:
    if not key or len(key) > 120 or _NOISE_KEY_RE.search(key):
        return False
    # Never let numeric SteamID / AccountID segments inside JSON keys become fact paths or IDs
    if _STEAM_ANY_ID_RE.search(key) or any(_STEAM_ID_SEG_RE.fullmatch(seg) for seg in key.split(".")):
        return False
    if isinstance(val, bool):
        return False
    if isinstance(val, int):
        if 1_400_000_000 <= val <= 2_500_000_000:
            return False
        return -1_000_000 <= val <= 100_000_000
    if isinstance(val, float):
        if not math.isfinite(val):
            return False
        if 1_400_000_000.0 <= val <= 2_500_000_000.0:
            return False
        return -1_000_000.0 <= val <= 100_000_000.0
    if isinstance(val, str):
        if len(val) < 2 or len(val) > 64:
            return False
        if "/" in val or "\\" in val or "://" in val or "@" in val:
            return False
        if re.fullmatch(r"[0-9a-fA-F-]{16,}", val) or _STEAM_ANY_ID_RE.search(val):
            return False
        if re.search(r"_\d{8,}$", val):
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
    leaf_toks, _ = _key_tokens(key)
    if isinstance(val, str):
        if leaf_toks & set(_PLACE_HINTS):
            return "place", "flag", _KNOWN_LABELS["location"][1]
        if leaf_toks & set(_CHAPTER_HINTS) or leaf == "mission_name":
            return "chapter", "book", _KNOWN_LABELS["chapter"][1]
        if leaf_toks & set(_OBJ_HINTS):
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


def _detect_cloud_conflict(candidates: list[dict[str, Any]], *, lang_code: str = "en") -> Optional[dict[str, Any]]:
    """Strictly read-only Steam Cloud conflict detector comparing remotecache.vdf vs local file stats.

    Zero writes to game folders or userdata. Uses 120s upload-latency tolerance and optional
    bounded SHA-1 confirmation when sizes match so normal uploads or copy-touched timestamps
    never trigger false positives.
    """
    local_newer = 0
    cloud_newer = 0
    explicit_conflict = 0
    max_delta_sec = 0
    latest_local_ts = 0
    latest_cloud_ts = 0
    sha_checks = 0

    for c in candidates:
        vdf = c.get("vdf")
        if not isinstance(vdf, dict):
            continue
        syncstate = int(vdf.get("syncstate") or 0)
        v_loc = int(vdf.get("localtime") or 0)
        v_rem = int(vdf.get("remotetime") or 0)
        v_sz = int(vdf.get("size") or 0)
        v_sha = str(vdf.get("sha") or "")

        if c.get("missing_local"):
            if syncstate == 2 and _has_real_cloud_copy(vdf):
                cloud_newer += 1
                latest_cloud_ts = max(latest_cloud_ts, v_rem or v_loc)
            continue

        mtime = int(c.get("mtime") or 0)
        size = int(c.get("size") or 0)
        if mtime > 0:
            latest_local_ts = max(latest_local_ts, mtime)
        if v_rem > 0:
            latest_cloud_ts = max(latest_cloud_ts, v_rem)

        if syncstate == 4:
            explicit_conflict += 1
            max_delta_sec = max(max_delta_sec, abs(mtime - (v_rem or v_loc)))
            continue
        if syncstate == 3:
            local_newer += 1
            max_delta_sec = max(max_delta_sec, max(0, mtime - max(v_loc, v_rem)))
            continue
        if syncstate == 2:
            if _has_real_cloud_copy(vdf):
                cloud_newer += 1
                max_delta_sec = max(max_delta_sec, max(0, v_rem - mtime))
            continue

        # Heuristic skew check when Steam hasn't updated syncstate yet (e.g. offline play or external restore)
        ref_cloud = max(v_loc, v_rem)
        is_loc_skew = bool(
            (ref_cloud > 0 and mtime > ref_cloud + 120)
            or (v_sz > 0 and size != v_sz and v_loc > 0 and mtime > v_loc + 15)
        )
        is_cld_skew = bool(v_rem > 0 and mtime > 0 and v_rem > mtime + 120 and (v_loc == 0 or v_rem > v_loc + 120))

        # If size matches and SHA-1 matches remotecache.vdf, bytes are identical — ignore timestamp-only touch!
        if (is_loc_skew or is_cld_skew) and v_sha and v_sz > 0 and size == v_sz and c.get("path") is not None:
            if sha_checks >= 4:
                # Synced same-size file beyond bounded SHA-1 budget: avoid false-positive conflict alerts
                if syncstate == 1:
                    continue
            else:
                sha_checks += 1
                try:
                    raw = bounded_read_bytes(c["path"], max_bytes=_MAX_SAVE_BYTES)
                    if hashlib.sha1(raw).hexdigest().lower() == v_sha:
                        continue
                except Exception:
                    pass

        if is_loc_skew:
            local_newer += 1
            max_delta_sec = max(max_delta_sec, max(0, mtime - ref_cloud))
        elif is_cld_skew:
            cloud_newer += 1
            max_delta_sec = max(max_delta_sec, max(0, v_rem - mtime))

    if explicit_conflict > 0 or (local_newer > 0 and cloud_newer > 0):
        state = "conflict"
        affected = explicit_conflict + local_newer + cloud_newer
    elif local_newer > 0:
        state = "local_newer"
        affected = local_newer
    elif cloud_newer > 0:
        state = "cloud_newer"
        affected = cloud_newer
    else:
        return None

    texts = _CLOUD_CONFLICT_TEXT[state]
    return {
        "state": state,
        "files_count": affected,
        "delta_minutes": max(0, int(max_delta_sec // 60)),
        "local_ts": latest_local_ts,
        "cloud_ts": latest_cloud_ts,
        "text": texts.get(lang_code) or texts["en"],
        "texts": dict(texts),
    }


def _is_human_diff_item(d: dict[str, Any]) -> bool:
    key_l = str(d.get("key") or "").lower()
    if key_l.endswith(".tagname") or key_l.endswith(".name"):
        return False
    for side in (d.get("before"), d.get("after")):
        if isinstance(side, str) and (side.count(".") >= 2 or "::" in side):
            return False
    return True


def _build_session_diff(
    discovered: list[dict[str, Any]],
    *,
    playtime_delta_min: int = 0,
    lang_code: str = "en",
    appid: str = "",
    loc_deadline: Optional[float] = None,
) -> tuple[str, dict[str, str], list[dict[str, Any]]]:
    """Build a human-readable 7-language one-liner summarizing what changed since last session."""
    if not discovered and playtime_delta_min <= 0:
        return "", {}, []

    def _priority(d: dict[str, Any]) -> tuple[int, str]:
        role = str(d.get("role") or "fact")
        key_l = str(d.get("key") or "").lower()
        leaf_toks, _ = _key_tokens(key_l)
        if role == "chapter" or (leaf_toks & set(_CHAPTER_HINTS)):
            return (0, key_l)
        if role == "place" or (leaf_toks & set(_PLACE_HINTS)):
            return (1, key_l)
        if leaf_toks & {"level", "rank", "stage", "floor", "day"}:
            return (2, key_l)
        if role == "objective" or (leaf_toks & set(_OBJ_HINTS)):
            return (3, key_l)
        return (4, key_l)

    valid_items = [
        d for d in discovered
        if isinstance(d, dict) and d.get("key") and d.get("before") is not None and d.get("after") is not None
    ]
    human_items = [d for d in valid_items if _is_human_diff_item(d)]
    pool_items = human_items if human_items else valid_items
    pool_items.sort(key=_priority)
    picked = pool_items[:3] if playtime_delta_min <= 0 else pool_items[:2]

    all_langs: dict[str, str] = {}
    if loc_deadline is None:
        loc_deadline = time.monotonic() + 0.45
    ordered_langs = [lang_code] + [c for c in community_readers.LANGS if c != lang_code]
    for code in ordered_langs:
        chunks: list[str] = []
        for d in picked:
            role = str(d.get("role") or "fact")
            labels = d.get("labels") if isinstance(d.get("labels"), dict) else {}
            lbl = _clean_text(str(labels.get(code) or labels.get("en") or d.get("label") or d.get("key", "")), 28)
            b_txt = _humanize_value(d.get("before"), appid=appid, lang_code=code, max_len=34, loc_deadline=loc_deadline)
            a_txt = _humanize_value(d.get("after"), appid=appid, lang_code=code, max_len=34, loc_deadline=loc_deadline)
            if not b_txt or not a_txt or b_txt == a_txt:
                continue
            # Places read naturally without redundant "Location / Локация" prefix
            if role == "place":
                chunks.append(f"{b_txt} → {a_txt}")
            elif lbl:
                chunks.append(f"{lbl} {b_txt} → {a_txt}")
            else:
                chunks.append(f"{b_txt} → {a_txt}")
        if playtime_delta_min > 0:
            pt_chunk = _format_playtime_delta(playtime_delta_min, code)
            if pt_chunk:
                chunks.append(pt_chunk)
        if chunks:
            prefix = _SESSION_DIFF_PREFIX.get(code, _SESSION_DIFF_PREFIX["en"])
            all_langs[code] = (prefix + " · ".join(chunks))[:180]

    if not all_langs:
        return "", {}, []

    items_out = [
        {
            "key": d.get("key", ""),
            "role": d.get("role", "fact"),
            "label": (d.get("labels") or {}).get(lang_code) or d.get("label") or d.get("key", ""),
            "before": _humanize_value(d.get("before"), appid=appid, lang_code=lang_code, max_len=34, loc_deadline=loc_deadline),
            "after": _humanize_value(d.get("after"), appid=appid, lang_code=lang_code, max_len=34, loc_deadline=loc_deadline),
        }
        for d in picked
    ]
    chosen_text = all_langs.get(lang_code) or all_langs.get("en") or ""
    if not chosen_text:
        return "", {}, []
    return chosen_text, all_langs, items_out


_REL_TIME_I18N: dict[str, tuple[str, str, str, str]] = {
    "en": ("today", "yesterday", "{n} d ago", "{n} mo ago"),
    "ru": ("сегодня", "вчера", "{n} дн. назад", "{n} мес. назад"),
    "uk": ("сьогодні", "вчора", "{n} дн. тому", "{n} міс. тому"),
    "de": ("heute", "gestern", "vor {n} T.", "vor {n} Mon."),
    "es": ("hoy", "ayer", "hace {n} d", "hace {n} mes."),
    "pt-br": ("hoje", "ontem", "há {n} d", "há {n} m"),
    "zh-cn": ("今天", "昨天", "{n} 天前", "{n} 个月前"),
}


def _format_rel_time(ts: int, now_ts: float, lang_code: str) -> str:
    if ts <= 0:
        return ""
    days = int(max(0.0, now_ts - ts) / 86400.0)
    today_s, yest_s, days_tpl, mo_tpl = _REL_TIME_I18N.get(lang_code, _REL_TIME_I18N["en"])
    if days == 0:
        return today_s
    if days == 1:
        return yest_s
    if days < 365:
        return days_tpl.format(n=days)
    return mo_tpl.format(n=max(1, round(days / 30)))


def _build_where_summary_full(
    chosen_fields: dict[str, Any],
    discovered: list[dict[str, Any]],
    *,
    appid: str = "",
    last_saved_ts: int = 0,
    now_ts: float = 0.0,
    lang_code: str = "en",
    card_hint: Optional[dict[str, Any]] = None,
    loc_deadline: Optional[float] = None,
) -> tuple[str, dict[str, str], dict[str, str], str]:
    """Build a concise 7-language header summary: human place + chapter/percent (if proven) + relative save time."""
    raw_place: Any = None
    raw_chapter: Optional[int | str] = None
    raw_percent: Optional[int] = None

    # 1. Prefer proven discovered fields
    for d in discovered:
        if not isinstance(d, dict):
            continue
        role = str(d.get("role") or "")
        leaf_toks, _ = _key_tokens(str(d.get("key") or ""))
        val = d.get("after")
        if raw_place is None and role == "place" and isinstance(val, str) and val and val.count(".") < 2 and "::" not in val:
            raw_place = val
        if raw_chapter is None and (role == "chapter" or bool(leaf_toks & set(_CHAPTER_HINTS))):
            if isinstance(val, (int, float)) and not isinstance(val, bool) and 0 <= val <= 999:
                raw_chapter = int(val)
            elif isinstance(val, str) and val:
                m_ch = _CHAPTER_TAG_RE.search(val)
                if m_ch:
                    raw_chapter = int(m_ch.group(1))
                elif val.count(".") < 2 and "::" not in val:
                    raw_chapter = val

    # 2. Scan newest snapshot fields for place, chapter, or completion percent
    if isinstance(chosen_fields, dict):
        for k, v in chosen_fields.items():
            kl = k.lower()
            leaf_toks, full_toks = _key_tokens(k)
            if raw_place is None and isinstance(v, str) and v and not kl.endswith(".tagname"):
                if (leaf_toks & set(_PLACE_HINTS)) and v.count(".") < 2 and "::" not in v:
                    raw_place = v
            if raw_chapter is None:
                if leaf_toks & set(_CHAPTER_HINTS):
                    if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= 999:
                        raw_chapter = int(v)
                    elif isinstance(v, str) and v:
                        m_ch = _CHAPTER_TAG_RE.search(v)
                        if m_ch:
                            raw_chapter = int(m_ch.group(1))
                elif isinstance(v, str) and ("progress" in full_toks):
                    m_ch = _CHAPTER_TAG_RE.search(v)
                    if m_ch:
                        raw_chapter = int(m_ch.group(1))
            if raw_percent is None and (leaf_toks & {"percent", "completion"}):
                if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 100:
                    raw_percent = int(round(v))

    hint_place = _clean_text(str((card_hint or {}).get("place") or ""), 48)
    hint_chap = _clean_text(str((card_hint or {}).get("chapter") or ""), 28)
    hint_pct = _clean_text(str((card_hint or {}).get("progress") or ""), 20)

    chap_labels = _KNOWN_LABELS["chapter"][1]
    all_langs: dict[str, str] = {}
    core_langs: dict[str, str] = {}
    if loc_deadline is None:
        loc_deadline = time.monotonic() + 0.45
    ordered_langs = [lang_code] + [c for c in community_readers.LANGS if c != lang_code]
    for code in ordered_langs:
        core_parts: list[str] = []
        p_txt = (
            _humanize_value(raw_place, appid=appid, lang_code=code, max_len=40, loc_deadline=loc_deadline)
            if raw_place is not None
            else ""
        )
        if not p_txt and hint_place:
            p_txt = hint_place
        if p_txt:
            core_parts.append(p_txt)
        if raw_chapter is not None:
            if isinstance(raw_chapter, int):
                core_parts.append(f"{chap_labels.get(code, 'Chapter')} {raw_chapter}")
            else:
                ch_txt = _humanize_value(raw_chapter, appid=appid, lang_code=code, max_len=32, loc_deadline=loc_deadline)
                if ch_txt:
                    core_parts.append(ch_txt)
        elif hint_chap:
            core_parts.append(hint_chap)
        if raw_percent is not None:
            core_parts.append(f"{raw_percent}%")
        elif hint_pct:
            core_parts.append(hint_pct)
        if core_parts:
            core_langs[code] = " · ".join(core_parts)[:110]
        parts = list(core_parts)
        if last_saved_ts > 0:
            rel_t = _format_rel_time(last_saved_ts, now_ts, code)
            if rel_t:
                parts.append(rel_t)
        if parts:
            all_langs[code] = " · ".join(parts)[:140]

    raw_place_safe = ""
    if isinstance(raw_place, str) and raw_place.strip():
        cand_raw = _clean_text(raw_place, 64)
        if cand_raw and "/" not in cand_raw and "\\" not in cand_raw and not _STEAM_ANY_ID_RE.search(cand_raw):
            raw_place_safe = cand_raw

    chosen_where = all_langs.get(lang_code) or all_langs.get("en") or ""
    if not chosen_where:
        return "", {}, {}, raw_place_safe
    return chosen_where, all_langs, core_langs, raw_place_safe


def _build_where_summary(
    chosen_fields: dict[str, Any],
    discovered: list[dict[str, Any]],
    *,
    appid: str = "",
    last_saved_ts: int = 0,
    now_ts: float = 0.0,
    lang_code: str = "en",
    card_hint: Optional[dict[str, Any]] = None,
) -> tuple[str, dict[str, str]]:
    """Build a concise 7-language header summary: human place + chapter/percent (if proven) + relative save time."""
    chosen_where, all_langs, _, _ = _build_where_summary_full(
        chosen_fields, discovered, appid=appid, last_saved_ts=last_saved_ts,
        now_ts=now_ts, lang_code=lang_code, card_hint=card_hint,
    )
    return chosen_where, all_langs


def _build_stale_save_recap(
    core_where_labels: dict[str, str],
    *,
    last_saved_ts: int,
    now_ts: float,
    lang_code: str = "en",
    card_hint: Optional[dict[str, Any]] = None,
) -> tuple[int, str, dict[str, str]]:
    """Build a strictly factual 7-language 'Quick recap' hint for saves older than 6 months (>= 180 days)."""
    if last_saved_ts <= 0 or now_ts <= last_saved_ts:
        return 0, "", {}
    age_days = int((now_ts - last_saved_ts) // 86400)
    if age_days < _STALE_SAVE_DAYS or age_days > 20 * 365:
        return 0, "", {}
    hint_obj = _clean_text(str((card_hint or {}).get("objective") or ""), 48)
    all_langs: dict[str, str] = {}
    for code in community_readers.LANGS:
        age_txt = _format_rel_time(last_saved_ts, now_ts, code)
        if not age_txt:
            continue
        where_core = str(core_where_labels.get(code) or core_where_labels.get("en") or "").strip()
        if hint_obj and hint_obj.lower() not in where_core.lower():
            where_core = f"{where_core} · {hint_obj}" if where_core else hint_obj
        if where_core:
            tpl = _STALE_RECAP_TPL.get(code, _STALE_RECAP_TPL["en"])
            all_langs[code] = tpl.format(age=age_txt, where=where_core)[:180]
        else:
            tpl_fb = _STALE_RECAP_FALLBACK_TPL.get(code, _STALE_RECAP_FALLBACK_TPL["en"])
            all_langs[code] = tpl_fb.format(age=age_txt)[:180]
    chosen = all_langs.get(lang_code) or all_langs.get("en") or ""
    if not chosen:
        return 0, "", {}
    return age_days, chosen, all_langs


def observe_save_radar(
    data_dir: Path | str,
    appid: Any,
    *,
    extra_userdata: Optional[list] = None,
    last_played_ts: Optional[int] = None,
    now: Optional[float] = None,
    game_name: str = "",
    shortcut_info: Optional[dict[str, Any]] = None,
    playtime_minutes: Optional[int] = None,
    card_hint: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Scan local Steam/Non-Steam/Emulator saves for ``appid`` (read-only), update field baseline, return safe summary.

    Never raises; never exposes paths, SteamIDs, or usernames.
    """
    try:
        if isinstance(appid, bool) or not valid_appid(appid):
            return {}
        aid = str(int(appid))
        all_candidates = discover_save_files(
            aid, extra_userdata=extra_userdata, game_name=game_name,
            shortcut_info=shortcut_info, data_dir=data_dir,
        )
        if not all_candidates:
            return {}

        lang_code = _common.lang()
        candidates = [c for c in all_candidates if not c.get("missing_local")]
        if not candidates:
            cloud_conflict = _detect_cloud_conflict(all_candidates, lang_code=lang_code)
            if cloud_conflict:
                return {
                    "save_files_count": 0,
                    "backup_ready": False,
                    "cloud_conflict": cloud_conflict,
                }
            return {}

        ts_now = float(now if now is not None else time.time())
        root = Path(data_dir)
        store_path = root / "save_radar.json"
        try:
            _st = store_path.lstat()
            store_sig = (_st.st_mtime_ns, _st.st_size)
        except OSError:
            store_sig = (0, 0)
        cand_fp = (
            len(all_candidates),
            tuple(
                (
                    str(c.get("path") or ""),
                    int(c.get("mtime_ns") or c.get("mtime") or 0),
                    int(c.get("size") or 0),
                    bool(c.get("missing_local")),
                    (
                        int((c.get("vdf") or {}).get("localtime") or 0),
                        int((c.get("vdf") or {}).get("remotetime") or 0),
                        int((c.get("vdf") or {}).get("syncstate") or 0),
                        str((c.get("vdf") or {}).get("sha") or ""),
                    ) if isinstance(c.get("vdf"), dict) else None,
                )
                for c in all_candidates[:8]
            ),
        )
        hint_fp = (
            str((card_hint or {}).get("place") or ""),
            str((card_hint or {}).get("chapter") or ""),
            str((card_hint or {}).get("progress") or ""),
            str((card_hint or {}).get("objective") or ""),
        ) if isinstance(card_hint, dict) else None
        # M7 battery optimization: check cache BEFORE SHA-1 conflict checks and 6x16 MiB save parsing
        cache_key_base = (
            os.path.normcase(os.path.abspath(str(root))),
            aid,
            lang_code,
            last_played_ts,
            playtime_minutes,
            hint_fp,
            int(ts_now // 60),
            cand_fp,
        )
        cache_key = (cache_key_base, store_sig)
        with _LOCK:
            cached = _OBSERVE_CACHE.get(cache_key)
        if cached is not None:
            return copy.deepcopy(cached)

        cloud_conflict = _detect_cloud_conflict(all_candidates, lang_code=lang_code)

        known_uids = {str(c["_uid"]) for c in all_candidates if c.get("_uid")} | _local_steam_uids(extra_userdata)
        newest = candidates[0]
        last_saved_ts = int(newest["mtime"])
        preview_files = [
            {
                "name": _mask_rel_path(c["rel_path"], known_uids=known_uids).rsplit("/", 1)[-1][:64],
                "root": c.get("root_label") or c.get("community_root") or f"root{c['root_id']}",
                "size": int(c["size"]),
                "mtime": int(c["mtime"]),
            }
            for c in candidates[:6]
        ]
        result: dict[str, Any] = {
            "save_files_count": len(candidates),
            "save_files_more": max(0, len(candidates) - len(preview_files)),
            "last_saved_ts": last_saved_ts,
            "last_saved_text": steam_local_facts.format_relative_time(last_saved_ts, now=ts_now) if last_saved_ts > 0 else "",
            "backup_ready": True,
            "save_files_preview": preview_files,
        }
        if cloud_conflict:
            result["cloud_conflict"] = cloud_conflict
        # Only report unsaved session time when last_played_ts is plausibly within the same session
        # (15 min .. 6 hours after save mtime); never clamp stale multi-day/month gaps to a fake 1440 min!
        if (
            isinstance(last_played_ts, int)
            and not isinstance(last_played_ts, bool)
            and last_saved_ts > 0
            and (last_saved_ts + _UNSAVED_GAP_MIN_SEC) < last_played_ts <= (last_saved_ts + _UNSAVED_GAP_MAX_SEC)
            and (ts_now - last_played_ts) < 30 * 86400
        ):
            result["unsaved_play_minutes"] = (last_played_ts - last_saved_ts) // 60

        # Inspect top candidates (up to 6) with stable-read verification (never ingest mid-write torn saves!).
        # If candidates[0] (newest) is locked or actively changing, do NOT fall back to an older slot to mutate baseline!
        open_slots: list[tuple[dict[str, Any], str, dict[str, Any]]] = []
        chosen_fmt = ""
        newest_unreadable = False
        for idx_c, cand in enumerate(candidates[:6]):
            stable = _read_stable_bytes(
                cand["path"],
                max_bytes=_MAX_SAVE_BYTES,
                expected_size=int(cand.get("size") or 0),
                retries=1,
            )
            if stable is None:
                if idx_c == 0:
                    newest_unreadable = True
                    break
                continue
            raw, st_read = stable
            cand = dict(cand)
            cand["mtime"] = int(st_read.st_mtime) if st_read.st_mtime > 0 else cand["mtime"]
            cand["mtime_ns"] = int(st_read.st_mtime_ns)
            cand["size"] = int(st_read.st_size)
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
        instant_is_cross_slot = False
        if len(open_slots) >= 2:
            same_fmt = [s for s in open_slots if s[1] == chosen_fmt]
            if len(same_fmt) >= 2:
                older_cand, _, older_fields = same_fmt[-1]
                if older_cand["rel_path"] != chosen["rel_path"] or older_cand["mtime"] != chosen["mtime"]:
                    instant_diff = _diff_fields(older_fields, chosen_fields)
                    instant_is_cross_slot = older_cand["rel_path"] != chosen["rel_path"]

        def _is_cross_slot_regression(items: list[dict[str, Any]]) -> bool:
            mono = set(_MONOTONIC_STAT_TOKENS)
            for it in items:
                if not isinstance(it, dict):
                    continue
                leaf_toks, _ = _key_tokens(str(it.get("key") or ""))
                b, a = it.get("before"), it.get("after")
                if (
                    isinstance(b, (int, float)) and not isinstance(b, bool)
                    and isinstance(a, (int, float)) and not isinstance(a, bool)
                    and a < b
                    and bool(leaf_toks & mono)
                ):
                    return True
            return False

        result["save_format"] = chosen_fmt
        pt_valid = isinstance(playtime_minutes, int) and not isinstance(playtime_minutes, bool) and playtime_minutes >= 0
        playtime_delta = 0
        # Single shared wall-clock budget for all cold UE .locres/.pak reads inside this observe call
        loc_deadline = time.monotonic() + 0.45

        # Attach last backup info + track playtime delta (even for binary saves!)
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
            prev_pt = _existing_entry.get("last_playtime_minutes")
            if pt_valid:
                if isinstance(prev_pt, int) and playtime_minutes > prev_pt:
                    playtime_delta = min(24 * 60, playtime_minutes - prev_pt)
                elif isinstance(_existing_entry.get("playtime_delta_minutes"), int):
                    playtime_delta = max(0, min(24 * 60, int(_existing_entry["playtime_delta_minutes"])))

        if newest_unreadable:
            # Newest save is locked or mid-write: preserve stored state without rolling back progress!
            stored_disc = _existing_entry.get("discovered") if isinstance(_existing_entry.get("discovered"), list) else []
            stored_fields = _existing_entry.get("fields") if isinstance(_existing_entry.get("fields"), dict) else {}
            if stored_disc and bool(_existing_entry.get("diff_reliable", True)):
                diff_text, diff_labels, diff_items = _build_session_diff(
                    stored_disc, playtime_delta_min=playtime_delta, lang_code=lang_code, appid=aid,
                    loc_deadline=loc_deadline,
                )
                if diff_text:
                    result["session_diff_text"] = diff_text
                    result["session_diff_labels"] = diff_labels
                    result["session_diff_items"] = diff_items
            where_text, where_labels, where_core, raw_place_safe = _build_where_summary_full(
                stored_fields, stored_disc, appid=aid, last_saved_ts=last_saved_ts,
                now_ts=ts_now, lang_code=lang_code, card_hint=card_hint, loc_deadline=loc_deadline,
            )
            if where_text:
                result["where_summary"] = where_text
                result["where_summary_labels"] = where_labels
            if raw_place_safe:
                result["raw_place"] = raw_place_safe
            stale_days, stale_recap, stale_labels = _build_stale_save_recap(
                where_core, last_saved_ts=last_saved_ts, now_ts=ts_now, lang_code=lang_code, card_hint=card_hint,
            )
            if stale_days >= _STALE_SAVE_DAYS and stale_recap:
                result["stale_save_days"] = stale_days
                result["stale_save_recap"] = stale_recap
                result["stale_save_recap_labels"] = stale_labels
            return result

        if chosen_fmt in ("json", "ini", "xml", "sqlite", "gvas", "msgpack", "zip") and chosen_fields:
            slot_pattern = _infer_slot_pattern([s[0]["rel_path"] for s in open_slots if s[1] == chosen_fmt], chosen["rel_path"])
            if slot_pattern and known_uids:
                masked_pat = _mask_rel_path(slot_pattern, placeholder="YOUR_STEAM_ID", known_uids=known_uids)
                if "YOUR_STEAM_ID" in masked_pat:
                    slot_pattern = ""
            masked_rel = _mask_rel_path(chosen["rel_path"], placeholder="YOUR_STEAM_ID", known_uids=known_uids)
            masked_parts = masked_rel.split("/")
            dir_parts, masked_base = masked_parts[:-1], masked_parts[-1]
            has_acct_seg = "YOUR_STEAM_ID" in dir_parts
            has_embedded_id_in_dir = any("YOUR_STEAM_ID" in d and d != "YOUR_STEAM_ID" for d in dir_parts)
            has_pure_id_file = (masked_base == "YOUR_STEAM_ID")
            has_inline_id_in_filename = ("YOUR_STEAM_ID" in masked_base) and (not has_pure_id_file)
            if has_inline_id_in_filename and not slot_pattern and masked_base.count("YOUR_STEAM_ID") == 1:
                derived_pat = masked_base.replace("YOUR_STEAM_ID", "*")
                if len(re.findall(r"[A-Za-z]", derived_pat.split("*", 1)[0])) >= 2:
                    try:
                        community_readers._validate_slot_pattern(derived_pat)
                        slot_pattern = derived_pat
                    except ValueError:
                        pass
            sig = f"{masked_rel}:{chosen.get('mtime_ns') or chosen['mtime']}:{chosen['size']}"
            with _LOCK:
                store = _load_store(root)
                entry = store.get(aid) or {}
                prev_sig = entry.get("sig")
                prev_rel = str(entry.get("rel_path") or "")
                prev_fields = entry.get("fields") if isinstance(entry.get("fields"), dict) else None
                discovered = entry.get("discovered") if isinstance(entry.get("discovered"), list) else []
                diff_reliable = bool(entry.get("diff_reliable", True))
                prev_backup = entry.get("last_backup")
                stored_pt = entry.get("last_playtime_minutes")
                stored_pt_delta = int(entry.get("playtime_delta_minutes") or 0)
                if pt_valid and isinstance(stored_pt, int) and playtime_minutes > stored_pt:
                    stored_pt_delta = min(24 * 60, playtime_minutes - stored_pt)
                playtime_delta = stored_pt_delta

                if prev_fields is None:
                    discovered = instant_diff
                    diff_reliable = not (instant_is_cross_slot and _is_cross_slot_regression(instant_diff))
                    entry = {
                        "sig": sig,
                        "format": chosen_fmt,
                        "community_root": chosen.get("community_root"),
                        "rel_path": masked_rel,
                        "fields": chosen_fields,
                        "discovered": discovered,
                        "diff_reliable": diff_reliable,
                        "snapshots": 2 if discovered else 1,
                        "updated_at": ts_now,
                    }
                    if has_acct_seg:
                        entry["account_dir_wildcard"] = True
                    if slot_pattern:
                        entry["slot_pattern"] = slot_pattern
                    if pt_valid:
                        entry["last_playtime_minutes"] = int(playtime_minutes)
                        if stored_pt_delta > 0:
                            entry["playtime_delta_minutes"] = stored_pt_delta
                    if prev_backup:
                        entry["last_backup"] = prev_backup
                    store[aid] = entry
                    _save_store(root, store)
                elif prev_sig != sig:
                    same_slot = bool(prev_rel and prev_rel == masked_rel)
                    step_diff = _diff_fields(prev_fields, chosen_fields)
                    if step_diff:
                        discovered = step_diff
                        diff_reliable = same_slot or not _is_cross_slot_regression(step_diff)
                    elif instant_diff:
                        discovered = instant_diff
                        diff_reliable = not (instant_is_cross_slot and _is_cross_slot_regression(instant_diff))
                    entry = {
                        "sig": sig,
                        "format": chosen_fmt,
                        "community_root": chosen.get("community_root"),
                        "rel_path": masked_rel,
                        "fields": chosen_fields,
                        "discovered": discovered,
                        "diff_reliable": diff_reliable,
                        "snapshots": int(entry.get("snapshots") or 1) + 1,
                        "updated_at": ts_now,
                    }
                    if has_acct_seg:
                        entry["account_dir_wildcard"] = True
                    if slot_pattern:
                        entry["slot_pattern"] = slot_pattern
                    if pt_valid:
                        entry["last_playtime_minutes"] = int(playtime_minutes)
                        if stored_pt_delta > 0:
                            entry["playtime_delta_minutes"] = stored_pt_delta
                    if prev_backup:
                        entry["last_backup"] = prev_backup
                    store[aid] = entry
                    _save_store(root, store)
                elif (
                    (not discovered and instant_diff)
                    or (slot_pattern and entry.get("slot_pattern") != slot_pattern)
                    or (entry.get("rel_path") != masked_rel)
                    or (pt_valid and entry.get("last_playtime_minutes") != int(playtime_minutes))
                ):
                    if not discovered and instant_diff:
                        discovered = instant_diff
                        diff_reliable = not (instant_is_cross_slot and _is_cross_slot_regression(instant_diff))
                        entry["discovered"] = discovered
                        entry["diff_reliable"] = diff_reliable
                        entry["snapshots"] = max(2, int(entry.get("snapshots") or 1))
                    if slot_pattern:
                        entry["slot_pattern"] = slot_pattern
                    entry["rel_path"] = masked_rel
                    entry["sig"] = sig
                    if has_acct_seg:
                        entry["account_dir_wildcard"] = True
                    if pt_valid:
                        entry["last_playtime_minutes"] = int(playtime_minutes)
                        if stored_pt_delta > 0:
                            entry["playtime_delta_minutes"] = stored_pt_delta
                    entry["updated_at"] = ts_now
                    store[aid] = entry
                    _save_store(root, store)

                fmt_e = str(entry.get("format") or "")
                has_compilable_field = any(
                    isinstance(d, dict) and _valid_cr_path(fmt_e, str(d.get("key") or "")) is not None
                    for d in discovered
                )
                can_compile = bool(
                    discovered
                    and has_compilable_field
                    and fmt_e in ("json", "ini", "xml", "gvas", "sqlite", "msgpack")
                    and entry.get("community_root") in community_readers.ROOTS
                    and entry.get("rel_path")
                    and not has_embedded_id_in_dir
                    and not has_pure_id_file
                    and (not has_inline_id_in_filename or bool(slot_pattern))
                )
                result["snapshots"] = int(entry.get("snapshots") or 1)
                result["auto_reader_ready"] = can_compile
                result["discovered_count"] = len(discovered)
                result["instant_multi_slot"] = bool(instant_diff)
                if discovered:
                    valid_disc = [d for d in discovered if isinstance(d, dict)]
                    human_disc = [d for d in valid_disc if _is_human_diff_item(d)]
                    preview_src = human_disc if human_disc else valid_disc
                    result["discovered_count"] = len(preview_src)
                    result["discovered_preview"] = [
                        {
                            "key": d.get("key", ""),
                            "role": d.get("role", "fact"),
                            "label": (d.get("labels") or {}).get(lang_code) or d.get("label") or d.get("key", ""),
                            "before": _humanize_value(d.get("before"), appid=aid, lang_code=lang_code, max_len=36, loc_deadline=loc_deadline),
                            "after": _humanize_value(d.get("after"), appid=aid, lang_code=lang_code, max_len=36, loc_deadline=loc_deadline),
                        }
                        for d in preview_src[:8]
                    ]
                diff_src = discovered if diff_reliable else []
                diff_text, diff_labels, diff_items = _build_session_diff(
                    diff_src, playtime_delta_min=playtime_delta, lang_code=lang_code, appid=aid,
                    loc_deadline=loc_deadline,
                )
                if diff_text:
                    result["session_diff_text"] = diff_text
                    result["session_diff_labels"] = diff_labels
                    result["session_diff_items"] = diff_items
                where_text, where_labels, where_core, raw_place_safe = _build_where_summary_full(
                    chosen_fields,
                    discovered,
                    appid=aid,
                    last_saved_ts=last_saved_ts,
                    now_ts=ts_now,
                    lang_code=lang_code,
                    card_hint=card_hint,
                    loc_deadline=loc_deadline,
                )
                if where_text:
                    result["where_summary"] = where_text
                    result["where_summary_labels"] = where_labels
                if raw_place_safe:
                    result["raw_place"] = raw_place_safe
                stale_days, stale_recap, stale_labels = _build_stale_save_recap(
                    where_core, last_saved_ts=last_saved_ts, now_ts=ts_now, lang_code=lang_code, card_hint=card_hint,
                )
                if stale_days >= _STALE_SAVE_DAYS and stale_recap:
                    result["stale_save_days"] = stale_days
                    result["stale_save_recap"] = stale_recap
                    result["stale_save_recap_labels"] = stale_labels
        else:
            if pt_valid:
                with _LOCK:
                    store = _load_store(root)
                    entry = dict(store.get(aid) or {})
                    stored_pt = entry.get("last_playtime_minutes")
                    stored_pt_delta = int(entry.get("playtime_delta_minutes") or 0)
                    if isinstance(stored_pt, int) and playtime_minutes > stored_pt:
                        stored_pt_delta = min(24 * 60, playtime_minutes - stored_pt)
                    playtime_delta = stored_pt_delta
                    if entry.get("last_playtime_minutes") != int(playtime_minutes):
                        entry["format"] = chosen_fmt or entry.get("format") or "binary"
                        entry["last_playtime_minutes"] = int(playtime_minutes)
                        if stored_pt_delta > 0:
                            entry["playtime_delta_minutes"] = stored_pt_delta
                        entry["updated_at"] = ts_now
                        store[aid] = entry
                        _save_store(root, store)
            if playtime_delta > 0:
                diff_text, diff_labels, _ = _build_session_diff(
                    [], playtime_delta_min=playtime_delta, lang_code=lang_code, appid=aid,
                    loc_deadline=loc_deadline,
                )
                if diff_text:
                    result["session_diff_text"] = diff_text
                    result["session_diff_labels"] = diff_labels
            where_text, where_labels, where_core, raw_place_safe = _build_where_summary_full(
                chosen_fields,
                [],
                appid=aid,
                last_saved_ts=last_saved_ts,
                now_ts=ts_now,
                lang_code=lang_code,
                card_hint=card_hint,
                loc_deadline=loc_deadline,
            )
            if where_text:
                result["where_summary"] = where_text
                result["where_summary_labels"] = where_labels
            if raw_place_safe:
                result["raw_place"] = raw_place_safe
            stale_days, stale_recap, stale_labels = _build_stale_save_recap(
                where_core, last_saved_ts=last_saved_ts, now_ts=ts_now, lang_code=lang_code, card_hint=card_hint,
            )
            if stale_days >= _STALE_SAVE_DAYS and stale_recap:
                result["stale_save_days"] = stale_days
                result["stale_save_recap"] = stale_recap
                result["stale_save_recap_labels"] = stale_labels
        try:
            _st_after = store_path.lstat()
            final_store_sig = (_st_after.st_mtime_ns, _st_after.st_size)
        except OSError:
            final_store_sig = (0, 0)
        with _LOCK:
            if len(_OBSERVE_CACHE) >= _MAX_OBSERVE_CACHE:
                _OBSERVE_CACHE.clear()
            _OBSERVE_CACHE[(cache_key_base, final_store_sig)] = copy.deepcopy(result)
        return result
    except Exception:
        return {}


def _valid_cr_path(fmt: str, raw_key: str) -> Optional[str]:
    if fmt == "xml":
        parts = raw_key.split(".")
        if not 1 <= len(parts) <= 32:
            return None
        for idx, p in enumerate(parts):
            if idx > 0 and idx == len(parts) - 1 and p.startswith("@"):
                if not re.fullmatch(r"@[A-Za-z0-9_:-]+", p):
                    return None
            elif not re.fullmatch(r"[A-Za-z0-9_:-]+", p):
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
    extra_userdata: Optional[list] = None,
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
    if fmt not in ("json", "ini", "xml", "gvas", "sqlite", "msgpack") or croot not in community_readers.ROOTS or not rel or not isinstance(discovered, list) or not discovered:
        return None
    local_uids = _local_steam_uids(extra_userdata)
    masked_rel = _mask_rel_path(rel, placeholder="YOUR_STEAM_ID", known_uids=local_uids)
    masked_parts = masked_rel.split("/")
    dir_parts, masked_base = masked_parts[:-1], masked_parts[-1]
    has_acct_seg = ("YOUR_STEAM_ID" in dir_parts) or bool(entry.get("account_dir_wildcard"))
    has_embedded_id_in_dir = any("YOUR_STEAM_ID" in d and d != "YOUR_STEAM_ID" for d in dir_parts)
    has_pure_id_file = (masked_base == "YOUR_STEAM_ID")
    has_inline_id_in_filename = ("YOUR_STEAM_ID" in masked_base) and (not has_pure_id_file)
    slot_pat = entry.get("slot_pattern")
    if has_inline_id_in_filename and not slot_pat and masked_base.count("YOUR_STEAM_ID") == 1:
        derived_pat = masked_base.replace("YOUR_STEAM_ID", "*")
        if len(re.findall(r"[A-Za-z]", derived_pat.split("*", 1)[0])) >= 2:
            try:
                community_readers._validate_slot_pattern(derived_pat)
                slot_pat = derived_pat
            except ValueError:
                pass
    if for_share or has_acct_seg or has_inline_id_in_filename or has_embedded_id_in_dir or has_pure_id_file:
        rel = masked_rel
    if _STEAM_ANY_ID_RE.search(rel):
        return None
    if any(re.search(rf"(?<!\d){re.escape(u)}(?!\d)", rel) for u in local_uids):
        return None
    if has_embedded_id_in_dir or has_pure_id_file:
        return None
    if has_inline_id_in_filename and not (isinstance(slot_pat, str) and slot_pat):
        return None

    allow_set = {str(k) for k in selected_keys} if isinstance(selected_keys, (list, tuple, set)) and len(selected_keys) > 0 else None

    spec: dict[str, Any] = {
        "version": 1,
        "format": fmt,
        "root": croot,
        "path": rel,
        "facts": [],
    }
    if has_acct_seg:
        spec["account_dir_wildcard"] = True
    if isinstance(slot_pat, str) and slot_pat and not _STEAM_ANY_ID_RE.search(slot_pat) and not re.search(r"[0-9]{7,}", slot_pat):
        try:
            community_readers._validate_slot_pattern(slot_pat)
            spec["slot_pattern"] = slot_pat
        except ValueError:
            pass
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
    extra_userdata: Optional[list] = None,
) -> dict[str, Any]:
    """Compile and install the auto-discovered Community JSON Reader for ``appid``."""
    spec = build_auto_reader_spec(
        data_dir, appid, game_name=game_name, selected_keys=selected_keys,
        for_share=False, extra_userdata=extra_userdata,
    )
    if not spec:
        return {"ok": False, "error": "no_discovered_fields"}
    try:
        res = community_readers.import_reader_spec(Path(data_dir), int(appid), spec)
        if isinstance(res, dict) and res.get("ok"):
            with _LOCK:
                _OBSERVE_CACHE.clear()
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
    extra_userdata: Optional[list] = None,
) -> dict[str, Any]:
    """Write a shareable sanitized ``continue-reader-<appid>.json`` to Desktop/Downloads."""
    spec = build_auto_reader_spec(
        data_dir, appid, game_name=game_name, selected_keys=selected_keys,
        for_share=True, extra_userdata=extra_userdata,
    )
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
    shortcut_info: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Create a strictly read-only timestamped Save Backup ZIP on Desktop/Downloads.

    Never writes to game folders. Zero SteamIDs, usernames, or absolute paths in ZIP or response.
    """
    if isinstance(appid, bool) or not valid_appid(appid):
        return {"ok": False, "error": "invalid_appid"}
    aid = str(int(appid))
    candidates = [
        c for c in discover_save_files(
            aid, extra_userdata=extra_userdata, game_name=game_name,
            shortcut_info=shortcut_info, data_dir=data_dir,
        )
        if not c.get("missing_local") and c.get("path") is not None
    ]
    if not candidates:
        return {"ok": False, "error": "no_saves_found"}
    dest_info = _pick_export_dir(export_dir)
    if not dest_info:
        return {"ok": False, "error": "no_export_dir"}
    out_dir, loc_label = dest_info
    ts = time.localtime(now if now is not None else time.time())
    stem = f"continue-save-backup-{aid}-{time.strftime('%Y%m%d-%H%M%S', ts)}"
    fname = f"{stem}.zip"
    dest = out_dir / fname
    for seq in range(2, 100):
        if not dest.exists():
            break
        fname = f"{stem}-{seq}.zip"
        dest = out_dir / fname

    files_meta: list[dict[str, Any]] = []
    entries: list[tuple[str, bytes]] = []
    used_arc: set[str] = set()
    total_bytes = 0
    unstable_count = 0
    known_uids = {str(c["_uid"]) for c in candidates if c.get("_uid")} | _local_steam_uids(extra_userdata)
    for cand in candidates[:_MAX_BACKUP_FILES]:
        if total_bytes >= _MAX_BACKUP_TOTAL_BYTES:
            break
        cand_size = int(cand.get("size") or 0)
        if cand_size > 0 and total_bytes + cand_size > _MAX_BACKUP_TOTAL_BYTES:
            continue
        stable = _read_stable_bytes(
            cand["path"],
            max_bytes=min(_MAX_SAVE_BYTES, _MAX_BACKUP_TOTAL_BYTES - total_bytes),
            expected_size=cand_size,
            retries=2,
        )
        if stable is None:
            unstable_count += 1
            continue
        raw, _ = stable
        root_tag = cand.get("root_label") or cand.get("community_root") or f"root{cand['root_id']}"
        safe_rel = _mask_rel_path(cand["rel_path"], placeholder="user", known_uids=known_uids)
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

    if unstable_count > 0:
        return {"ok": False, "error": "save_in_use"}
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
                _OBSERVE_CACHE.clear()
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
