#!/usr/bin/env python3
"""Save-Field Inspector & Community JSON Reader generator for Continue?.

Compares two to four save copies in play order (oldest first)
for JSON, INI, XML, SQLite, or Unreal Engine GVAS saves. Comparison is bounded.
Generates selected JSON/INI/XML drafts for ``tools/validate_community_reader.py``;
automatic guessing requires --auto-draft and is never proof.

Strictly read-only on save inputs. Pure Python stdlib only.
"""
from __future__ import annotations

import argparse
import configparser
import json
import math
import os
import re
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
if str(PY_MODULES) not in sys.path:
    sys.path.insert(0, str(PY_MODULES))

import community_readers
from non_steam_resolver import _is_unsafe_path

_MAX_INSPECT_BYTES = 16 * 1024 * 1024
_MAX_FLAT_KEYS = 20_000
_SAFE_ID_RE = re.compile(r"[^a-z0-9_]+")
_PLACE_HINTS = ("zone", "area", "region", "location", "map", "room", "scene", "level_name", "world", "place")
_OBJ_HINTS = ("quest", "objective", "mission", "task", "goal")


class FieldMap(dict):
    """Flattened values with diagnostics that must survive a bounded traversal."""
    def __init__(self):
        super().__init__()
        self.warnings: set[str] = set()
        self.document = None


class SaveDiff(dict):
    """Keep local lookup context out of the JSON diagnostics."""
    def __init__(self, stages, **values):
        super().__init__(values)
        self.stages = stages
        self.before, self.after = stages[0], stages[-1]


def _warn(out, message):
    if isinstance(out, FieldMap):
        out.warnings.add(message)

_KNOWN_LABELS: dict[str, dict[str, str]] = {
    "level": {"en": "Level", "ru": "Уровень", "uk": "Рівень", "de": "Stufe", "es": "Nivel", "pt-br": "Nível", "zh-cn": "等级"},
    "chapter": {"en": "Chapter", "ru": "Глава", "uk": "Розділ", "de": "Kapitel", "es": "Capítulo", "pt-br": "Capítulo", "zh-cn": "章节"},
    "gold": {"en": "Gold", "ru": "Золото", "uk": "Золото", "de": "Gold", "es": "Oro", "pt-br": "Ouro", "zh-cn": "金币"},
    "money": {"en": "Money", "ru": "Деньги", "uk": "Гроші", "de": "Geld", "es": "Dinero", "pt-br": "Dinheiro", "zh-cn": "金钱"},
    "score": {"en": "Score", "ru": "Счёт", "uk": "Рахунок", "de": "Punkte", "es": "Puntuación", "pt-br": "Pontuação", "zh-cn": "得分"},
    "deaths": {"en": "Deaths", "ru": "Смертей", "uk": "Смертей", "de": "Tode", "es": "Muertes", "pt-br": "Mortes", "zh-cn": "死亡次数"},
    "kills": {"en": "Kills", "ru": "Убийства", "uk": "Вбивства", "de": "Kills", "es": "Bajas", "pt-br": "Abates", "zh-cn": "击杀"},
    "day": {"en": "Day", "ru": "День", "uk": "День", "de": "Tag", "es": "Día", "pt-br": "Dia", "zh-cn": "天数"},
    "health": {"en": "Health", "ru": "Здоровье", "uk": "Здоров'я", "de": "Gesundheit", "es": "Salud", "pt-br": "Saúde", "zh-cn": "生命"},
    "hp": {"en": "Health", "ru": "Здоровье", "uk": "Здоров'я", "de": "Gesundheit", "es": "Salud", "pt-br": "Saúde", "zh-cn": "生命"},
    "xp": {"en": "XP", "ru": "Опыт", "uk": "Досвід", "de": "EP", "es": "EXP", "pt-br": "EXP", "zh-cn": "经验"},
    "act": {"en": "Act", "ru": "Акт", "uk": "Акт", "de": "Akt", "es": "Acto", "pt-br": "Ato", "zh-cn": "幕"},
}


