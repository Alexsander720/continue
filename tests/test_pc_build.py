"""Public PC builder tests, including real-source ZIP packaging checks."""
import hashlib
import importlib.util
import json
import re
import os
import shutil
from pathlib import Path
import tempfile
import time
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PC_ALLOWLIST = (
    "bp_prelude.js",
    "bp_suffix.js",
    "desktop_page.js",
    "desktop_drives.js",
    "desktop_tidy.js",
    "public_drives.py",
    "gamehub_bp.py",
    "collect_save.py", "sync_profile.py", "install_linux.sh",
    "hltb_stdlib.py",
    "install.ps1",
    "pc_cdp.py", "steam_vite.py",
    "public_update.py",
    "self_update.py",
    "public_bootstrap.py", "recover-install.ps1",
    "python_runtime.json",
    "Continue-Setup.ps1",
    "setup.cmd",
    "status.ps1", "diagnose.ps1",
    "uninstall.ps1",
    "windows_common.ps1",
    "ws_min.py",
    "bp_public_controls.js", "public_customization.py", "public_themes.py", "public_theme_cdp.py", "public_visuals.py",
    "bp_public_settings.js", "public_preferences.py", "public_media_runtime.py",
    "public_owner_theme.py", "bp_owner_theme.js", "public_owner_recordings.py",
    "trophy_toast_win.py", "launch_curtain.py",
)


