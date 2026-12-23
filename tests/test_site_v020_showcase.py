"""Tests for the v0.2.0 showcase site upgrades.

Verifies: 30 built-in readers, translation parity for new keys,
interactive customizer presence, ECG/SFW/JSON feature wiring,
and JS syntax validity.
"""
from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


# ---------------------------------------------------------------------------
# 30 built-in readers
# ---------------------------------------------------------------------------

class ThirtyReadersTests(unittest.TestCase):
    """CATALOG must contain ≥ 30 entries including the five spotlight games."""

    def setUp(self):
        self._data = (SITE / "data.js").read_text(encoding="utf-8")
        catalog_idx = self._data.find("const CATALOG = [")
        self.assertGreater(catalog_idx, 0, "CATALOG not found in data.js")
        catalog_end = self._data.find("];", catalog_idx)
        self._catalog = self._data[catalog_idx:catalog_end]

    def _count_entries(self):
        return len(re.findall(r'\{\s*id:', self._catalog))

    def test_catalog_has_at_least_38_entries(self):
        count = self._count_entries()
        self.assertGreaterEqual(count, 38,
                                f"CATALOG must have ≥ 38 entries (found {count})")

    def test_death_stranding_dc_1850570(self):
        self.assertIn("1850570", self._catalog, "DEATH STRANDING DIRECTOR'S CUT (1850570) must be in CATALOG")

    def test_balatro_2379780(self):
        self.assertIn("2379780", self._catalog, "Balatro (2379780) must be in CATALOG")

    def test_ghost_of_tsushima_2215430(self):
        self.assertIn("2215430", self._catalog, "Ghost of Tsushima (2215430) must be in CATALOG")

    def test_dispatch_2592160(self):
        self.assertIn("2592160", self._catalog, "Dispatch (2592160) must be in CATALOG")

    def test_silent_hill_f_2947440(self):
        self.assertIn("2947440", self._catalog, "SILENT HILL f (2947440) must be in CATALOG")

    def test_crash_bandicoot_731490(self):
        self.assertIn("731490", self._catalog, "Crash Bandicoot (731490) must be in CATALOG")

    def test_hades2_1145350(self):
        self.assertIn("1145350", self._catalog, "Hades II (1145350) must be in CATALOG")

    def test_hades_1145360(self):
        self.assertIn("1145360", self._catalog, "Hades (1145360) must be in CATALOG")

    def test_stardew_valley_413150(self):
        self.assertIn("413150", self._catalog, "Stardew Valley (413150) must be in CATALOG")

    def test_dead_cells_588650(self):
        self.assertIn("588650", self._catalog, "Dead Cells (588650) must be in CATALOG")

    def test_celeste_504230(self):
        self.assertIn("504230", self._catalog, "Celeste (504230) must be in CATALOG")

    def test_cyberpunk_1091500(self):
        self.assertIn("1091500", self._catalog, "Cyberpunk 2077 (1091500) must be in CATALOG")


# ---------------------------------------------------------------------------
# v0.2.0 i18n parity (en / uk / ru)
# ---------------------------------------------------------------------------

class V020TranslationParityTests(unittest.TestCase):
    """Every new STR key must appear in all three language blocks."""

    def setUp(self):
        self._data = (SITE / "data.js").read_text(encoding="utf-8")

    def _assert_parity(self, key, min_count=3):
        count = self._data.count(f'"{key}"')
        self.assertGreaterEqual(
            count, min_count,
            f'"{key}" must appear in en/uk/ru STR (found {count})',
        )

    def test_v020_kicker_parity(self):
        self._assert_parity("v020.kicker")

    def test_v020_h2_parity(self):
        self._assert_parity("v020.h2")

    def test_v020_f1_t_parity(self):
        self._assert_parity("v020.f1.t")

    def test_v020_f2_t_parity(self):
        self._assert_parity("v020.f2.t")

    def test_v020_f3_t_parity(self):
        self._assert_parity("v020.f3.t")

    def test_v020_f4_t_parity(self):
        self._assert_parity("v020.f4.t")

    def test_v020_f5_t_parity(self):
        self._assert_parity("v020.f5.t")

    def test_cust_toggle_parity(self):
        self._assert_parity("cust.toggle")

    def test_cust_counter_inc_parity(self):
        self._assert_parity("cust.counter.inc")

    def test_json_copy_parity(self):
        self._assert_parity("json.copy")

    def test_sfw_label_parity(self):
        self._assert_parity("sfw.label")

    def test_nav_v020_parity(self):
        self._assert_parity("nav.v020")


# ---------------------------------------------------------------------------
# Interactive customizer wiring
# ---------------------------------------------------------------------------

