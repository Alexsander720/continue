"""Bounded read-only DEATH STRANDING DIRECTOR'S CUT (appid 1850570) save reader.

Reads ONLY the unencrypted 24-byte ASCII size header and plaintext URL-encoded
``[Slot]`` INI metadata section of ``checkpoint.dat`` (verifying the following PNG
thumbnail magic and exact container byte length). Never decrypts the private
payload and never exposes account IDs.

Sequential 6-stage playthrough proof and SHA-256 provenance:
``games/death_stranding_dc/proof.md``.
"""
from __future__ import annotations

import configparser
import os
from pathlib import Path
import re
import stat
import urllib.parse

from ddsaves._common import LANGUAGES, _stat_is_link, empty, finish, is_unsafe_path, lang, proton_user, table

APPID = 1850570
MAX_BYTES = 16 * 1024 * 1024
MAX_META_BYTES = 64 * 1024
MAX_DIR_ENTRIES = 256
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_GREGORIAN_EPOCH_DIFF_SEC = 62135596800  # seconds from 0001-01-01 to 1970-01-01
_MIN_VALID_EPOCH = 1546300800.0  # 2019-01-01T00:00:00Z
_MAX_VALID_EPOCH = 4102444800.0  # 2100-01-01T00:00:00Z

_PLAYTIME_RE = re.compile(r"\s*[-–—]\s*([0-9]{1,5}):([0-5][0-9]):([0-5][0-9])\s*\Z")
_ORDER_NUM_RE = re.compile(
    r"(?:(?:Order\s*)?(?:No\.?|№|Nr\.?|N[°º]\.?|#)\s*([0-9]{1,4})|第\s*([0-9]{1,4})\s*(?:号|號))",
    re.IGNORECASE,
)
_QUOTE_PAIRS = (
    ("«", "»"),
    ('"', '"'),
    ("„", "“"),
    ("“", "”"),
    ("「", "」"),
    ("『", "』"),
)


def _unsafe(path: Path) -> bool:
    return is_unsafe_path(path)


def _pick_i18n(leaf: object, language: str) -> str | None:
    if isinstance(leaf, str):
        return leaf
    if not isinstance(leaf, dict):
        return None
    for code in dict.fromkeys((language, "en", "ru")):
        val = leaf.get(code)
        if isinstance(val, str) and val:
            return val
    return None


def _default_dirs() -> list[Path]:
    roots: list[Path] = []
    explicit = os.environ.get("CONTINUE_DEATH_STRANDING_DC_SAVE_DIR")
    if explicit:
        roots.append(Path(explicit))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(Path(local) / "KojimaProductions/DeathStrandingDC")
    profile = os.environ.get("USERPROFILE")
    if profile:
        roots.append(Path(profile) / "AppData/Local/KojimaProductions/DeathStrandingDC")
    for user in proton_user(APPID):
        roots.append(user / "AppData/Local/KojimaProductions/DeathStrandingDC")
    out: list[Path] = []
    seen: set[str] = set()
    for folder in roots:
        key = str(folder)
        if key not in seen and not _unsafe(folder) and folder.is_dir():
            seen.add(key)
            out.append(folder)
    return out


def _leaf_unsafe(path: Path) -> bool:
    try:
        st = path.lstat()
    except OSError:
        return True
    return _stat_is_link(st)


def _iter_checkpoints(root: Path) -> list[Path]:
    """Bounded discovery (depth <= 2) of checkpoint.dat inside already-verified safe root."""
    if _unsafe(root) or not root.is_dir():
        return []
    found: list[Path] = []
    direct = root / "checkpoint.dat"
    if not _leaf_unsafe(direct) and direct.is_file():
        found.append(direct)

    def _scan_dir(folder: Path, depth: int) -> None:
        if depth > 2:
            return
        try:
            with os.scandir(folder) as it:
                for idx, entry in enumerate(it):
                    if idx >= MAX_DIR_ENTRIES:
                        break
                    if entry.is_symlink():
                        continue
                    try:
                        est = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if _stat_is_link(est):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        p = Path(entry.path)
                        cand = p / "checkpoint.dat"
                        if not _leaf_unsafe(cand) and cand.is_file():
                            found.append(cand)
                        elif depth < 2:
                            _scan_dir(p, depth + 1)
        except OSError:
            return

    _scan_dir(root, 1)
    return found


