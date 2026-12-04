"""Extract official OneShot: World Machine Edition map & zone names from gamedata/loc/*.po."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "plugin/py_modules"))
from ddsaves._engines import SaveFormatError, bounded_read_bytes

SOURCES = {"en": "en", "ru": "ru", "es": "es", "pt-br": "pt_br", "zh-cn": "zh_cn"}
_PO_PAIR = re.compile(r'msgid\s+"([^"]+)"\s*\nmsgstr\s+"([^"]*)"')


def parse_po_kv(raw: bytes) -> dict[str, str]:
    text = raw.decode("utf-8-sig")
    out: dict[str, str] = {}
    for m in _PO_PAIR.finditer(text):
        mid, mstr = m.group(1), m.group(2)
        if "=" in mid and mstr.strip():
            k, _ = mid.split("=", 1)
            out[k.strip()] = mstr.strip()
    return out


def generate(game_files: Path, output: Path | None = None) -> dict[str, Path]:
    source = Path(game_files).resolve()
    out_dir = Path(output).resolve() if output is not None else (Path(__file__).resolve().parent / "data")
    if out_dir == source or source in out_dir.parents:
        raise SaveFormatError("refusing to write inside game directory")
    out_dir.mkdir(parents=True, exist_ok=True)
    map_json_raw = bounded_read_bytes(source / "gamedata/oneshot_map_names.json", max_bytes=1024 * 1024)
    zone_json_raw = bounded_read_bytes(source / "gamedata/oneshot_map_zone_names.json", max_bytes=1024 * 1024)
    # Strip trailing commas tolerated by Newtonsoft.Json in oneshot_map_zone_names.json
    zone_clean = re.sub(r",\s*([}\]])", r"\1", zone_json_raw.decode("utf-8-sig"))
    base_maps = {str(item["id"]): item["name"] for item in json.loads(map_json_raw.decode("utf-8-sig"))["map_names"] if item.get("name")}
    base_zones = json.loads(zone_clean)

    generated: dict[str, Path] = {}
    for lang_key, loc_folder in SOURCES.items():
        strings: dict[str, str] = {}
        prov = [
            {"path": "gamedata/oneshot_map_names.json", "sha256": hashlib.sha256(map_json_raw).hexdigest()},
            {"path": "gamedata/oneshot_map_zone_names.json", "sha256": hashlib.sha256(zone_json_raw).hexdigest()},
        ]
        if lang_key == "en":
            for mid, mname in base_maps.items():
                strings[f"map.{mid}"] = mname
            for zid, zname in base_zones.items():
                strings[f"zone.{zid}"] = zname
        else:
            m_rel = f"gamedata/loc/{loc_folder}/map_name_strs.po"
            z_rel = f"gamedata/loc/{loc_folder}/map_zone_name_strs.po"
            mp = source / m_rel
            zp = source / z_rel
            if not mp.is_file() or not zp.is_file():
                continue
            m_raw = bounded_read_bytes(mp, max_bytes=1024 * 1024)
            z_raw = bounded_read_bytes(zp, max_bytes=1024 * 1024)
            for mid, tr in parse_po_kv(m_raw).items():
                strings[f"map.{mid}"] = tr
            for zid, tr in parse_po_kv(z_raw).items():
                strings[f"zone.{zid}"] = tr
            prov.append({"path": m_rel, "sha256": hashlib.sha256(m_raw).hexdigest()})
            prov.append({"path": z_rel, "sha256": hashlib.sha256(z_raw).hexdigest()})
        dst = out_dir / f"oneshot_wme.{lang_key}.json"
        dst.write_text(json.dumps({"game": "oneshot_wme", "language": lang_key, "sources": prov, "strings": strings}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        generated[lang_key] = dst
    return generated
