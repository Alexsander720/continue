"""Extract SILENT HILL f location, mission-hint, and ending strings from an unencrypted SHf-Windows.pak."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))


_PAK_LANGS = (
    ("en", "en"),
    ("ru", "ru"),
    ("de", "de"),
    ("es", "es"),
    ("pt-br", "pt-BR"),
    ("zh-cn", "zh-Hans"),
)

_ENDING_KEYS = (
    ("A", "Str_EndingList_EndingA_Title"),
    ("B", "Str_EndingList_EndingB_Title"),
    ("C", "Str_EndingList_EndingC_Title"),
    ("D", "Str_EndingList_EndingD_Title"),
    ("UFO", "Str_EndingList_EndingUFO_Title"),
)


def build_from_pak(install_dir: Path) -> dict:
    from i18n_assets import Pak, locres

    pak_path = install_dir / "SHf/Content/Paks/SHf-Windows.pak"
    pak = Pak(pak_path)
    lang_maps: dict[str, dict[str, str]] = {}
    source: dict[str, object] = {
        "appid": 2947440,
        "pak": "SHf/Content/Paks/SHf-Windows.pak",
        "pak_bytes": pak_path.stat().st_size,
        "official_langs_absent_in_game": ["uk"],
    }
    exe_path = install_dir / "SHf/Binaries/Win64/SHf-Win64-Shipping.exe"
    if exe_path.is_file():
        h_exe = hashlib.sha256()
        with exe_path.open("rb") as efh:
            for chunk in iter(lambda: efh.read(1 << 20), b""):
                h_exe.update(chunk)
        source["shipping_exe"] = "SHf/Binaries/Win64/SHf-Win64-Shipping.exe"
        source["shipping_exe_sha256"] = h_exe.hexdigest()
    for code, ue_dir in _PAK_LANGS:
        member = f"SHf/Content/Localization/Game/{ue_dir}/Game.locres"
        if member not in pak.entries:
            continue
        raw = pak.read(member)
        lmap: dict[str, str] = {}
        for full_k, val in locres(raw).items():
            short_k = full_k.split("::", 1)[-1]
            if val and short_k not in lmap:
                lmap[short_k] = val
        lang_maps[code] = lmap
        slug = code.replace("-", "_")
        source[f"pak_member_{slug}"] = member
        source[f"pak_member_{slug}_sha256"] = hashlib.sha256(raw).hexdigest()
        source[f"pak_member_{slug}_bytes"] = len(raw)

    en_map = lang_maps.get("en", {})

    def _entry(key: str) -> dict[str, object]:
        row: dict[str, object] = {"_i18n": 1}
        for code, _ in _PAK_LANGS:
            val = lang_maps.get(code, {}).get(key, "")
            if val:
                row[code] = val
        return row

    locations = {}
    for key in sorted(k for k in en_map if k.startswith("Str_Loc_")):
        m = re.match(r"^Str_Loc_(?:Dark|Fog)_(.+)$", key)
        if m:
            locations[m.group(1)] = _entry(key)
    endings = {ek: _entry(loc_key) for ek, loc_key in _ENDING_KEYS if loc_key in en_map}
    missions = {
        key: _entry(key)
        for key in sorted(k for k in en_map if k.startswith("Str_MH_"))
    }
    return {
        "_generator": "games/silent_hill_f/tables.py",
        "_source": source,
        "locations": locations,
        "endings": endings,
        "missions": missions,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("install_dir", nargs="?", type=Path)
    args = ap.parse_args()
    if args.install_dir:
        print(json.dumps(build_from_pak(args.install_dir), ensure_ascii=False, indent=2))
    else:
        print("Pass the SILENT HILL f install directory to regenerate silent_hill_f.json.")


if __name__ == "__main__":
    main()
