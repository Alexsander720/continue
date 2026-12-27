"""Keep the Decky frozen-stdlib limitations from breaking plugin startup."""
from __future__ import annotations

import ast
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap


ROOT = Path(__file__).resolve().parents[1]

# Measured against the live Steam Deck on Decky 3.2.9, 07.12.2026.
DECKY_MISSING = {
    "html.parser", "http.server", "socketserver", "xml", "xml.etree",
    "xml.etree.ElementTree", "xml.dom", "xml.dom.minidom",
    "msvcrt", "winreg", "winsound",
}


_BLOCKED_IMPORT_SCRIPT = textwrap.dedent(r'''
    import asyncio
    import importlib.abc
    import importlib.util
    import logging
    import pathlib
    import sys
    import types

    root = pathlib.Path(sys.argv[1]).resolve()
    temp = pathlib.Path(sys.argv[2]).resolve()
    missing = {
        "html.parser", "http.server", "socketserver", "xml", "xml.etree",
        "xml.etree.ElementTree", "xml.dom", "xml.dom.minidom",
        "msvcrt", "winreg", "winsound",
    }

    class BlockDeckyModules(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if any(fullname == name or fullname.startswith(name + ".") for name in missing):
                raise ModuleNotFoundError("blocked Decky stdlib module: " + fullname, name=fullname)
            return None

    for loaded in list(sys.modules):
        if any(loaded == name or loaded.startswith(name + ".") for name in missing):
            del sys.modules[loaded]
    sys.meta_path.insert(0, BlockDeckyModules())

    decky = types.ModuleType("decky")
    decky.DECKY_PLUGIN_RUNTIME_DIR = str(temp / "runtime")
    decky.logger = logging.getLogger("decky-stdlib-guard")
    sys.modules["decky"] = decky
    aiohttp = types.ModuleType("aiohttp")
    aiohttp.ClientSession = lambda *args, **kwargs: (_ for _ in ()).throw(OSError("offline test stub"))
    aiohttp.ClientTimeout = lambda *args, **kwargs: None
    sys.modules["aiohttp"] = aiohttp
    plugin_dir = root / "plugin"
    sys.path[:0] = [str(plugin_dir), str(plugin_dir / "py_modules")]

    import local_trophies
    import community_readers
    assert local_trophies._parse_trophy_xml(
        b'<trophyconf><trophy id="1"><name>Fixture</name></trophy></trophyconf>')[1]
    assert community_readers._xml(b'<save><level>7</level></save>')["save/level"] == "7"
    print("TROPHY_XML_OK: local trophies and community XML without xml package")

    spec = importlib.util.spec_from_file_location("guarded_plugin_main", plugin_dir / "main.py")
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    plugin = main.Plugin()
    plugin._is_standalone = lambda: False
    plugin._sync_trophy_watcher = lambda settings: None
    asyncio.run(plugin._main())
    asyncio.run(plugin._unload())
    print("IMPORT_OK: plugin/main.py and Plugin._main()")

    from lan_sync import LanShareSession, receive_profile_from_lan
    from resume_notes import ResumeNotes

    source = temp / "source"
    destination = temp / "destination"
    source.mkdir(parents=True)
    destination.mkdir(parents=True)
    ResumeNotes(str(source / "resume_notes.json")).set_entry("413150", "Decky fixture", "RB=parry")
    session = LanShareSession(source, ttl_seconds=60, bind_host="127.0.0.1",
                              display_host="127.0.0.1", advertise=False)
    try:
        result = receive_profile_from_lan(destination, session.address, session.pin, dry_run=True)
        assert result["ok"], result
        assert result["notes_added"] == 1, result
    finally:
        session.close()
    assert not session.status()["active"]
    print("LAN_ROUND_TRIP_OK: profile fetched with the client path; session stopped")

    from tekken_wavu import parse_profile

    fixture = (
        "<html><h2>Ratings</h2><table><tr><td>Jin</td>"
        "<td>\u03bc 1742</td><td>\u03c3\xb2 45</td>"
        "<td>1,200 games</td></tr></table></html>"
    ).encode("utf-8")
    parser = parse_profile.__globals__["_ProfileHTML"]()
    parser.feed(fixture.decode("utf-8"))
    parsed = parse_profile(fixture)
    assert parsed["character"] == "Jin" and parsed["rating"] == 1742 and parsed["games"] == 1200, parsed
    print("TEKKEN_FIXTURE_OK: fallback parser returned Jin / 1742 / 1200")
''')


