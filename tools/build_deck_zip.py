"""Build Continue/ zip and checksum from this checkout, with no network or local paths."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
_LF_TEXT_EXTS = frozenset({
    ".py", ".js", ".json", ".css", ".svg", ".md", ".txt", ".html", ".sh", ".ps1", ".cmd", ".xml", ".yml", ".yaml",
})
_LF_TEXT_NAMES = frozenset({"LICENSE", "NOTICE"})


def _normalize_entry_bytes(name: str, data: bytes) -> bytes:
    """Normalize CRLF -> LF on text entries so Windows and Linux builds emit identical SHA-256."""
    base = name.rsplit("/", 1)[-1]
    ext = Path(base).suffix.lower()
    if (ext in _LF_TEXT_EXTS or base in _LF_TEXT_NAMES) and b"\r\n" in data:
        return data.replace(b"\r\n", b"\n")
    return data


def runtime_file(path, source):
    """Exclude local caches, editor backups and temporary files on both platforms."""
    relative = path.relative_to(source)
    return (path.is_file() and not any(part.startswith('.') or part in ('__pycache__', 'node_modules')
                                      for part in relative.parts)
            and path.suffix.lower() not in ('.pyc', '.pyo', '.tmp', '.bak', '.swp', '.swo')
            and not path.name.endswith('~') and '.bak-' not in path.name)


def _write_entry(zipped, name, data):
    data = _normalize_entry_bytes(name, data)
    info = zipfile.ZipInfo(name, date_time=ZIP_TIMESTAMP)
    info.create_system = 3
    info.external_attr = (0o100644 << 16)
    zipped.writestr(info, data, compress_type=zipfile.ZIP_STORED)


def verify_card_layout_package(entries, source, prefix):
    """Real checkouts must ship the shared layout backend on both platforms."""
    name = "py_modules/card_layout.py"
    if (source / name).is_file() and prefix + name not in entries:
        raise ValueError("Card layout package missing " + name)


def verify_tekken_package(entries, source, prefix):
    """If this checkout ships Wavu, require its client and complete authored icon set."""
    if not (source / "py_modules/tekken_wavu.py").is_file():
        return  # Minimal synthetic fixtures and older source trees.
    required = ["py_modules/tekken_wavu.py"] + [
        "assets/game_icons/1778820/tekken_" + name + ".png"
        for name in ("rank", "power", "rating", "matches")]
    for name in required:
        if prefix + name not in entries:
            raise ValueError("Wavu package missing " + name)


def scan_public_source(source):
    """Keep reviewed examples scoped to their repository path when scanning a subtree."""
    spec = importlib.util.spec_from_file_location("continue_private_scan", Path(__file__).with_name("scan_private.py"))
    scanner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scanner)
    prefix = source.name + "/"
    scanner.PUBLIC_EXAMPLES = {name[len(prefix):]: rules for name, rules in scanner.PUBLIC_EXAMPLES.items()
                               if name.startswith(prefix)}
    return scanner.scan_tree(source)


def build(root: Path, version: str, candidate: str = "") -> tuple[Path, Path]:
    version = version.removeprefix("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Version must have the form 0.1.0 or v0.1.0")
    if candidate and not re.fullmatch(r"r[1-9][0-9]*", candidate):
        raise ValueError("Candidate must have the form r2")
    root = root.resolve()
    source = root / "plugin"
    for required in ("main.py", "dist/index.js", "plugin.json", "package.json", "py_modules/deck_saves.py",
                     "py_modules/community_readers.py", "py_modules/sfw.py"):
        if not (source / required).is_file():
            raise ValueError(f"Missing public source: plugin/{required}")
    findings = scan_public_source(source)
    if findings:
        raise ValueError(f"Plugin private scan failed: {len(findings)} findings (run tools/scan_private.py)")
    destination = root / "dist"
    destination.mkdir(exist_ok=True)
    label = version + ("-" + candidate if candidate else "")
    archive = destination / f"continue-deck-{label}.zip"
    checksum = archive.with_name(archive.name + ".sha256")
    with tempfile.NamedTemporaryFile(dir=destination, suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        entries = {}
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_STORED) as zipped:
            for path in sorted(source.rglob("*")):
                if not runtime_file(path, source):
                    continue
                relative = path.relative_to(source).as_posix()
                if relative == "RELEASE.json":
                    continue
                data = path.read_bytes()
                if relative == "package.json":
                    package = json.loads(data)
                    package["version"] = version
                    data = (json.dumps(package, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
                if relative in ("LICENSE", "NOTICE.md"):
                    continue
                entries["Continue/" + relative] = data
            for name in ("LICENSE", "NOTICE.md"):
                entries["Continue/" + name] = (root / name).read_bytes()
            entries["Continue/RELEASE.json"] = (json.dumps({"version": version, "channel": "public"}, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            verify_tekken_package(entries, source, "Continue/")
            verify_card_layout_package(entries, source, "Continue/")
            for name, data in sorted(entries.items()):
                _write_entry(zipped, name, data)
        with zipfile.ZipFile(temporary) as zipped:
            if zipped.testzip() is not None:
                raise ValueError("Built ZIP failed CRC verification")
        temporary.replace(archive)
    except Exception:
        # Retain a failed build for inspection; never remove previous artifacts.
        raise
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum.write_text(f"{digest}  {archive.name}\n", encoding="utf-8", newline="\n")
    print(f"Built {archive.name}: {archive.stat().st_size} bytes")
    print(f"SHA256 {digest}")
    return archive, checksum


def get_package_version(root: Path = ROOT) -> str:
    package_json = root / "plugin" / "package.json"
    data = json.loads(package_json.read_text(encoding="utf-8"))
    version = data.get("version")
    if not version or not isinstance(version, str):
        raise ValueError(f"Invalid or missing version in {package_json}")
    return version


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", nargs="?", default=None, help="Release version (defaults to plugin/package.json version)")
    parser.add_argument("--candidate", default="", help="Local archive suffix such as r2; embedded version stays semantic")
    args = parser.parse_args()
    version = args.version or get_package_version(ROOT)
    try:
        build(ROOT, version, args.candidate)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Build failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