def _parse_header(prefix: bytes, total_size: int) -> tuple[int, int, int] | None:
    if len(prefix) < 24:
        return None
    sizes: list[int] = []
    for off in (0, 8, 16):
        chunk = prefix[off : off + 8].split(b"\x00", 1)[0]
        if not chunk or not chunk.isdigit():
            return None
        try:
            val = int(chunk.decode("ascii"))
        except ValueError:
            return None
        if val < 0:
            return None
        sizes.append(val)
    meta_sz, png_sz, payload_sz = sizes
    if meta_sz == 0 or meta_sz > MAX_META_BYTES:
        return None
    if 24 + meta_sz + png_sz + payload_sz != total_size:
        return None
    need = 24 + meta_sz + (len(PNG_MAGIC) if png_sz >= len(PNG_MAGIC) else 0)
    if len(prefix) < need:
        return None
    if png_sz >= len(PNG_MAGIC):
        if prefix[24 + meta_sz : 24 + meta_sz + len(PNG_MAGIC)] != PNG_MAGIC:
            return None
    return meta_sz, png_sz, payload_sz


def _strip_outer_quotes(text: str) -> str:
    s = text.strip()
    for left, right in _QUOTE_PAIRS:
        if len(s) >= 2 and s.startswith(left) and s.endswith(right):
            return s[len(left) : len(s) - len(right)].strip()
    return s


def _match_token_code(text: str, token_map: dict[str, list[str]]) -> str | None:
    low = text.casefold()
    for code, tokens in token_map.items():
        if any(tok.casefold() in low for tok in tokens):
            return code
    return None


def _parse_title(title: str, status_tokens: dict[str, list[str]]) -> dict:
    out: dict = {
        "order_id": None,
        "order_name": None,
        "order_status_code": None,
        "playtime_seconds": None,
    }
    raw = (title or "").strip()
    if not raw:
        return out
    m_time = _PLAYTIME_RE.search(raw)
    if m_time:
        h, m, s = int(m_time.group(1)), int(m_time.group(2)), int(m_time.group(3))
        out["playtime_seconds"] = h * 3600 + m * 60 + s
        core = raw[: m_time.start()].strip()
    else:
        core = raw

    m_num = _ORDER_NUM_RE.search(core)
    if m_num:
        prefix = core[: m_num.start()].strip()
        num_str = m_num.group(1) or m_num.group(2)
        out["order_id"] = int(num_str)
        out["order_status_code"] = _match_token_code(prefix, status_tokens)
        after = core[m_num.end() :].lstrip("]:：- \t")
        name = _strip_outer_quotes(after)
        if name:
            out["order_name"] = name[:160]
    else:
        out["order_status_code"] = _match_token_code(core, status_tokens)
    return out


def _detect_slot_type(path: Path, subtitle: str, slot_tokens: dict[str, list[str]]) -> str | None:
    parent_low = path.parent.name.lower()
    if parent_low.startswith("autosave"):
        return "autosave"
    if parent_low.startswith("quicksave"):
        return "checkpoint"
    if parent_low.startswith("manualsave"):
        return "manual"
    tail = subtitle.rsplit(" - ", 1)[-1] if " - " in subtitle else subtitle
    return _match_token_code(tail, slot_tokens)


def _ticks_to_epoch(ticks: int) -> float | None:
    if ticks <= 0:
        return None
    sec = ticks / 1_000_000.0 - _GREGORIAN_EPOCH_DIFF_SEC
    if _MIN_VALID_EPOCH <= sec <= _MAX_VALID_EPOCH:
        return sec
    return None