def detect_format(path: Path, data: bytes) -> str:
    if data.startswith(b"GVAS"):
        return "gvas"
    if data.startswith(b"SQLite format 3\x00"):
        return "sqlite"
    try:
        # A short prefix can split a multibyte character. Ignore only for
        # detection. The actual decoder below is strict.
        head = data[:4096]
        if head.startswith((b'\xff\xfe\x00\x00', b'\x00\x00\xfe\xff')):
            text = head.decode("utf-32", "ignore")
        elif head.startswith((b'\xff\xfe', b'\xfe\xff')):
            text = head.decode("utf-16", "ignore")
        else:
            text = head.decode("utf-8-sig", "ignore")
    except UnicodeError:
        return "unknown"
    stripped = text.lstrip()
    ext = path.suffix.lower()
    if stripped.startswith("<"):
        return "xml"
    if stripped.startswith("{") or stripped.startswith(("eyJ", "W3s", "eyB")):
        return "json"
    if stripped.startswith("["):
        # An array such as [1,2] followed by a newline isn't an INI section.
        header = re.match(r"^\[[^\]\r\n]+\][ \t]*(?:[;#][^\n]*)?[\r\n]", stripped)
        if header and re.search(r"(?m)^[^;#\s][^=\r\n]*[=:]", stripped[header.end():]):
            return "ini"
        if ext not in (".ini", ".cfg", ".conf"):
            return "json"
    if ext in (".ini", ".cfg", ".conf") or re.match(r"(?m)^[^=\r\n]{1,128}=", stripped):
        return "ini"
    if ext in (".json", ".xml"):
        return ext[1:]
    if "{" in stripped[:128] and data.rstrip(b"\0 \t\r\n").endswith(b"}"):
        return "json"
    return "unknown"


def _flatten_mapping(obj: Any, prefix: str = "", out: Optional[dict[str, Any]] = None, depth: int = 0) -> dict[str, Any]:
    if out is None:
        out = FieldMap()
        out.document = obj
    if depth > 12 or len(out) >= _MAX_FLAT_KEYS:
        _warn(out, "flattening_truncated: depth or field limit reached")
        return out
    if isinstance(obj, dict):
        entries = obj.items()
    elif isinstance(obj, list):
        if len(obj) > 64:
            _warn(out, "flattening_truncated: only the first 64 list entries compared")
        entries = enumerate(obj[:64])
    else:
        return out
    for name, value in entries:
        if len(out) >= _MAX_FLAT_KEYS:
            _warn(out, "flattening_truncated: field limit reached")
            break
        part = str(name)
        key = f"{prefix}.{part}" if prefix else part
        if not part or len(key) > 1024:
            _warn(out, "skipped empty or oversized field path")
            continue
        if isinstance(value, (dict, list)):
            _flatten_mapping(value, key, out, depth + 1)
        elif isinstance(value, (str, int, float, bool)):
            if key in out:
                _warn(out, "ambiguous dotted paths: using the runtime's nested-key priority")
            out[key] = value
    if depth == 0 and not prefix and isinstance(out, FieldMap):
        # Literal dotted keys can shadow a nested field (including an object
        # that isn't itself a displayable scalar). Respect runtime precedence.
        for key in list(out):
            if "." in key and _is_valid_community_path("json", key):
                value = community_readers._walk(obj, key.split("."))
                if isinstance(value, (str, int, float, bool)):
                    out[key] = value
                else:
                    _warn(out, "ambiguous dotted paths: runtime sees a non-scalar value")
                    del out[key]
    return out


def _text_value(text):
    # Preserve identifiers like 0012. Don't pass unbounded digit runs to int().
    return int(text) if re.fullmatch(r"0|-?[1-9][0-9]{0,17}", text) else text


