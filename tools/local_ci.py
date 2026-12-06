"""Run every offline CI/build step. It never creates or uploads a GitHub Release."""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def run(command, cwd=ROOT, timeout=900):
    display = ["python" if part == sys.executable else part for part in command]
    print("$ " + " ".join(display), flush=True)
    result = subprocess.run(command, cwd=cwd, timeout=timeout, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
    if result.returncode:
        raise SystemExit(result.returncode)


def get_package_version(root: Path = ROOT) -> str:
    package_json = root / "plugin" / "package.json"
    data = json.loads(package_json.read_text(encoding="utf-8"))
    version = data.get("version")
    if not version or not isinstance(version, str):
        raise ValueError(f"Invalid or missing version in {package_json}")
    return version


def _root_pytest_files(tests_dir: Path) -> list[str]:
    """Discover top-level tests/test_*.py files defining standalone pytest functions (skipped by unittest discover)."""
    found: list[str] = []
    for path in sorted(tests_dir.glob("test_*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        if any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_") for node in tree.body):
            found.append(path.resolve().relative_to(ROOT).as_posix())
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=None, help="Release version (defaults to plugin/package.json version)")
    parser.add_argument("--basetemp", default=None, help="Optional pytest --basetemp directory (or CONTINUE_PYTEST_BASETEMP env)")
    args = parser.parse_args()
    version = args.version or get_package_version(ROOT)
    # These are the workflow steps. Unit tests contain synthetic proof stages only.
    run([sys.executable, "tools/scan_private.py"])
    run([sys.executable, "tools/check_links.py"])
    run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    root_pytest = _root_pytest_files(ROOT / "tests")
    pytest_cmd = [sys.executable, "-m", "pytest", "-q", *root_pytest, "tests/pc", "tests/deck"]
    basetemp = args.basetemp or os.environ.get("CONTINUE_PYTEST_BASETEMP")
    if basetemp:
        pytest_cmd.extend(["--basetemp", Path(basetemp).as_posix() if os.name == "nt" else basetemp])
    elif os.name == "nt" and "--basetemp" not in os.environ.get("PYTEST_ADDOPTS", ""):
        pytest_cmd.extend(["--basetemp", (Path(tempfile.gettempdir()) / f"pytest-continue-ci-{os.getpid()}").as_posix()])
    run(pytest_cmd, timeout=1500)
    run(["node", "--check", "plugin/dist/index.js"])
    for js_file in (
        sorted((ROOT / "plugin" / "assets").glob("*.js"))
        + sorted((ROOT / "pc").glob("*.js"))
        + sorted((ROOT / "site").glob("*.js"))
    ):
        run(["node", "--check", js_file.relative_to(ROOT).as_posix()])
    folders = sorted(
        path for path in (ROOT / "games").glob("*")
        if path.is_dir() and ((path / "game.json").is_file() or (path / "test_reader.py").is_file())
    )
    for folder in folders:
        run([sys.executable, "-I", "tools/run_game_tests.py", folder.name])
        run([sys.executable, "tools/gate/check_cards.py", "--allow-missing-stages", "--timeout", "15", folder.name])
    research_folders = sorted(
        path for path in (ROOT / "research" / "games").glob("*")
        if path.is_dir() and ((path / "game.json").is_file() or (path / "test_reader.py").is_file())
    )
    for folder in research_folders:
        run([sys.executable, "-I", "tools/run_game_tests.py", "--root", "research", folder.name])
    if not folders:
        print("Contribution proof gate: no games/ contributions present; gate behavior tested with synthetic stages", flush=True)
    run([sys.executable, "tools/build_deck_zip.py", version])
    version = version.removeprefix("v")
    archive = ROOT / "dist" / f"continue-deck-{version}.zip"
    checksum = archive.with_name(archive.name + ".sha256")
    expected = hashlib.sha256(archive.read_bytes()).hexdigest()
    if checksum.read_text(encoding="utf-8") != f"{expected}  {archive.name}\n":
        raise SystemExit("Checksum mismatch")
    with zipfile.ZipFile(archive) as zipped:
        if zipped.testzip() is not None:
            raise SystemExit("ZIP CRC check failed")
        marker = json.loads(zipped.read("Continue/RELEASE.json"))
        if marker != {"version": version, "channel": "public"}:
            raise SystemExit("RELEASE.json mismatch")
        deck_names = set(zipped.namelist())
        for req in (
            "Continue/main.py",
            "Continue/dist/index.js",
            "Continue/py_modules/card_layout.py",
            "Continue/py_modules/profile_sync.py",
            "Continue/py_modules/save_radar.py",
            "Continue/py_modules/steam_local_facts.py",
        ):
            if req not in deck_names:
                raise SystemExit(f"Deck package missing {req}")
        if any("__pycache__" in name or name.endswith(".pyc") for name in deck_names):
            raise SystemExit("Bytecode in release")
        print(f"Release readback: {len(deck_names)} files; marker and checksum verified", flush=True)
    run([sys.executable, "tools/build_pc_zip.py", version])
    pc_archive = ROOT / "dist" / f"continue-pc-{version}.zip"
    pc_checksum = pc_archive.with_name(pc_archive.name + ".sha256")
    pc_expected = hashlib.sha256(pc_archive.read_bytes()).hexdigest()
    if pc_checksum.read_text(encoding="utf-8") != f"{pc_expected}  {pc_archive.name}\n":
        raise SystemExit("PC checksum mismatch")
    with zipfile.ZipFile(pc_archive) as zipped:
        if zipped.testzip() is not None:
            raise SystemExit("PC ZIP CRC check failed")
        pc_marker = json.loads(zipped.read("Continue/RELEASE.json"))
        if pc_marker != {"version": version, "channel": "public", "platform": "windows"}:
            raise SystemExit("PC RELEASE.json mismatch")
        if json.loads(zipped.read("Continue/plugin/RELEASE.json")) != {"version": version, "channel": "public"}:
            raise SystemExit("PC shared backend public-mode marker mismatch")
        names = set(zipped.namelist())
        for req in (
            "Continue/pc/ws_min.py",
            "Continue/pc/install.ps1",
            "Continue/pc/uninstall.ps1",
            "Continue/pc/gamehub_bp.py",
            "Continue/pc/launch_curtain.py",
            "Continue/pc/sync_profile.py",
            "Continue/plugin/main.py",
            "Continue/plugin/py_modules/hltb.py",
            "Continue/plugin/py_modules/card_layout.py",
            "Continue/plugin/py_modules/profile_sync.py",
            "Continue/plugin/py_modules/save_radar.py",
            "Continue/plugin/py_modules/steam_local_facts.py",
            "Continue/setup.cmd",
            "Continue/LICENSE",
            "Continue/NOTICE.md",
            "Continue/docs/install-pc.md",
        ):
            if req not in names:
                raise SystemExit(f"PC package missing {req}")
        if any("__pycache__" in name or name.endswith(".pyc") for name in names):
            raise SystemExit("Bytecode in PC release")
        print(f"PC release readback: {len(names)} files; marker and checksum verified", flush=True)
    print("Local CI: PASSED. GitHub upload is a workflow-only draft step and was not executed.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
