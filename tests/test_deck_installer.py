"""Tests for the 1-command Steam Deck installer (deck/install_deck.sh)."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "deck" / "install_deck.sh"


def _make_fake_deck_zip(dest: Path, *, version: str = "0.2.0", channel: str = "public",
                        plugin_name: str = "Continue", extra_entries: dict[str, bytes] | None = None,
                        symlink_entry: str | None = None) -> str:
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("Continue/plugin.json", json.dumps({"name": plugin_name, "version": version}))
        zf.writestr("Continue/RELEASE.json", json.dumps({"channel": channel, "version": version}))
        zf.writestr("Continue/main.py", "class Plugin:\n    pass\n")
        zf.writestr("Continue/dist/index.js", "export default function(){}\n")
        for k, v in (extra_entries or {}).items():
            zf.writestr(k, v)
        if symlink_entry:
            zi = zipfile.ZipInfo(symlink_entry)
            zi.external_attr = (0o120777 << 16)
            zf.writestr(zi, "/etc/passwd")
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    dest.with_name(dest.name + ".sha256").write_text(f"{digest}  {dest.name}\n", encoding="utf-8")
    return digest


def _has_linux_bash() -> bool:
    if sys.platform.startswith("linux"):
        return shutil.which("bash") is not None and shutil.which("python3") is not None
    return False


class DeckInstallerTests(unittest.TestCase):
    def test_script_uses_lf_and_strict_security_guards(self):
        raw = INSTALLER.read_bytes()
        self.assertNotIn(b"\r\n", raw, "deck/install_deck.sh must use LF line endings")
        text = raw.decode("utf-8")
        self.assertIn("ALLOWED_HOSTS", text)
        self.assertIn("SHA-256 mismatch", text)
        self.assertIn("_StrictHttpsRedirect", text)
        self.assertIn("stat.S_ISLNK", text)
        self.assertIn("os.replace(backup, target)", text)
        self.assertIn("channel", text)
        self.assertIn("systemctl --user is-active", text)
        desktop = (ROOT / "deck" / "Install-Continue.desktop").read_text(encoding="utf-8")
        self.assertIn("install_deck.sh", desktop)

    def test_embedded_python_syntax_valid(self):
        text = INSTALLER.read_text(encoding="utf-8")
        start = text.index("python3 - <<'PY'\n") + len("python3 - <<'PY'\n")
        end = text.index("\nPY\n", start)
        compile(text[start:end], str(INSTALLER), "exec")

    def test_embedded_python_install_update_status_uninstall_and_security_guards(self):
        """Run the embedded Python engine cross-platform (Windows + Linux) on synthetic & hostile ZIPs."""
        text = INSTALLER.read_text(encoding="utf-8")
        start = text.index("python3 - <<'PY'\n") + len("python3 - <<'PY'\n")
        end = text.index("\nPY\n", start)
        py_body = text[start:end]

        def run_py(action: str, plugins_dir: Path, *, zip_path: Path | None = None,
                   sha256: str = "", dry_run: bool = False) -> subprocess.CompletedProcess:
            env = os.environ.copy()
            env.update({
                "CONTINUE_DECK_ACTION": action,
                "CONTINUE_DECK_ZIP": str(zip_path) if zip_path else "",
                "CONTINUE_DECK_SHA256": sha256,
                "CONTINUE_DECK_VERSION": "",
                "CONTINUE_DECK_PLUGINS_DIR": str(plugins_dir),
                "CONTINUE_DECK_DRY_RUN": "1" if dry_run else "0",
            })
            return subprocess.run(
                [sys.executable, "-B", "-c", py_body],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )

        with tempfile.TemporaryDirectory(prefix="deck_inst_") as td:
            base = Path(td)
            plugins_dir = base / "homebrew" / "plugins"
            data_dir = base / "homebrew" / "data" / "Continue"
            data_dir.mkdir(parents=True)
            user_note = data_dir / "resume_notes.json"
            user_note.write_text('{"413150":{"note":"keep me"}}', encoding="utf-8")

            # 1. Dry-run leaves filesystem untouched
            z1 = base / "continue-deck-0.1.7.zip"
            sha1 = _make_fake_deck_zip(z1, version="0.1.7")
            r = run_py("install", plugins_dir, zip_path=z1, dry_run=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse((plugins_dir / "Continue").exists())

            # 2. Install v0.1.7 with matching sidecar SHA-256
            r = run_py("install", plugins_dir, zip_path=z1)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Installed Continue? v0.1.7", r.stdout)
            self.assertTrue((plugins_dir / "Continue" / "main.py").is_file())

            # 3. Status reports v0.1.7
            r = run_py("status", plugins_dir)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("v0.1.7", r.stdout)

            # 4. Wrong SHA-256 rejected BEFORE modifying existing install
            z2 = base / "continue-deck-0.2.0.zip"
            _make_fake_deck_zip(z2, version="0.2.0")
            r = run_py("update", plugins_dir, zip_path=z2, sha256="0" * 64)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("SHA-256 mismatch", r.stderr)
            self.assertEqual(json.loads((plugins_dir / "Continue" / "RELEASE.json").read_text())["version"], "0.1.7")

            # 5. Hostile zip-slip and symlink ZIP entries rejected without damaging v0.1.7
            z_slip = base / "bad_slip.zip"
            _make_fake_deck_zip(z_slip, extra_entries={"Continue/../evil.txt": b"x"})
            r = run_py("update", plugins_dir, zip_path=z_slip)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("Unsafe ZIP entry", r.stderr)

            z_sym = base / "bad_sym.zip"
            _make_fake_deck_zip(z_sym, symlink_entry="Continue/link.py")
            r = run_py("update", plugins_dir, zip_path=z_sym)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("symlinked ZIP entry", r.stderr)

            # 6. Valid update v0.1.7 -> v0.2.0 succeeds and preserves user data
            r = run_py("update", plugins_dir, zip_path=z2)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Installed Continue? v0.2.0", r.stdout)
            self.assertEqual(json.loads((plugins_dir / "Continue" / "RELEASE.json").read_text())["version"], "0.2.0")
            self.assertEqual(user_note.read_text(encoding="utf-8"), '{"413150":{"note":"keep me"}}')

            # 7. Uninstall removes plugin, keeps user data
            r = run_py("uninstall", plugins_dir)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse((plugins_dir / "Continue").exists())
            self.assertTrue(user_note.is_file())

            # 8. Ownership guard refuses to overwrite or delete foreign Continue directory
            foreign = plugins_dir / "Continue"
            foreign.mkdir(parents=True)
            (foreign / "README.txt").write_text("unrelated", encoding="utf-8")
            r_un = run_py("uninstall", plugins_dir)
            self.assertNotEqual(r_un.returncode, 0)
            self.assertTrue((foreign / "README.txt").is_file())
            r_in = run_py("install", plugins_dir, zip_path=z2)
            self.assertNotEqual(r_in.returncode, 0)
            self.assertTrue((foreign / "README.txt").is_file())

            # 9. VERIFY-R7 #8(a): PermissionError prints actionable sudo/chown guidance without raw traceback
            fresh_dir = base / "root_owned_plugins"
            fresh_dir.mkdir()
            wrapper = (
                "import os\n"
                "os.replace = lambda *a, **k: (_ for _ in ()).throw(PermissionError(13, 'Permission denied'))\n"
                + py_body
            )
            env = os.environ.copy()
            env.update({
                "CONTINUE_DECK_ACTION": "install",
                "CONTINUE_DECK_ZIP": str(z2),
                "CONTINUE_DECK_SHA256": "",
                "CONTINUE_DECK_VERSION": "",
                "CONTINUE_DECK_PLUGINS_DIR": str(fresh_dir),
                "CONTINUE_DECK_DRY_RUN": "0",
            })
            r_perm = subprocess.run(
                [sys.executable, "-B", "-c", wrapper],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertNotEqual(r_perm.returncode, 0)
            self.assertIn("chown", r_perm.stderr)
            self.assertIn("sudo", r_perm.stderr)
            self.assertNotIn("Traceback", r_perm.stderr)

    @unittest.skipUnless(_has_linux_bash(), "needs Linux bash")
    def test_under_sudo_the_plugin_goes_to_the_home_of_the_player(self):
        """The script itself advises sudo when Decky's folder belongs to root, and there HOME is /root."""
        with tempfile.TemporaryDirectory(prefix="deck_sudo_") as td:
            fake = Path(td) / "bin"
            fake.mkdir()
            for name, body in (("id", 'echo 0'), ("getent", f'echo "deck:x:1000:1000::{td}/home/deck:/bin/bash"')):
                (fake / name).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
                (fake / name).chmod(0o755)
            done = subprocess.run(["bash", str(INSTALLER), "status"], capture_output=True, text=True,
                                  env={**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "HOME": "/root", "SUDO_USER": "deck"})
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn(f"{td}/home/deck/homebrew/plugins", done.stdout)
            self.assertNotIn("/root", done.stdout)

    @unittest.skipUnless(_has_linux_bash(), "needs Linux bash")
    def test_bash_end_to_end_on_linux(self):
        with tempfile.TemporaryDirectory(prefix="deck_bash_") as td:
            base = Path(td)
            z = base / "continue-deck-0.2.0.zip"
            _make_fake_deck_zip(z, version="0.2.0")
            pdir = base / "plugins"
            for cmd in (
                ["bash", "-n", str(INSTALLER)],
                ["bash", str(INSTALLER), "install", "--zip", str(z), "--plugins-dir", str(pdir), "--no-restart"],
                ["bash", str(INSTALLER), "status", "--plugins-dir", str(pdir)],
                ["bash", str(INSTALLER), "uninstall", "--plugins-dir", str(pdir), "--no-restart"],
            ):
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                self.assertEqual(r.returncode, 0, f"{cmd}: {r.stdout}\n{r.stderr}")


    @unittest.skipUnless(_has_linux_bash(), "needs Linux bash")
    def test_symlinked_home_allows_install_and_status_but_refuses_plugin_links(self):
        with tempfile.TemporaryDirectory(prefix='deck_home_') as td:
            base = Path(td).resolve()
            home, alias = base / 'real-home', base / 'home-alias'
            home.mkdir()
            alias.symlink_to(home, target_is_directory=True)
            archive = home / 'release.zip'
            _make_fake_deck_zip(archive)
            env = {**os.environ, 'HOME': str(alias), 'SUDO_USER': ''}

            def invoke(action, *args):
                return subprocess.run(['bash', str(INSTALLER), action, '--no-restart', *args],
                                      env=env, capture_output=True, text=True, timeout=30)

            result = invoke('status')
            self.assertEqual(result.returncode, 0, result.stderr)
            result = invoke('install', '--zip', str(alias / 'release.zip'))
            self.assertEqual(result.returncode, 0, result.stderr)
            target = home / 'homebrew/plugins/Continue'
            self.assertTrue((target / 'main.py').is_file())
            result = invoke('status')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(str(home / 'homebrew/plugins'), result.stdout)
            result = invoke('uninstall')
            self.assertEqual(result.returncode, 0, result.stderr)
            outside = base / 'outside'
            outside.mkdir()
            for linked in (target, target.parent, home / 'homebrew'):
                with self.subTest(linked=linked):
                    if linked.exists():
                        linked.rmdir()
                    linked.symlink_to(outside, target_is_directory=True)
                    for action in ('status', 'install'):
                        result = invoke(action, '--zip', str(archive))
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn('symlinked path component', result.stderr)
                    self.assertEqual(list(outside.iterdir()), [])
                    linked.unlink()


if __name__ == "__main__":
    unittest.main()
