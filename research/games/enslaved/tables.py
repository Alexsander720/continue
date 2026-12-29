"""No official unencrypted localization source has been verified for ENSLAVED."""
import argparse
from pathlib import Path

from reader import checked_path


def generate(game_files, language="en"):
    if not checked_path(game_files).is_dir():
        raise ValueError("expected an install directory")
    raise ValueError("blocked: official localization layout is unverified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_files", type=Path)
    parser.add_argument("--language", default="en")
    args = parser.parse_args()
    try:
        generate(args.game_files, args.language)
    except (OSError, ValueError) as error:
        parser.exit(2, str(error) + "\n")


if __name__ == "__main__":
    main()