def _flatten_ini(data: bytes) -> dict[str, Any]:
    try:
        cp = community_readers._ini(data)
    except (configparser.Error, ValueError) as exc:
        raise ValueError(f"Invalid INI save: {type(exc).__name__}. Check encoding, duplicate keys and line length.") from exc
    out = FieldMap()
    # Enumerate explicit settings once. items(section) expands every DEFAULT
    # into every section, multiplying both memory and candidate counts.
    for sec, options in [(cp.default_section, cp.defaults()), *cp._sections.items()]:
        for k, v in options.items():
            if len(out) >= _MAX_FLAT_KEYS:
                _warn(out, "flattening_truncated: field limit reached")
                return out
            text = community_readers._ini_value(v)
            if text is not None:
                out[f"{sec}.{k}"] = _text_value(text)
    return out


def _flatten_xml(data: bytes) -> dict[str, Any]:
    out = FieldMap()
    # Use exactly the runtime's first-nonempty-element and mixed-text rules.
    duplicates = set()
    try:
        values = community_readers._xml(data, duplicate_paths=duplicates)
    except ValueError as exc:
        raise ValueError(f"Invalid XML save: {exc}") from exc
    for path, text in values.items():
        if len(out) >= _MAX_FLAT_KEYS:
            _warn(out, "flattening_truncated: field limit reached")
            break
        if "/@" in path:
            _warn(out, "skipped_xml_attribute_candidates: draft generation uses plain element paths only; review attributes manually in the schema")
        out[path] = _text_value(text)
    if duplicates:
        _warn(out, "duplicate_xml_paths: using first nonempty value, matching runtime preview; review: " +
              ", ".join(path[:256] for path in sorted(duplicates)[:12]))
    return out


def _flatten_sqlite(data: bytes, source_path=None) -> dict[str, Any]:
    out = FieldMap()
    try:
        with community_readers._sqlite_snapshot(data, source_path) as con:
            tables = con.execute(community_readers._SQLITE_TABLES + " LIMIT 33").fetchall()
            if len(tables) > 32:
                _warn(out, "flattening_truncated: only the first 32 SQLite tables compared")
            for (tbl,) in tables[:32]:
                if not re.fullmatch(r"[A-Za-z0-9_]{1,256}", tbl):
                    _warn(out, "skipped unsupported SQLite table name")
                    continue
                cur = con.execute(f'SELECT * FROM "{tbl}" LIMIT 33')
                cols = [d[0] for d in cur.description]
                for idx, row in enumerate(cur):
                    if idx == 32:
                        _warn(out, "flattening_truncated: only the first 32 SQLite rows compared")
                        break
                    for c, v in zip(cols, row):
                        if isinstance(v, (str, int, float)):
                            if len(out) >= _MAX_FLAT_KEYS:
                                _warn(out, "flattening_truncated: field limit reached")
                                return out
                            out[f"{tbl}[{idx}].{c}"] = v
    except ValueError as exc:
        raise ValueError(f"Invalid SQLite save: {exc}") from exc
    return out


def extract_fields(path: Path, fmt: str = "auto") -> tuple[str, dict[str, Any]]:
    if _is_unsafe_path(path) or not path.is_file():
        raise ValueError("Save file missing or unsafe path")
    raw, _ = community_readers._read_file(path.absolute(), _MAX_INSPECT_BYTES)
    data = community_readers._decompress_bounded(raw, _MAX_INSPECT_BYTES)
    if not data.strip():
        raise ValueError("Empty save. Choose a completed save copy.")
    if data.startswith((b'PK\x03\x04', b'7z\xbc\xaf', b'\x28\xb5\x2f\xfd', b'\x04\x22\x4d\x18', b'BZh', b'\xfd7zXZ')):
        raise ValueError("Unsupported compressed save. Compare uncompressed copies exported by the game.")
    resolved_fmt = detect_format(path, data) if fmt == "auto" else fmt
    if resolved_fmt == "json":
        try:
            doc = community_readers._decode_json_bytes(data)
        except ValueError as exc:
            raise ValueError(f"Invalid JSON save: {exc}. Check the format and use a complete, uncompressed copy.") from exc
        return "json", _flatten_mapping(doc)
    if resolved_fmt == "ini":
        return "ini", _flatten_ini(data)
    if resolved_fmt == "xml":
        return "xml", _flatten_xml(data)
    if resolved_fmt == "gvas":
        try:
            parsed = community_readers._gvas(data)
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError(f"Invalid GVAS save: {exc}") from exc
        return "gvas", _flatten_mapping(parsed)
    if resolved_fmt == "sqlite":
        return "sqlite", _flatten_sqlite(data, path if data is raw else None)
    raise ValueError("Unrecognized or opaque save. Try --format for a known layout, or use a plain export. "
                     "Only gzip and zlib compression are supported. Encrypted saves are blocked.")