def test_local_trophy_pack_and_playerprefs_without_xml(tmp_path):
    # File I/O uses the host ABI: Windows needs msvcrt for its share-delete descriptor.
    # The startup guard above separately denies every Deck-missing module.
    script = textwrap.dedent(r'''
        import importlib.abc
        import json
        import pathlib
        import sys
        class NoXml(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if fullname == "xml" or fullname.startswith("xml."):
                    raise ModuleNotFoundError(fullname, name=fullname)
        for name in list(sys.modules):
            if name == "xml" or name.startswith("xml."):
                del sys.modules[name]
        sys.meta_path.insert(0, NoXml())
        sys.path.insert(0, sys.argv[1])
        import local_trophies
        import community_readers
        from ddsaves._engines import read_playerprefs_xml
        root = pathlib.Path(sys.argv[2])
        (root / "trophies").mkdir()
        (root / "trophies/42.json").write_text(json.dumps({"title": "Fixture", "items": [
            {"id": "1", "name": "Synthetic trophy", "unlocked": True}]}), encoding="utf-8")
        trophies = local_trophies.get_trophies(root, 42)
        assert trophies and trophies["total"] == trophies["unlocked"] == 1, trophies
        assert community_readers._xml(b'<save><level>7</level></save>')["save/level"] == "7"
        prefs = root / "prefs.xml"
        prefs.write_bytes(b'<unity_prefs><pref name="level" type="int">7</pref></unity_prefs>')
        assert read_playerprefs_xml(prefs)["level"] == 7
        assert not any(name == "xml" or name.startswith("xml.") for name in sys.modules)
        print("TROPHY_PACK_XML_OK")
    ''')
    result = subprocess.run([sys.executable, "-B", "-c", script, str(ROOT / "plugin/py_modules"), str(tmp_path)],
                            text=True, encoding="utf-8", capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "TROPHY_PACK_XML_OK" in result.stdout


def _is_decky_missing(name: str) -> bool:
    return any(name == missing or name.startswith(missing + ".") for missing in DECKY_MISSING)


def _imported_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        names = [node.module or ""]
        # Catch import forms that request one of the absent child modules.
        for alias in node.names:
            if alias.name == "*":
                continue
            names.append((node.module + "." if node.module else "") + alias.name)
        return names
    return []


def _handler_catches_import_error(handler: ast.ExceptHandler) -> bool:
    def names(node):
        if isinstance(node, ast.Name):
            return {node.id}
        if isinstance(node, ast.Tuple):
            return set().union(*(names(item) for item in node.elts))
        return set()

    return bool(names(handler.type) & {"ImportError", "ModuleNotFoundError", "Exception"})


def _is_windows_test(node: ast.AST) -> bool:
    if not isinstance(node, ast.Compare) or len(node.ops) != 1 or len(node.comparators) != 1:
        return False
    pairs = ((node.left, node.comparators[0]), (node.comparators[0], node.left))
    for left, right in pairs:
        if not isinstance(left, ast.Attribute) or not isinstance(left.value, ast.Name):
            continue
        if not isinstance(right, ast.Constant) or not isinstance(right.value, str):
            continue
        if (left.value.id, left.attr, right.value) in {
            ("os", "name", "nt"), ("sys", "platform", "win32"),
        } and isinstance(node.ops[0], (ast.Eq, ast.Is)):
            return True
    return False


def _unsafe_import(path: Path, tree: ast.AST) -> list[str]:
    parents = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent

    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        names = [name for name in _imported_names(node) if _is_decky_missing(name)]
        if not names:
            continue
        safe = False
        child = node
        parent = parents.get(child)
        while parent is not None:
            if isinstance(parent, ast.Try) and child in parent.body:
                if any(_handler_catches_import_error(handler) for handler in parent.handlers):
                    safe = True
                    break
            if isinstance(parent, ast.If) and child in parent.body and _is_windows_test(parent.test):
                safe = True
                break
            child, parent = parent, parents.get(parent)
        if not safe:
            violations.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno}: {', '.join(names)}")
    return violations


def test_decky_stdlib_guard():
    with tempfile.TemporaryDirectory(prefix="decky-stdlib-guard-") as temp_dir:
        result = subprocess.run(
            [sys.executable, "-c", _BLOCKED_IMPORT_SCRIPT, str(ROOT), temp_dir],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=90,
        )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "IMPORT_OK: plugin/main.py and Plugin._main()" in result.stdout
    assert "LAN_ROUND_TRIP_OK" in result.stdout
    assert "TEKKEN_FIXTURE_OK" in result.stdout
    assert "TROPHY_XML_OK" in result.stdout

    violations = []
    for path in sorted((ROOT / "plugin").rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError) as exc:
            violations.append(f"{path.relative_to(ROOT).as_posix()}: {exc}")
            continue
        violations.extend(_unsafe_import(path, tree))
    assert not violations, "unsafe Decky stdlib imports:\n" + "\n".join(violations)
