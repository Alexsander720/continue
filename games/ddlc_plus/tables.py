"""Identify official language sources without decrypting or exporting text.

The installed .cy bundles are loaded through XorFileStream. AGENTS.md forbids
bypassing encryption, so generation is deliberately blocked.
"""
from __future__ import annotations
import argparse
import hashlib
from pathlib import Path
from reader import bounded_bytes

# SupportedLanguages.LoadLinesForEnglishLookup names this bundle explicitly.
# Other mappings live in encrypted assets and are not inferred from filenames.
LANGUAGE_FILES = {"en": "langen-us.cy"}

class BlockedError(ValueError):
    pass


def source_inventory(game_files, language="en") -> dict:
    """Return identity only. Bytes are never transformed or deserialized."""
    if language not in LANGUAGE_FILES:
        raise ValueError("unsupported language")
    path = (Path(game_files) / "Doki Doki Literature Club Plus_Data" /
            "StreamingAssets/AssetBundles/Windows" / LANGUAGE_FILES[language])
    raw = bounded_bytes(path)
    return {"file": str(path), "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "status": "blocked", "reason": "encrypted_official_language_bundle"}


def generate(game_files, language="en", output=None):
    source_inventory(game_files, language)
    raise BlockedError("blocked: official language bundles use XorFileStream; encryption must not be bypassed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_files", type=Path)
    parser.add_argument("--language", choices=tuple(LANGUAGE_FILES), default="en")
    parser.add_argument("--output", type=Path, help="Reserved; no output is written while blocked")
    args = parser.parse_args()
    try:
        generate(args.game_files, args.language, args.output)
    except (OSError, ValueError) as error:
        parser.exit(2, str(error) + "\n")

if __name__ == "__main__":
    main()