def _equal(first, second):
    return first == second and isinstance(first, bool) == isinstance(second, bool)


def _change(path, values):
    first, last = values[0], values[-1]
    if all(_equal(first, item) for item in values[1:]):
        return None
    kind = "changed"
    if _equal(first, last):
        kind = "returned_to_start"
    elif type(first) in (int, float) and type(last) in (int, float):
        kind = "increased" if last > first else "decreased"
    elif isinstance(first, str) and isinstance(last, str):
        kind = "string_changed"
    change = {"path": path, "before": first, "after": last, "kind": kind}
    if len(values) > 2:
        change["values"] = values
    return change


def diff_saves(before_path: Path, after_path: Path, fmt: str = "auto") -> dict[str, Any]:
    return diff_stages([before_path, after_path], fmt)


def diff_stages(paths, fmt="auto", *, selectors=()):
    if not 2 <= len(paths) <= 4:
        raise ValueError("Choose two to four saves in play order.")
    stages = []
    fmt1 = None
    for index, path in enumerate(paths, 1):
        actual, fields = extract_fields(path, fmt=fmt)
        if stages and actual != fmt1:
            raise ValueError(f"Format mismatch at stage {index}: {fmt1} vs {actual}")
        fmt1 = actual
        if any(isinstance(value, float) and not math.isfinite(value) for value in fields.values()):
            raise ValueError(f"Nonfinite save value at stage {index}")
        stages.append(fields)
    all_keys = sorted(set().union(*stages))
    changes = []
    for key in all_keys:
        change = _change(key, [fields.get(key) for fields in stages])
        if change:
            changes.append(change)
    # A moving index is a comparison of its own. A fixed alias already
    # represented by its positive path in the preview counts only once.
    if fmt1 == "json" and selectors:
        reported = {ch["path"] for ch in changes}
        for path in dict.fromkeys(selectors):
            if path in reported or not _is_valid_community_path(fmt1, path):
                continue
            identity, change = _selection(stages, path)
            if len(set(identity)) == 1 and identity[0] in reported:
                continue
            if change and all(identity):
                changes.append(change)
                all_keys.append(path)
    warnings = sorted(set().union(*(fields.warnings for fields in stages)))
    if fmt1 in ("json", "ini", "xml"):
        skipped = [ch["path"] for ch in changes if not _is_valid_community_path(fmt1, ch["path"])]
        if skipped:
            warnings.append(f"skipped_draft_candidates: {len(skipped)} unsupported paths; first candidates: " + ", ".join(path[:256] for path in skipped[:12]))
    if fmt1 in ("gvas", "sqlite"):
        warnings.append("Draft generation supports JSON/INI/XML only. Runtime also reads GVAS/SQLite; use manual templates and docs/community-readers.md schema.")
    if fmt1 == "sqlite":
        warnings.append("SQLite table[0].column is a diagnostic row position; runtime extraction uses table.column.")
    return SaveDiff(stages, format=fmt1, stage_count=len(stages), total_fields=len(all_keys),
                    changed_count=len(changes), changes=changes, warnings=warnings)


