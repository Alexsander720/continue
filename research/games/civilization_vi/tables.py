"""Fail-closed localization blueprint: Civilization VI game content unavailable.

The installed directory at the task-supplied library path was empty: no executable,
content directory, localization assets, or app manifest were present.
No text, schema, or localization layout can be verified without the game files.
"""
import argparse
from pathlib import Path

from reader import checked_path


def inspect_source(game_files):
    try:
        root = checked_path(Path(game_files))
        if not root.is_dir():
            return "blocked: source directory missing or inaccessible"
        base = root / "Base/Assets/Text"
        dlc1 = root / "DLC/Expansion1/Assets/Text"
        dlc2 = root / "DLC/Expansion2/Assets/Text"
        for candidate in (base, dlc1, dlc2):
            if candidate.exists():
                return "blocked: localization container found but layout unverified; no text extracted"
        return "blocked: Base/Assets/Text absent; official localization source unavailable"
    except (OSError, ValueError, TypeError):
        return "blocked: source directory missing or inaccessible"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_files", type=Path)
    parser.add_argument("--language", choices=("en", "ru", "uk"), default="en")
    args = parser.parse_args(argv)
    print(inspect_source(args.game_files))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
