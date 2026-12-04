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

import json
import os
import re
import struct
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

from ddsaves._engines import bounded_read_bytes
from non_steam_resolver import _is_unsafe_path, normalize_title
from ui_i18n import date_text, t

_MAX_SFO_BYTES = 256 * 1024
_MAX_SFO_ENTRIES = 256
_MAX_DIR_SCAN = 256
_MAX_FIELD_CHARS = 180
_MAX_CUSTOM_ROOTS_BYTES = 64 * 1024
_MAX_CUSTOM_ROOTS = 16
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


def load_custom_emu_roots(data_dir: Optional[Path | str]) -> list[Path]:
    """Read optional user-configured custom emulator save folders from DATA/custom_emu_roots.json."""
    if data_dir is None:
        return []
    root = Path(data_dir)
    cfg = root / "custom_emu_roots.json"
    if _is_unsafe_path(cfg, root) or not cfg.is_file():
        return []
    try:
        raw = json.loads(bounded_read_bytes(cfg, max_bytes=_MAX_CUSTOM_ROOTS_BYTES).decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return []
    entries = raw.get("roots") if isinstance(raw, dict) else raw
    if not isinstance(entries, list):
        return []
    out: list[Path] = []
    for item in entries[:_MAX_CUSTOM_ROOTS]:
        if isinstance(item, str) and item.strip() and "\x00" not in item:
            out.append(Path(item.strip()))
        elif isinstance(item, dict) and isinstance(item.get("path"), str) and item["path"].strip() and "\x00" not in item["path"]:
            out.append(Path(item["path"].strip()))
    return out


def save_custom_emu_roots(data_dir: Path | str, roots: Any) -> dict[str, Any]:
    """Validate and atomically persist user-configured custom emulator save roots."""
    if not isinstance(roots, list):
        raise ValueError("roots must be a list")
    root = Path(data_dir)
    if _is_unsafe_path(root):
        raise ValueError("Unsafe data directory")
    root.mkdir(parents=True, exist_ok=True)
    dest = root / "custom_emu_roots.json"
    if _is_unsafe_path(dest, root):
        raise ValueError("Unsafe config path")
    clean: list[str] = []
    seen: set[str] = set()
    for item in roots[:_MAX_CUSTOM_ROOTS]:
        if not isinstance(item, str):
            raise ValueError("Invalid path entry")
        s = _CTRL_RE.sub("", item).strip()
        if not s or "\x00" in s or len(s) > 400:
            continue
        p = Path(s)
        if not p.is_absolute() or _is_unsafe_path(p):
            raise ValueError("Path must be an absolute non-symlink directory")
        key = str(p)
        if key not in seen:
            seen.add(key)
            clean.append(key)
    payload = json.dumps({"roots": clean}, ensure_ascii=False, indent=2).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".custom_emu_roots.", suffix=".tmp", dir=str(root))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
        os.replace(str(tmp), str(dest))
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return {"ok": True, "count": len(clean), "names": [Path(x).name or x for x in clean]}


def _emu_save_roots(
    emulator: str,
    roots_override: Optional[dict[str, list[Path]]] = None,
    *,
    data_dir: Optional[Path | str] = None,
) -> list[Path]:
    if roots_override and emulator in roots_override:
        return [Path(p) for p in roots_override[emulator]]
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
        if sys.platform == "win32":
            candidates.append(docs / "Dolphin Emulator" / "StateSaves")
            if appdata:
                candidates.append(appdata / "Dolphin Emulator" / "StateSaves")
        candidates.extend([
            home / ".local" / "share" / "dolphin-emu" / "StateSaves",
            home / ".var" / "app" / "org.DolphinEmu.dolphin-emu" / "data" / "dolphin-emu" / "StateSaves",
            home / "Emulation" / "saves" / "dolphin" / "states",
        ])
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
        key = str(p)
        if key not in seen and not _is_unsafe_path(p) and p.is_dir():
            seen.add(key)
            out.append(p)
    return out