def _label_for_key(leaf: str) -> dict[str, str]:
    clean = leaf.lower().strip()
    if clean in _KNOWN_LABELS:
        return dict(_KNOWN_LABELS[clean])
    return {"en": "Review label"}


def _is_valid_community_path(fmt: str, path: str) -> bool:
    """Match community_readers._schema path validation rules before emitting spec fields."""
    sep = "/" if fmt == "xml" else "."
    if not isinstance(path, str) or not path or len(path) > 256:
        return False
    parts = path.split(sep)
    if not (1 <= len(parts) <= 32):
        return False
    if fmt == "ini" and len(parts) != 2:
        return False
    return all(re.fullmatch(r"[A-Za-z0-9_:-]+", part) is not None for part in parts)


def _selection(stages, path):
    """Resolve each list index against that save, even beyond the 64-row preview."""
    identities, values = [], []
    for fields in stages:
        resolved = []
        try:
            value = community_readers._walk(fields.document, path.split("."), resolved)
        except (KeyError, IndexError):
            value = None
        identities.append(".".join(resolved))
        values.append(value if type(value) in (bool, int, float, str) else None)
    return tuple(identities), _change(path, values)


_UUID = re.compile(r"(?i)[0-9a-f]{8}(?:-?[0-9a-f]{4}){3}-?[0-9a-f]{12}")
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?")
_NOISE = {"timestamp", "time", "datetime", "lastsave", "lastsaved", "lastmodified", "savedat", "updatedat",
          "createdat", "savetime", "lastsavetime", "session", "sessionid", "sessiontime", "uuid", "guid",
          "resolution", "fullscreen", "volume", "muted"}
_DISPLAY = {"screen", "display", "window"}
_DIMENSIONS = {"width", "height", "resolution"}
_NOISE.update(prefix + dimension for prefix in _DISPLAY for dimension in _DIMENSIONS)
_WORD_BREAK = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|[^A-Za-z0-9]+")


def _volatile_name(part):
    words = [word.lower() for word in _WORD_BREAK.split(part) if word]
    if words and words[-1] == "utc":
        words.pop()
    if "".join(words) in _NOISE:
        return True
    if any(w in {"timestamp", "uuid", "guid", "volume"} for w in words):
        return True
    return any(a + b in {"sessionid", "sessiontime", "savetime", "timestamp"}
               or (a in _DISPLAY and b in _DIMENSIONS) for a, b in zip(words, words[1:]))


def _noisy(change):
    parts = re.split(r"[./]", change["path"])
    if any(_volatile_name(part) for part in parts):
        return True
    if len(parts) > 1 and parts[-2].lower() in _DISPLAY and parts[-1].lower() in _DIMENSIONS:
        return True
    values = change.get("values", [change["before"], change["after"]])
    return any(v is None or isinstance(v, bool) or (isinstance(v, str) and (
        not v.strip() or len(v) > 512 or _UUID.fullmatch(v) or _TIMESTAMP.fullmatch(v)))
        or (isinstance(v, float) and abs(v) >= 1e18) for v in values)


