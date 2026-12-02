"""Automated tests for the Continue? interactive site demo.

Runs entirely offline in CI — no external network calls, no browser required.
Verifies data.js content via text/regex and app.js via static analysis.
Node.js syntax check requires ``node`` on PATH; tests skip gracefully if absent.
"""
from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


# ---------------------------------------------------------------------------
# Cult of the Lamb (AppID 1313140)
# ---------------------------------------------------------------------------

class CultOfTheLambPresenceTests(unittest.TestCase):
    """Verify Cult of the Lamb (1313140) is in CATALOG and GAMES with en/ru/uk support."""

    def setUp(self):
        self._data = (SITE / "data.js").read_text(encoding="utf-8")

    def test_catalog_has_1313140(self):
        catalog_idx = self._data.find("const CATALOG = [")
        self.assertGreater(catalog_idx, 0, "CATALOG not found in data.js")
        catalog_end = self._data.find("];", catalog_idx)
        catalog = self._data[catalog_idx:catalog_end]
        self.assertIn('"1313140"', catalog,
                      "CATALOG must contain Cult of the Lamb (AppID 1313140)")

    def test_catalog_cult_status_proven(self):
        catalog_idx = self._data.find("const CATALOG = [")
        catalog_end = self._data.find("];", catalog_idx)
        catalog = self._data[catalog_idx:catalog_end]
        idx = catalog.find('"1313140"')
        self.assertGreater(idx, 0, "1313140 not found in CATALOG")
        entry = catalog[idx:idx + 200]
        self.assertIn('"proven"', entry,
                      "Cult of the Lamb CATALOG entry must have status 'proven'")

    def test_games_array_has_1313140(self):
        games_idx = self._data.find("const GAMES = [")
        self.assertGreater(games_idx, 0, "GAMES not found in data.js")
        games_end = self._data.find("];", games_idx)
        games = self._data[games_idx:games_end]
        self.assertIn('"id": "1313140"', games,
                      "GAMES array must contain Cult of the Lamb (AppID 1313140)")

    def test_games_cult_has_en_kicker(self):
        idx = self._data.find('"id": "1313140"')
        self.assertGreater(idx, 0, "1313140 entry not found in data.js")
        entry = self._data[idx:idx + 600]
        self.assertIn('"kicker"', entry, "Cult of the Lamb must have 'kicker' field")
        self.assertIn('"en"', entry, "Cult of the Lamb must have 'en' locale")

    def test_games_cult_has_ru_kicker(self):
        idx = self._data.find('"id": "1313140"')
        entry = self._data[idx:idx + 600]
        self.assertIn('"ru"', entry, "Cult of the Lamb must have 'ru' locale")

    def test_games_cult_has_uk_kicker(self):
        idx = self._data.find('"id": "1313140"')
        entry = self._data[idx:idx + 600]
        self.assertIn('"uk"', entry, "Cult of the Lamb must have 'uk' locale")


# ---------------------------------------------------------------------------
# Universal Card (universal_demo) — presence and i18n
# ---------------------------------------------------------------------------

