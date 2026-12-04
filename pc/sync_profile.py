#!/usr/bin/env python3
"""Export or import a portable Continue? profile (resume notes & card layouts) across PC and Steam Deck."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin" / "py_modules"))
import profile_sync


def _default_data_dir() -> Path:
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            base = Path(local_app) / "Continue"
            if (base / "data").is_dir():
                return base / "data"
            return base
    home = Path.home()
    for candidate in (
        home / "homebrew" / "data" / "Continue",
        home / ".local" / "share" / "Continue" / "data",
        home / ".local" / "share" / "Continue",
    ):
        if candidate.is_dir():
            return candidate
    return Path.cwd()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_exp = sub.add_parser("export", help="Export resume notes and card layouts to a portable JSON file")
    p_exp.add_argument("--out", type=Path, required=True, help="Output JSON file path")
    p_exp.add_argument("--data-dir", type=Path, help="Continue? runtime data directory")
    p_exp.add_argument("--overwrite", action="store_true", help="Overwrite existing output file")

    p_imp = sub.add_parser("import", help="Import and merge/replace resume notes and card layouts from JSON")
    p_imp.add_argument("profile", type=Path, help="Input portable profile JSON file")
    p_imp.add_argument("--mode", choices=("merge", "replace"), default="merge", help="Import mode (default: merge)")
    p_imp.add_argument("--dry-run", action="store_true", help="Preview merge counts without modifying local files")
    p_imp.add_argument("--data-dir", type=Path, help="Continue? runtime data directory")

    args = parser.parse_args(argv)
    data_dir = args.data_dir or _default_data_dir()

    try:
        if args.command == "export":
            result = profile_sync.export_profile_file(data_dir, args.out, overwrite=args.overwrite)
        else:
            result = profile_sync.import_profile_file(data_dir, args.profile, mode=args.mode, dry_run=args.dry_run)
    except (OSError, ValueError) as error:
        if isinstance(error, ValueError):
            message = str(error)
        elif isinstance(error, FileExistsError):
            message = "Output file already exists; pass --overwrite or choose another --out path"
        elif isinstance(error, FileNotFoundError):
            message = "Profile file not found"
        else:
            message = "Cannot read or write profile; check file permissions"
        print(json.dumps({"ok": False, "error": message}), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
