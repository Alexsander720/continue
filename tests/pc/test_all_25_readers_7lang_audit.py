"""Comprehensive 7-language audit for all 33 public readers and _labels.json.

Verifies:
  1. _labels.json has 100% 7-language key parity; en/de/es/pt-br/zh-cn are
     Cyrillic-free; every value is non-empty.
  2. cult_of_the_lamb.json labels table has the same guarantees.
  3. All 33 public reader modules (.py files in ddsaves/ not starting with _)
     can be imported.
  4. Each reader's read() returns a dict with the standard keys when called
     with a nonexistent path (no crash, no exception leaking as an error).
  5. Fact labels produced by read() contain no Cyrillic for non-RU/UK
     languages, tested using cult_of_the_lamb with mocked valid metadata and
     god_of_war_ragnarok panel_row / favor_row helpers directly.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import math
import os
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "plugin" / "py_modules"
sys.path[:0] = [str(MODULES)]

LANGUAGES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")
NON_CYRILLIC = ("en", "de", "es", "pt-br", "zh-cn")
CYRILLIC = re.compile(r"[Ѐ-ԯⷠ-ⷿꙀ-ꚟ]")

LABELS_PATH = MODULES / "ddsaves" / "data" / "_labels.json"
COTL_TABLE_PATH = MODULES / "ddsaves" / "data" / "cult_of_the_lamb.json"

PUBLIC_READERS = sorted(
    p.stem for p in (MODULES / "ddsaves").glob("*.py")
    if not p.name.startswith("_") and p.stem not in ("gvas",)
)

STANDARD_KEYS = {"place", "objective", "chapter", "progress", "facts",
                 "unproven", "observed_at"}


def _all_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            if k not in ("source_path", "reason"):
                yield from _all_strings(v)
    elif isinstance(value, list):
        for item in value:
            yield from _all_strings(item)


class LabelsParity(unittest.TestCase):
    def test_hades_and_stardew_official_table_parity(self):
        for slug, sections in [('hades', ('locations', 'labels')),
                               ('stardew_valley', ('seasons', 'labels'))]:
            data = json.loads((MODULES / 'ddsaves/data' / (slug+'.json')).read_text(encoding='utf-8'))
            self.assertEqual(data['_source']['fallbacks'], {'uk': 'en'})
            for section in sections:
                for key, values in data[section].items():
                    self.assertEqual(set(values), set(LANGUAGES), (slug, section, key))
                    self.assertEqual(values['uk'], values['en'])
                    for code in LANGUAGES:
                        self.assertTrue(values[code].strip())
                    for code in NON_CYRILLIC:
                        self.assertIsNone(CYRILLIC.search(values[code]), (slug, section, key, code))

    def _load_labels(self):
        return json.loads(LABELS_PATH.read_text(encoding="utf-8"))

    def test_labels_json_all_seven_keys_present(self):
        data = self._load_labels()
        for section in ("labels", "ui"):
            for key, mapping in data[section].items():
                self.assertEqual(
                    set(mapping.keys()), set(LANGUAGES),
                    f"_labels.json {section}.{key} missing languages: "
                    f"{set(LANGUAGES) - set(mapping.keys())}"
                )

    def test_labels_json_no_empty_values(self):
        data = self._load_labels()
        for section in ("labels", "ui"):
            for key, mapping in data[section].items():
                for lang in LANGUAGES:
                    text = mapping.get(lang, "")
                    self.assertTrue(
                        isinstance(text, str) and text.strip(),
                        f"_labels.json {section}.{key}.{lang} is empty"
                    )

    def test_labels_json_no_cyrillic_in_non_cyr_languages(self):
        data = self._load_labels()
        for section in ("labels", "ui"):
            for key, mapping in data[section].items():
                for lang in NON_CYRILLIC:
                    text = mapping.get(lang, "")
                    self.assertIsNone(
                        CYRILLIC.search(text),
                        f"_labels.json {section}.{key}.{lang} contains Cyrillic: {text!r}"
                    )

    def test_cult_of_the_lamb_table_labels_all_seven_languages(self):
        data = json.loads(COTL_TABLE_PATH.read_text(encoding="utf-8"))
        labels = data["labels"]
        for key, mapping in labels.items():
            self.assertEqual(
                set(mapping.keys()), set(LANGUAGES),
                f"cult_of_the_lamb.json labels.{key} missing: "
                f"{set(LANGUAGES) - set(mapping.keys())}"
            )
            for lang in LANGUAGES:
                text = mapping.get(lang, "")
                self.assertTrue(
                    isinstance(text, str) and text.strip(),
                    f"cult_of_the_lamb.json labels.{key}.{lang} is empty"
                )
            for lang in NON_CYRILLIC:
                text = mapping.get(lang, "")
                self.assertIsNone(
                    CYRILLIC.search(text),
                    f"cult_of_the_lamb.json labels.{key}.{lang} Cyrillic: {text!r}"
                )


    def test_celeste_table_seven_language_parity_and_fallback(self):
        data = json.loads((MODULES / 'ddsaves/data/celeste.json').read_text(encoding='utf-8'))
        self.assertEqual(data['_source']['fallbacks'], {'uk': 'en'})
        self.assertEqual(set(data['areas']), {str(i) for i in range(11)})
        self.assertEqual(set(data['modes']), {'BSide', 'CSide'})
        for section in ('areas', 'modes', 'labels'):
            for key, values in data[section].items():
                self.assertEqual(set(values), set(LANGUAGES), (section, key))
                for code in LANGUAGES:
                    self.assertTrue(values[code].strip())
                for code in NON_CYRILLIC:
                    self.assertIsNone(CYRILLIC.search(values[code]), (section, key, code))
                if key != 'play_seconds':
                    self.assertEqual(values['uk'], values['en'])

    def test_new_readers_produce_localized_non_cyrillic_labels(self):
        from ddsaves import balatro, celeste, cyberpunk2077, dead_cells, death_stranding_dc, ghost_of_tsushima, hades2
        import base64
        import struct
        _got_body = (
            b'\x00' * 512
            + b'\x04\x00\x00\x00\x07\x00\x00\x00Izuhara\x00\x08\x00\x00\x00Toyotama\x00\x09\x00\x00\x00Kamiagata\x00\x03\x00\x00\x00Iki\x00'
            + b'\x00' * 256
            + b''.join(b'\t\x00\x00\x00ArmorAcc' + str(i).encode() + b'\x03\x00\x00\x00Nil\x01' for i in range(1, 7))
            + b'\x0b\x00\x00\x00SwordKatana\xff\xff\xff\xff\xff\xff\xff\xff\x04\x00\x00\x00\x03\x00\x00\x00Nil\x00\x00'
            + b'\x08\x00\x00\x00Supplies\x01\x00\x00\x00d\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xff\xff\xff\xff'
            + b'\x07\x00\x00\x00Flowers\x01\x00\x00\x00\x0c\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xff\xff\xff\xff'
        )
        _got_sample = struct.pack('<II', 334, 8 + len(_got_body)) + _got_body
        fixtures = [
            (dead_cells, 'user_0.dat', base64.b64decode('3q3OEQEwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMjAxOC0wOC0wNk8AAAB4nFvCwMDA4hERzMgaWpxaxMDQ+PXaFi4QM7gksaSYgTEseWoZQ17DC2YGBkYW9tLi1CLPFKGk/OLioNK8VMfkksyyxJLUFC6QBFgHCyMjG0J/w0uQPlbWotK8Yp7k1JycYtfEorzUFO70/JwUCJMPJOecn1uQk1qSmsLKCAIN7deEGBiY2Bv2MzAwNBheYUAADiQ2AOtWNJE='), 3),
            (celeste, '0.celeste', b'<SaveData><TotalStrawberries>7</TotalStrawberries><TotalDeaths>407</TotalDeaths><Time>70622590000</Time><LastArea ID="3" Mode="Normal"/></SaveData>', 2),
            (cyberpunk2077, 'metadata.9.json', b'{"Data":{"metadata":{"level":20,"streetCred":35,"finishedQuests":"a b c","playTime":73030}}}', 3),
            (balatro, 'profile.jkr', b'return {career_stats={c_wins=5,c_rounds=120},high_scores={furthest_ante={amt=10}}}', 3),
            (ghost_of_tsushima, 'auto.sav', _got_sample, 4),
            (hades2, 'Profile1.sav', b'SGB1\x00\x00\x00\x00\x12\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00\r\x00\x00\x00Location_Home\x0f\x00\x00\x00\x00\x00\x00\x00\x02\x00\x00\x00\x1a\x00\x00\x00)\x07\x00\x00\x00\x00\x01\x00\x00\x00\t\x00\x00\x00WeaponAxe', 5),
            (death_stranding_dc, 'checkpoint.dat', b'209\x00\x00\x00\x00\x0024\x00\x00\x00\x00\x00\x0016\x00\x00\x00\x00\x00\x00[Slot]\nTitle=Order%20in%20Progress%3A%20No.%205%20%22Rare%20Metals%22%20-%2010%3A29%3A56\nSubTitle=DEATH%20STRANDING%20DIRECTOR%27S%20CUT%20-%20Checkpoint\nDetail=Head%20West!\nModificationTime=63790724771000000\n\x89PNG\r\n\x1a\n' + b'\x00' * 32, 3),
        ]
        with tempfile.TemporaryDirectory() as temporary:
            for module, filename, payload, count in fixtures:
                path = Path(temporary) / filename
                path.write_bytes(payload)
                for code in LANGUAGES:
                    card = module.read(path, language=code)
                    self.assertEqual(len(card['facts']), count)
                    for fact in card['facts']:
                        self.assertTrue(fact['label'].strip())
                        if code in NON_CYRILLIC:
                            self.assertIsNone(CYRILLIC.search(fact['label']))


class ReadersImport(unittest.TestCase):
    def test_all_public_readers_importable(self):
        self.assertGreaterEqual(len(PUBLIC_READERS), 38, PUBLIC_READERS)
        for name in PUBLIC_READERS:
            with self.subTest(reader=name):
                mod = importlib.import_module(f"ddsaves.{name}")
                self.assertTrue(hasattr(mod, "read"),
                                f"ddsaves.{name} has no read() function")


class ReadersEmptyStructure(unittest.TestCase):
    def _check_empty_result(self, name, result):
        self.assertIsInstance(result, dict,
                              f"{name}.read() returned {type(result).__name__}, not dict")
        missing = STANDARD_KEYS - set(result.keys())
        self.assertFalse(missing, f"{name}.read() missing keys: {missing}")
        self.assertIsInstance(result["facts"], list,
                              f"{name}.read() facts is not a list")
        self.assertIsInstance(result["unproven"], list,
                              f"{name}.read() unproven is not a list")
        self.assertIsInstance(result["progress"], dict,
                              f"{name}.read() progress is not a dict")

    def test_all_30_readers_return_valid_empty_structure(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            nonexistent = Path(tmpdir) / "nonexistent_save_file.sav"
            for name in PUBLIC_READERS:
                with self.subTest(reader=name):
                    mod = importlib.import_module(f"ddsaves.{name}")
                    try:
                        result = mod.read(str(nonexistent))
                    except Exception as exc:
                        self.fail(f"{name}.read(nonexistent) raised {type(exc).__name__}: {exc}")
                    self._check_empty_result(name, result)


class CultOfTheLambLabels(unittest.TestCase):
    def _make_mp_payload(self, day, followers, play_seconds):
        """Build a minimal valid MessagePack list payload matching cult_of_the_lamb._FIELDS."""
        from ddsaves.cult_of_the_lamb import _FIELDS
        # _FIELDS: day=(4,"Day"), followers=(1,"FollowerCount"), play_seconds=(6,"PlayTime")
        # List of 7 entries minimum; indices 4=day, 1=followers, 6=play_seconds
        items = [0] * 7
        items[4] = day
        items[1] = followers
        items[6] = int(play_seconds)

        def pack_int(v):
            if 0 <= v <= 0x7f:
                return bytes([v])
            if 0 <= v <= 0xff:
                return b"\xcc" + bytes([v])
            return b"\xcd" + struct.pack(">H", v)

        payload = bytes([0x90 | len(items)])
        for item in items:
            payload += pack_int(item)
        return payload

    def test_cult_of_the_lamb_no_cyrillic_in_non_cyr_languages(self):
        from ddsaves import cult_of_the_lamb
        payload = self._make_mp_payload(day=42, followers=20, play_seconds=3661)
        with tempfile.TemporaryDirectory() as tmpdir:
            meta = Path(tmpdir) / "meta_0.mp"
            meta.write_bytes(payload)
            for lang in LANGUAGES:
                with self.subTest(language=lang), \
                     patch.dict(os.environ, {"CONTINUE_LANG": lang}), \
                     patch.object(cult_of_the_lamb, "find", return_value=meta):
                    result = cult_of_the_lamb.read(str(tmpdir))
                    self.assertIsInstance(result, dict)
                    self.assertTrue(result.get("facts"), f"No facts for lang={lang}")
                    for fact in result["facts"]:
                        label = fact.get("label", "")
                        if lang in NON_CYRILLIC:
                            self.assertIsNone(
                                CYRILLIC.search(label),
                                f"Cyrillic in cult_of_the_lamb label for {lang}: {label!r}"
                            )

    def test_cult_of_the_lamb_uk_labels_follow_documented_en_fallback(self):
        data = json.loads(COTL_TABLE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(data["_source"]["fallbacks"], {"uk": "en"})
        for key, mapping in data["labels"].items():
            self.assertEqual(
                mapping.get("uk"),
                mapping.get("en"),
                f"cult_of_the_lamb.json labels.{key}.uk must match documented en fallback",
            )


class GodOfWarRagnarokFallback(unittest.TestCase):
    def test_every_counter_has_its_own_name_in_all_languages(self):
        from ddsaves._common import LANGUAGES, table
        from ddsaves.god_of_war_ragnarok import panel_row, FAVOR_ROW
        doc = table("god_of_war_ragnarok")
        self.assertEqual(set(doc["names"]), {*FAVOR_ROW, "nornir", "chests", "apples", "horns"})
        for leaf in (doc["heading"], *doc["names"].values()):
            self.assertEqual({key for key in leaf if key != "_i18n"}, set(LANGUAGES))
        for lang in LANGUAGES:
            with self.subTest(language=lang):
                row = panel_row({"stags": {"done": 4, "total": 4}}, {"chests": 1, "apples": 1, "horns": 0}, lang)
                self.assertEqual([group["label"] for group in row["groups"]], [doc["names"]["nornir"][lang], doc["heading"][lang]])
                names = [person["name"] for group in row["groups"] for person in group["people"]]
                self.assertEqual(len(names), len(set(names)), names)
                if lang != "en":
                    self.assertFalse({names["en"] for names in doc["names"].values()} & set(names), "an English name is left")

    def test_favor_row_no_cyrillic_for_western_languages(self):
        from ddsaves.god_of_war_ragnarok import favor_row, JOURNAL_COUNTERS
        fake_journal = {key: {"done": 5, "total": total}
                        for key, (_, total) in JOURNAL_COUNTERS.items()}
        for lang in NON_CYRILLIC:
            with self.subTest(language=lang):
                row = favor_row(fake_journal, lang=lang)
                self.assertIsNotNone(row)
                label = row.get("label", "")
                self.assertIsNone(CYRILLIC.search(label),
                                  f"Cyrillic in favor_row label for {lang}: {label!r}")
                for person in row.get("people", []):
                    name = person.get("name", "")
                    self.assertIsNone(CYRILLIC.search(name),
                                      f"Cyrillic in favor_row person name for {lang}: {name!r}")

    def test_panel_row_no_cyrillic_for_western_languages(self):
        from ddsaves.god_of_war_ragnarok import panel_row, JOURNAL_COUNTERS
        fake_journal = {key: {"done": 3, "total": total}
                        for key, (_, total) in JOURNAL_COUNTERS.items()}
        fake_nornir = {"chests": 10, "apples": 7, "horns": 3}
        for lang in NON_CYRILLIC:
            with self.subTest(language=lang):
                row = panel_row(fake_journal, fake_nornir, lang=lang)
                self.assertIsNotNone(row)
                for group in row.get("groups", []):
                    label = group.get("label", "")
                    self.assertIsNone(CYRILLIC.search(label),
                                      f"Cyrillic in panel_row group label for {lang}: {label!r}")
                    for person in group.get("people", []):
                        name = person.get("name", "")
                        self.assertIsNone(CYRILLIC.search(name),
                                          f"Cyrillic in panel_row person name for {lang}: {name!r}")


class FactLabelsNoLeaks(unittest.TestCase):
    def test_all_legacy_labels_resolve_without_cyrillic_for_non_cyr(self):
        from ddsaves._common import labels, select
        data = labels()
        legacy = data["legacy"]
        label_table = data["labels"]
        for ru_text, key in legacy.items():
            mapped = label_table.get(key)
            if mapped is None:
                continue
            for lang in NON_CYRILLIC:
                with self.subTest(key=key, lang=lang), \
                     patch.dict(os.environ, {"CONTINUE_LANG": lang}):
                    text = select(mapped)
                    self.assertIsNotNone(text, f"select({key!r}) returned None for {lang}")
                    self.assertIsNone(
                        CYRILLIC.search(text),
                        f"Cyrillic leaked via legacy[{ru_text!r}]={key!r} for {lang}: {text!r}"
                    )


if __name__ == "__main__":
    unittest.main()
