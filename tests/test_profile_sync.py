"""Tests for portable PC <-> Steam Deck profile export/import/merge (profile_sync.py & pc/sync_profile.py)."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
if str(PY_MODULES) not in sys.path:
    sys.path.insert(0, str(PY_MODULES))

import card_layout
import profile_sync
from resume_notes import ResumeNotes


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

    def test_backend_public_and_allowlist_exposure(self):
        spec = importlib.util.spec_from_file_location("gamehub_bp_test", ROOT / "pc" / "gamehub_bp.py")
        bp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bp)
        self.assertIn("export_profile", bp.Backend.PUBLIC)
        self.assertIn("import_profile", bp.Backend.PUBLIC)


if __name__ == "__main__":
    unittest.main()
