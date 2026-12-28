"""Tests for portable PC <-> Steam Deck profile export/import/merge (profile_sync.py & pc/sync_profile.py)."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
if str(PY_MODULES) not in sys.path:
    sys.path.insert(0, str(PY_MODULES))

import card_layout
import profile_sync
from resume_notes import ResumeNotes


@pytest.mark.parametrize('xdg', ['absolute', 'unset', 'relative'])
def test_cli_default_linux_export_import_uses_installed_runtime(tmp_path, xdg):
    home = tmp_path / 'home'
    home.mkdir()
    anchor = tmp_path / 'xdg data' if xdg == 'absolute' else home / '.local/share'
    data = anchor / 'continue-bp/data'
    data.mkdir(parents=True)
    ResumeNotes(str(data / 'resume_notes.json')).set('123', 'Installed profile')
    # Conflicting legacy and cwd data must never hide an installed runtime.
    legacy = home / 'homebrew/data/Continue'
    legacy.mkdir(parents=True)
    ResumeNotes(str(legacy / 'resume_notes.json')).set('999', 'Other profile')
    env = {**os.environ, 'HOME': str(home), 'USERPROFILE': str(home),
           'XDG_DATA_HOME': str(anchor) if xdg == 'absolute' else 'relative-data' if xdg == 'relative' else ''}
    cli = ROOT / 'pc/sync_profile.py'
    # Windows also exercises Linux discovery without importing a Linux runtime
    # or redirecting any real profile. WSL runs the CLI entry point directly.
    bootstrap = '''
import importlib.util, sys, types
spec = importlib.util.spec_from_file_location('sync_cli', sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
mod.sys = types.SimpleNamespace(platform='linux', stderr=sys.stderr)
raise SystemExit(mod.main(sys.argv[2:]))
'''
    prefix = [sys.executable, '-B', '-c', bootstrap, str(cli)] if os.name == 'nt' else [sys.executable, '-B', str(cli)]
    exported = tmp_path / 'profile.json'
    result = subprocess.run([*prefix, 'export', '--out', str(exported)], env=env, cwd=tmp_path,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['notes_count'] == 1
    assert set(json.loads(exported.read_text())['resume_notes']) == {'123'}
    payload = json.loads(exported.read_text())
    payload['resume_notes'] = {'456': {'note': 'Imported into runtime', 'controls': '', 'updated_at': 1}}
    exported.write_text(json.dumps(payload))
    result = subprocess.run([*prefix, 'import', str(exported), '--mode', 'replace'], env=env, cwd=tmp_path,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert ResumeNotes(str(data / 'resume_notes.json')).get('456') == 'Imported into runtime'
    assert ResumeNotes(str(legacy / 'resume_notes.json')).get('999') == 'Other profile'
    assert not (tmp_path / 'resume_notes.json').exists()


@pytest.mark.skipif(os.name != 'nt', reason='Windows default remains platform-specific')
def test_cli_default_windows_profile_is_preserved(tmp_path):
    data = tmp_path / 'Continue/data'
    data.mkdir(parents=True)
    ResumeNotes(str(data / 'resume_notes.json')).set('123', 'Windows profile')
    result = subprocess.run([sys.executable, '-B', str(ROOT / 'pc/sync_profile.py'), 'export',
                             '--out', str(tmp_path / 'export.json')],
                            env={**os.environ, 'LOCALAPPDATA': str(tmp_path)}, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['notes_count'] == 1


@pytest.mark.parametrize("payload", [
    {"schema": True}, {"schema": 1.0}, {"schema": 1, "product": "Another app"},
    {"schema": 1}, {"schema": 1, "resume_notes": None}, {"schema": 1, "card_layout": []},
    '{"schema":99,"schema":1,"resume_notes":{}}',
    b'{"schema":1,"resume_notes":{"1":{"note":"a","note":"b"}}}',
])
def test_invalid_replacement_preserves_both_files(tmp_path, payload):
    notes = tmp_path / "resume_notes.json"
    layouts = tmp_path / "card_layout.json"
    notes.write_bytes(b'{"1":"existing note"}')
    layouts.write_bytes(b'{"1":{"hidden_facts":["deaths"]}}')
    before = notes.read_bytes(), layouts.read_bytes()
    with pytest.raises(ValueError):
        profile_sync.import_profile(tmp_path, payload, mode="replace")
    assert (notes.read_bytes(), layouts.read_bytes()) == before


@pytest.mark.parametrize("section,untouched", [("resume_notes", "card_layout"), ("card_layout", "resume_notes")])
def test_replace_only_changes_explicit_section(tmp_path, section, untouched):
    ResumeNotes(str(tmp_path / "resume_notes.json")).set("1", "old")
    card_layout.set_game_layout(tmp_path, 1, {"hidden_facts": ["deaths"]})
    before = profile_sync.export_profile(tmp_path)[untouched]
    profile_sync.import_profile(tmp_path, {"schema": 1, section: {}}, mode="replace")
    after = profile_sync.export_profile(tmp_path)
    assert after[section] == {}
    assert after[untouched] == before


@pytest.mark.parametrize("existing", [False, True])
def test_second_profile_publication_failure_restores_exact_pair(tmp_path, monkeypatch, existing):
    paths = [tmp_path / "resume_notes.json", tmp_path / "card_layout.json"]
    if existing:
        paths[0].write_bytes(b'{"1":"old note"}\n')
        paths[1].write_bytes(b'{"1":{"hidden_facts":["deaths"]}}\n')
    before = [p.read_bytes() if p.exists() else None for p in paths]
    replace = os.replace

    def fail_layout(source, target):
        if Path(source).name == ".profile-card_layout.next":
            # Both new files are staged and old bytes journalled before notes change.
            assert paths[0].read_bytes() != before[0]
            assert (tmp_path / ".profile-transaction.json").exists()
            raise OSError("injected layout publication failure")
        return replace(source, target)

    monkeypatch.setattr(profile_sync.os, "replace", fail_layout)
    with pytest.raises(OSError):
        profile_sync.import_profile(tmp_path, {"schema": 1, "resume_notes": {"1": "new note"},
                                              "card_layout": {"1": {"hidden_facts": ["playtime"]}}}, mode="replace")
    assert [p.read_bytes() if p.exists() else None for p in paths] == before
    assert not list(tmp_path.glob(".profile-*"))


def test_interrupted_profile_commit_recovers_on_next_import(tmp_path):
    notes = b'{"1":"previous note"}'
    layouts = b'{"1":{"hidden_facts":["deaths"]}}'
    (tmp_path / ".profile-transaction.json").write_text(json.dumps([notes.hex(), layouts.hex()]), encoding="utf-8")
    (tmp_path / "resume_notes.json").write_text('{"1":"unconfirmed note"}', encoding="utf-8")
    (tmp_path / "card_layout.json").write_bytes(layouts)
    profile_sync.import_profile(tmp_path, {"schema": 1})
    assert ResumeNotes(str(tmp_path / "resume_notes.json")).get("1") == "previous note"
    assert card_layout.get_game_layout(tmp_path, 1)["hidden_facts"] == ["deaths"]
    assert not (tmp_path / ".profile-transaction.json").exists()


def _interrupted_pair(data_dir):
    notes = b'{"400":"previous note"}'
    layouts = b'{"400":{"hidden_facts":["deaths"]}}'
    journal = data_dir / ".profile-transaction.json"
    journal.write_text(json.dumps([notes.hex(), layouts.hex()]), encoding="utf-8")
    (data_dir / "resume_notes.json").write_text('{"400":"unconfirmed note"}', encoding="utf-8")
    (data_dir / "card_layout.json").write_bytes(b'{}')
    return journal, notes, layouts


@pytest.mark.parametrize("entrypoint", ["export", "preview", "init", "existing_store", "recover"])
def test_interrupted_pair_recovers_before_read_preview_or_edit(tmp_path, entrypoint):
    existing = ResumeNotes(str(tmp_path / "resume_notes.json"))
    journal, old_notes, old_layouts = _interrupted_pair(tmp_path)
    if entrypoint == "export":
        exported = profile_sync.export_profile(tmp_path)
        assert exported["resume_notes"]["400"]["note"] == "previous note"
        assert exported["card_layout"]["400"]["hidden_facts"] == ["deaths"]
    elif entrypoint == "preview":
        preview = profile_sync.import_profile(tmp_path, {"schema": 1, "resume_notes": {}}, dry_run=True)
        assert preview["ok"] and preview["dry_run"]
    elif entrypoint == "init":
        ResumeNotes(str(tmp_path / "resume_notes.json"))
    elif entrypoint == "existing_store":
        assert existing.get("400") == "previous note"
    else:
        profile_sync.recover_profile_pair(tmp_path)
    assert not journal.exists()
    assert (tmp_path / "resume_notes.json").read_bytes() == old_notes
    assert (tmp_path / "card_layout.json").read_bytes() == old_layouts
    existing.set("400", "user edit after restart")
    card_layout.set_game_layout(tmp_path, 400, {"hidden_facts": ["playtime"]})
    profile_sync.import_profile(tmp_path, {"schema": 1})
    assert existing.get("400") == "user edit after restart"
    assert card_layout.get_game_layout(tmp_path, 400)["hidden_facts"] == ["playtime"]


@pytest.mark.parametrize("entrypoint", ["export", "preview", "init", "edit", "recover"])
def test_failed_immediate_recovery_retains_journal_and_blocks_access(tmp_path, monkeypatch, entrypoint):
    existing = ResumeNotes(str(tmp_path / "resume_notes.json"))
    journal, _, _ = _interrupted_pair(tmp_path)
    def fail(*args):
        raise OSError("injected recovery failure")
    with monkeypatch.context() as patch:
        patch.setattr(profile_sync, "_atomic_write_bytes", fail)
        with pytest.raises(OSError, match="recovery failure"):
            if entrypoint == "export":
                profile_sync.export_profile(tmp_path)
            elif entrypoint == "preview":
                profile_sync.import_profile(tmp_path, {"schema": 1}, dry_run=True)
            elif entrypoint == "init":
                ResumeNotes(str(tmp_path / "resume_notes.json"))
            elif entrypoint == "edit":
                existing.set("400", "must not be written")
            else:
                profile_sync.recover_profile_pair(tmp_path)
    assert journal.exists()
    assert "must not be written" not in (tmp_path / "resume_notes.json").read_text()
    assert existing.get("400") == "previous note"
    assert not journal.exists()


def test_failed_profile_rollback_retains_recovery_journal(tmp_path, monkeypatch):
    notes = tmp_path / "resume_notes.json"
    layouts = tmp_path / "card_layout.json"
    notes.write_bytes(b'{"1":"old note"}')
    layouts.write_bytes(b'{}')
    before = notes.read_bytes(), layouts.read_bytes()
    replace = os.replace
    with monkeypatch.context() as patch:
        def fail(source, target):
            if Path(source).name == ".profile-card_layout.next" or (
                    Path(target) == notes and Path(source).name != ".profile-resume_notes.next"):
                raise OSError("injected commit/rollback failure")
            return replace(source, target)
        patch.setattr(profile_sync.os, "replace", fail)
        with pytest.raises(OSError):
            profile_sync.import_profile(tmp_path, {"schema": 1, "resume_notes": {"1": "new note"}})
        assert (tmp_path / ".profile-transaction.json").exists()
    profile_sync._recover_profile_pair(notes, layouts)
    assert (notes.read_bytes(), layouts.read_bytes()) == before
    assert not (tmp_path / ".profile-transaction.json").exists()


def test_profile_staging_failure_never_changes_destinations(tmp_path, monkeypatch):
    notes = tmp_path / "resume_notes.json"
    layouts = tmp_path / "card_layout.json"
    notes.write_bytes(b'{"1":"old note"}')
    layouts.write_bytes(b'{}')
    write = profile_sync._atomic_write_bytes
    def fail(path, value):
        if path.name == ".profile-card_layout.next":
            raise OSError("injected stage failure")
        write(path, value)
    monkeypatch.setattr(profile_sync, "_atomic_write_bytes", fail)
    with pytest.raises(OSError):
        profile_sync.import_profile(tmp_path, {"schema": 1, "resume_notes": {"1": "new note"}})
    assert notes.read_bytes() == b'{"1":"old note"}'
    assert layouts.read_bytes() == b'{}'
    assert not list(tmp_path.glob(".profile-*"))


class ProfileSyncTests(unittest.TestCase):
    def test_export_excludes_secrets_and_default_layouts(self):
        with tempfile.TemporaryDirectory(prefix="ps_exp_") as td:
            d = Path(td)
            # Put unrelated sensitive settings file next to notes & layouts
            fake_secret = "token-" + "9988776655"
            (d / "settings.json").write_text(
                json.dumps({"tekken_id": "5AB1-2CD3-4EF5", "private_token": fake_secret}),
                encoding="utf-8",
            )
            notes = ResumeNotes(str(d / "resume_notes.json"))
            notes.set_entry("1030300", "Before Lace arena", "RB = bind")
            notes.set("367520", "Legacy plain string note")
            card_layout.set_game_layout(d, 1030300, {
                "hidden_facts": ["playtime"],
                "sections": {"achievements": False},
                "custom_facts": [{"label": "Goal", "value": "No hit"}],
            })
            # Default-only layout should be omitted from export
            card_layout.set_game_layout(d, 367520, card_layout.default_layout())

            prof = profile_sync.export_profile(d)
            blob = json.dumps(prof)
            self.assertEqual(prof["schema"], 1)
            self.assertEqual(prof["product"], "Continue?")
            self.assertIn("1030300", prof["resume_notes"])
            self.assertEqual(prof["resume_notes"]["1030300"]["note"], "Before Lace arena")
            self.assertEqual(prof["resume_notes"]["1030300"]["controls"], "RB = bind")
            self.assertEqual(prof["resume_notes"]["367520"]["note"], "Legacy plain string note")
            self.assertIn("1030300", prof["card_layout"])
            self.assertNotIn("367520", prof["card_layout"])
            self.assertNotIn("5AB1-2CD3-4EF5", blob)
            self.assertNotIn(fake_secret, blob)
            self.assertNotIn(d.name, blob)

    def test_timestamp_merge_and_layout_merge(self):
        with tempfile.TemporaryDirectory(prefix="ps_mrg_") as td:
            pc_dir = Path(td) / "pc"
            deck_dir = Path(td) / "deck"
            pc_dir.mkdir()
            deck_dir.mkdir()

            # PC state: 100 (older), 200 (newer), 300 (PC only)
            (pc_dir / "resume_notes.json").write_text(json.dumps({
                "100": {"note": "PC older", "controls": "X", "updated_at": 1000},
                "200": {"note": "PC newer", "controls": "LT parry", "updated_at": 5000},
                "300": {"note": "PC only", "controls": "", "updated_at": 2000},
            }), encoding="utf-8")
            card_layout.set_game_layout(pc_dir, 100, {
                "hidden_facts": ["deaths"],
                "fact_order": ["chapter", "area"],
                "sections": {"screenshot": False},
                "custom_facts": [{"label": "Build", "value": "Dex"}],
            })

            # Deck state: 100 (newer), 200 (older), 400 (Deck only)
            (deck_dir / "resume_notes.json").write_text(json.dumps({
                "100": {"note": "Deck newer", "controls": "R1", "updated_at": 3000},
                "200": {"note": "Deck older", "controls": "", "updated_at": 1000},
                "400": {"note": "Deck only", "controls": "B dodge", "updated_at": 4000},
            }), encoding="utf-8")
            card_layout.set_game_layout(deck_dir, 100, {
                "hidden_facts": ["playtime"],
                "fact_order": ["area", "boss"],
                "sections": {"achievements": False},
                "custom_facts": [{"label": "Note", "value": "NG+"}],
            })

            exported_pc = profile_sync.export_profile(pc_dir)
            # Dry run must not touch deck_dir
            dry = profile_sync.import_profile(deck_dir, exported_pc, mode="merge", dry_run=True)
            self.assertTrue(dry["dry_run"])
            self.assertEqual(dry["notes_added"], 1)    # 300
            self.assertEqual(dry["notes_updated"], 1)  # 200
            self.assertEqual(dry["notes_kept"], 1)     # 100
            self.assertIsNone(ResumeNotes(str(deck_dir / "resume_notes.json")).get("300"))

            # Real merge
            res = profile_sync.import_profile(deck_dir, exported_pc, mode="merge", dry_run=False)
            self.assertTrue(res["ok"])
            self.assertFalse(res["dry_run"])
            deck_notes = ResumeNotes(str(deck_dir / "resume_notes.json"))
            self.assertEqual(deck_notes.get_entry("100")["note"], "Deck newer")  # Deck newer kept!
            self.assertEqual(deck_notes.get_entry("200")["note"], "PC newer")    # PC newer won!
            self.assertEqual(deck_notes.get_entry("300")["note"], "PC only")     # Added from PC!
            self.assertEqual(deck_notes.get_entry("400")["note"], "Deck only")   # Preserved on Deck!

            merged_layout = card_layout.get_game_layout(deck_dir, 100)
            self.assertEqual(set(merged_layout["hidden_facts"]), {"playtime", "deaths"})
            self.assertFalse(merged_layout["sections"]["achievements"])
            self.assertFalse(merged_layout["sections"]["screenshot"])
            self.assertTrue(merged_layout["sections"]["place"])
            labels = {c["label"] for c in merged_layout["custom_facts"]}
            self.assertEqual(labels, {"Note", "Build"})

    def test_replace_mode_overwrites_local(self):
        with tempfile.TemporaryDirectory(prefix="ps_rep_") as td:
            d = Path(td)
            ResumeNotes(str(d / "resume_notes.json")).set("999", "Old local")
            card_layout.set_game_layout(d, 999, {"hidden_facts": ["playtime"]})
            payload = {
                "schema": 1,
                "resume_notes": {"123": {"note": "Fresh", "controls": "A jump", "updated_at": 100}},
                "card_layout": {},
            }
            res = profile_sync.import_profile(d, payload, mode="replace")
            self.assertTrue(res["ok"])
            self.assertEqual(res["notes_added"], 1)
            notes = ResumeNotes(str(d / "resume_notes.json"))
            self.assertIsNone(notes.get("999"))
            self.assertEqual(notes.get("123"), "Fresh")
            self.assertEqual(card_layout.get_game_layout(d, 999), card_layout.default_layout())

    def test_adversarial_and_validation_guards(self):
        with tempfile.TemporaryDirectory(prefix="ps_adv_") as td:
            d = Path(td)
            with self.assertRaises(ValueError):
                profile_sync.import_profile(d, {"schema": 99, "resume_notes": {}, "card_layout": {}})
            with self.assertRaises(ValueError):
                profile_sync.import_profile(d, {"schema": 1, "resume_notes": {}, "card_layout": {}}, mode="delete_all")
            with self.assertRaises(ValueError):
                profile_sync.import_profile(d, b"{not valid json")
            too_many = {str(i): {"note": "x", "controls": "", "updated_at": 1} for i in range(1, 505)}
            with self.assertRaises(ValueError):
                profile_sync.import_profile(d, {"schema": 1, "resume_notes": too_many, "card_layout": {}})

            # Invalid appids skipped; control chars stripped; length capped
            payload = {
                "schema": 1,
                "resume_notes": {
                    "../evil": {"note": "bad"},
                    "0": {"note": "zero"},
                    "42": {"note": "Hi\x00\x07" + ("A" * 400), "controls": "LT\x01" + ("B" * 300), "updated_at": 12345},
                },
                "card_layout": {
                    "not_a_number": {"hidden_facts": ["x"]},
                    "42": {"hidden_facts": ["playtime", "BAD SPACE!!"], "custom_facts": [{"label": "Tag\x07", "value": "Val\x00"}]},
                },
            }
            res = profile_sync.import_profile(d, payload, mode="merge")
            self.assertEqual(res["skipped_invalid"], 3)
            ent = ResumeNotes(str(d / "resume_notes.json")).get_entry("42")
            self.assertEqual(len(ent["note"]), 240)
            self.assertNotIn("\x00", ent["note"])
            self.assertEqual(len(ent["controls"]), 160)
            lay = card_layout.get_game_layout(d, 42)
            self.assertEqual(lay["hidden_facts"], ["playtime"])
            self.assertEqual(lay["custom_facts"][0]["label"], "Tag")
            self.assertEqual(lay["custom_facts"][0]["value"], "Val")

    def test_cli_export_import_roundtrip_and_no_path_leak(self):
        cli = ROOT / "pc" / "sync_profile.py"
        with tempfile.TemporaryDirectory(prefix="ps_cli_") as td:
            src = Path(td) / "src"
            dst = Path(td) / "dst"
            src.mkdir()
            dst.mkdir()
            ResumeNotes(str(src / "resume_notes.json")).set_entry("2592160", "Episode 3 choice", "RB = map")
            out_file = Path(td) / "my_profile.json"

            p1 = subprocess.run(
                [sys.executable, str(cli), "export", "--data-dir", str(src), "--out", str(out_file)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p1.returncode, 0, p1.stderr)
            exp = json.loads(p1.stdout)
            self.assertTrue(exp["ok"])
            self.assertEqual(exp["filename"], "my_profile.json")
            self.assertEqual(exp["notes_count"], 1)
            self.assertNotIn(Path(td).name, p1.stdout)

            # Second export without --overwrite fails cleanly without echoing full path
            p_dup = subprocess.run(
                [sys.executable, str(cli), "export", "--data-dir", str(src), "--out", str(out_file)],
                capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(p_dup.returncode, 0)
            self.assertNotIn(Path(td).name, p_dup.stderr)

            # Import into dst via CLI
            p2 = subprocess.run(
                [sys.executable, str(cli), "import", str(out_file), "--data-dir", str(dst)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p2.returncode, 0, p2.stderr)
            imp = json.loads(p2.stdout)
            self.assertTrue(imp["ok"])
            self.assertEqual(imp["notes_added"], 1)
            self.assertEqual(ResumeNotes(str(dst / "resume_notes.json")).get("2592160"), "Episode 3 choice")

    def test_default_exchange_export_and_import_roundtrip(self):
        with tempfile.TemporaryDirectory(prefix="ps_exch_") as td:
            root = Path(td)
            home = root / "home"
            (home / "Desktop").mkdir(parents=True)
            (home / "Downloads").mkdir(parents=True)
            pc_data = root / "pc_data"
            deck_data = root / "deck_data"
            pc_data.mkdir()
            deck_data.mkdir()

            # Empty Desktop/Downloads -> not_found without path leak
            empty = profile_sync.import_latest_profile_from_downloads(deck_data, home=home, dry_run=True)
            self.assertFalse(empty["ok"])
            self.assertEqual(empty["error"], "not_found")
            self.assertNotIn(root.name, json.dumps(empty))

            # Populate PC data and export to default dir (Desktop)
            ResumeNotes(str(pc_data / "resume_notes.json")).set_entry("2124490", "Blue Creek Apt", "R2 = swing")
            card_layout.set_game_layout(pc_data, 2124490, {"hidden_facts": ["playtime"]})
            exp1 = profile_sync.export_profile_to_downloads(pc_data, home=home)
            self.assertTrue(exp1["ok"])
            self.assertEqual(exp1["location"], "Desktop")
            self.assertRegex(exp1["filename"], r"^continue-profile-\d{8}-\d{6}\.json$")
            self.assertEqual(exp1["notes_count"], 1)
            self.assertEqual(exp1["layouts_count"], 1)
            self.assertNotIn(root.name, json.dumps(exp1))

            # Second rapid export must not fail on same-second collision
            exp2 = profile_sync.export_profile_to_downloads(pc_data, home=home)
            self.assertTrue(exp2["ok"])
            self.assertNotEqual(exp1["filename"], exp2["filename"])

            # Put an unrelated file and a newer profile in Downloads -> picks newest matching profile
            (home / "Downloads" / "other.json").write_text('{"schema":1}', encoding="utf-8")
            newer_file = home / "Downloads" / "continue-profile-99991231-235959.json"
            newer_payload = {
                "schema": 1,
                "product": "Continue?",
                "exported_at": 1700000000,
                "resume_notes": {"2124490": {"note": "Brookhaven Hospital", "controls": "L1 = map", "updated_at": 9000}},
                "card_layout": {"2124490": {"hidden_facts": ["deaths"]}},
            }
            newer_file.write_text(json.dumps(newer_payload), encoding="utf-8")
            future_ns = time.time_ns() + 10_000_000_000
            os.utime(newer_file, ns=(future_ns, future_ns))

            # Preview (dry_run=True) must NOT mutate deck_data
            prev = profile_sync.import_latest_profile_from_downloads(deck_data, home=home, mode="merge", dry_run=True)
            self.assertTrue(prev["ok"])
            self.assertTrue(prev["dry_run"])
            self.assertEqual(prev["location"], "Downloads")
            self.assertEqual(prev["filename"], newer_file.name)
            self.assertEqual(prev["notes_added"], 1)
            self.assertEqual(prev["layouts_added"], 1)
            self.assertNotIn(root.name, json.dumps(prev))
            self.assertIsNone(ResumeNotes(str(deck_data / "resume_notes.json")).get("2124490"))

            # Apply merge
            applied = profile_sync.import_latest_profile_from_downloads(deck_data, home=home, mode="merge", dry_run=False)
            self.assertTrue(applied["ok"])
            self.assertFalse(applied["dry_run"])
            self.assertEqual(ResumeNotes(str(deck_data / "resume_notes.json")).get("2124490"), "Brookhaven Hospital")
            self.assertEqual(card_layout.get_game_layout(deck_data, 2124490)["hidden_facts"], ["deaths"])

    def test_onedrive_cloud_reparse_allowed_while_junction_rejected(self):
        from unittest import mock

        class _FakeStat:
            def __init__(self, mode, attrs, tag):
                self.st_mode = mode
                self.st_file_attributes = attrs
                self.st_reparse_tag = tag

        fake_path = Path("fake_onedrive_desktop")
        # OneDrive cloud placeholder reparse point (0x9000001A) -> allowed!
        cloud_st = _FakeStat(0o040755, 0x400, 0x9000001A)
        with mock.patch.object(Path, "is_symlink", return_value=False), \
             mock.patch.object(Path, "is_junction", return_value=False, create=True), \
             mock.patch.object(Path, "lstat", return_value=cloud_st):
            self.assertFalse(profile_sync._is_link_or_junction(fake_path))

        # NTFS mount-point junction (0xA0000003) -> rejected!
        junc_st = _FakeStat(0o040755, 0x400, 0xA0000003)
        with mock.patch.object(Path, "is_symlink", return_value=False), \
             mock.patch.object(Path, "is_junction", return_value=False, create=True), \
             mock.patch.object(Path, "lstat", return_value=junc_st):
            self.assertTrue(profile_sync._is_link_or_junction(fake_path))

    def test_backend_public_and_allowlist_exposure(self):
        spec = importlib.util.spec_from_file_location("gamehub_bp_test", ROOT / "pc" / "gamehub_bp.py")
        bp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bp)
        for name in ("export_profile", "import_profile", "export_profile_file", "import_latest_profile"):
            self.assertIn(name, bp.Backend.PUBLIC)

    def test_profile_sync_ui_helpers_and_component_syntax(self):
        js_test = r"""
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const src = fs.readFileSync(path.join(process.argv[1], 'plugin/dist/index.js'), 'utf8');
const chunk = src.slice(src.indexOf('// BEGIN PROFILE SYNC UX'), src.indexOf('// END PROFILE SYNC UX'));
const ctx = {
  React: { Fragment: 'Fragment' },
  h: (type, props, ...children) => ({ type, props, children }),
  useLanguage: () => 'en',
  useState: init => [init, () => {}],
  useEffect: () => {},
  useRef: v => ({ current: v }),
  t: (k, ...a) => `${k}:${a.join(',')}`,
  DFL: { PanelSectionRow: 'Row', ButtonItem: 'Btn', Focusable: 'Focus' },
  call: async () => ({ ok: true }),
};
vm.runInNewContext(chunk + '\nthis.safeProfileName = safeProfileName; this.safeProfileLoc = safeProfileLoc; this.ProfileSyncControls = ProfileSyncControls;', ctx);
if (ctx.safeProfileName('continue-profile-20261204-150000.json') !== 'continue-profile-20261204-150000.json') throw new Error('valid name rejected');
if (ctx.safeProfileName('../etc/passwd') !== 'continue-profile.json') throw new Error('path traversal not sanitized');
if (ctx.safeProfileLoc('Desktop') !== 'Desktop' || ctx.safeProfileLoc('/private/secret') !== 'Downloads') throw new Error('loc not sanitized');
const deckTree = ctx.ProfileSyncControls({ pcStyle: false });
const pcTree = ctx.ProfileSyncControls({ pcStyle: true });
if (!deckTree || !pcTree) throw new Error('component render failed');
console.log('PROFILE_SYNC_UI_OK');
"""
        proc = subprocess.run(["node", "-e", js_test, str(ROOT)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PROFILE_SYNC_UI_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
