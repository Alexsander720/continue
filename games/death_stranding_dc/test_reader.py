"""Offline unit tests and guarded real-stage goldens for DEATH STRANDING DIRECTOR'S CUT (1850570)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
import urllib.parse

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "plugin/py_modules") not in sys.path:
    sys.path.insert(0, str(ROOT / "plugin/py_modules"))

from ddsaves import death_stranding_dc  # noqa: E402

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.gate.check_cards import check_game  # noqa: E402

LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")
NON_CYRILLIC = ("en", "de", "es", "pt-br", "zh-cn")
CYRILLIC_RE = re.compile(r"[\u0400-\u052f\u2de0-\u2dff\ua640-\ua69f]")
STAGES_DIR = Path(__file__).resolve().parent / "stages"


def make_checkpoint_dat(
    *,
    title: str = 'Order in Progress: [Order No. 14] "Aid Package Delivery: Port Knot City" - 12:34:56',
    subtitle: str = "DEATH STRANDING DIRECTOR'S CUT - Checkpoint",
    detail: str = "Head West!\nDeliver the aid package to Port Knot City.\nCapital Knot City",
    mod_ticks: int = 63790724771000000,
    png_stub: bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
    payload: bytes = b"\xAA\xBB\xCC\xDD" * 16,
) -> bytes:
    enc = lambda s: urllib.parse.quote(s, safe="")
    meta = (
        "[Slot]\n"
        f"Title={enc(title)}\n"
        f"SubTitle={enc(subtitle)}\n"
        f"Detail={enc(detail)}\n"
        f"ModificationTime={mod_ticks}\n"
    ).encode("utf-8")

    def pad8(n: int) -> bytes:
        b = str(n).encode("ascii")
        assert len(b) <= 8
        return b + b"\x00" * (8 - len(b))

    return pad8(len(meta)) + pad8(len(png_stub)) + pad8(len(payload)) + meta + png_stub + payload


class DeathStrandingDCSyntheticTests(unittest.TestCase):
    def test_objective_provenance_tracks_verified_detail(self):
        cases = [
            ("Head West!\nDeliver the aid package.\nCapital Knot City", "Deliver the aid package."),
            ("Head West!\n\nCapital Knot City", "Head West!"),
            ("\n\nCapital Knot City", None),
            ("", None),
        ]
        with tempfile.TemporaryDirectory() as td:
            slot = Path(td) / "checkpoint.dat"
            for detail, expected in cases:
                slot.write_bytes(make_checkpoint_dat(detail=detail))
                for code in LANGUAGES:
                    with self.subTest(detail=detail, language=code):
                        card = death_stranding_dc.read(slot, language=code)
                        self.assertEqual(card["objective"], expected)
                        if expected:
                            source = "objective" if "objective" in card["proven"] else card["fact_sources"].get("objective")
                            self.assertIn(source, card["proven"])
                            self.assertNotIn(source, card["unproven"])
                            self.assertNotIn("objective", card["unproven"])
                        else:
                            self.assertNotIn("objective", card["proven"])
                            self.assertIn("objective", card["unproven"])

    def test_objectives_pass_strict_cards_gate(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            game = root / "games/death_stranding_dc"
            package = root / "plugin/py_modules/ddsaves"
            (package / "data").mkdir(parents=True)
            game.mkdir(parents=True)
            source = ROOT / "plugin/py_modules/ddsaves"
            for name in ("__init__.py", "_common.py", "_engines.py", "death_stranding_dc.py", "data/_labels.json", "data/death_stranding_dc.json"):
                shutil.copy2(source / name, package / name)
            shutil.copy2(ROOT / "games/death_stranding_dc/reader.py", game / "reader.py")
            stages = []
            for index in (1, 2):
                relative = f"stages/stage_{index}/checkpoint.dat"
                slot = game / relative
                slot.parent.mkdir(parents=True)
                status = "Order in Progress" if index == 1 else "Order Completed"
                slot_type = "Checkpoint" if index == 1 else "Manual Save"
                place = "Capital Knot City" if index == 1 else "Port Knot City"
                slot.write_bytes(make_checkpoint_dat(
                    title=f'{status}: No. {index} "Delivery {index}" - 0{index}:00:00',
                    subtitle=f"DEATH STRANDING DIRECTOR'S CUT - {slot_type}",
                    detail=f"Head West {index}!\nDeliver package {index}.\n{place}",
                    mod_ticks=63790724771000000 + index,
                ))
                stages.append({"path": relative})
            (game / "stages.json").write_text(json.dumps({
                "stages": stages,
                "verbatim_save_text": "ds_dc_slot",
            }), encoding="utf-8")
            errors, notes = check_game(root, "death_stranding_dc", timeout=15)
            self.assertEqual(errors, [], "\n".join(errors + notes))

    def test_parses_english_checkpoint_and_all_7_languages_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            slot = Path(td) / "100001" / "quicksave3" / "checkpoint.dat"
            slot.parent.mkdir(parents=True)
            raw = make_checkpoint_dat()
            slot.write_bytes(raw)
            before_mtime = slot.stat().st_mtime_ns

            for code in LANGUAGES:
                card = death_stranding_dc.read(Path(td), language=code)
                self.assertEqual(card["place"], "Capital Knot City")
                self.assertEqual(card["objective"], "Deliver the aid package to Port Knot City.")
                self.assertEqual(card["chapter"], "Aid Package Delivery: Port Knot City")
                self.assertEqual(card["progress"]["order_id"], 14)
                self.assertEqual(card["progress"]["order_name"], "Aid Package Delivery: Port Knot City")
                self.assertEqual(card["progress"]["order_status"], "active")
                self.assertEqual(card["progress"]["save_slot_type"], "checkpoint")
                self.assertEqual(card["progress"]["playtime_seconds"], 12 * 3600 + 34 * 60 + 56)
                self.assertEqual([f["id"] for f in card["facts"]], ["order_id", "order_status", "playtime_seconds"])
                for f in card["facts"]:
                    self.assertTrue(f["label"].strip())
                    self.assertTrue(str(f["value"]).strip())
                    if code in NON_CYRILLIC:
                        self.assertIsNone(CYRILLIC_RE.search(f["label"]), (code, f["label"]))
                        self.assertIsNone(CYRILLIC_RE.search(str(f["value"])), (code, f["value"]))

            self.assertEqual(slot.read_bytes(), raw)
            self.assertEqual(slot.stat().st_mtime_ns, before_mtime)

    def test_multilingual_save_headers_and_nested_quotes(self):
        samples = [
            (
                "quicksave0",
                "Выполняемый заказ: No. 1 «Доставка «умных» лекарств» - 00:02:22",
                "DEATH STRANDING DIRECTOR'S CUT - Контрольная точка",
                1,
                "Доставка «умных» лекарств",
                "active",
                "checkpoint",
                142,
            ),
            (
                "autosave1",
                "Auftrag abgeschlossen: Nr. 7 „Lieferung von Metall“ - 04:10:05",
                "DEATH STRANDING DIRECTOR'S CUT - Automatisches Speichern",
                7,
                "Lieferung von Metall",
                "completed",
                "autosave",
                15005,
            ),
            (
                "manualsave2",
                "Encargo completado: N° 9 «Entrega urgente» - 08:00:00",
                "DEATH STRANDING DIRECTOR'S CUT - Guardado manual",
                9,
                "Entrega urgente",
                "completed",
                "manual",
                28800,
            ),
            (
                "slot_zh",
                "进行中的订单：第12号「紧急医疗配送」 - 02:15:30",
                "DEATH STRANDING DIRECTOR'S CUT - 手动保存",
                12,
                "紧急医疗配送",
                "active",
                "manual",
                8130,
            ),
        ]
        with tempfile.TemporaryDirectory() as td:
            for folder_name, title, subtitle, exp_id, exp_name, exp_status, exp_slot, exp_sec in samples:
                with self.subTest(folder=folder_name):
                    f = Path(td) / folder_name / "checkpoint.dat"
                    f.parent.mkdir(parents=True)
                    f.write_bytes(make_checkpoint_dat(title=title, subtitle=subtitle))
                    card = death_stranding_dc.read(f, language="en")
                    self.assertEqual(card["progress"]["order_id"], exp_id)
                    self.assertEqual(card["progress"]["order_name"], exp_name)
                    self.assertEqual(card["progress"]["order_status"], exp_status)
                    self.assertEqual(card["progress"]["save_slot_type"], exp_slot)
                    self.assertEqual(card["progress"]["playtime_seconds"], exp_sec)

    def test_selects_newest_slot_by_modification_time(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "acct"
            older = root / "autosave0" / "checkpoint.dat"
            newer = root / "manualsave1" / "checkpoint.dat"
            older.parent.mkdir(parents=True)
            newer.parent.mkdir(parents=True)
            older.write_bytes(make_checkpoint_dat(
                title='Order in Progress: No. 3 "Old Order" - 01:00:00',
                subtitle="DEATH STRANDING DIRECTOR'S CUT - Autosave",
                mod_ticks=63784600000000000,
            ))
            newer.write_bytes(make_checkpoint_dat(
                title='Order Completed: No. 8 "New Order" - 05:30:00',
                subtitle="DEATH STRANDING DIRECTOR'S CUT - Manual Save",
                mod_ticks=63790800000000000,
            ))
            card = death_stranding_dc.read(Path(td), language="en")
            self.assertEqual(card["progress"]["order_id"], 8)
            self.assertEqual(card["progress"]["order_status"], "completed")
            self.assertEqual(card["progress"]["save_slot_type"], "manual")

    def test_adversarial_inputs_fail_closed_without_path_leaks(self):
        with tempfile.TemporaryDirectory(prefix="DSDC_SENTINEL_") as td:
            base = Path(td)
            sentinel = base.name
            bad_cases = [
                b"",
                b"bad header" * 10,
                b"10\x00\x00\x00\x00\x00\x0010\x00\x00\x00\x00\x00\x0010\x00\x00\x00\x00\x00\x00" + b"X" * 20,  # size mismatch
                make_checkpoint_dat(png_stub=b"NOT_A_PNG_123456"),  # invalid PNG magic
                make_checkpoint_dat(title="No numbers here"),
                b"20\x00\x00\x00\x00\x00\x008\x00\x00\x00\x00\x00\x00\x000\x00\x00\x00\x00\x00\x00\x00" + b"[Broken\n===\n\x00" + b"X" * 7 + b"\x89PNG\r\n\x1a\n",
            ]
            for idx, blob in enumerate(bad_cases):
                p = base / f"bad_{idx}.dat"
                p.write_bytes(blob)
                card = death_stranding_dc.read(p)
                self.assertEqual(card["facts"], [], idx)
                self.assertIsNone(card.get("source_path"))
                self.assertNotIn(sentinel, str(card.get("reason") or ""))

            # Embedded NUL byte in path
            nul_card = death_stranding_dc.read(str(base) + os.sep + "bad\x00checkpoint.dat")
            self.assertEqual(nul_card["facts"], [])
            self.assertNotIn(sentinel, str(nul_card.get("reason") or ""))

            # Oversize file rejected without opening
            big = base / "oversize.dat"
            with big.open("wb") as fh:
                fh.truncate(death_stranding_dc.MAX_BYTES + 1)
            self.assertEqual(death_stranding_dc.read(big)["facts"], [])


@unittest.skipUnless((STAGES_DIR / "stage_06").is_dir(), "local proof stages not checked in")
class DeathStrandingDCGoldenStagesTests(unittest.TestCase):
    def test_six_chronological_real_stages_progression(self):
        expected = [
            ("stage_01", 2, "active", "checkpoint", 3348, "Столичный узел"),
            ("stage_02", 3, "active", "manual", 14003, "Столичный узел"),
            ("stage_03", 3, "completed", "checkpoint", 16836, "Столичный узел"),
            ("stage_04", 3, "completed", "autosave", 23514, "Столичный узел"),
            ("stage_05", 4, "completed", "checkpoint", 37079, "Пункт к западу от Столичного узла"),
            ("stage_06", 5, "active", "checkpoint", 37796, "Пункт к западу от Столичного узла"),
        ]
        prev_time = -1
        prev_order = -1
        for st, order_id, status, slot_type, sec, place in expected:
            card = death_stranding_dc.read(STAGES_DIR / st, language="en")
            self.assertEqual(card["progress"]["order_id"], order_id, st)
            self.assertEqual(card["progress"]["order_status"], status, st)
            self.assertEqual(card["progress"]["save_slot_type"], slot_type, st)
            self.assertEqual(card["progress"]["playtime_seconds"], sec, st)
            self.assertEqual(card["place"], place, st)
            if card["objective"]:
                self.assertIn("objective", card["proven"], st)
                self.assertNotIn("objective", card["unproven"], st)
            else:
                self.assertIn("objective", card["unproven"], st)
            self.assertGreater(sec, prev_time)
            self.assertGreaterEqual(order_id, prev_order)
            prev_time = sec
            prev_order = order_id


if __name__ == "__main__":
    unittest.main()
