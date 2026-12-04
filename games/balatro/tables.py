"""Extract Balatro official Lua localization from Balatro.exe ZIP without executing Lua."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugin/py_modules"))
from ddsaves.balatro import MAX_DECOMPRESSED, parse_lua
from ddsaves._engines import SaveFormatError, bounded_read_bytes

SOURCES = {"en": "en-us", "ru": "ru", "de": "de", "es": "es_ES", "pt-br": "pt_BR", "zh-cn": "zh_CN"}


def selected_strings(data: dict) -> dict[str, str]:
    result: dict[str, str] = {}
    descriptions = data.get("descriptions", {})
    if not isinstance(descriptions, dict):
        raise SaveFormatError("invalid descriptions")
    for category, entries in descriptions.items():
        if isinstance(entries, dict):
            for key, item in entries.items():
                if isinstance(item, dict) and isinstance(item.get("name"), str):
                    result[f"descriptions.{category}.{key}.name"] = item["name"]
    misc = data.get("misc", {})
    if not isinstance(misc, dict):
        raise SaveFormatError("invalid misc")
    for category, entries in misc.items():
        if isinstance(entries, dict):
            for key, item in entries.items():
                if isinstance(item, str):
                    result[f"misc.{category}.{key}"] = item
    return result


def generate(game_files: Path, output: Path | None = None) -> dict[str, Path]:
    source = Path(game_files).resolve()
    out_dir = Path(output).resolve() if output is not None else (Path(__file__).resolve().parent / "data")
    if out_dir == source or source in out_dir.parents:
        raise SaveFormatError("refusing to write inside game directory")
    out_dir.mkdir(parents=True, exist_ok=True)
    exe_bytes = bounded_read_bytes(source / "Balatro.exe", max_bytes=128 * 1024 * 1024)
    digest = hashlib.sha256(exe_bytes).hexdigest()
    generated: dict[str, Path] = {}
    with zipfile.ZipFile(io.BytesIO(exe_bytes)) as archive:
        names = archive.namelist()
        for language, code in SOURCES.items():
            member = f"localization/{code}.lua"
            if member not in names:
                continue
            info = archive.getinfo(member)
            if info.file_size > MAX_DECOMPRESSED or info.flag_bits & 1:
                raise SaveFormatError("oversized or encrypted ZIP member")
            raw = archive.read(info)
            strings = selected_strings(parse_lua(raw))
            target = out_dir / f"balatro.{language}.json"
            payload = {
                "game": "balatro",
                "language": language,
                "sources": [
                    {"path": "Balatro.exe", "sha256": digest},
                    {"path": member, "sha256": hashlib.sha256(raw).hexdigest()},
                ],
                "strings": strings,
            }
            target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
            generated[language] = target
    return generated


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("game_files", type=Path, nargs="?")
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    if args.game_files is None:
        print("Numeric Balatro card facts use _labels.json; pass Balatro install path to extract localization tables.")
        return
    for lang_code in generate(args.game_files, args.output):
        print(lang_code)


if __name__ == "__main__":
    main()