class UniversalCardPresenceTests(unittest.TestCase):
    """Verify 'Any Steam Game (Universal Card)' entry exists across en/ru/uk."""

    def setUp(self):
        data = (SITE / "data.js").read_text(encoding="utf-8")
        idx = data.find('"id": "universal_demo"')
        self.assertGreater(idx, 0, "universal_demo entry not found in data.js")
        # Grab the entry block (up to 1500 chars is enough for the full entry)
        self._entry = data[idx:idx + 1500]

    def test_universal_demo_flag_true(self):
        self.assertIn('"universal_demo": true', self._entry,
                      "universal_demo flag must be true")

    def test_en_name_any_steam_game(self):
        self.assertIn("Any Steam Game (Universal Card)", self._entry,
                      "Universal Card English name must be 'Any Steam Game (Universal Card)'")

    def test_uk_name_present(self):
        self.assertIn("картка", self._entry,
                      "Universal Card must have Ukrainian name (contains 'картка')")

    def test_ru_name_present(self):
        # Russian name: "Любая игра Steam (Унив. карточка)"
        self.assertIn("Любая игра Steam", self._entry,
                      "Universal Card must have Russian name 'Любая игра Steam'")

    def test_en_note_field_present(self):
        self.assertIn('"note"', self._entry,
                      "Universal Card en entry must have a 'note' field for Resume Note demo")

    def test_en_controls_field_present(self):
        self.assertIn('"controls"', self._entry,
                      "Universal Card en entry must have a 'controls' field for Controls Reminder demo")

    def test_en_kicker_where_you_left_off(self):
        self.assertIn("Where you left off", self._entry,
                      "Universal Card EN kicker must be 'Where you left off'")

    def test_ru_kicker_present(self):
        # Russian kicker is "Где остановился"
        self.assertIn("Где остановился", self._entry,
                      "Universal Card must have Russian kicker 'Где остановился'")

    def test_uk_kicker_present(self):
        self.assertIn("Де зупинився", self._entry,
                      "Universal Card must have Ukrainian kicker 'Де зупинився'")


# ---------------------------------------------------------------------------
# XSS Safety: Resume Note + Controls fields use textContent, not innerHTML
# ---------------------------------------------------------------------------

class UniversalCardXssSafetyTests(unittest.TestCase):
    """Structural verification that editable fields never use innerHTML.

    Because ``val.textContent = payload`` creates a text node, payloads like
    ``<img src=x onerror=alert(1)>`` and ``<script>alert(1)</script>``
    are displayed as literal characters — no HTML is parsed, no event handler fires.
    """

    def setUp(self):
        self._appjs = (SITE / "app.js").read_text(encoding="utf-8")
        idx = self._appjs.find("makeEditRow")
        self.assertGreater(idx, 0, "makeEditRow not found in app.js")
        # Capture the full makeEditRow definition + call sites (~2 KB)
        self._fn = self._appjs[idx:idx + 2000]

    def test_value_assigned_via_textContent(self):
        """Editable value element must be set via textContent, never innerHTML."""
        self.assertIn(
            "val.textContent = initialText",
            self._fn,
            "makeEditRow must assign initialText via textContent (XSS-safe)",
        )

    def test_no_innerHTML_on_val_with_user_data(self):
        """val.innerHTML = initialText must not appear anywhere."""
        dangerous = re.findall(r'val\.innerHTML\s*=\s*initialText', self._fn)
        self.assertFalse(
            dangerous,
            f"val.innerHTML must NOT be used with user data: {dangerous}",
        )

    def test_label_assigned_via_textContent(self):
        """Label element must also use textContent."""
        self.assertIn(
            "lbl.textContent = T(labelKey)",
            self._fn,
            "makeEditRow label must use textContent",
        )

    def test_script_payload_cannot_reach_innerHTML(self):
        """<script> payload structural guarantee: textContent is a text node, never parsed as HTML."""
        # The guarantee is the textContent assignment.
        # If a future change switches to innerHTML, this test catches it.
        idx_tc = self._appjs.find("val.textContent = initialText")
        self.assertGreater(idx_tc, 0, "textContent assignment not found")
        # Verify no val.innerHTML appears in a 500-char window around the assignment
        window = self._appjs[max(0, idx_tc - 300):idx_tc + 300]
        self.assertNotIn("val.innerHTML", window,
                         "val.innerHTML must not appear near val.textContent = initialText")

    def test_img_onerror_payload_cannot_reach_innerHTML(self):
        """<img src=x onerror=alert(1)> structural guarantee: same textContent invariant."""
        # Same invariant as above — both payloads are covered by one code path
        self.assertIn("val.textContent = initialText", self._appjs,
                      "textContent is the invariant that makes all XSS payloads literal")

    def test_note_default_value_has_no_html(self):
        """The default 'note' value in data.js must be a plain string, not HTML."""
        data = (SITE / "data.js").read_text(encoding="utf-8")
        idx = data.find('"id": "universal_demo"')
        entry = data[idx:idx + 1500]
        note_match = re.search(r'"note"\s*:\s*"([^"]*)"', entry)
        if note_match:
            value = note_match.group(1)
            self.assertNotIn("<script", value.lower(),
                             "Note default value must not contain script tags")
            self.assertNotIn("onerror", value.lower(),
                             "Note default value must not contain onerror")
            self.assertNotIn("javascript:", value.lower(),
                             "Note default value must not contain javascript: URI")


