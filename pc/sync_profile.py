#!/usr/bin/env python3
"""Export or import a portable Continue? profile (resume notes & card layouts) across PC and Steam Deck."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin" / "py_modules"))
import lan_sync
import profile_sync


def _default_data_dir() -> Path:
    home = Path.home()
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        base = (Path(local_app) if os.path.isabs(local_app) else home / "AppData/Local") / "Continue"
        # On first import data/ may not exist yet. Use the old flat layout
        # only when an actual legacy profile is present.
        if not (base / "data").exists() and any((base / name).is_file() for name in
                ("resume_notes.json", "card_layout.json", ".profile-transaction.json")):
            return base
        return base / "data"
    if sys.platform.startswith('linux'):
        # Match gamehub_bp.default_root and install_linux.sh, including the XDG
        # requirement that an override be absolute. An installed PC profile wins
        # over legacy/Deck locations, even when it currently contains no notes.
        data_home = os.environ.get('XDG_DATA_HOME', '')
        anchor = Path(data_home) if os.path.isabs(data_home) else home / '.local/share'
        if any(ord(c) < 32 for c in str(anchor)):
            raise ValueError("Invalid data home")
        # Match install_linux.sh: only the configured anchor is trusted.
        # Check links below it before considering fallback profiles.
        runtime_data = anchor.resolve() / 'continue-bp' / 'data'
        _check_components(runtime_data)
        if runtime_data.parent.is_dir():
            return runtime_data
    for candidate in (
        home / "homebrew" / "data" / "Continue",
        home / ".local" / "share" / "Continue" / "data",
        home / ".local" / "share" / "Continue",
    ):
        if candidate.is_dir():
            return candidate
    return runtime_data if sys.platform.startswith('linux') else Path.cwd()


def _check_components(path: Path) -> None:
    # Check before abspath can erase a linked component followed by "..".
    path = Path.cwd() / path
    for part in (*reversed(path.parents), path):
        if profile_sync._is_link_or_junction(part):
            raise ValueError("Unsafe symlink or reparse point in path")


def _comparison_path(path: Path) -> Path:
    absolute = Path(os.path.abspath(path))
    if sys.platform == "win32":
        # Win32 aliases trailing dots and spaces in directory names as well.
        return Path(*(part.rstrip(" .").casefold() for part in absolute.parts))
    return absolute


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

    p_lshare = sub.add_parser("lan-share", help="Temporarily share profile over local Wi-Fi with a 6-digit PIN")
    p_lshare.add_argument("--ttl", type=int, default=180, help="Session timeout in seconds (15..600, default: 180)")
    p_lshare.add_argument("--data-dir", type=Path, help="Continue? runtime data directory")

    p_lrecv = sub.add_parser("lan-receive", help="Receive and merge/replace profile from a local Wi-Fi peer")
    p_lrecv.add_argument("address", help="Peer IPv4:port shown on the other device (e.g. IP:54321)")
    p_lrecv.add_argument("pin", help="6-digit PIN shown on the other device")
    p_lrecv.add_argument("--mode", choices=("merge", "replace"), default="merge", help="Import mode (default: merge)")
    p_lrecv.add_argument("--dry-run", action="store_true", help="Preview merge counts without modifying local files")
    p_lrecv.add_argument("--data-dir", type=Path, help="Continue? runtime data directory")

    p_ldisc = sub.add_parser("lan-discover", help="Discover active Continue? Wi-Fi LAN share peers via UDP")
    p_ldisc.add_argument("--timeout", type=float, default=1.5, help="Scan duration in seconds (default: 1.5)")

    args = parser.parse_args(argv)
    try:
        if args.command != "lan-discover":
            data_dir = args.data_dir or _default_data_dir()
            _check_components(data_dir)
        if args.command in ("export", "import"):
            path = args.out if args.command == "export" else args.profile
            _check_components(path)
            target = _comparison_path(path)
            live = _comparison_path(data_dir)
            if target == live or (target.parent == live and target.name.casefold() in {
                    "resume_notes.json", "card_layout.json", ".profile-transaction.json"}):
                raise ValueError("Choose a file separate from the live profile")
        if args.command == "export":
            result = profile_sync.export_profile_file(data_dir, args.out, overwrite=args.overwrite)
        elif args.command == "import":
            result = profile_sync.import_profile_file(data_dir, args.profile, mode=args.mode, dry_run=args.dry_run)
        elif args.command == "lan-discover":
            result = {"ok": True, "peers": lan_sync.discover_lan_peers(timeout=args.timeout)}
        elif args.command == "lan-share":
            import time as _time
            sess = lan_sync.LanShareSession(data_dir, ttl_seconds=max(15, min(args.ttl, 600)))
            try:
                print(json.dumps(sess.status(), indent=2, ensure_ascii=False), flush=True)
                while sess.status()["active"]:
                    _time.sleep(0.5)
            except KeyboardInterrupt:
                pass
            finally:
                sess.close()
            # Never print an active session or repeat the PIN on Ctrl+C.
            result = sess.status()
        else:
            pin = lan_sync.normalize_pin(args.pin)
            if not pin.isascii():
                raise ValueError("invalid_pin")
            result = lan_sync.receive_profile_from_lan(
                data_dir, args.address, pin, mode=args.mode, dry_run=args.dry_run
            )
            if not result.get("ok"):
                print(json.dumps(result, indent=2, ensure_ascii=False), file=sys.stderr)
                return 1
    except (OSError, ValueError, RuntimeError) as error:
        if isinstance(error, RecursionError):
            message = "Profile JSON is too deeply nested"
        elif isinstance(error, RuntimeError):
            message = "Cannot initialize profile sync"
        elif isinstance(error, ValueError):
            message = str(error)
        elif isinstance(error, FileExistsError):
            message = "Output file already exists; pass --overwrite or choose another --out path"
        elif isinstance(error, FileNotFoundError):
            message = "Profile file not found"
        else:
            message = "Cannot read or write profile; check file permissions"
        print(json.dumps({"ok": False, "error": message}), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
