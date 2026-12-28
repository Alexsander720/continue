"""Portable release tooling tests; every fixture is synthetic, never a real save."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def load_tool(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseTools(unittest.TestCase):
    def test_linux_readiness_waits_for_slow_start_and_returns_immediately(self):
        import ast
        from types import SimpleNamespace
        from unittest.mock import Mock

        script = (ROOT / 'pc/install_linux.sh').read_text()
        block = script.split("<<'PY_LIFECYCLE'\n", 1)[1].split('\nPY_LIFECYCLE', 1)[0]
        start = next(node for node in ast.parse(block).body if isinstance(node, ast.FunctionDef) and node.name == 'start')
        code = compile(ast.Module(body=[start], type_ignores=[]), '<linux readiness>', 'exec')
        for delay in (0, 16, 31):
            with self.subTest(delay=delay):
                elapsed = [0.0]
                def sleep(seconds):
                    self.assertEqual(seconds, 0.1)
                    elapsed[0] += seconds
                ready = {'at': 1000, 'version': '0.3.0', 'media_port': 8888, 'pid': 123}
                def read_ready():
                    if elapsed[0] < delay:
                        raise FileNotFoundError('not ready yet')
                    return json.dumps(ready)
                marker = Mock()
                marker.read_text.side_effect = read_ready
                response = Mock()
                response.read.return_value = json.dumps({**ready, 'service': 'ContinueBigPicture'}).encode()
                request = Mock()
                request.build_opener.return_value.open.return_value.__enter__ = Mock(return_value=response)
                request.build_opener.return_value.open.return_value.__exit__ = Mock(return_value=False)
                namespace = dict(systemd=True, root=Path('/fixture'), safe=lambda path: marker,
                                 time=SimpleNamespace(time=lambda: 1000, monotonic=lambda: elapsed[0], sleep=sleep),
                                 ctl=Mock(), json=json, urllib=SimpleNamespace(request=request), idle=lambda: False)
                exec(code, namespace)
                if delay > 30:
                    with self.assertRaisesRegex(RuntimeError, 'failed fresh owned readiness'):
                        namespace['start']('0.3.0')
                    self.assertLess(elapsed[0], 30.2)
                else:
                    namespace['start']('0.3.0')
                    self.assertGreaterEqual(elapsed[0], delay)
                    self.assertLess(elapsed[0], delay + 0.2)

    def test_author_credit_allowance_does_not_allow_account_metadata(self):
        scanner = load_tool("credit_scanner", "tools/scan_private.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            account = "7656119" + "8038135489"
            (root / "NOTICE.md").write_text("Doctor_Nerd (https://steamcommunity.com/profiles/" + account + ")\n")
            (root / "owner.json").write_text(json.dumps({"steamid": account}))
            findings = scanner.scan_tree(root)
            self.assertEqual([(row["path"], row["rule"]) for row in findings], [("owner.json", "steam-account")])

    def test_game_ci_runner_exposes_documented_stdlib_helpers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "games/demo"
            folder.mkdir(parents=True)
            helper = root / "plugin/py_modules/ddsaves"
            helper.mkdir(parents=True)
            (helper / "__init__.py").touch()
            (helper / "_common.py").write_text("VALUE = 42\n")
            (folder / "reader.py").write_text("from ddsaves._common import VALUE\ndef read(): return VALUE\n")
            (folder / "test_reader.py").write_text("import unittest\nfrom reader import read\nclass Helper(unittest.TestCase):\n def test_value(self): self.assertEqual(read(), 42)\n")
            result = subprocess.run([sys.executable, "-I", str(ROOT / "tools/run_game_tests.py"), "demo", "--root", str(root)], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_private_scanner_redacts_secrets_and_rejects_local_paths(self):
        scanner = load_tool("private_scanner", "tools/scan_private.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            secret = "gh" + "p_" + "x" * 36
            (root / "unsafe.py").write_text(secret + "\n" + "Q:" + "/Scripts/private\n", encoding="utf-8")
            findings = scanner.scan_tree(root)
            self.assertEqual({item["rule"] for item in findings}, {"token", "local-path"})
            self.assertNotIn(secret, json.dumps(findings))

    def test_private_scanner_catches_private_file_even_when_empty(self):
        scanner = load_tool("private_scanner_names", "tools/scan_private.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ("deck_saves_" + "private.py")).touch()
            self.assertEqual(scanner.scan_tree(root)[0]["rule"], "private-file")

    def test_private_scanner_includes_plugin_frontend_dist(self):
        scanner = load_tool("private_scanner_js", "tools/scan_private.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "dist").mkdir()
            (root / "dist/index.js").write_text("Q:" + "/Scripts/private\n")
            self.assertEqual(scanner.scan_tree(root)[0]["rule"], "local-path")

    def test_new_game_is_blocked_until_real_proof_exists(self):
        tool = load_tool("new_game", "tools/new_game.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = tool.create_game(root, "test_game", 12345)
            expected = {"reader.py", "tables.py", "stages.json", "icons.json", "README.md", "test_reader.py", "proof.md", "SOURCE.md"}
            self.assertTrue(expected.issubset({path.name for path in folder.iterdir()}))
            self.assertEqual(json.loads((folder / "stages.json").read_text())["stages"], [])
            result = subprocess.run([sys.executable, str(ROOT / "tools/gate/check_cards.py"), "test_game", "--root", str(root)], capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 1)
            self.assertIn("at least two", result.stdout)
            self.assertIn("blocked", (folder / "proof.md").read_text())
            provenance = (folder / "SOURCE.md").read_text(encoding="utf-8")
            for text in ("Steam UFS", "Windows relative", "Proton relative", "Edition", "Non-personal provenance", "unverified"):
                self.assertIn(text, provenance)
            readme = (folder / "README.md").read_text(encoding="utf-8")
            self.assertIn("python -I tools/run_game_tests.py test_game", readme)
            self.assertIn("python tools/gate/check_cards.py test_game", readme)
            self.assertTrue(all(b"\r\n" not in path.read_bytes() for path in folder.rglob("*") if path.is_file()))
            with self.assertRaises(ValueError):
                tool.create_game(root, "../outside", 12345)
            with self.assertRaises(FileExistsError):
                tool.create_game(root, "test_game", 12345)

    def test_build_uses_expected_asset_names_and_in_archive_version(self):
        tool = load_tool("public_builder", "tools/build_deck_zip.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plugin = root / "plugin"
            (plugin / "dist").mkdir(parents=True)
            (plugin / "py_modules").mkdir()
            for name in ("main.py", "dist/index.js", "py_modules/deck_saves.py", "py_modules/community_readers.py", "py_modules/sfw.py"):
                (plugin / name).write_text("# synthetic\n" if name.endswith(".py") else "// synthetic\n")
            (plugin / "plugin.json").write_text(json.dumps({"name": "Continue?"}))
            (plugin / "package.json").write_text(json.dumps({"version": "0.0.0"}))
            (root / "LICENSE").write_text("synthetic license\n")
            (root / "NOTICE.md").write_text("synthetic notice\n")
            archive, checksum = tool.build(root, "v2.3.4")
            self.assertEqual(archive.name, "continue-deck-2.3.4.zip")
            self.assertEqual(checksum.name, archive.name + ".sha256")
            self.assertEqual(checksum.read_text(), hashlib.sha256(archive.read_bytes()).hexdigest() + "  " + archive.name + "\n")
            with zipfile.ZipFile(archive) as zipped:
                self.assertEqual(json.loads(zipped.read("Continue/RELEASE.json")), {"version": "2.3.4", "channel": "public"})
                self.assertEqual(json.loads(zipped.read("Continue/package.json"))["version"], "2.3.4")
            self.assertEqual(json.loads((plugin / "package.json").read_text())["version"], "0.0.0")
            with self.assertRaises(ValueError):
                tool.build(root, "../../unsafe")

    def test_build_produces_reproducible_zip_metadata_and_storage(self):
        tool = load_tool("public_builder_repro", "tools/build_deck_zip.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            plugin = root / "plugin"
            (plugin / "dist").mkdir(parents=True)
            (plugin / "py_modules").mkdir()
            for name in ("main.py", "dist/index.js", "py_modules/deck_saves.py", "py_modules/community_readers.py", "py_modules/sfw.py"):
                (plugin / name).write_text("# synthetic\n" if name.endswith(".py") else "// synthetic\n")
            (plugin / "plugin.json").write_text(json.dumps({"name": "Continue?"}))
            (plugin / "package.json").write_text(json.dumps({"version": "0.1.2"}))
            (root / "LICENSE").write_text("synthetic license\n")
            (root / "NOTICE.md").write_text("synthetic notice\n")
            archive, _ = tool.build(root, "0.1.2")
            with zipfile.ZipFile(archive) as zipped:
                infos = zipped.infolist()
                self.assertGreater(len(infos), 0)
                names = [info.filename for info in infos]
                self.assertEqual(names, sorted(names), "ZIP entries must be sorted")
                for info in infos:
                    self.assertEqual(info.compress_type, zipfile.ZIP_STORED, f"Entry {info.filename} not ZIP_STORED")
                    self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0), f"Entry {info.filename} timestamp not fixed")
                    self.assertEqual(info.create_system, 3, f"Entry {info.filename} create_system not Unix (3)")
                    self.assertEqual(info.external_attr, (0o100644 << 16), f"Entry {info.filename} not 0644 regular file")
                    self.assertFalse(info.filename.endswith("/"), f"Entry {info.filename} is a directory")
                    self.assertNotIn("__pycache__", info.filename)
                    self.assertFalse(info.filename.endswith(".pyc"))

    def test_local_ci_version_resolution_reads_package_json_and_preserves_cli_flag(self):
        tool = load_tool("local_ci_tool", "tools/local_ci.py")
        self.assertTrue(hasattr(tool, "get_package_version"), "local_ci must expose get_package_version helper")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pkg = root / "plugin"
            pkg.mkdir(parents=True)
            (pkg / "package.json").write_text(json.dumps({"version": "0.1.9"}), encoding="utf-8")
            self.assertEqual(tool.get_package_version(root), "0.1.9")


class CardsGate(unittest.TestCase):
    def test_static_aliases_do_not_cross_functions_or_reassignments(self):
        tool = load_tool("scoped_heading_sources", "tools/gate/check_cards.py")
        collision = '''def place_from_save(p):
    result = {}
    result["place"] = "Garden"
    return result["place"]

def read(p):
    result = {"place": "scene"}
    return {"place": place_from_save(p), "fact_sources": result}
'''
        cases = [collision,
                 '''def read(p):
    result = {}
    result["place"] = "Garden"
    result = {"place": "scene"}
    return {"place": p["name"], "fact_sources": result}
''',
                 '''def read(p):
    value = "Garden"
    card = {"place": value}
    value = p["name"]
    return card
''',
                 '''class Card:
    result = {"place": "Garden"}
    def read(self, p):
        result = {"place": "scene"}
        return {"place": p["name"], "fact_sources": result}
''',
                 '''result = "Garden"
lookup = lambda result: {"place": result}
card = {"place": result}
''']
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "reader.py"
            for source in cases:
                with self.subTest(source=source):
                    path.write_text(source, encoding="utf-8")
                    self.assertTrue(any("display literal for place" in error for error in tool.static_errors(path)))
            # An alias keeps its original object when the source name is rebound.
            path.write_text('''def read(p):
    result = {"place": "scene"}
    metadata = result
    result = {}
    result["place"] = "Garden"
    return {"place": result["place"], "fact_sources": metadata}
''', encoding="utf-8")
            self.assertEqual(tool.static_errors(path), ["reader.py:5 display literal for place"])
            # Lambda arguments and nested class bodies cannot inherit class
            # bindings; an unresolved input must remain a lookup, not a literal.
            for source in (
                    'result = "Garden"\nlookup = lambda result: {"place": result}\n',
                    'class Outer:\n    result = "Garden"\n    class Inner:\n        card = {"place": result}\n'):
                path.write_text(source, encoding="utf-8")
                self.assertEqual(tool.static_errors(path), [])
            # Late-bound globals and enclosing closure names resolve at runtime.
            path.write_text('def read(p):\n    return {"place": TITLE}\nTITLE = "Garden"\n', encoding="utf-8")
            self.assertEqual(tool.static_errors(path), ["reader.py:2 display literal for place"])
            path.write_text('def read(p):\n    return {"place": p["name"], "fact_sources": sources}\nsources = {"place": "scene"}\n', encoding="utf-8")
            self.assertEqual(tool.static_errors(path), [])
            path.write_text('def read(p):\n    def card():\n        return {"place": title}\n    title = "Garden"\n    return card()\n', encoding="utf-8")
            self.assertEqual(tool.static_errors(path), ["reader.py:3 display literal for place"])

    def test_gate_allows_optional_objective_only_with_two_present_values(self):
        for field, values, ok in (
                ("objective", [None, None, "Garden1", "Garden2"], True),
                ("objective", [None, "Garden1", "Garden1"], False),
                ("count", [None, 1, 2], False)):
            with self.subTest(field=field, values=values), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                folder = self.make_game(root, counts=range(len(values)))
                source = (folder / "reader.py").read_text()
                if field == "objective":
                    source = source.replace('"objective": None', '"objective": save["objective"]')
                    source = source.replace('"proven": ["count"]',
                                            '"proven": ["count"] + (["objective"] if save["objective"] else [])')
                (folder / "reader.py").write_text(source)
                for index, value in enumerate(values):
                    data = {"count": index, field: value}
                    (folder / "stages" / f"{index}.json").write_text(json.dumps(data))
                result = self.run_gate(root)
                self.assertEqual(result.returncode, 0 if ok else 1, result.stdout + result.stderr)
                if not ok:
                    self.assertIn(f"proven field {field} absent in a stage", result.stdout)
                if field == "objective" and not ok:
                    self.assertIn("proven field objective never changes", result.stdout)

    def test_static_heading_sources_allow_aliases_and_subscript_assignments(self):
        tool = load_tool("heading_source_aliases", "tools/gate/check_cards.py")
        for heading in ("place", "chapter", "objective"):
            for setup, name in (
                    (f'    sources = {{"{heading}": "scene"}}\n', "sources"),
                    (f'    sources = {{"{heading}": "scene"}}\n    alias = sources\n', "alias"),
                    (f'    fact_sources = {{}}\n    fact_sources["{heading}"] = "scene"\n', "fact_sources"),
                    (f'    sources = {{}}\n    sources["{heading}"] = "scene"\n', "sources"),
                    (f'    sources = {{}}\n    alias = sources\n    alias["{heading}"] = "scene"\n', "sources")):
                with self.subTest(heading=heading, setup=setup), tempfile.TemporaryDirectory() as temporary:
                    path = Path(temporary) / "reader.py"
                    source = ('def read(p):\n' + setup +
                              f'    return {{"{heading}": p["name"], "fact_sources": {name}}}\n')
                    path.write_text(source, encoding="utf-8")
                    self.assertEqual(tool.static_errors(path), [])
                    # Metadata aliases must not exempt a separate displayed dictionary or assignment.
                    for displayed in (f'    return {{"{heading}": "Garden", "fact_sources": {name}}}\n',
                                      f'    card = {{"fact_sources": {name}}}\n'
                                      f'    card["{heading}"] = "Garden"\n    return card\n',
                                      f'    return {{"facts": [{{"value": "Garden"}}], "fact_sources": {name}}}\n'):
                        path.write_text('def read(p):\n' + setup + displayed, encoding="utf-8")
                        self.assertTrue(any("display literal" in error for error in tool.static_errors(path)))

    def test_empty_skeleton_with_two_stages_still_fails(self):
        tool = load_tool("empty_game", "tools/new_game.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = tool.create_game(root, "demo", 12345)
            for name in ("a", "b"):
                (folder / "stages" / name).touch()
            (folder / "stages.json").write_text(json.dumps({"stages": [{"path": "stages/a"}, {"path": "stages/b"}]}))
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("no proven", result.stdout)
    def make_game(self, root, reader=None, counts=(1, 2)):
        folder = root / "games" / "demo"
        (folder / "stages").mkdir(parents=True)
        (root / "data").mkdir()
        (root / "data/demo.en.json").write_text(json.dumps({"place": "Garden"}))
        source = reader or '''import json
from pathlib import Path
def read(path):
    save = json.loads(Path(path).read_text())
    tables = json.loads((Path(__file__).resolve().parents[2] / "data/demo.en.json").read_text())
    return {"place": tables["place"] + str(save["count"]), "chapter": None, "objective": None,
            "progress": {"count": save["count"]}, "facts": [{"id": "count", "icon": "gem", "value": str(save["count"])}],
            "proven": ["count"], "unproven": [], "fact_sources": {"count": "count", "place": "count"}}
'''
        (folder / "reader.py").write_text(source, encoding="utf-8")
        stages = []
        for i, count in enumerate(counts):
            path = folder / "stages" / f"{i}.json"
            path.write_text(json.dumps({"count": count}))
            stages.append({"path": f"stages/{i}.json", "name": str(i)})
        (folder / "stages.json").write_text(json.dumps({"stages": stages}))
        return folder

    def run_gate(self, root, slug="demo", timeout="10"):
        return subprocess.run([sys.executable, str(ROOT / "tools/gate/check_cards.py"), slug, "--root", str(root), "--timeout", timeout], capture_output=True, text=True, timeout=45)

    def test_gate_passes_proven_synthetic_stages(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_game(root)
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("2 stage runs", result.stdout)

    def test_gate_reads_letters_the_console_does_not_know(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_game(root)
            (root / "data/demo.en.json").write_text(json.dumps({"place": "Lumi\u00e8re \u5149"}))
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_gate_rejects_unknown_slug_and_no_games(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = self.run_gate(Path(temporary), "missing")
            self.assertEqual(result.returncode, 1)
            self.assertIn("missing reader", result.stdout)

    def test_gate_rejects_constant_or_decreasing_proof(self):
        for counts, phrase in [((2, 2), "never changes"), ((2, 1), "decreases")]:
            with self.subTest(counts=counts), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                self.make_game(root, counts=counts)
                result = self.run_gate(root)
                self.assertEqual(result.returncode, 1)
                self.assertIn(phrase, result.stdout)

    def test_gate_accepts_the_code_of_the_game_as_proof_and_says_so(self):
        for by_code, counts, phrase in (({"count": "SaveMenu.Refresh shows it as the level"}, (2, 2), "human review needed"),
                                        ({"count": "SaveMenu.Refresh shows it as the level"}, (2, 1), "decreases"),
                                        ({"count": "trust me"}, (2, 2), "needs a reason"),
                                        ({"count": "SaveMenu.Refresh shows it as the level", "boss": "read from Boss.Defeated"}, (1, 2),
                                         "names boss, which no card gives")):
            with self.subTest(phrase=phrase), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                config = self.make_game(root, counts=counts) / "stages.json"
                config.write_text(json.dumps({**json.loads(config.read_text()), "proven_by_code": by_code}))
                result = self.run_gate(root)
                self.assertEqual(result.returncode, 0 if phrase.startswith("human") else 1, result.stdout + result.stderr)
                self.assertIn(phrase, result.stdout)

    def test_gate_reads_cross_checks_but_compares_only_the_stages(self):
        older = {"count": 1}   # an older save of somebody else is not a step back
        for check, phrase in ((older, "2 stage runs, 1 cross checks"), ({**older, "name": "Nowhere"}, "absent from generated tables: Nowhere"),
                              (None, "cross check 0"), ("none", "cross_checks must be a list")):
            with self.subTest(phrase=phrase), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                folder = self.make_game(root, counts=(2, 3))
                source = folder / "reader.py"
                source.write_text(source.read_text().replace('"place": tables["place"]', '"place": save.get("name") or tables["place"]'))
                if isinstance(check, dict):
                    (folder / "stages/other.json").write_text(json.dumps(check))
                config = folder / "stages.json"
                checks = check if check == "none" else [{"path": "stages/other.json", "name": "another player"}]
                config.write_text(json.dumps({**json.loads(config.read_text()), "cross_checks": checks}))
                result = self.run_gate(root)
                self.assertEqual(result.returncode, 0 if check == older else 1, result.stdout + result.stderr)
                self.assertIn(phrase, result.stdout)
                self.assertNotIn("decreases", result.stdout)

    def test_gate_rejects_english_display_literal(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = self.make_game(root)
            source = (folder / "reader.py").read_text().replace('"place": tables["place"]', '"place": "Garden"')
            (folder / "reader.py").write_text(source)
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 1)
            self.assertIn("display literal", result.stdout)

    def test_gate_rejects_fact_from_unproven_field(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = self.make_game(root)
            source = (folder / "reader.py").read_text().replace('"count": "count"', '"count": "unknown"')
            (folder / "reader.py").write_text(source)
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 1)
            self.assertIn("not proven", result.stdout)

    def test_gate_checks_every_counter_of_a_group(self):
        source = """import json