# ---------------------------------------------------------------------------
# SECURITY.md link presence
# ---------------------------------------------------------------------------

class SecurityMdPresenceTests(unittest.TestCase):
    """Verify SECURITY.md link is in site/index.html and site/data.js for en/ru/uk."""

    def setUp(self):
        self._html = (SITE / "index.html").read_text(encoding="utf-8")
        self._data = (SITE / "data.js").read_text(encoding="utf-8")

    def test_security_md_in_html(self):
        self.assertIn("SECURITY.md", self._html,
                      "index.html must reference SECURITY.md")

    def test_security_md_href_in_html(self):
        links = re.findall(r'href="[^"]*SECURITY\.md[^"]*"', self._html)
        self.assertTrue(links,
                        "index.html must have an href linking to SECURITY.md")

    def test_foot_security_key_in_data_js(self):
        self.assertIn('"foot.security"', self._data,
                      "data.js must have the 'foot.security' i18n key")

    def test_foot_security_in_all_three_langs(self):
        count = self._data.count('"foot.security"')
        self.assertGreaterEqual(
            count, 3,
            f"'foot.security' must appear in en, ru, uk STR (found {count})",
        )

    def test_foot_security_values_nonempty(self):
        values = re.findall(r'"foot\.security"\s*:\s*"([^"]+)"', self._data)
        self.assertGreaterEqual(len(values), 3,
                                f"foot.security must have values in en/ru/uk (found {values})")
        for v in values:
            self.assertTrue(v.strip(), f"foot.security has an empty value: {repr(v)}")

    def test_udemo_note_label_in_en_ru_uk(self):
        """Resume Note label must be translated in all three site languages."""
        count = self._data.count('"udemo.note.label"')
        self.assertGreaterEqual(count, 3,
                                f"udemo.note.label must appear in en/ru/uk STR (found {count})")

    def test_udemo_ctrl_label_in_en_ru_uk(self):
        """Controls Reminder label must be translated in all three site languages."""
        count = self._data.count('"udemo.ctrl.label"')
        self.assertGreaterEqual(count, 3,
                                f"udemo.ctrl.label must appear in en/ru/uk STR (found {count})")


# ---------------------------------------------------------------------------
# node --check syntax validation
# ---------------------------------------------------------------------------

class NodeSyntaxCheckTests(unittest.TestCase):
    """Verify all site/*.js files pass node --check."""

    def _node_check(self, path: Path) -> None:
        try:
            result = subprocess.run(
                ["node", "--check", str(path)],
                capture_output=True, text=True,
            )
        except FileNotFoundError:
            self.skipTest("node not installed — skipping syntax check")
        self.assertEqual(
            result.returncode, 0,
            f"node --check failed for {path.name}:\n{result.stderr.strip()}",
        )

    def test_app_js(self):
        self._node_check(SITE / "app.js")

    def test_data_js(self):
        self._node_check(SITE / "data.js")

    def test_store_js(self):
        store = SITE / "store.js"
        if store.exists():
            self._node_check(store)
        else:
            self.skipTest("store.js not present")

    def test_site_js_files_exist(self):
        for name in ("app.js", "data.js", "index.html", "style.css"):
            self.assertTrue((SITE / name).exists(), f"site/{name} must exist")


if __name__ == "__main__":
    unittest.main()
