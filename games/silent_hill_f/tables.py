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


def build_from_pak(install_dir: Path) -> dict:
    from i18n_assets import Pak, locres

    pak_path = install_dir / "SHf/Content/Paks/SHf-Windows.pak"
    pak = Pak(pak_path)
    en_raw = pak.read("SHf/Content/Localization/Game/en/Game.locres")
    ru_raw = pak.read("SHf/Content/Localization/Game/ru/Game.locres")
    en_map = {k.split("::", 1)[-1]: v for k, v in locres(en_raw).items()}
    ru_map = {k.split("::", 1)[-1]: v for k, v in locres(ru_raw).items()}
    locations = {}
    for key in sorted(k for k in en_map if k.startswith("Str_Loc_")):
        m = re.match(r"^Str_Loc_(?:Dark|Fog)_(.+)$", key)
        if m:
            locations[m.group(1)] = {"_i18n": 1, "en": en_map[key], "ru": ru_map.get(key, "")}
    missions = {
        key: {"_i18n": 1, "en": en_map[key], "ru": ru_map.get(key, "")}
        for key in sorted(k for k in en_map if k.startswith("Str_MH_"))
    }
    return {
        "_generator": "games/silent_hill_f/tables.py",
        "_source": {
            "appid": 2947440,
            "pak_member_en_sha256": hashlib.sha256(en_raw).hexdigest(),
            "pak_member_ru_sha256": hashlib.sha256(ru_raw).hexdigest(),
        },
        "locations": locations,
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
