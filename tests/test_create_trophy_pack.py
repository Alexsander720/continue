"""Tests for tools/create_trophy_pack.py CLI (init, validate, unlock)."""
from __future__ import annotations

import json
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "create_trophy_pack.py"
PY_MODS = ROOT / "plugin" / "py_modules"
if str(PY_MODS) not in sys.path:
    sys.path.insert(0, str(PY_MODS))


@pytest.mark.parametrize('flag', ['unlocked', 'hidden'])
@pytest.mark.parametrize('value', ['false', 'true', 0, 1, None, [], {}])
def test_validator_rejects_non_boolean_flags(tmp_path, flag, value):
    spec = importlib.util.spec_from_file_location('tested_create_trophy_pack', CLI)
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    pack = tmp_path / 'pack.json'
    pack.write_text(json.dumps({'items': [{'id': 1, 'name': 'First', flag: value}]}), encoding='utf-8')
    ok, errors = cli.validate_pack_file(pack)
    assert not ok
    assert any(flag in error and 'boolean' in error for error in errors)
    for valid in (True, False):
        pack.write_text(json.dumps({'items': [{'id': 1, 'name': 'First', flag: valid}]}), encoding='utf-8')
        assert cli.validate_pack_file(pack) == (True, [])


class CreateTrophyPackCliTests(unittest.TestCase):
    def test_init_validate_unlock_and_bad_pack_rejection(self):
        import local_trophies as lt

        with tempfile.TemporaryDirectory(prefix="tp_cli_") as td:
            data = Path(td)
            # 1. Init starter pack
            r_init = subprocess.run(
                [sys.executable, "-B", str(CLI), "init", "3100001", "--title", "Uncharted 1", "--data-dir", str(data)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_init.returncode, 0, r_init.stderr)
            pack_path = data / "trophies" / "3100001.json"
            self.assertTrue(pack_path.is_file())

            # 2. Validate starter pack
            r_val = subprocess.run(
                [sys.executable, "-B", str(CLI), "validate", str(pack_path)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_val.returncode, 0, r_val.stderr)

            # 3. Unlock trophy #1 (and deduplicate second call)
            r_u1 = subprocess.run(
                [sys.executable, "-B", str(CLI), "unlock", "3100001", "1", "--data-dir", str(data), "--timestamp", "1733000000"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_u1.returncode, 0, r_u1.stderr)
            r_u2 = subprocess.run(
                [sys.executable, "-B", str(CLI), "unlock", "3100001", "1", "--data-dir", str(data)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_u2.returncode, 0)
            self.assertIn("Already unlocked", r_u2.stdout)

            # Verify runtime loader reads 1/4 unlocked
            loaded = lt.read_local_trophy_pack(data, 3100001, language="en")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["unlocked"], 1)
            self.assertEqual(loaded["total"], 4)
            self.assertEqual(loaded["latest_ts"], 1733000000)

            # 4. Path-traversal icon rejected by validate
            bad_pack = data / "bad.json"
            bad_pack.write_text(json.dumps({
                "title": "Evil",
                "items": [{"id": 1, "name": "Bad", "icon": "../secret.png"}],
            }), encoding="utf-8")
            r_bad = subprocess.run(
                [sys.executable, "-B", str(CLI), "validate", str(bad_pack)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertNotEqual(r_bad.returncode, 0)
            self.assertIn("unsafe icon", r_bad.stderr)

            # 5. Control-char / newline trophy_id and negative timestamp rejected cleanly
            r_nl = subprocess.run(
                [sys.executable, "-B", str(CLI), "unlock", "3100001", "1\n2", "--data-dir", str(data)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertNotEqual(r_nl.returncode, 0)
            r_neg = subprocess.run(
                [sys.executable, "-B", str(CLI), "unlock", "3100001", "2", "--data-dir", str(data), "--timestamp", "-5"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertNotEqual(r_neg.returncode, 0)

            # 6. Regression (VERIFY-R9 #3): unknown trophy_id rejected without --force; missing trailing \n in log does NOT corrupt old unlock
            r_unk = subprocess.run(
                [sys.executable, "-B", str(CLI), "unlock", "3100001", "zzz", "--data-dir", str(data)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertNotEqual(r_unk.returncode, 0)
            self.assertIn("not found", r_unk.stderr)

            log_path = data / "trophies" / "3100001.log"
            log_path.write_bytes(b"1\t1700000000")  # no trailing newline
            r_no_nl = subprocess.run(
                [sys.executable, "-B", str(CLI), "unlock", "3100001", "2", "--data-dir", str(data), "--timestamp", "1700000500"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_no_nl.returncode, 0, r_no_nl.stderr)
            parsed_log = lt.parse_unlock_log(log_path.read_bytes())
            self.assertEqual(parsed_log.get("1"), 1700000000)
            self.assertEqual(parsed_log.get("2"), 1700000500)

            # 7. Regression (VERIFY-R9 #6): --data-dir pointing to an existing file returns clean rc=1 (no Python traceback)
            not_a_dir = data / "regular_file.txt"
            not_a_dir.write_text("hi", encoding="utf-8")
            for args in (
                ["init", "3100002", "--data-dir", str(not_a_dir)],
                ["unlock", "3100002", "1", "--data-dir", str(not_a_dir)],
            ):
                r_file = subprocess.run(
                    [sys.executable, "-B", str(CLI), *args],
                    capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(r_file.returncode, 1)
                self.assertNotIn("Traceback", r_file.stderr)
                self.assertIn("Error:", r_file.stderr)

            # 8. Regression (VERIFY-R10 #2): dotted IDs ('boss.1'), colon IDs ('ch1:boss'), and
            # zero-padded string IDs ('01') stay 100% consistent across validate, unlock, runtime & TrophyWatcher.
            import trophy_watcher as tw

            tdir = data / "trophies"
            dot_pack = tdir / "777003.json"
            dot_pack.write_text(json.dumps({
                "title": {"en": "Dotted Game"},
                "items": [
                    {"id": "boss.1", "grade": "gold", "name": {"en": "Boss One"}},
                    {"id": "ch1:secret", "grade": "silver", "name": {"en": "Secret Room"}},
                ],
            }), encoding="utf-8")
            self.assertEqual(
                subprocess.run([sys.executable, "-B", str(CLI), "validate", str(dot_pack)], capture_output=True, text=True, timeout=60).returncode,
                0,
            )
            r_dot = subprocess.run(
                [sys.executable, "-B", str(CLI), "unlock", "777003", "boss.1", "--data-dir", str(data), "--timestamp", "1733100000"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_dot.returncode, 0, r_dot.stderr)
            loaded_dot = lt.read_local_trophy_pack(data, 777003, language="en")
            self.assertIsNotNone(loaded_dot)
            self.assertEqual(loaded_dot["unlocked"], 1)
            self.assertEqual(loaded_dot["total"], 2)

            pad_pack = tdir / "777004.json"
            pad_pack.write_text(json.dumps({
                "title": {"en": "Padded Game"},
                "items": [{"id": "01", "grade": "silver", "name": {"en": "Stage 01"}}],
            }), encoding="utf-8")
            self.assertEqual(
                subprocess.run([sys.executable, "-B", str(CLI), "validate", str(pad_pack)], capture_output=True, text=True, timeout=60).returncode,
                0,
            )
            r_pad1 = subprocess.run(
                [sys.executable, "-B", str(CLI), "unlock", "777004", "01", "--data-dir", str(data), "--timestamp", "1733100100"],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_pad1.returncode, 0, r_pad1.stderr)
            r_pad2 = subprocess.run(
                [sys.executable, "-B", str(CLI), "unlock", "777004", "01", "--data-dir", str(data)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r_pad2.returncode, 0)
            self.assertIn("Already unlocked", r_pad2.stdout)
            loaded_pad = lt.read_local_trophy_pack(data, 777004, language="en")
            self.assertIsNotNone(loaded_pad)
            self.assertEqual(loaded_pad["unlocked"], 1)
            self.assertEqual(loaded_pad["total"], 1)
            watcher = tw.TrophyWatcher(data, rpcs3_roots=[], shadps4_roots=[], sound_enabled=False, win_overlay_enabled=False)
            evs = watcher._resolve_new_events(str(tdir / "777004.log"), "pack_log", data, {"1"})
            self.assertEqual(len(evs), 1)
            self.assertEqual(evs[0]["name"], "Stage 01")
            self.assertEqual(evs[0]["grade"], "silver")

            # Pack with whitespace-only localized name or canonical duplicate ('01' + 1) rejected by validate
            blank_pack = data / "blank_name.json"
            blank_pack.write_text(json.dumps({
                "title": "Bad",
                "items": [
                    {"id": "1", "name": {"en": "OK"}},
                    {"id": "2", "name": {"en": "   "}},
                ],
            }), encoding="utf-8")
            self.assertNotEqual(
                subprocess.run([sys.executable, "-B", str(CLI), "validate", str(blank_pack)], capture_output=True, text=True, timeout=60).returncode,
                0,
            )
            dup_pack = data / "dup_pad.json"
            dup_pack.write_text(json.dumps({
                "title": "Dup",
                "items": [
                    {"id": "01", "name": {"en": "First"}},
                    {"id": 1, "name": {"en": "Second"}},
                ],
            }), encoding="utf-8")
            self.assertNotEqual(
                subprocess.run([sys.executable, "-B", str(CLI), "validate", str(dup_pack)], capture_output=True, text=True, timeout=60).returncode,
                0,
            )
            # Leading punctuation IDs ('-1', '..', '.hidden') must be rejected consistently
            for bad_id in ("-1", "..", ".hidden", ":::"):
                bad_id_pack = data / "bad_id.json"
                bad_id_pack.write_text(json.dumps({
                    "title": "BadID",
                    "items": [{"id": bad_id, "name": {"en": "Nope"}}],
                }), encoding="utf-8")
                self.assertNotEqual(
                    subprocess.run([sys.executable, "-B", str(CLI), "validate", str(bad_id_pack)], capture_output=True, text=True, timeout=60).returncode,
                    0,
                    f"Expected rejection for trophy_id={bad_id!r}",
                )

            # 9. Regression (VERIFY-R11 #7): unknown grade typos ('platnum', '') rejected by validate;
            #    runtime read_local_trophy_pack deduplicates canonical IDs ('01' and 1) cleanly.
            for bad_grade in ("platnum", "", "mythic", 123):
                bg_pack = data / "bad_grade.json"
                bg_pack.write_text(json.dumps({
                    "title": "BadGrade",
                    "items": [{"id": "1", "grade": bad_grade, "name": {"en": "Typo"}}],
                }), encoding="utf-8")
                r_bg = subprocess.run([sys.executable, "-B", str(CLI), "validate", str(bg_pack)], capture_output=True, text=True, timeout=60)
                self.assertNotEqual(r_bg.returncode, 0, f"Expected grade rejection for {bad_grade!r}")
                self.assertIn("unknown grade", r_bg.stderr)

            (tdir / "777002.json").write_text(json.dumps({
                "title": {"en": "Manual Dup"},
                "items": [
                    {"id": "01", "grade": "gold", "name": {"en": "Stage A"}},
                    {"id": 1, "grade": "bronze", "name": {"en": "Stage A dup"}},
                    {"name": {"en": "Implicit idx=2"}},
                ],
            }), encoding="utf-8")
            (tdir / "777002.log").write_text("1\t1700000000\n", encoding="utf-8")
            dedup_pack = lt.read_local_trophy_pack(data, 777002, language="en", include_items=True)
            self.assertIsNotNone(dedup_pack)
            self.assertEqual(dedup_pack["total"], 2)
            self.assertEqual(dedup_pack["unlocked"], 1)
            self.assertEqual([it["id"] for it in dedup_pack["items"]], ["1", "2"])

            # 10. Regression (VERIFY-R12 #3): a nameless/malformed first duplicate must NOT shadow
            #     a subsequent valid entry with the same canonical ID or drop its unlock.
            (tdir / "777010.json").write_text(json.dumps({
                "title": {"en": "Shadow Guard"},
                "items": [
                    {"id": "1"},
                    {"id": "01", "name": "Real Stage One", "grade": "gold"},
                    {"id": "2", "name": "Two", "grade": "Gold"},
                    {"id": "3", "name": "Three", "grade": " silver "},
                ],
            }), encoding="utf-8")
            (tdir / "777010.log").write_text("1\t1700000000\n", encoding="utf-8")
            shadow_pack = lt.read_local_trophy_pack(data, 777010, language="en", include_items=True)
            self.assertIsNotNone(shadow_pack)
            self.assertEqual(shadow_pack["total"], 3)
            self.assertEqual(shadow_pack["unlocked"], 1)
            self.assertEqual([(it["id"], it["name"], it["grade"]) for it in shadow_pack["items"]], [
                ("1", "Real Stage One", "gold"),
                ("2", "Two", "gold"),
                ("3", "Three", "silver"),
            ])


if __name__ == "__main__":
    unittest.main()