def _parse_checkpoint(path: Path, cfg: dict, *, ancestor_verified: bool = False) -> dict | None:
    if ( _leaf_unsafe(path) if ancestor_verified else _unsafe(path) ):
        return None
    try:
        st = path.lstat()
    except OSError:
        return None
    if _stat_is_link(st) or not stat.S_ISREG(st.st_mode):
        return None
    total_size = st.st_size
    if total_size < 24 or total_size > MAX_BYTES:
        return None
    try:
        with path.open("rb") as fh:
            hdr24 = fh.read(24)
            if len(hdr24) < 24:
                return None
            # Quick pre-parse of meta_sz so we read ONLY header + [Slot] + 8-byte PNG magic (~1 KiB, not 130 KiB)
            m_chunk = hdr24[0:8].split(b"\x00", 1)[0]
            if not m_chunk or not m_chunk.isdigit():
                return None
            meta_sz_est = int(m_chunk.decode("ascii"))
            if meta_sz_est <= 0 or meta_sz_est > MAX_META_BYTES:
                return None
            rest = fh.read(meta_sz_est + len(PNG_MAGIC))
            prefix = hdr24 + rest
    except OSError:
        return None
    hdr = _parse_header(prefix, total_size)
    if hdr is None:
        return None
    meta_sz, png_sz, payload_sz = hdr
    try:
        meta_text = prefix[24 : 24 + meta_sz].decode("utf-8")
    except UnicodeDecodeError:
        return None
    if "[Slot]" not in meta_text:
        return None

    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read_string(meta_text)
    except (configparser.Error, ValueError):
        return None
    if "Slot" not in cp:
        return None
    slot = cp["Slot"]

    def _get(key: str) -> str:
        val = slot.get(key, "")
        return urllib.parse.unquote(val) if val else ""

    title = _get("Title")
    subtitle = _get("SubTitle")
    detail = _get("Detail")
    mod_raw = _get("ModificationTime").strip()

    if not title or not subtitle:
        return None

    parsed_title = _parse_title(title, cfg.get("status_tokens") or {})
    if parsed_title["order_id"] is None or parsed_title["playtime_seconds"] is None:
        return None

    slot_type_code = _detect_slot_type(path, subtitle, cfg.get("slot_tokens") or {})
    if slot_type_code is None:
        return None

    mod_ticks = 0
    if mod_raw.isdigit():
        mod_ticks = int(mod_raw)

    mtime = float(st.st_mtime)
    observed_at = _ticks_to_epoch(mod_ticks) or (mtime if mtime > 0 else None)

    lines = detail.replace("\r\n", "\n").split("\n")
    main_goal = lines[0].strip() if len(lines) > 0 and lines[0].strip() else None
    current_task = lines[1].strip() if len(lines) > 1 and lines[1].strip() else None
    place = lines[2].strip() if len(lines) > 2 and lines[2].strip() else None
    objective = current_task or main_goal

    return {
        "path": path,
        "order_id": parsed_title["order_id"],
        "order_name": parsed_title["order_name"],
        "order_status_code": parsed_title["order_status_code"],
        "playtime_seconds": parsed_title["playtime_seconds"],
        "save_slot_type_code": slot_type_code,
        "place": place,
        "objective": objective,
        "main_goal": main_goal,
        "current_task": current_task,
        "modification_time_ticks": mod_ticks,
        "observed_at": observed_at,
        "mtime": mtime,
        "png_size": png_sz,
        "payload_size": payload_sz,
    }


def _select_best(path_or_dir: str | Path | None, cfg: dict) -> dict | None:
    candidates: list[Path] = []
    if path_or_dir is not None:
        try:
            raw_path = os.fspath(path_or_dir)
            if isinstance(raw_path, bytes) or "\x00" in raw_path:
                return None
            target = Path(raw_path)
        except (TypeError, ValueError):
            return None
        if _unsafe(target):
            return None
        try:
            is_file = target.is_file()
            is_dir = target.is_dir()
        except OSError:
            return None
        if is_file:
            return _parse_checkpoint(target, cfg)
        if not is_dir:
            return None
        candidates = _iter_checkpoints(target)
    else:
        for folder in _default_dirs():
            candidates.extend(_iter_checkpoints(folder))

    parsed_rows: list[tuple[tuple[int, int, float, str], dict]] = []
    seen_paths: set[str] = set()
    for cand in candidates:
        key = str(cand)
        if key in seen_paths:
            continue
        seen_paths.add(key)
        parsed = _parse_checkpoint(cand, cfg, ancestor_verified=True)
        if parsed is not None:
            rank = (
                int(parsed["modification_time_ticks"]),
                int(parsed["playtime_seconds"]),
                float(parsed["mtime"]),
                cand.parent.name.lower(),
            )
            parsed_rows.append((rank, parsed))
    if not parsed_rows:
        return None
    parsed_rows.sort(key=lambda item: item[0], reverse=True)
    return parsed_rows[0][1]


