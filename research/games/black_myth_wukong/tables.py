"""Fail-closed localization blueprint: installed Wukong content was unavailable.

The inspected directory held saves only. No source text, totals, schema, or
package encryption status can be verified without official game content.
"""
import argparse
from pathlib import Path

from reader import linked


def inspect_source(game_files):
    try:
        root = Path(game_files)
        if linked(root) or not root.is_dir():
            return "blocked: source directory missing, linked or inaccessible"
        content = root / "b1/Content"
        if not content.exists():
            return "blocked: b1/Content absent; official localization source unavailable"
        if linked(content):
            return "blocked: linked content directory"
        return "blocked: localization container/schema not verified; no text extracted"
    except (OSError, ValueError, TypeError):
        return "blocked: source directory missing, linked or inaccessible"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_files", type=Path)
    parser.add_argument("--language", choices=("en", "ru", "uk"), default="en")
    args = parser.parse_args(argv)
    print(inspect_source(args.game_files))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