def build_community_reader_spec(
    diff_result: dict[str, Any],
    *,
    root_kind: str = "documents",
    rel_path: str = "MyGame/save.json",
    max_facts: int = 5,
    include: Optional[list[str]] = None,
    place: Optional[str] = None,
    objective: Optional[str] = None,
    auto_draft: bool = False,
) -> dict[str, Any]:
    """Build a selected, unproven JSON/INI/XML draft; guessing is opt-in."""
    fmt = diff_result["format"]
    if fmt not in ("json", "ini", "xml"):
        raise ValueError(f"Draft generation supports JSON/INI/XML only (got {fmt}). Runtime reads GVAS/SQLite too; use manual templates and docs/community-readers.md schema. SQLite diagnostic table[0].column becomes runtime table.column.")
    if root_kind not in community_readers.ROOTS:
        raise ValueError(f"Unsupported root '{root_kind}'. Valid: {sorted(community_readers.ROOTS)}")

    changes = list(diff_result["changes"])
    if not (include or place or objective or auto_draft):
        candidates = [ch["path"] for ch in changes if _is_valid_community_path(fmt, ch["path"])][:12]
        raise ValueError("Select --include, --place or --objective; or opt in with --auto-draft. Changed candidates: " + ", ".join(candidates))
    selected = set(include or [])
    if len(selected) > 32:
        raise ValueError("Select at most 32 facts")
    available = {ch["path"] for ch in changes}
    selections = [*selected, *([place] if place else []), *([objective] if objective else [])]
    if len(selected) != len(include or []):
        raise ValueError("Choose each path once")
    identities = set()
    selected_positive = set()
    for path in selections:
        if not _is_valid_community_path(fmt, path):
            raise ValueError("Selected path is not a supported changed candidate: " + path[:256])
        if fmt == "json" and isinstance(diff_result, SaveDiff):
            identity, change = _selection(diff_result.stages, path)
            if identity in identities:
                raise ValueError("Choose each path once: aliases select the same field")
            identities.add(identity)
            selected_positive.update(identity)
            if path not in available and change and all(identity):
                changes.append(change)
                available.add(path)
        if path not in available:
            raise ValueError("Selected path is not a supported changed candidate: " + path[:256])
    if (place and place == objective) or selected.intersection(filter(None, [place, objective])):
        raise ValueError("Choose each path once: place, objective or fact")
    place_path = place
    objective_path = objective
    fact_candidates: list[dict[str, Any]] = []

    for ch in changes:
        p = ch["path"]
        if not _is_valid_community_path(fmt, p):
            continue
        if p in (place, objective):
            continue
        if p in selected:
            fact_candidates.append(ch)
            continue
        if not auto_draft:
            continue
        if p in selected_positive or _noisy(ch):
            continue
        leaf = p.split(".")[-1].split("/")[-1].lower()
        if ch["kind"] == "string_changed" and place_path is None and any(h in leaf for h in _PLACE_HINTS):
            place_path = p
            continue
        if ch["kind"] == "string_changed" and objective_path is None and any(h in leaf for h in _OBJ_HINTS):
            objective_path = p
            continue
        if ch["kind"] in ("increased", "decreased", "string_changed"):
            fact_candidates.append(ch)

    # Preserve explicit priorities, then sort optional guesses by numeric change.
    priority = {path: index for index, path in enumerate(include or [])}
    fact_candidates.sort(key=lambda c: (priority.get(c["path"], len(priority)),
                                         0 if c["kind"] == "increased" else 1, c["path"]))

    spec: dict[str, Any] = {
        "version": 1,
        "format": fmt,
        "root": root_kind,
        "path": rel_path,
    }
    if "YOUR_STEAM_ID" in rel_path.split("/"):
        spec["account_dir_wildcard"] = True
    if place_path:
        spec["place"] = {"path": place_path}
    if objective_path:
        spec["objective"] = {"path": objective_path}

    facts: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    for ch in fact_candidates[:min(32, max(max_facts, len(selected)))]:
        leaf = ch["path"].split(".")[-1].split("/")[-1]
        fid = _SAFE_ID_RE.sub("_", leaf.lower()).strip("_")[:32] or f"fact_{len(facts) + 1}"
        if not fid[0].isalpha():
            fid = "f_" + fid
        base_id, idx = fid, 2
        while fid in used_ids:
            fid = f"{base_id}_{idx}"
            idx += 1
        used_ids.add(fid)
        facts.append({
            "id": fid,
            "label": _label_for_key(leaf),
            "path": ch["path"],
            **({"extra": True} if len(facts) >= 3 else {}),
        })
    if facts:
        spec["facts"] = facts
    elif not place_path and not objective_path:
        raise ValueError("No suitable changed fields found to build a community reader")

    # Self-validate against the real community_readers schema before returning
    community_readers._schema(spec)
    return spec


