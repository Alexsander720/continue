"""Generate data/hades.<lang>.json from the user's own installed Hades game files.

Hades stores its localized text in SJSON files under:
  Content/Game/Text/<lang>/HelpText.<lang>.sjson
  Content/Game/Text/<lang>/CodexText.<lang>.sjson  (weapon lore text)

The SJSON format is a Supergiant-specific relaxed JSON variant with C-style block
comments (/* ... */) and unquoted keys.  This module contains a minimal pure-stdlib
SJSON parser sufficient to extract Id/DisplayName pairs.

Provenance (SHA-256 of source file, first 16 hex chars):
  en  HelpText  3e9236427492819d...
  ru  HelpText  e5b1407d663a2c5d...
  de  HelpText  82abc8ae1d507247...
  es  HelpText  50708e749538fd25...
  pt-BR HelpText c8dc2860a9f472bf...
  zh-CN HelpText 0dc218bc3b8fc2e5...

Language coverage (games with English-to-X verified):
  en, ru, de, es, pt-BR, zh-CN  — Ukrainian not present in this release.

The extracted tables contain:
  biomes   — in-game region display names keyed by game Id (Tartarus, etc.)
  weapons  — in-game weapon display names keyed by game Id (SwordWeapon, etc.)

Do NOT commit the generated JSON.  Run this script with the game folder as the
first argument to regenerate:
  python tables.py "<Hades install dir>"
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path

SUPPORTED_LANGS = ("en", "ru", "de", "es", "pt-BR", "zh-CN")
SJSON_TEXT_DIR = "Content/Game/Text"

BIOME_IDS = ("Tartarus", "Asphodel", "Elysium", "Styx", "Surface")
WEAPON_IDS = ("SwordWeapon", "SpearWeapon", "ShieldWeapon", "BowWeapon", "FistWeapon", "GunWeapon")


def _strip_comments(text: str) -> str:
    """Remove /* ... */ block comments and // line comments from SJSON."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def _extract_id_display(sjson_text: str) -> dict:
    """Return {Id: DisplayName} mapping from an SJSON Texts array."""
    clean = _strip_comments(sjson_text)
    pairs = re.findall(
        r'Id\s*=\s*"([^"]+)"\s+DisplayName\s*=\s*"([^"]*)"',
        clean,
    )
    return {eid: name for eid, name in pairs}


def _load_file(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
        return _extract_id_display(text)
    except (OSError, UnicodeDecodeError):
        return {}


def build_table(game_dir: Path, lang: str) -> dict:
    """Extract biome and weapon names for *lang* from the installed game files."""
    text_dir = game_dir / SJSON_TEXT_DIR / lang
    helptext = text_dir / f"HelpText.{lang}.sjson"

    if not helptext.is_file():
        raise FileNotFoundError(f"HelpText not found: {helptext}")

    raw = helptext.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    all_ids = _extract_id_display(raw.decode("utf-8", errors="replace"))

    biomes = {bid: all_ids[bid] for bid in BIOME_IDS if bid in all_ids}
    weapons = {wid: all_ids[wid] for wid in WEAPON_IDS if wid in all_ids}

    return {
        "lang": lang,
        "source": {"file": f"Content/Game/Text/{lang}/HelpText.{lang}.sjson", "sha256": sha},
        "biomes": biomes,
        "weapons": weapons,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_dir", type=Path, help="Hades install directory")
    parser.add_argument(
        "--language",
        choices=SUPPORTED_LANGS,
        default="en",
        help="Language to extract (default: en)",
    )
    parser.add_argument(
        "--all-languages",
        action="store_true",
        help="Extract all supported languages",
    )
    args = parser.parse_args()

    langs = SUPPORTED_LANGS if args.all_languages else [args.language]
    out_dir = Path("data")
    out_dir.mkdir(exist_ok=True)

    for lang in langs:
        try:
            table = build_table(args.game_dir, lang)
        except FileNotFoundError as e:
            print(f"SKIP {lang}: {e}")
            continue
        dest = out_dir / f"hades.{lang}.json"
        dest.write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {dest}")


if __name__ == "__main__":
    main()
