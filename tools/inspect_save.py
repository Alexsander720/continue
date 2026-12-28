#!/usr/bin/env python3
"""Save-Field Inspector & Community JSON Reader generator for Continue?.

Compares two save files from different stages of a playthrough (before vs after)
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
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
if str(PY_MODULES) not in sys.path:
    sys.path.insert(0, str(PY_MODULES))

import community_readers
from ddsaves._engines import bounded_read_bytes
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
        self.list_lengths: dict[str, int] = {}


class SaveDiff(dict):
    """Keep local lookup context out of the JSON diagnostics."""
    def __init__(self, before, after, **values):
        super().__init__(values)
        self.before, self.after = before, after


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
    ext = path.suffix.lower()
    if ext in (".ini", ".cfg", ".conf"):
        return "ini"
    stripped = data.lstrip(b"\xef\xbb\xbf \t\r\n")
    if re.match(rb"^\[[^\]\r\n]{1,120}\]\r?\n", stripped):
        return "ini"
    if stripped.startswith((b"{", b"[")):
        return "json"
    if stripped.startswith(b"<"):
        return "xml"
    if ext == ".json":
        return "json"
    if ext == ".xml":
        return "xml"
    if b"=" in stripped[:2048] and b"[" in stripped[:2048]:
        return "ini"
    return "unknown"


def _flatten_mapping(obj: Any, prefix: str = "", out: Optional[dict[str, Any]] = None, depth: int = 0) -> dict[str, Any]:
    if out is None:
        out = FieldMap()
    if depth > 12 or len(out) >= _MAX_FLAT_KEYS:
        _warn(out, "flattening_truncated: depth or field limit reached")
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            ks = str(k)
            key = f"{prefix}.{ks}" if prefix else ks
            if isinstance(v, (dict, list)):
                _flatten_mapping(v, key, out, depth + 1)
            elif isinstance(v, (str, int, float, bool)):
                out[key] = v
                if len(out) >= _MAX_FLAT_KEYS:
                    _warn(out, "flattening_truncated: field limit reached")
                    return out
    elif isinstance(obj, list):
        if isinstance(out, FieldMap):
            if len(out.list_lengths) < _MAX_FLAT_KEYS:
                out.list_lengths[prefix] = len(obj)
            else:
                _warn(out, "flattening_truncated: list metadata limit reached")
        if len(obj) > 64:
            _warn(out, "flattening_truncated: only the first 64 list entries compared")
        for i, v in enumerate(obj[:64]):
            key = f"{prefix}.{i}" if prefix else str(i)
            if isinstance(v, (dict, list)):
                _flatten_mapping(v, key, out, depth + 1)
            elif isinstance(v, (str, int, float, bool)):
                out[key] = v
                if len(out) >= _MAX_FLAT_KEYS:
                    _warn(out, "flattening_truncated: field limit reached")
                    return out
    return out


def _flatten_ini(data: bytes) -> dict[str, Any]:
    text = data.decode("utf-8", errors="replace").lstrip("\ufeff")
    cp = configparser.RawConfigParser(interpolation=None, strict=True)
    cp.optionxform = str  # preserve exact key casing
    try:
        cp.read_string(text)
    except configparser.Error as exc:
        raise ValueError(f"Invalid INI save: {exc}") from exc
    out = FieldMap()
    for sec in cp.sections():
        for k, v in cp.items(sec):
            if len(out) >= _MAX_FLAT_KEYS:
                _warn(out, "flattening_truncated: field limit reached")
                return out
            val_s = v.strip().strip('"')
            if re.fullmatch(r"-?\d+", val_s):
                out[f"{sec}.{k}"] = int(val_s)
            else:
                out[f"{sec}.{k}"] = val_s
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
        out[path] = int(text) if re.fullmatch(r"-?\d+", text) else text
    if duplicates:
        _warn(out, "duplicate_xml_paths: using first nonempty value, matching runtime preview; review: " +
              ", ".join(path[:256] for path in sorted(duplicates)[:12]))
    return out


def _flatten_sqlite(data: bytes) -> dict[str, Any]:
    out = FieldMap()
    with tempfile.NamedTemporaryFile(prefix="inspect_sql_", suffix=".db", delete=False) as tf:
        tf.write(data)
        tmp = Path(tf.name)
    try:
        try:
            con = sqlite3.connect(f"file:{tmp.as_posix()}?mode=ro", uri=True)
        except sqlite3.Error as exc:
            raise ValueError(f"Invalid SQLite save: {exc}") from exc
        try:
            tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            if len(tables) > 32:
                _warn(out, "flattening_truncated: only the first 32 SQLite tables compared")
            for tbl in tables[:32]:
                if not re.fullmatch(r"[A-Za-z0-9_]+", tbl):
                    continue
                cur = con.execute(f'SELECT * FROM "{tbl}" LIMIT 33')
                cols = [d[0] for d in (cur.description or [])]
                rows = cur.fetchall()
                if len(rows) > 32:
                    _warn(out, "flattening_truncated: only the first 32 SQLite rows compared")
                for idx, row in enumerate(rows[:32]):
                    for c, v in zip(cols, row):
                        if isinstance(v, (str, int, float)):
                            out[f"{tbl}[{idx}].{c}"] = v
                            if len(out) >= _MAX_FLAT_KEYS:
                                _warn(out, "flattening_truncated: field limit reached")
                                return out
        except sqlite3.Error as exc:
            raise ValueError(f"Invalid SQLite save: {exc}") from exc
        finally:
            con.close()
    finally:
        tmp.unlink(missing_ok=True)
    return out


def _reject_constant(value):
    raise ValueError(f"Nonfinite JSON value: {value}")


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Nonfinite JSON number")
    return number


def extract_fields(path: Path, fmt: str = "auto") -> tuple[str, dict[str, Any]]:
    if _is_unsafe_path(path) or not path.is_file():
        raise ValueError("Save file missing or unsafe path")
    data = bounded_read_bytes(path, max_bytes=_MAX_INSPECT_BYTES)
    resolved_fmt = detect_format(path, data) if fmt == "auto" else fmt
    if resolved_fmt == "json":
        try:
            doc = json.loads(data.decode("utf-8-sig"), parse_constant=_reject_constant, parse_float=_finite_float)
        except (UnicodeDecodeError, ValueError) as exc:
            raise ValueError(f"Invalid JSON save: {exc}") from exc
        return "json", _flatten_mapping(doc)
    if resolved_fmt == "ini":
        return "ini", _flatten_ini(data)
    if resolved_fmt == "xml":
        return "xml", _flatten_xml(data)
    if resolved_fmt == "gvas":
        from ddsaves import gvas
        try:
            props = gvas.read(data).get("props")
            if not isinstance(props, dict):
                raise ValueError("missing or invalid properties mapping")
            parsed = gvas.unwrap(props or {})
        except Exception as exc:
            raise ValueError(f"Invalid GVAS save: {exc}") from exc
        return "gvas", _flatten_mapping(parsed)
    if resolved_fmt == "sqlite":
        return "sqlite", _flatten_sqlite(data)
    raise ValueError(f"Unsupported or unrecognized save format: {resolved_fmt}")


def diff_saves(before_path: Path, after_path: Path, fmt: str = "auto") -> dict[str, Any]:
    fmt1, fields1 = extract_fields(before_path, fmt=fmt)
    fmt2, fields2 = extract_fields(after_path, fmt=fmt if fmt != "auto" else fmt1)
    if any(isinstance(value, float) and not math.isfinite(value)
           for fields in (fields1, fields2) for value in fields.values()):
        raise ValueError("Nonfinite save value")
    if fmt1 != fmt2:
        raise ValueError(f"Format mismatch between saves: {fmt1} vs {fmt2}")

    changes: list[dict[str, Any]] = []
    all_keys = sorted(set(fields1) | set(fields2))
    for key in all_keys:
        v1 = fields1.get(key)
        v2 = fields2.get(key)
        if v1 == v2:
            continue
        kind = "changed"
        if isinstance(v1, (int, float)) and isinstance(v2, (int, float)) and not isinstance(v1, bool) and not isinstance(v2, bool):
            kind = "increased" if v2 > v1 else "decreased"
        elif isinstance(v1, str) and isinstance(v2, str):
            kind = "string_changed"
        changes.append({"path": key, "before": v1, "after": v2, "kind": kind})

    warnings = sorted(getattr(fields1, "warnings", set()) | getattr(fields2, "warnings", set()))
    if fmt1 in ("json", "ini", "xml"):
        skipped = [ch["path"] for ch in changes if not _is_valid_community_path(fmt1, ch["path"])]
        if skipped:
            warnings.append(f"skipped_draft_candidates: {len(skipped)} unsupported paths; first candidates: " + ", ".join(path[:256] for path in skipped[:12]))
    if fmt1 in ("gvas", "sqlite"):
        warnings.append("Draft generation supports JSON/INI/XML only. Runtime also reads GVAS/SQLite; use manual templates and docs/community-readers.md schema.")
    if fmt1 == "sqlite":
        warnings.append("SQLite table[0].column is a diagnostic row position; runtime extraction uses table.column.")
    return SaveDiff(fields1, fields2, format=fmt1, total_fields=len(all_keys),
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


def _indexed_path(fields: FieldMap, path: str) -> str:
    parts = path.split(".")
    for index, part in enumerate(parts):
        parent = ".".join(parts[:index])
        if re.fullmatch(r"-\d+", part) and parent in fields.list_lengths:
            resolved = fields.list_lengths[parent] + int(part)
            if resolved < 0:
                return ""  # Out of bounds, never wrap a second time.
            parts[index] = str(resolved)
    return ".".join(parts)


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
    identities = set()
    selected_positive = set()
    for path in selections:
        if fmt == "json" and isinstance(diff_result, SaveDiff):
            before, after = diff_result.before, diff_result.after
            first, last = _indexed_path(before, path), _indexed_path(after, path)
            identity = (first, last)
            if identity in identities:
                raise ValueError("Choose each path once: aliases select the same field")
            identities.add(identity)
            selected_positive.update((first, last))
            if path not in available and first in before and last in after and before[first] != after[last]:
                changes.append({"path": path, "before": before[first], "after": after[last], "kind": "changed"})
                available.add(path)
        if path not in available or not _is_valid_community_path(fmt, path):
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
        if p in selected_positive:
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


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="Earlier save file (stage 1)")
    parser.add_argument("after", type=Path, help="Later save file (stage 2)")
    parser.add_argument("--format", default="auto", choices=("auto", "json", "ini", "xml", "gvas", "sqlite"))
    parser.add_argument("--root", default="documents", choices=sorted(community_readers.ROOTS), help="Save root registry key")
    parser.add_argument("--path", dest="rel_path", default=None, help="Relative save path inside --root (e.g. Game/save.json)")
    parser.add_argument("--out", "--generate", type=Path, default=None, help="Write generated Community JSON Reader spec to this file")
    parser.add_argument("--include", action="append", default=[], help="Changed fact path to include (repeatable)")
    parser.add_argument("--place", help="Changed path explicitly selected as the place")
    parser.add_argument("--objective", help="Changed path explicitly selected as the objective")
    parser.add_argument("--auto-draft", action="store_true", help="Opt in to unproven automatic field suggestions")
    args = parser.parse_args(argv)

    try:
        diff_res = diff_saves(args.before, args.after, fmt=args.format)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, allow_nan=False), file=sys.stderr)
        return 1

    output: dict[str, Any] = {"ok": True, **diff_res}
    if args.out is not None:
        rel = args.rel_path or f"MyGame/{args.after.name}"
        try:
            if (_is_unsafe_path(args.out) or any(
                    args.out.resolve() == source.resolve() or
                    (args.out.exists() and os.path.samefile(args.out, source))
                    for source in (args.before, args.after))):
                raise ValueError("Draft output must be a separate ordinary file; saves are read-only")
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
        print(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))
    except (TypeError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, allow_nan=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