def _fmt_hms(seconds: int) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def read(path_or_dir: str | Path | None = None, *, language: str | None = None) -> dict:
    req = (language or "").strip().lower()
    lg = req if req in LANGUAGES else lang()
    try:
        cfg = table("death_stranding_dc")
        labels = table("_labels")["labels"]
    except (OSError, ValueError, KeyError):
        return empty("DEATH STRANDING DIRECTOR'S CUT metadata table unavailable")

    selected = _select_best(path_or_dir, cfg)
    if selected is None:
        return empty("DEATH STRANDING DIRECTOR'S CUT checkpoint.dat not found or invalid")

    lbl = lambda key: _pick_i18n(labels.get(key), lg) or key
    status_code = selected["order_status_code"]
    status_display = _pick_i18n((cfg.get("status") or {}).get(status_code), lg) if status_code else None
    slot_code = selected["save_slot_type_code"]
    slot_display = _pick_i18n((cfg.get("slot_types") or {}).get(slot_code), lg) if slot_code else None

    facts: list[dict] = [
        {
            "id": "order_id",
            "icon": "order",
            "label": lbl("ds_order"),
            "value": f"#{selected['order_id']}",
        },
    ]
    fact_sources: dict[str, str] = {"order_id": "order_id"}
    proven: list[str] = ["order_id", "playtime_seconds", "modification_time_ticks"]

    if selected["order_name"]:
        facts.append(
            {
                "id": "order_name",
                "icon": "order",
                "label": lbl("ds_order_name"),
                "value": selected["order_name"],
            }
        )
        fact_sources["order_name"] = "order_name"
        proven.append("order_name")

    if status_display and status_code:
        facts.append(
            {
                "id": "order_status",
                "icon": "status",
                "label": lbl("ds_order_status"),
                "value": status_display,
            }
        )
        fact_sources["order_status"] = "order_status"
        proven.append("order_status")

    if slot_display and slot_code:
        facts.append(
            {
                "id": "save_slot_type",
                "icon": "episode",
                "label": lbl("ds_save_slot"),
                "value": slot_display,
            }
        )
        fact_sources["save_slot_type"] = "save_slot_type"
        proven.append("save_slot_type")

    facts.append(
        {
            "id": "playtime_seconds",
            "icon": "time",
            "label": lbl("play_seconds"),
            "value": _fmt_hms(selected["playtime_seconds"]),
        }
    )
    fact_sources["playtime_seconds"] = "playtime_seconds"

    unproven: list[str] = ["chapter", "episode_number", "encrypted_payload_stats"]
    if selected["place"]:
        proven.append("place")
    else:
        unproven.append("place")
    if not selected["objective"]:
        unproven.append("objective")

    progress = {
        "order_id": selected["order_id"],
        "order_name": selected["order_name"],
        "order_status": status_code,
        "save_slot_type": slot_code,
        "playtime_seconds": selected["playtime_seconds"],
        "play_seconds": selected["playtime_seconds"],
        "modification_time_ticks": selected["modification_time_ticks"],
        "main_goal": selected["main_goal"],
        "current_task": selected["current_task"],
    }

    card = finish(
        {
            "place": selected["place"],
            "chapter": None,
            "objective": selected["objective"],
            "progress": progress,
            "facts": facts,
            "proven": proven,
            "unproven": unproven,
            "fact_sources": fact_sources,
            "play_seconds": selected["playtime_seconds"],
        },
        selected["path"],
    )
    if selected["observed_at"] is not None:
        card["observed_at"] = selected["observed_at"]
    return card
