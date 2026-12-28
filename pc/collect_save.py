#!/usr/bin/env python3
"""Collect local save samples for a Continue? game request; never uploads files."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugin/py_modules'))
from save_request_bundle import collect_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('appid')
    parser.add_argument('--out', type=Path, help='Existing output directory (default: Desktop/Downloads)')
    parser.add_argument('--save-dir', type=Path, help='Game save directory (required when no game-specific location is known)')
    parser.add_argument('--dry-run', action='store_true', help='List anonymous entries and hashes without writing')
    args = parser.parse_args()
    try:
        result = collect_bundle(args.appid, out=args.out, save_dir=args.save_dir, dry_run=args.dry_run)
    except (OSError, ValueError) as error:
        # OSError text includes absolute source/output paths. Never echo it.
        message = str(error) if isinstance(error, ValueError) else (
            'Bundle already exists; move it or choose another --out' if isinstance(error, FileExistsError)
            else 'Cannot read sources or write output; check permissions')
        print(json.dumps({'ok': False, 'error': message}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
