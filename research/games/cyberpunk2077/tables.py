"""Cyberpunk 2077 localization table generator — currently BLOCKED.

The game's localized text lives inside RDAR binary archive files:
  archive/pc/content/lang_<xx>_text.archive  (magic: 0x52444152 / "RDAR")

RDAR archives require a custom parser (implemented in e.g. WolvenKit).
Extracting text in pure Python stdlib is not possible without implementing
the full RDAR + LZ4/OODLE decompression pipeline, which is out of scope for
a contribution reader that must remain zero-dependency.

Provenance of the archive files:
  lang_en_text.archive — found at archive/pc/content/ (7786496 bytes)
  lang_ru_text.archive — found at archive/pc/content/
  lang_de_text.archive — found at archive/pc/content/
  lang_es-es_text.archive — found at archive/pc/content/
  lang_es-mx_text.archive — found at archive/pc/content/
  lang_pt_text.archive  — found at archive/pc/content/
  lang_zh-cn_text.archive — found at archive/pc/content/
  lang_ua_text.archive  — found at archive/pc/content/ (Ukrainian)

RDAR magic confirmed: b'RDAR\\x0c\\x00\\x00\\x00' (version 12)

String values found in ``r6/cache/final.redscripts`` (binary)
(SHA-256: b78043064ae90fb8...):
  difficulty values:   offset 135557 → field name ``difficulty``
  lifepath variants:   ``Nomad`` at 10685, ``StreetKid`` at 10706, ``Corpo`` at 10664
  runtime field names: ``saveVersion`` at 263939, ``gameVersion`` at 263951, ``playTime`` at 1784979

For a future implementation: install WolvenKit and export the
``onscreens.json`` / ``subtitle`` .json files, then rewrite this module
to parse the exported UTF-8 JSON.
"""
from __future__ import annotations
import argparse
from pathlib import Path

SUPPORTED_LANGS = ("en", "ru", "de", "es", "pt-BR", "zh-CN", "uk")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_dir", type=Path, help="Cyberpunk 2077 install directory")
    parser.add_argument(
        "--language",
        choices=SUPPORTED_LANGS,
        default="en",
    )
    args = parser.parse_args()

    archive_dir = args.game_dir / "archive" / "pc" / "content"
    if not archive_dir.is_dir():
        raise SystemExit(f"Cannot find archive dir: {archive_dir}")

    lang_map = {
        "en": "lang_en_text.archive",
        "ru": "lang_ru_text.archive",
        "de": "lang_de_text.archive",
        "es": "lang_es-mx_text.archive",
        "pt-BR": "lang_pt_text.archive",
        "zh-CN": "lang_zh-cn_text.archive",
        "uk": "lang_ua_text.archive",
    }
    archive = archive_dir / lang_map[args.language]
    if not archive.is_file():
        raise SystemExit(f"Archive not found: {archive}")

    magic = archive.read_bytes()[:4]
    if magic != b"RDAR":
        raise SystemExit(f"Unexpected archive magic: {magic!r}")

    raise SystemExit(
        "BLOCKED: RDAR archive parsing requires WolvenKit or equivalent; "
        "pure-stdlib extraction is not supported."
    )


if __name__ == "__main__":
    main()