def load_pc_builder():
    spec = importlib.util.spec_from_file_location("public_pc_builder", ROOT / "tools/build_pc_zip.py")
    if spec is None or not (ROOT / "tools/build_pc_zip.py").is_file():
        raise FileNotFoundError("tools/build_pc_zip.py not found")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DesktopTidyBundleTests(unittest.TestCase):
    def test_update_docs_require_button_then_prepare_reconnect_or_rollback(self):
        for name, button, preparing, reconnect in [
            ('install-pc.md', 'Install update', 'preparing', 'reconnect'),
            ('install-pc.ru.md', 'Установить обновление', 'подготов', 'подключ'),
            ('install-pc.uk.md', 'Встановити оновлення', 'підготов', 'підключ'),
        ]:
            text = (ROOT / 'docs' / name).read_text(encoding='utf-8')
            self.assertIn(button, text, name)
            self.assertIn(preparing, text.lower(), name)
            self.assertIn(reconnect, text.lower(), name)

    def test_version_marker_follows_every_bundle_module(self):
        from types import SimpleNamespace
        import sys
        sys.path.insert(0, str(ROOT / 'pc'))
        spec = importlib.util.spec_from_file_location('marker_bundle', ROOT / 'pc/gamehub_bp.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        source, version = mod.build_bundle(SimpleNamespace(app=ROOT, plugin=ROOT / 'plugin', media_url='http://fixture.invalid/'))
        # None of the earlier modules may advertise readiness before the tail.
        suffix = source[source.index('window.__ghPC = {'):]
        marker_line = next((line for line in suffix.splitlines() if 'ver:' in line), '')
        self.assertNotIn(version, marker_line, 'suffix publishes marker before desktop modules')
        self.assertGreater(source.rfind('window.__ghPC.ver ='), source.index('window.__continueDesktopTidy=installDesktopTidy();'))

    def test_tidy_bundle_order_and_hash(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location('tidy_bundle_builder', ROOT / 'pc/gamehub_bp.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cfg = SimpleNamespace(app=ROOT, plugin=ROOT / 'plugin', media_url='http://fixture.invalid/')
        source, version = mod.build_bundle(cfg)
        ordered = ['function installDesktopPage()', 'function installDesktopDriveFilter()', 'function installDesktopTidy()']
        positions = [source.index(text) for text in ordered]
        self.assertEqual(positions, sorted(positions))
        original = Path.read_text
        def changed(path, *args, **kwargs):
            text = original(path, *args, **kwargs)
            return text + '\n// hash probe\n' if path.name == 'desktop_tidy.js' else text
        with patch.object(Path, 'read_text', changed):
            altered, new_version = mod.build_bundle(cfg)
        self.assertNotEqual(version, new_version)
        self.assertIn('// hash probe', altered)


def create_fixture(root: Path):
    plugin = root / "plugin"
    (plugin / "dist").mkdir(parents=True, exist_ok=True)
    (plugin / "py_modules").mkdir(parents=True, exist_ok=True)
    (plugin / "main.py").write_text(
        '# synthetic main\nctx = ssl.create_default_context(cafile="/etc/ssl/certs/ca-certificates.crt")\n',
        encoding="utf-8",
        newline="\n",
    )
    (plugin / "dist/index.js").write_text("// synthetic js\n", encoding="utf-8", newline="\n")
    (plugin / "plugin.json").write_text(json.dumps({"name": "Continue?"}), encoding="utf-8", newline="\n")
    (plugin / "package.json").write_text(json.dumps({"version": "0.0.0"}), encoding="utf-8", newline="\n")
    (plugin / "py_modules/deck_saves.py").write_text("# synthetic deck_saves\n", encoding="utf-8", newline="\n")
    (plugin / "py_modules/community_readers.py").write_text("# synthetic community reader\n", encoding="utf-8")
    (plugin / "py_modules/sfw.py").write_text("# synthetic SFW helper\n", encoding="utf-8")
    (plugin / "py_modules/hltb.py").write_text("# synthetic deck hltb\n", encoding="utf-8", newline="\n")

    pc = root / "pc"
    pc.mkdir(parents=True, exist_ok=True)
    for name in PC_ALLOWLIST:
        content = "# synthetic pc\n" if name.endswith(".py") else ("// synthetic pc\n" if name.endswith(".js") else "{}\n")
        if name == "hltb_stdlib.py":
            content = "# windows hltb stdlib\n"
        elif name == "setup.cmd":
            content = "@echo off\n"
        (pc / name).write_text(content, encoding="utf-8", newline="\n")

    docs = root / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    for name in load_pc_builder().PACKED_DOCS:
        (docs / name).write_text(f"# doc {name}\n", encoding="utf-8", newline="\n")

    (root / "LICENSE").write_text("synthetic license\n", encoding="utf-8", newline="\n")
    (root / "NOTICE.md").write_text("synthetic notice\n", encoding="utf-8", newline="\n")


class PcBuildTests(unittest.TestCase):
    def test_build_scanner_preserves_exact_example_path_and_text(self):
        scan = load_pc_builder()._helpers.scan_public_source
        examples = json.loads((ROOT / 'tools/private_scan_examples.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as temporary:
            for folder, relative, rule in (('pc', 'public_drives.py', 'local-path'),
                                           ('plugin', 'py_modules/ddsaves/_common.py', 'mount-path')):
                with self.subTest(folder=folder):
                    source = Path(temporary) / folder
                    path = source / relative
                    path.parent.mkdir(parents=True)
                    hashes = examples[f'{folder}/{relative}'][rule]
                    example = next(line for line in (ROOT / folder / relative).read_text(encoding='utf-8').splitlines()
                                   if hashlib.sha256(line.encode('utf-8')).hexdigest() in hashes)
                    path.write_text(example + '\n', encoding='utf-8')
                    self.assertEqual(scan(source), [])
                    path.write_text(example + ' # changed\n', encoding='utf-8')
                    self.assertIn(rule, {item['rule'] for item in scan(source)})
                    path.write_text(example + '\n', encoding='utf-8')
                    path.with_name('renamed.py').write_text(example + '\n', encoding='utf-8')
                    self.assertIn(rule, {item['rule'] for item in scan(source)})

    def test_real_pc_and_deck_zips_include_sgdb_cache(self):
        pc = load_pc_builder()
        deck = pc._helpers
        with tempfile.TemporaryDirectory(prefix='continue-wave21-zips-') as temporary:
            root = Path(temporary)
            # Build actual shipping sources outside the checkout, never creating its dist/.
            for name in ('plugin', 'pc', 'docs'):
                shutil.copytree(ROOT / name, root / name,
                                ignore=shutil.ignore_patterns('__pycache__', '*.pyc', 'node_modules'))
            for name in ('LICENSE', 'NOTICE.md'):
                shutil.copyfile(ROOT / name, root / name)
            source = (ROOT / 'plugin/py_modules/sgdb_cache.py').read_bytes()
            for builder, prefix in ((pc, 'Continue/plugin/'), (deck, 'Continue/')):
                with self.subTest(platform=prefix):
                    archive, checksum = builder.build(root, '0.3.0')
                    with zipfile.ZipFile(archive) as zipped:
                        self.assertEqual(zipped.read(prefix + 'py_modules/sgdb_cache.py'),
                                         source.replace(b'\r\n', b'\n'))
                        self.assertIsNone(zipped.testzip())
                    self.assertEqual(checksum.read_text(encoding='utf-8'),
                                     f'{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n')

    def test_build_expected_shape_and_version_and_docs_and_licenses(self):
        tool = load_pc_builder()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_fixture(root)
            archive, checksum = tool.build(root, "v0.1.2")
            self.assertEqual(archive.name, "continue-pc-0.1.2.zip")
            self.assertEqual(checksum.name, "continue-pc-0.1.2.zip.sha256")
            expected_digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertEqual(checksum.read_text(encoding="utf-8"), f"{expected_digest}  {archive.name}\n")

            with zipfile.ZipFile(archive) as zipped:
                names = set(zipped.namelist())
                # Marker
                self.assertIn("Continue/RELEASE.json", names)
                marker = json.loads(zipped.read("Continue/RELEASE.json").decode("utf-8"))
                self.assertEqual(marker, {"version": "0.1.2", "channel": "public", "platform": "windows"})
                self.assertIn("Continue/plugin/RELEASE.json", names, "Shared backend needs its own public-mode marker")
                backend_marker = json.loads(zipped.read("Continue/plugin/RELEASE.json"))
                self.assertEqual(backend_marker, {"version": "0.1.2", "channel": "public"})

                # Plugin version rewrite
                pkg = json.loads(zipped.read("Continue/plugin/package.json").decode("utf-8"))
                self.assertEqual(pkg["version"], "0.1.2")
                # Source package.json unmodified
                orig_pkg = json.loads((root / "plugin/package.json").read_text(encoding="utf-8"))
                self.assertEqual(orig_pkg["version"], "0.0.0")

                # Windows adaptations
                main_code = zipped.read("Continue/plugin/main.py").decode("utf-8")
                self.assertIn("ssl.create_default_context()", main_code)
                self.assertNotIn('cafile="/etc/ssl/certs/ca-certificates.crt"', main_code)

                hltb_code = zipped.read("Continue/plugin/py_modules/hltb.py").decode("utf-8")
                self.assertEqual(hltb_code, "# windows hltb stdlib\n")

                # Setup forwarding
                setup_code = zipped.read("Continue/setup.cmd").decode("utf-8")
                self.assertIn('call "%~dp0pc\\setup.cmd"', setup_code)

                # Licenses & docs
                self.assertEqual(zipped.read("Continue/LICENSE").decode("utf-8"), "synthetic license\n")
                self.assertEqual(zipped.read("Continue/NOTICE.md").decode("utf-8"), "synthetic notice\n")
                self.assertEqual({name for name in names if name.startswith("Continue/docs/")},
                                 {f"Continue/docs/{name}" for name in tool.PACKED_DOCS})

                # PC allowlist exactly 13
                pc_names = {name for name in names if name.startswith("Continue/pc/")}
                expected_pc = {f"Continue/pc/{item}" for item in PC_ALLOWLIST}
                self.assertEqual(pc_names, expected_pc)

    def test_no_link_in_the_packed_guides_is_dead(self):
        """The package holds the guides for the owner of a PC. A link to any other file leads to the repository."""
        tool, repository = load_pc_builder(), Path(__file__).resolve().parents[1]
        packed = {f"docs/{name}" for name in tool.PACKED_DOCS}
        self.assertEqual(tool.links_for_package("[a](install-pc.ru.md#x) [b](../README.md) ![c](img/c.png) [d](#e) [f](https://x.y/z.md)", "docs/q.md", packed),
                         f"[a](install-pc.ru.md#x) [b]({tool.REPOSITORY}/blob/main/README.md) ![c]({tool.REPOSITORY}/raw/main/docs/img/c.png) [d](#e) [f](https://x.y/z.md)")
        away = 0
        for name in tool.PACKED_DOCS:
            text = tool.links_for_package((repository / "docs" / name).read_text(encoding="utf-8"), f"docs/{name}", packed)
            for target in re.findall(r"\]\(([^)\s]+)\)", text):
                if target.startswith(tool.REPOSITORY + "/"):
                    kind, branch, *path = target[len(tool.REPOSITORY) + 1:].partition("#")[0].split("/")
                    if (kind, branch) in {("blob", "main"), ("raw", "main")}:
                        away += 1
                        self.assertTrue((repository / "/".join(path)).is_file(), (name, target))
                elif not re.match(r"[a-z]+:|#", target):
                    self.assertIn("docs/" + target.partition("#")[0], packed, name)
        self.assertGreater(away, 10)

    def test_build_excludes_pyc_and_bytecode_and_unallowlisted_pc_files(self):
        tool = load_pc_builder()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_fixture(root)

            # Leakage attempts
            (root / "plugin/__pycache__").mkdir()
            (root / "plugin/__pycache__/main.pyc").write_bytes(b"bytecode")
            (root / "pc/__pycache__").mkdir()
            (root / "pc/__pycache__/extra.pyc").write_bytes(b"bytecode")
            (root / "pc/extra_helper.py").write_text("# extra\n")
            (root / "pc/dangerous.exe").write_bytes(b"MZ\x00\x00")

            archive, _ = tool.build(root, "0.1.2")
            with zipfile.ZipFile(archive) as zipped:
                names = zipped.namelist()
                for name in names:
                    self.assertNotIn("__pycache__", name)
                    self.assertFalse(name.endswith(".pyc"))
                    self.assertFalse(name.endswith(".exe"))
                    self.assertNotIn("extra_helper.py", name)
                    self.assertNotIn("dangerous.exe", name)

    def test_build_rejects_malformed_version_and_missing_required_sources(self):
        tool = load_pc_builder()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_fixture(root)

            for bad_ver in ("invalid", "0.1", "0.1.2.3", "../../unsafe", ""):
                with self.subTest(bad_ver=bad_ver):
                    with self.assertRaises(ValueError):
                        tool.build(root, bad_ver)

            # Missing required plugin file
            (root / "plugin/main.py").unlink()
            with self.assertRaises(ValueError):
                tool.build(root, "0.1.2")
            create_fixture(root)

            # Missing allowlisted PC file
            (root / "pc/gamehub_bp.py").unlink()
            with self.assertRaises(ValueError):
                tool.build(root, "0.1.2")
            create_fixture(root)

            # Missing doc file
            (root / "docs/install-pc.md").unlink()
            with self.assertRaises(ValueError):
                tool.build(root, "0.1.2")
            create_fixture(root)

            # Missing root LICENSE
            (root / "LICENSE").unlink()
            with self.assertRaises(ValueError):
                tool.build(root, "0.1.2")

    def test_build_privacy_scanner_refusal(self):
        tool = load_pc_builder()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_fixture(root)

            # Inject a secret into pc/
            secret = "gh" + "p_" + "s" * 36
            (root / "pc/ws_min.py").write_text(f"{secret}\n", encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                tool.build(root, "0.1.2")
            self.assertIn("scan failed", str(ctx.exception).lower())

            # Ensure candidate archive was not created
            dist = root / "dist"
            if dist.exists():
                self.assertFalse((dist / "continue-pc-0.1.2.zip").exists())

    def test_build_deterministic_reproducible_metadata(self):
        tool = load_pc_builder()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_fixture(root)

            archive1, _ = tool.build(root, "0.1.2")
            bytes1 = archive1.read_bytes()

            # Alter mtimes of all files in root
            future_time = time.time() + 100000
            for path in root.rglob("*"):
                if path.is_file():
                    os.utime(path, (future_time, future_time))

            archive2, _ = tool.build(root, "0.1.2")
            bytes2 = archive2.read_bytes()
            self.assertEqual(bytes1, bytes2, "PC archive build must be byte-for-byte deterministic")

            with zipfile.ZipFile(archive1) as zipped:
                infos = zipped.infolist()
                names = [info.filename for info in infos]
                self.assertEqual(names, sorted(names), "ZIP entries must be sorted")
                for info in infos:
                    self.assertEqual(info.compress_type, zipfile.ZIP_STORED)
                    self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                    self.assertEqual(info.create_system, 3)
                    self.assertEqual(info.external_attr, (0o100644 << 16))
                    self.assertFalse(info.filename.endswith("/"))

    def test_build_atomic_failure_preserves_previous_artifacts(self):
        tool = load_pc_builder()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            create_fixture(root)

            archive, checksum = tool.build(root, "0.1.2")
            orig_bytes = archive.read_bytes()
            orig_checksum = checksum.read_text(encoding="utf-8")

            # Inject a secret to fail scanner
            secret = "gh" + "p_" + "x" * 36
            (root / "pc/ws_min.py").write_text(f"{secret}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                tool.build(root, "0.1.2")

            # Previous archive and checksum are still intact
            self.assertEqual(archive.read_bytes(), orig_bytes)
            self.assertEqual(checksum.read_text(encoding="utf-8"), orig_checksum)


if __name__ == "__main__":
    unittest.main()
