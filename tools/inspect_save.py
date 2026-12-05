#!/usr/bin/env python3
"""Save-Field Inspector & Community JSON Reader generator for Continue?.

Compares two save files from different stages of a playthrough (before vs after)
for JSON, INI, XML, SQLite, or Unreal Engine GVAS saves, lists every scalar
field that changed, and generates a schema-valid 7-language Continue? Community
JSON Reader definition ready for ``tools/validate_community_reader.py``.

Strictly read-only on save inputs. Pure Python stdlib only.
"""
from __future__ import annotations

import argparse
import configparser
import json
import re
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional
from xml.parsers import expat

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
        out = {}
    if depth > 12 or len(out) >= _MAX_FLAT_KEYS:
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
                    return out
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:64]):
            key = f"{prefix}.{i}" if prefix else str(i)
            if isinstance(v, (dict, list)):
                _flatten_mapping(v, key, out, depth + 1)
            elif isinstance(v, (str, int, float, bool)):
                out[key] = v
                if len(out) >= _MAX_FLAT_KEYS:
                    return out
    return out


def _flatten_ini(data: bytes) -> dict[str, Any]:
    text = data.decode("utf-8", errors="replace").lstrip("\ufeff")
    cp = configparser.RawConfigParser(interpolation=None, strict=False)
    cp.optionxform = str  # preserve exact key casing
    try:
        cp.read_string(text)
    except configparser.Error as exc:
        raise ValueError(f"Invalid INI save: {exc}") from exc
    out: dict[str, Any] = {}
    for sec in cp.sections():
        for k, v in cp.items(sec):
            val_s = v.strip().strip('"')
            if re.fullmatch(r"-?\d+", val_s):
                out[f"{sec}.{k}"] = int(val_s)
            else:
                out[f"{sec}.{k}"] = val_s
    return out


def _flatten_xml(data: bytes) -> dict[str, Any]:
    out: dict[str, Any] = {}
    stack: list[str] = []
    buf: list[str] = []

    def _reject_dtd(*_args: Any, **_kwargs: Any) -> None:
        raise ValueError("XML DOCTYPE/ENTITY declarations are not allowed")

    def start(name: str, attrs: dict[str, str]):
        stack.append(name)
        buf.clear()
        prefix = "/".join(stack)
        # Unity PlayerPrefs style <pref name="key">val</pref>
        if attrs.get("name"):
            stack[-1] = f"{name}[@name={attrs['name']}]"
        else:
            for ak, av in attrs.items():
                if len(out) < _MAX_FLAT_KEYS:
                    out[f"{prefix}/@{ak}"] = av

    def chars(chunk: str):
        if len(buf) < 128:
            buf.append(chunk)

    def end(_name: str):
        text = "".join(buf).strip()
        if text and stack and len(out) < _MAX_FLAT_KEYS:
            path = "/".join(stack)
            out[path] = int(text) if re.fullmatch(r"-?\d+", text) else text
        buf.clear()
        if stack:
            stack.pop()

    parser = expat.ParserCreate("utf-8")
    parser.StartDoctypeDeclHandler = _reject_dtd
    parser.EntityDeclHandler = _reject_dtd
    parser.UnparsedEntityDeclHandler = _reject_dtd
    parser.ExternalEntityRefHandler = lambda *_a: 0
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = chars
    try:
        parser.Parse(data.lstrip(b"\xef\xbb\xbf"), True)
    except expat.ExpatError as exc:
        raise ValueError(f"Invalid XML save: {exc}") from exc
    return out