def _matches_game(folder_name: str, sfo_title: str, title_id: Optional[str], display_name: str) -> bool:
    if title_id:
        tid = title_id.upper().replace("-", "")
        fname = folder_name.upper().replace("-", "")
        if fname == tid or fname.startswith(tid):
            return True
    norm_disp = normalize_title(display_name)
    norm_sfo = normalize_title(sfo_title)
    if norm_disp and norm_sfo and (norm_disp == norm_sfo or norm_disp in norm_sfo or norm_sfo in norm_disp):
        return True
    if norm_disp and len(norm_disp) >= 4:
        norm_fn = normalize_title(folder_name)
        if norm_fn and (norm_disp in norm_fn or norm_fn in norm_disp):
            return True
    return False


def _read_sfo_emulator(
    emulator: str,
    roots: list[Path],
    title_id: Optional[str],
    display_name: str,
) -> Optional[dict[str, Any]]:
    best: Optional[tuple[float, dict[str, Any], int]] = None
    matched_slots = 0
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
                try:
                    raw = bounded_read_bytes(sfo_path, max_bytes=_MAX_SFO_BYTES)
                    mtime = sfo_path.stat().st_mtime
                except (OSError, ValueError):
                    continue
                sfo = parse_param_sfo(raw)
                if not sfo:
                    continue
                sfo_title = str(sfo.get("TITLE") or sfo.get("SAVEDATA_TITLE") or "")
                if not _matches_game(folder_key, sfo_title, title_id, display_name):
                    continue
                matched_slots += 1
                if best is None or mtime > best[0]:
                    best = (mtime, sfo, matched_slots)

    if best is None:
        return None
    mtime, sfo, _ = best
    sub_title = _clean_text(sfo.get("SUB_TITLE") or sfo.get("SAVEDATA_TITLE") or "")
    detail = _clean_text(sfo.get("DETAIL") or "")
    game_title = _clean_text(sfo.get("TITLE") or "")
    place = sub_title or game_title
    emu_label = _EMU_DISPLAY_NAMES.get(emulator, emulator.upper())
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


def _read_timestamp_emulator(
    emulator: str,
    roots: list[Path],
    title_id: Optional[str],
    display_name: str,
) -> Optional[dict[str, Any]]:
    """Bounded timestamp & slot-count reader for PCSX2 / Dolphin / RetroArch."""
    best_mtime: Optional[float] = None
    slot_count = 0
    norm_disp = normalize_title(display_name)
    tid_norm = (title_id or "").upper().replace("-", "")

    for root in roots:
        if _is_unsafe_path(root) or not root.is_dir():
            continue
        stack: list[tuple[Path, int]] = [(root, 0)]
        scanned = 0
        while stack and scanned < _MAX_DIR_SCAN:
            cur, depth = stack.pop()
            if depth > 3:
                continue
            try:
                entries = sorted(cur.iterdir(), key=lambda p: p.name)[:64]
            except OSError:
                continue
            for entry in entries:
                scanned += 1
                if scanned > _MAX_DIR_SCAN:
                    break
                if _is_unsafe_path(entry, root):
                    continue
                if entry.is_dir():
                    if tid_norm and entry.name.upper().replace("-", "") == tid_norm:
                        sub_stack: list[tuple[Path, int]] = [(entry, 0)]
                        sub_seen = 0
                        while sub_stack and sub_seen < 64:
                            scur, sdepth = sub_stack.pop()
                            if sdepth > 2:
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
                                    sub_stack.append((sub, sdepth + 1))
                                elif sub.is_file():
                                    try:
                                        st = sub.stat()
                                    except OSError:
                                        continue
                                    slot_count += 1
                                    if best_mtime is None or st.st_mtime > best_mtime:
                                        best_mtime = st.st_mtime
                    else:
                        stack.append((entry, depth + 1))
                elif entry.is_file():
                    ename = entry.name.upper().replace("-", "")
                    matched = False
                    if tid_norm and tid_norm in ename:
                        matched = True
                    elif norm_disp and len(norm_disp) >= 4:
                        enorm = normalize_title(entry.stem)
                        if enorm and (norm_disp in enorm or enorm in norm_disp):
                            matched = True
                    if matched:
                        try:
                            st = entry.stat()
                        except OSError:
                            continue
                        slot_count += 1
                        if best_mtime is None or st.st_mtime > best_mtime:
                            best_mtime = st.st_mtime

    if best_mtime is None:
        return None
    emu_label = _EMU_DISPLAY_NAMES.get(emulator, emulator.upper())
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
