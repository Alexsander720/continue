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
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            base = Path(local_app) / "Continue"
            if (base / "data").is_dir():
                return base / "data"
            return base
    home = Path.home()
    if sys.platform.startswith('linux'):
        # Match gamehub_bp.default_root and install_linux.sh, including the XDG
        # requirement that an override be absolute. An installed PC profile wins
        # over legacy/Deck locations, even when it currently contains no notes.
        data_home = os.environ.get('XDG_DATA_HOME', '')
        anchor = Path(data_home) if os.path.isabs(data_home) else home / '.local/share'
        runtime_data = anchor / 'continue-bp' / 'data'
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
    data_dir = getattr(args, 'data_dir', None) or _default_data_dir()

    try:
        if args.command == "export":
            result = profile_sync.export_profile_file(data_dir, args.out, overwrite=args.overwrite)
        elif args.command == "import":
            result = profile_sync.import_profile_file(data_dir, args.profile, mode=args.mode, dry_run=args.dry_run)
        elif args.command == "lan-discover":
            result = {"ok": True, "peers": lan_sync.discover_lan_peers(timeout=args.timeout)}
        elif args.command == "lan-share":
            import time as _time
            sess = lan_sync.LanShareSession(data_dir, ttl_seconds=args.ttl)
            try:
                print(json.dumps(sess.status(), indent=2, ensure_ascii=False), flush=True)
                while sess.status()["active"]:
                    _time.sleep(0.5)
                result = sess.status()
            except KeyboardInterrupt:
                result = sess.status()
            finally:
                sess.close()
        else:
            result = lan_sync.receive_profile_from_lan(
                data_dir, args.address, args.pin, mode=args.mode, dry_run=args.dry_run
            )
            if not result.get("ok"):
                print(json.dumps(result, indent=2, ensure_ascii=False), file=sys.stderr)
                return 1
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