def _flatten_sqlite(data: bytes) -> dict[str, Any]:
    out: dict[str, Any] = {}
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
            for tbl in tables[:32]:
                if not re.fullmatch(r"[A-Za-z0-9_]+", tbl):
                    continue
                cur = con.execute(f'SELECT * FROM "{tbl}" LIMIT 32')
                cols = [d[0] for d in (cur.description or [])]
                for idx, row in enumerate(cur.fetchall()):
                    for c, v in zip(cols, row):
                        if isinstance(v, (str, int, float)):
                            out[f"{tbl}[{idx}].{c}"] = v
                            if len(out) >= _MAX_FLAT_KEYS:
                                return out
        except sqlite3.Error as exc:
            raise ValueError(f"Invalid SQLite save: {exc}") from exc
        finally:
            con.close()
    finally:
        tmp.unlink(missing_ok=True)
    return out


def extract_fields(path: Path, fmt: str = "auto") -> tuple[str, dict[str, Any]]:
    if _is_unsafe_path(path) or not path.is_file():
        raise ValueError("Save file missing or unsafe path")
    data = bounded_read_bytes(path, max_bytes=_MAX_INSPECT_BYTES)
    resolved_fmt = detect_format(path, data) if fmt == "auto" else fmt
    if resolved_fmt == "json":
        try:
            doc = json.loads(data.decode("utf-8-sig"))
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
            parsed = gvas.parse(data)
        except Exception as exc:
            raise ValueError(f"Invalid GVAS save: {exc}") from exc
        return "gvas", _flatten_mapping(parsed)
    if resolved_fmt == "sqlite":
        return "sqlite", _flatten_sqlite(data)
    raise ValueError(f"Unsupported or unrecognized save format: {resolved_fmt}")


def diff_saves(before_path: Path, after_path: Path, fmt: str = "auto") -> dict[str, Any]:
    fmt1, fields1 = extract_fields(before_path, fmt=fmt)
    fmt2, fields2 = extract_fields(after_path, fmt=fmt if fmt != "auto" else fmt1)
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

    return {"format": fmt1, "total_fields": len(all_keys), "changed_count": len(changes), "changes": changes}


def _label_for_key(leaf: str) -> dict[str, str]:
    clean = leaf.lower().strip()
    if clean in _KNOWN_LABELS:
        return dict(_KNOWN_LABELS[clean])
    pretty = re.sub(r"[_-]+", " ", leaf).strip().title()[:32] or "Value"
    return {lang: pretty for lang in ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")}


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


def build_community_reader_spec(
    diff_result: dict[str, Any],
    *,
    root_kind: str = "documents",
    rel_path: str = "MyGame/save.json",
    max_facts: int = 5,
) -> dict[str, Any]:
    """Build a schema-valid 7-language Continue? Community JSON Reader from a save diff."""
    fmt = diff_result["format"]
    if fmt not in ("json", "ini", "xml"):
        raise ValueError(f"Community JSON readers support json/ini/xml (got {fmt}); use a Python reader for {fmt}.")
    if root_kind not in community_readers.ROOTS:
        raise ValueError(f"Unsupported root '{root_kind}'. Valid: {sorted(community_readers.ROOTS)}")

    changes = diff_result["changes"]
    place_path: Optional[str] = None
    objective_path: Optional[str] = None
    fact_candidates: list[dict[str, Any]] = []

    for ch in changes:
        p = ch["path"]
        if not _is_valid_community_path(fmt, p):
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

    # Prefer monotonically increasing numeric counters first
    fact_candidates.sort(key=lambda c: (0 if c["kind"] == "increased" else 1, c["path"]))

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
    for ch in fact_candidates[:max_facts]:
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
    parser.add_argument("--out", type=Path, default=None, help="Write generated Community JSON Reader spec to this file")
    args = parser.parse_args(argv)

    try:
        diff_res = diff_saves(args.before, args.after, fmt=args.format)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1

    output: dict[str, Any] = {"ok": True, **diff_res}
    if args.out is not None:
        rel = args.rel_path or f"MyGame/{args.after.name}"
        try:
            spec = build_community_reader_spec(diff_res, root_kind=args.root, rel_path=rel)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            output["generated_spec"] = str(args.out.name)
        except (OSError, ValueError) as exc:
            print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
            return 1

    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