def _check_destination(destination, sources):
    target = destination.absolute()
    if _is_unsafe_path(target) or (os.name == "nt" and ":" in str(target)[len(target.anchor):]):
        raise ValueError("Unsafe output path. Choose a separate ordinary draft file.")
    try:
        info = target.lstat()
    except FileNotFoundError:
        info = None
    if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
        raise ValueError("Draft output cannot be a link or special file")
    resolved = target.resolve()
    for source in sources:
        save = source.resolve()
        if (resolved == save or (info and os.path.samefile(target, source))
                or any(resolved == Path(str(save) + suffix) for suffix in ("-wal", "-shm", "-journal"))):
            raise ValueError("Draft output must be separate from every save and SQLite sidecar")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="Earlier save file (stage 1)")
    parser.add_argument("after", type=Path, help="Later save file (stage 2)")
    parser.add_argument("later", nargs="*", type=Path, help="Optional stages 3 and 4 in play order")
    parser.add_argument("--format", default="auto", choices=("auto", "json", "ini", "xml", "gvas", "sqlite"))
    parser.add_argument("--root", default="documents", choices=sorted(community_readers.ROOTS), help="Save root registry key")
    parser.add_argument("--path", dest="rel_path", default=None, help="Relative save path inside --root (e.g. Game/save.json)")
    parser.add_argument("--out", "--generate", type=Path, default=None, help="Write generated Community JSON Reader spec to this file")
    parser.add_argument("--include", action="append", default=[], help="Changed fact path to include (repeatable)")
    parser.add_argument("--place", help="Changed path explicitly selected as the place")
    parser.add_argument("--objective", help="Changed path explicitly selected as the objective")
    parser.add_argument("--auto-draft", action="store_true", help="Opt in to unproven automatic field suggestions")
    args = parser.parse_intermixed_args(argv)

    try:
        paths = [args.before, args.after, *args.later]
        if args.out and len(args.include) > 32:
            raise ValueError("Select at most 32 facts")
        selectors = [p for p in (*args.include, args.place, args.objective) if p] if args.out else []
        diff_res = diff_stages(paths, fmt=args.format, selectors=selectors)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, allow_nan=False), file=sys.stderr)
        return 1

    output: dict[str, Any] = {"ok": True, **diff_res}
    if args.out is not None:
        rel = args.rel_path or f"MyGame/{paths[-1].name}"
        try:
            _check_destination(args.out, paths)
            spec = build_community_reader_spec(diff_res, root_kind=args.root, rel_path=rel,
                                               include=args.include, place=args.place,
                                               objective=args.objective, auto_draft=args.auto_draft,
                                               max_facts=32 if args.include else 5)
            output["warnings"].append("Draft only: check every field locally against the game. Unknown labels use an English 'Review label' placeholder; replace it and add reviewed translations before sharing.")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            # Never open the destination for writing: even an alias introduced
            # after the identity check can only have its directory entry replaced.
            draft = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.out.parent,
                                                 prefix=".reader-draft-", delete=False) as stream:
                    draft = Path(stream.name)
                    stream.write(json.dumps(spec, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
                _check_destination(args.out, paths)
                os.replace(draft, args.out)
            finally:
                if draft is not None:
                    draft.unlink(missing_ok=True)
            output["generated_spec"] = str(args.out.name)
        except (OSError, ValueError) as exc:
            print(json.dumps({"ok": False, "error": str(exc), "warnings": diff_res["warnings"]}, allow_nan=False), file=sys.stderr)
            return 1

    output["changes"] = output["changes"][:100]
    output["changes_shown"] = len(output["changes"])
    if output["changes_shown"] < output["changed_count"]:
        output["warnings"].append("candidate_output_truncated: showing first 100 changes")
    try:
        print(json.dumps(output, indent=2, allow_nan=False))
    except (TypeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, allow_nan=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
