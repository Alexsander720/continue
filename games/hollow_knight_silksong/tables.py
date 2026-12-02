"""Silksong provenance audit only; extraction blocked at the encryption boundary.

This deliberately does not claim extracted languages or save fields. It hashes
only the supplied shipped managed assembly; it never loads or executes it.
"""
import argparse
import hashlib
from pathlib import Path
import sys
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'plugin/py_modules'))
from safe_data import checked_directory, snapshot, SaveFormatError

SOURCE = 'Hollow Knight Silksong_Data/Managed/Assembly-CSharp.dll'


def inspect_source(game_files):
    root = checked_directory(game_files)
    raw = snapshot(root / SOURCE)
    return {'path': SOURCE, 'sha256': hashlib.sha256(raw).hexdigest()}


def generate(game_files, output=None):
    inspect_source(game_files)
    raise SaveFormatError('blocked: encrypted-save research boundary; no localization extracted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game_files', type=Path)
    args = parser.parse_args()
    try:
        source = inspect_source(args.game_files)
        print(source['path'], source['sha256'])
    except (OSError, ValueError, TypeError):
        parser.exit(1, 'blocked: source unavailable\n')
    parser.exit(1, 'blocked: encryption boundary; no language tables generated\n')


if __name__ == '__main__':
    main()
