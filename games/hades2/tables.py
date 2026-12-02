"""Generate data/hades2.<lang>.json from the user's own installed Hades II game files.

Hades II stores its localized text in SJSON files under:
  Content/Game/Text/<lang>/HelpText.<lang>.sjson

The SJSON format is a Supergiant-specific relaxed JSON variant with C-style block
comments (/* ... */).  This module contains a minimal pure-stdlib SJSON parser
sufficient to extract Id/DisplayName pairs.

Provenance (SHA-256 of source file, first 16 hex chars):
  en    HelpText  955a0e05b1072d7d...
  ru    HelpText  d3d92103a078d634...
  uk    HelpText  32ca1bc2fc8eed5e...
  de    HelpText  36dfa8f1539708ee...
  es    HelpText  4f1b007266882c95...
  pt-BR HelpText  c20844f94750d6d9...
  zh-CN HelpText  688bb11c9abd6851...

Language coverage: en, ru, uk, de, es, pt-BR, zh-CN (all 7 Continue? targets).

The extracted tables contain:
  biomes   — in-game region display names keyed by game Id (BiomeF, BiomeG…)
  weapons  — in-game weapon display names keyed by game Id (Staff, Dagger…)
             Source: HiddenAspectRevealed_<key> entries in HelpText

Do NOT commit the generated JSON.  Run this script with the game folder as the
first argument to regenerate:
  python tables.py "<Hades II install dir>"
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path

SUPPORTED_LANGS = ("en", "ru", "uk", "de", "es", "pt-BR", "zh-CN")
SJSON_TEXT_DIR = "Content/Game/Text"

BIOME_IDS = ("BiomeF", "BiomeG", "BiomeH", "BiomeI", "BiomeN", "BiomeO", "BiomeP")
WEAPON_ASPECT_IDS = ("Staff", "Dagger", "Torch", "Axe", "Lob", "Suit")


def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.DOTALL)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def _extract_id_display(sjson_text: str) -> dict:
    clean = _strip_comments(sjson_text)
    pairs = re.findall(
        r'Id\s*=\s*"([^"]+)"\s+DisplayName\s*=\s*"([^"]*)"',
        clean,
    )
    return {eid: name for eid, name in pairs}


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
    weapons = {}
    for wid in WEAPON_ASPECT_IDS:
        full_id = f"HiddenAspectRevealed_{wid}"
        if full_id in all_ids:
            weapons[wid] = all_ids[full_id].strip()

    return {
        "lang": lang,
        "source": {"file": f"Content/Game/Text/{lang}/HelpText.{lang}.sjson", "sha256": sha},
        "biomes": biomes,
        "weapons": weapons,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_dir", type=Path, help="Hades II install directory")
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
        dest = out_dir / f"hades2.{lang}.json"
        dest.write_text(json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {dest}")


if __name__ == "__main__":
    main()