class InteractiveCustomizerTests(unittest.TestCase):
    """customizer_demo game entry must be present and app.js must render it."""

    def setUp(self):
        self._data = (SITE / "data.js").read_text(encoding="utf-8")
        self._appjs = (SITE / "app.js").read_text(encoding="utf-8")

    def test_customizer_demo_in_games(self):
        games_idx = self._data.find("const GAMES = [")
        self.assertGreater(games_idx, 0, "GAMES not found in data.js")
        games_end = self._data.find("];", games_idx)
        games = self._data[games_idx:games_end]
        self.assertIn('"customizer_demo"', games,
                      "customizer_demo must be in GAMES array")

    def test_customizer_flag_in_data(self):
        self.assertIn('"customizer": true', self._data,
                      'data.js must contain "customizer": true')

    def test_counter_true_in_data(self):
        self.assertIn('"counter": true', self._data,
                      'data.js must contain "counter": true for counter facts')

    def test_render_customizer_facts_in_appjs(self):
        self.assertIn("renderCustomizerFacts", self._appjs,
                      "app.js must define renderCustomizerFacts function")

    def test_cust_ctrl_class_in_appjs(self):
        self.assertIn("cust-ctrl", self._appjs,
                      "app.js must reference cust-ctrl CSS class")

    def test_customizer_branch_in_render_game(self):
        self.assertIn("g.customizer", self._appjs,
                      "renderGame must branch on g.customizer")


# ---------------------------------------------------------------------------
# ECG / SFW / JSON feature wiring
# ---------------------------------------------------------------------------

class SfwJsonEcgTests(unittest.TestCase):
    """ECG, SFW toggle, and JSON copy must be wired in HTML, data.js, and app.js."""

    def setUp(self):
        self._html = (SITE / "index.html").read_text(encoding="utf-8")
        self._data = (SITE / "data.js").read_text(encoding="utf-8")
        self._appjs = (SITE / "app.js").read_text(encoding="utf-8")
        self._css = (SITE / "style.css").read_text(encoding="utf-8")

    # ECG
    def test_ecg_flag_in_data(self):
        self.assertIn('"ecg": true', self._data,
                      'data.js SILENT HILL 2 entry must have "ecg": true')

    def test_render_ecg_fact_in_appjs(self):
        self.assertIn("renderEcgFact", self._appjs,
                      "app.js must define renderEcgFact function")

    def test_ecg_path_class_in_appjs(self):
        self.assertIn("ecg-path", self._appjs,
                      "app.js must reference ecg-path CSS class in ECG SVG")

    def test_ecg_path_animation_in_css(self):
        self.assertIn("ecg-path", self._css,
                      "style.css must define .ecg-path with animation")

    def test_ecgDraw_keyframes_in_css(self):
        self.assertIn("ecgDraw", self._css,
                      "style.css must define @keyframes ecgDraw")

    # SFW
    def test_sfw_toggle_in_html(self):
        self.assertIn('id="sfwDemoToggle"', self._html,
                      "index.html must have sfwDemoToggle checkbox")

    def test_sfw_screen_in_html(self):
        self.assertIn('id="sfwScreen"', self._html,
                      "index.html must have sfwScreen element")

    def test_sfw_toggle_handler_in_appjs(self):
        self.assertIn("sfwDemoToggle", self._appjs,
                      "app.js must wire sfwDemoToggle")

    # JSON
    def test_v020_json_in_data(self):
        self.assertIn("V020_JSON", self._data,
                      "data.js must define V020_JSON constant")

    def test_json_code_in_html(self):
        self.assertIn('id="v020JsonCode"', self._html,
                      "index.html must have v020JsonCode element")

    def test_json_copy_in_html(self):
        self.assertIn('id="v020JsonCopy"', self._html,
                      "index.html must have v020JsonCopy button")

    def test_json_copy_handler_in_appjs(self):
        self.assertIn("v020JsonCopy", self._appjs,
                      "app.js must wire v020JsonCopy")

    def test_json_code_populated_in_appjs(self):
        self.assertIn("v020JsonCode", self._appjs,
                      "app.js must populate v020JsonCode element")


# ---------------------------------------------------------------------------
# node --check syntax
# ---------------------------------------------------------------------------

class NodeSyntaxCheckV020Tests(unittest.TestCase):
    """site/app.js and site/data.js must pass node --check."""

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

    def test_app_js_syntax(self):
        self._node_check(SITE / "app.js")

    def test_data_js_syntax(self):
        self._node_check(SITE / "data.js")


if __name__ == "__main__":
    unittest.main()