from pathlib import Path
def read(path):
    save = json.loads(Path(path).read_text())
    tables = json.loads((Path(__file__).resolve().parents[2] / "data/demo.en.json").read_text())
    counter = {"key": "count", "name": tables["place"], "done": save["count"], "total": 9, "value": f"{save['count']}/9"}
    return {"place": tables["place"] + str(save["count"]), "chapter": None, "objective": None, "progress": {"count": save["count"], "same": 1},
            "facts": [{"id": "found", "groups": [{"kind": "fav", "label": tables["place"], "people": [counter]}]}],
            "proven": ["count"], "unproven": ["same"], "fact_sources": {"count": "count", "place": "count"}}
"""
        extra = ', "people": [counter, {"key": "same", "name": tables["place"], "value": "1"}]'
        for change, phrase in ((None, "PASSED"),
                               ((', "people": [counter]', extra), "fact same source is not proven"),
                               (('"name": tables["place"]', '"name": tables["place"] + chr(32) + "Invented"'), "absent from generated tables: Invented"),
                               ((', "people": [counter]', ', "people": []'), "a group needs counters")):
            with self.subTest(phrase=phrase), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                if change:
                    self.assertEqual(source.count(change[0]), 1)
                self.make_game(root, source.replace(*change) if change else source)
                result = self.run_gate(root)
                self.assertEqual(result.returncode, 0 if change is None else 1, result.stdout + result.stderr)
                self.assertIn(phrase, result.stdout)

    def test_gate_requires_proof_for_every_visible_heading(self):
        for heading in ("place", "chapter", "objective"):
            for mapping, proven, expect_ok in ((None, ["count"], False),
                                                ("count", ["count"], True),
                                                (None, ["count", heading], True),
                                                ("unused", ["count", heading], True),
                                                ("unknown", ["count"], False),
                                                ([], ["count"], False)):
                with self.subTest(heading=heading, mapping=mapping, proven=proven), tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    folder = self.make_game(root)
                    source = (folder / "reader.py").read_text()
                    source = source.replace('"place": tables["place"] + str(save["count"]), "chapter": None, "objective": None',
                                            ', '.join(f'"{key}": ' + ('tables["place"] + str(save["count"])' if key == heading else 'None')
                                                      for key in ("place", "chapter", "objective")))
                    sources = {"count": "count", **({heading: mapping} if mapping is not None else {})}
                    source = source.replace('"fact_sources": {"count": "count", "place": "count"}', '"fact_sources": ' + repr(sources))
                    source = source.replace('"proven": ["count"]', '"proven": ' + repr(proven))
                    (folder / "reader.py").write_text(source)
                    result = self.run_gate(root)
                    self.assertEqual(result.returncode, 0 if expect_ok else 1, result.stdout + result.stderr)
                    if not expect_ok:
                        self.assertIn(f"visible {heading} source is not proven", result.stdout)

    def test_gate_heading_sources_must_exist_and_change_or_have_code_proof(self):
        for mode, expected in (("constant", "never changes"), ("absent", "absent"),
                               ("code_absent", "absent"), ("code", "PASSED"), ("unproven", "not proven")):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                folder = self.make_game(root)
                source = (folder / "reader.py").read_text()
                source = source.replace('"place": "count"', '"place": "scene"')
                source = source.replace('"proven": ["count"]', '"proven": ["count", "scene"]')
                if mode not in ("absent", "code_absent"):
                    source = source.replace('"progress": {"count": save["count"]}', '"progress": {"count": save["count"], "scene": 1}')
                if mode == "unproven":
                    source = source.replace('"unproven": []', '"unproven": ["scene"]')
                (folder / "reader.py").write_text(source)
                if mode in ("code", "code_absent"):
                    config = json.loads((folder / "stages.json").read_text())
                    config["proven_by_code"] = {"scene": "Synthetic journal uses this scene identifier"}
                    (folder / "stages.json").write_text(json.dumps(config))
                result = self.run_gate(root)
                self.assertEqual(result.returncode, 0 if mode == "code" else 1, result.stdout + result.stderr)
                self.assertIn(expected, result.stdout)

    def test_gate_rejects_omitted_proof_for_constant_visible_place(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = self.make_game(root)
            source = (folder / "reader.py").read_text().replace(' + str(save["count"])', '')
            source = source.replace(', "place": "count"', '')
            (folder / "reader.py").write_text(source)
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("visible place source is not proven", result.stdout)

    def test_gate_contains_reader_timeout(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.make_game(root, 'def read(path):\n    while True:\n        pass\n')
            result = self.run_gate(root, timeout="0.2")
            self.assertEqual(result.returncode, 1)
            self.assertIn("timeout", result.stdout)

    def test_gate_rejects_display_text_stored_in_variable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = self.make_game(root)
            source = (folder / "reader.py").read_text().replace('def read(path):', 'NAME = "Garden"\ndef read(path):').replace('"place": tables["place"]', '"place": NAME')
            (folder / "reader.py").write_text(source)
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 1)
            self.assertIn("display literal", result.stdout)

    def test_gate_inspects_imported_implementation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = self.make_game(root)
            source = (folder / "reader.py").read_text().replace('"place": tables["place"]', '"place": "Garden"')
            (folder / "implementation.py").write_text(source)
            (folder / "reader.py").write_text("from implementation import read\n")
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 1)
            self.assertIn("display literal", result.stdout)

    def test_gate_rejects_malformed_nonmonotonic_contract_without_traceback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = self.make_game(root, counts=(2, 1))
            source = (folder / "reader.py").read_text().replace('"proven": ["count"]', '"nonmonotonic": [], "proven": ["count"]')
            (folder / "reader.py").write_text(source)
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("contract", result.stdout)

    def test_gate_allow_missing_stages_runs_static_and_schema_checks_in_ci(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = self.make_game(root)
            for p in list((folder / "stages").iterdir()):
                p.unlink()
            (folder / "stages/.gitignore").write_text("*\n!.gitignore\n", encoding="utf-8")
            (folder / "proof.md").write_text("# Evidence record\n\nStatus: proven (1 field across 2 stages).\n", encoding="utf-8")
            (folder / "icons.json").write_text(json.dumps({"count": {"subject": "gem"}}), encoding="utf-8")
            # Without flag: strict mode still fails when stage files are missing.
            strict = self.run_gate(root)
            self.assertEqual(strict.returncode, 1)
            self.assertIn("missing save stage", strict.stdout)
            # With --allow-missing-stages: CI passes static + schema checks.
            ci_run = subprocess.run([sys.executable, str(ROOT / "tools/gate/check_cards.py"), "demo", "--root", str(root), "--allow-missing-stages"],
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(ci_run.returncode, 0, ci_run.stdout + ci_run.stderr)
            self.assertIn("gitignored stages absent", ci_run.stdout)
            # Static errors (display literals) and blocked skeletons must still fail in CI mode.
            (folder / "proof.md").write_text("# Evidence record\n\nStatus: blocked.\n", encoding="utf-8")
            blocked = subprocess.run([sys.executable, str(ROOT / "tools/gate/check_cards.py"), "demo", "--root", str(root), "--allow-missing-stages"],
                                     capture_output=True, text=True, timeout=15)
            self.assertEqual(blocked.returncode, 1)
            self.assertIn("incomplete or blocked", blocked.stdout)

    def test_gate_strict_tables_by_default_and_opt_in_ds_dc_slot_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "games" / "demo"
            (folder / "stages").mkdir(parents=True)
            reader_src = (
                "import json\n"
                "from pathlib import Path\n"
                "def read(path):\n"
                "    save = json.loads(Path(path).read_text(encoding='utf-8'))\n"
                "    return {'place': save['place'], 'chapter': None, 'objective': None,\n"
                "            'progress': {'count': save['count']}, 'facts': [{'id': 'count', 'icon': 'gem', 'value': str(save['count'])}],\n"
                "            'proven': ['count', 'place'], 'unproven': [], 'fact_sources': {'count': 'count'}}\n"
            )
            (folder / "reader.py").write_text(reader_src, encoding="utf-8")
            (folder / "stages/0.json").write_text(json.dumps({"count": 1, "place": "KnotStationAlpha"}), encoding="utf-8")
            (folder / "stages/1.json").write_text(json.dumps({"count": 2, "place": "KnotStationBeta"}), encoding="utf-8")
            (folder / "stages.json").write_text(json.dumps({"stages": [{"path": "stages/0.json"}, {"path": "stages/1.json"}]}), encoding="utf-8")
            # Default game WITHOUT opt-in verbatim_save_text MUST reject un-tabled words from raw save bytes (VERIFY-R7 #3)
            denied = self.run_gate(root)
            self.assertEqual(denied.returncode, 1, denied.stdout + denied.stderr)
            self.assertIn("absent from generated tables", denied.stdout)

            # Unsupported verbatim_save_text mode rejected
            (folder / "stages.json").write_text(json.dumps({"verbatim_save_text": "raw_any", "stages": [{"path": "stages/0.json"}, {"path": "stages/1.json"}]}), encoding="utf-8")
            bad_mode = self.run_gate(root)
            self.assertEqual(bad_mode.returncode, 1)
            self.assertIn("unsupported verbatim_save_text", bad_mode.stdout)

            # Opt-in ds_dc_slot extracts ONLY parsed [Slot] Title/SubTitle/Detail, NEVER trailing binary payload words
            def _mk_ckpt(detail_val: str, payload: bytes) -> bytes:
                meta = f"[Slot]\nTitle=Order\nSubTitle=Quick\nDetail={detail_val}\n".encode("utf-8")
                hdr = f"{len(meta)}\0".encode("ascii").ljust(8, b"\0") + f"0\0".encode("ascii").ljust(8, b"\0") + f"{len(payload)}\0".encode("ascii").ljust(8, b"\0")
                return hdr + meta + payload

            ds_folder = root / "games" / "ds_demo"
            (ds_folder / "stages/s0").mkdir(parents=True)
            (ds_folder / "stages/s1").mkdir(parents=True)
            (ds_folder / "stages/s0/checkpoint.dat").write_bytes(_mk_ckpt("CapitalKnotOne", b"HiddenPayloadWordAlpha"))
            (ds_folder / "stages/s1/checkpoint.dat").write_bytes(_mk_ckpt("CapitalKnotTwo", b"HiddenPayloadWordBeta"))
            (ds_folder / "stages.json").write_text(json.dumps({
                "verbatim_save_text": "ds_dc_slot",
                "stages": [{"path": "stages/s0"}, {"path": "stages/s1"}],
            }), encoding="utf-8")
            ds_reader = (
                "from pathlib import Path\n"
                "def read(path):\n"
                "    raw = (Path(path) / 'checkpoint.dat').read_bytes()\n"
                "    msz = int(raw[:8].split(b'\\0', 1)[0])\n"
                "    meta = raw[24:24+msz].decode('utf-8')\n"
                "    det = [l.split('=',1)[1] for l in meta.splitlines() if l.startswith('Detail=')][0]\n"
                "    idx = 1 if det.endswith('One') else 2\n"
                "    return {'place': det, 'chapter': None, 'objective': None,\n"
                "            'progress': {'count': idx}, 'facts': [{'id': 'count', 'icon': 'gem', 'value': str(idx)}],\n"
                "            'proven': ['count', 'place'], 'unproven': [], 'fact_sources': {'count': 'count'}}\n"
            )
            (ds_folder / "reader.py").write_text(ds_reader, encoding="utf-8")
            ok_ds = self.run_gate(root, slug="ds_demo")
            self.assertEqual(ok_ds.returncode, 0, ok_ds.stdout + ok_ds.stderr)

            # Emitting a word from the binary payload (outside [Slot]) MUST be rejected even in ds_dc_slot mode
            bad_ds = ds_reader.replace("'place': det", "'place': raw[24+msz:].decode('ascii')")
            (ds_folder / "reader.py").write_text(bad_ds, encoding="utf-8")
            rej_ds = self.run_gate(root, slug="ds_demo")
            self.assertEqual(rej_ds.returncode, 1, rej_ds.stdout + rej_ds.stderr)
            self.assertIn("absent from generated tables", rej_ds.stdout)


class NewGameCliTests(unittest.TestCase):
    def test_supports_documented_flags_and_legacy_positional_cli(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            # Documented docs/add-a-game.md syntax: slug --appid N --name "Title"
            res_flags = subprocess.run(
                [sys.executable, str(ROOT / "tools/new_game.py"), "sample_one", "--appid", "123456", "--name", "Sample One", "--root", str(root)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(res_flags.returncode, 0, res_flags.stdout + res_flags.stderr)
            folder = root / "games/sample_one"
            self.assertIn("Sample One (`sample_one`)", (folder / "README.md").read_text(encoding="utf-8"))
            self.assertEqual(json.loads((folder / "stages.json").read_text(encoding="utf-8"))["appid"], 123456)
            self.assertIn('"zh-cn"', (folder / "tables.py").read_text(encoding="utf-8"))
            # Legacy positional syntax: slug appid
            res_pos = subprocess.run(
                [sys.executable, str(ROOT / "tools/new_game.py"), "sample_two", "654321", "--root", str(root)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(res_pos.returncode, 0, res_pos.stdout + res_pos.stderr)
            self.assertEqual(json.loads((root / "games/sample_two/stages.json").read_text(encoding="utf-8"))["appid"], 654321)
            # Conflicting appids rejected
            res_conflict = subprocess.run(
                [sys.executable, str(ROOT / "tools/new_game.py"), "sample_three", "111", "--appid", "222", "--root", str(root)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertNotEqual(res_conflict.returncode, 0)
            # Generated test_reader.py passes standalone
            res_test = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", str(folder), "-p", "test_*.py"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(res_test.returncode, 0, res_test.stdout + res_test.stderr)


if __name__ == "__main__":
    unittest.main()
