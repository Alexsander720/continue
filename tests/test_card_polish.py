"""Tests for v0.2.0 card polish (Tasks A-E):
- A: Steam overview time/playtime precedence + active account selection
- B: No time-gap / last-played / playtime text in .gh-universal (Steam's own row already shows launch date and playtime)
- C: SaveRadarModal / PlaythroughJournalModal removed from shipped UI
- D: Honest empty state save_not_found (playtime > 0) vs no_save (playtime == 0) across all 7 languages
- E: SD-card / multi-library compatdata discovery for Undertale (391540) and native Linux dirs
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY_MODULES = ROOT / "plugin" / "py_modules"
PC_DIR = ROOT / "pc"
for p in (str(PY_MODULES), str(PC_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)


def _synthetic_undertale_save(room_id: int = 12, lv: int = 3, gold: int = 240, time_frames: int = 9000) -> str:
    """Build a valid 549-line Undertale file0 matching undertale.json save_schema."""
    lines = ["0"] * 549
    lines[0] = "Chara"
    lines[1] = str(lv)       # lv
    lines[2] = "28"          # maxhp
    lines[3] = "28"          # maxen
    lines[4] = "14"          # at
    lines[5] = "3"           # wstrength
    lines[6] = "10"          # df
    lines[7] = "4"           # adef
    lines[8] = "4"           # sp
    lines[9] = "50"          # xp
    lines[10] = str(gold)    # gold
    lines[11] = "2"          # kills
    lines[547] = str(room_id)      # currentroom (12 = Ruins - Leaf Pile)
    lines[548] = str(time_frames)  # time (30 fps -> 300s = 5 min)
    return "\n".join(lines) + "\n"


class CardPolishFrontendTests(unittest.TestCase):
    def _run_node(self, script: str, *args: str) -> str:
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        proc = subprocess.run([node, "-e", script, *args], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)
        return proc.stdout

    def test_frontend_card_meta_helpers_and_render_rules_deck_and_pc(self) -> None:
        """Verify Tasks A, B, C, D in both plugin/dist/index.js and the built PC bundle."""
        import gamehub_bp

        cfg = types.SimpleNamespace(
            plugin=ROOT / "plugin",
            app=ROOT,
            media_url="http://127.0.0.1:8793/media/",
        )
        pc_bundle, _ver = gamehub_bp.build_bundle(cfg)

        probe = r"""
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const deckSrc = fs.readFileSync(process.argv[1], 'utf8');
const pcSrc = fs.readFileSync(process.argv[2], 'utf8');

function extractHelpers(src) {
  const i18nChunk = src.slice(src.indexOf('const I18N = {'), src.indexOf('// I18N_END'));
  const emptyChunk = src.slice(src.indexOf('// BEGIN EMPTY STATE UX'), src.indexOf('// END EMPTY STATE UX'));
  const metaChunk = src.slice(src.indexOf('// BEGIN CARD META HELPERS'), src.indexOf('// END CARD META HELPERS'));
  if (!i18nChunk || !emptyChunk || !metaChunk) throw new Error('Missing expected code markers');
  const ctx = {};
  vm.runInNewContext(
    i18nChunk + '\n' + emptyChunk + '\n' + metaChunk +
    '\nthis.setL = l => { LANGUAGE = l; }; this.t = t; this.EMPTY_TEXT = EMPTY_TEXT;' +
    'this.emptyState = emptyState; this.emptyMessage = emptyMessage; this.renderEmptyState = renderEmptyState;' +
    'this.resolveCardPlaytime = resolveCardPlaytime;',
    ctx
  );
  return ctx;
}

const h = (tag, props, ...children) => ({ tag, props: props || {}, children });
const NOW = 1765000000;

for (const [label, src] of [['deck', deckSrc], ['pc', pcSrc]]) {
  const ctx = extractHelpers(src);
  ctx.setL('ru');

  // --- Task A: Steam overview precedence over backend ---
  const ovRecent = { app_type: 1, rt_last_time_played: NOW - 5 * 86400, rt_last_time_locally_played: NOW - 3 * 86400, minutes_playtime_forever: 912 };
  const staleCard = {
    progress_state: 'no_save',
    universal: { last_played_ts: NOW - 960 * 86400, playtime_minutes: 1, last_played_text: '32 мес. назад', playtime_text: '1 мин' },
  };
  if (ctx.resolveCardPlaytime(ovRecent, staleCard) !== 912) throw new Error(label + ': resolveCardPlaytime should prefer ov');

  // Steam overview explicitly unplayed (app_type=1, all 0) overrides stale backend
  const ovZero = { app_type: 1, rt_last_time_played: 0, rt_last_time_locally_played: 0, minutes_playtime_forever: 0 };
  if (ctx.resolveCardPlaytime(ovZero, staleCard) !== 0) throw new Error(label + ': unplayed steam ov must return 0');

  // --- Task B: the "Back after N days" gap feature is removed entirely (owner decision 07.12.2026) ---
  if (/return_gap|ReturnGap|steamOverviewLastPlayed/.test(src)) throw new Error(label + ': return-gap feature must stay removed');

  // Source check: last_played_text and playtime_text must NOT be rendered in gh-universal
  const panelStart = src.indexOf('function GameHubPanel(');
  const panelEnd = src.indexOf('const DECK_H =', panelStart);
  const panelBody = src.slice(panelStart, panelEnd);
  if (panelBody.includes('card.universal?.last_played_text') || panelBody.includes('card.universal?.playtime_text')) {
    throw new Error(label + ': GameHubPanel still renders last_played_text or playtime_text');
  }
  if (panelBody.includes('SaveRadarModal') || panelBody.includes('PlaythroughJournalModal') || src.includes('function SaveRadarModal(') || src.includes('function PlaythroughJournalModal(')) {
    throw new Error(label + ': SaveRadarModal / PlaythroughJournalModal must stay removed');
  }

  // --- Task D: Honest empty state ---
  const elZero = ctx.renderEmptyState({ progress_state: 'no_save', display: { story: true } }, 'ru', h, 0);
  if (!elZero || elZero.props['data-state'] !== 'no_save') throw new Error(label + ': playtime 0 must show no_save');

  const elPlayed = ctx.renderEmptyState({ progress_state: 'no_save', display: { story: true } }, 'ru', h, 912);
  if (!elPlayed || elPlayed.props['data-state'] !== 'save_not_found' || !elPlayed.children[0].includes('Сейв не найден')) {
    throw new Error(label + ': playtime > 0 must show save_not_found: ' + JSON.stringify(elPlayed));
  }

  for (const lang of ['en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn']) {
    const msg = ctx.emptyMessage({ progress_state: 'no_save' }, lang, 120);
    if (!msg || msg === ctx.EMPTY_TEXT[lang].no_save || msg !== ctx.EMPTY_TEXT[lang].save_not_found) {
      throw new Error(label + ': save_not_found broken for ' + lang);
    }
  }
}

console.log('CARD_POLISH_FRONTEND_OK');
"""
        with tempfile.TemporaryDirectory() as td:
            pc_file = Path(td) / "pc_bundle.js"
            pc_file.write_text(pc_bundle, encoding="utf-8", newline="\n")
            out = self._run_node(probe, str(ROOT / "plugin" / "dist" / "index.js"), str(pc_file))
        self.assertIn("CARD_POLISH_FRONTEND_OK", out)


class SdCardLibrariesDiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        from ddsaves import _common
        self._common = _common
        self._orig_roots_cache = _common._STEAM_ROOTS_CACHE
        self._orig_libs = (_common._LIBS, _common._LIBS_AT, _common._LIBS_ENV_KEY)

    def tearDown(self) -> None:
        self._common._STEAM_ROOTS_CACHE = self._orig_roots_cache
        self._common._LIBS, self._common._LIBS_AT, self._common._LIBS_ENV_KEY = self._orig_libs

    def _reset_caches(self) -> None:
        self._common._STEAM_ROOTS_CACHE = None
        self._common._LIBS = None
        self._common._LIBS_AT = 0.0
        self._common._LIBS_ENV_KEY = None

    def test_undertale_discovers_save_in_second_library_compatdata(self) -> None:
        """Task E: Undertale (391540) finds & reads file0 from a second Steam library listed in libraryfolders.vdf."""
        from ddsaves import _common, undertale

        with tempfile.TemporaryDirectory(prefix="sd_lib_") as td:
            base = Path(td)
            home = base / "home_deck"
            main_steam = home / ".local" / "share" / "Steam"
            (main_steam / "steamapps").mkdir(parents=True)

            # Fake second library (SD card) holding Undertale's Proton prefix
            sd_lib = base / "SD32G"
            ut_dir = sd_lib / "steamapps" / "compatdata" / "391540" / "pfx" / "drive_c" / "users" / "steamuser" / "AppData" / "Local" / "UNDERTALE"
            ut_dir.mkdir(parents=True)
            save_file = ut_dir / "file0"
            save_file.write_text(_synthetic_undertale_save(room_id=12, lv=4, gold=350), encoding="utf-8")

            escaped_sd = str(sd_lib).replace("\\", "\\\\")
            vdf = (
                '"libraryfolders"\n{\n'
                f'  "0" {{ "path" "{str(main_steam).replace(chr(92), chr(92) * 2)}" }}\n'
                f'  "1" {{ "path" "{escaped_sd}" }}\n'
                '}\n'
            )
            (main_steam / "steamapps" / "libraryfolders.vdf").write_text(vdf, encoding="utf-8")

            env = {"CONTINUE_HOME": str(home), "LOCALAPPDATA": "", "USERPROFILE": ""}
            with mock.patch.dict(os.environ, env, clear=False), \
                 mock.patch.object(_common, "steam_roots", return_value=[main_steam]):
                self._reset_caches()
                libs = _common.steam_libraries()
                self.assertIn(sd_lib, libs)
                p_users = _common.proton_user(391540)
                expected_user = sd_lib / "steamapps" / "compatdata" / "391540" / "pfx" / "drive_c" / "users" / "steamuser"
                self.assertIn(expected_user, p_users)

                found = undertale.find(None)
                self.assertIsNotNone(found)
                self.assertEqual(found.resolve(), save_file.resolve())

                card = undertale.read(None)
                self.assertEqual(card["progress"]["lv"], 4)
                self.assertEqual(card["progress"]["gold"], 350)
                self.assertTrue(card.get("place"))
                self.assertTrue(card.get("source_path"))

    def test_undertale_discovers_native_linux_steamver_and_config_libraryfolders(self) -> None:
        """Task E: Undertale covers ~/.config/UNDERTALE_linux_steamver and config/libraryfolders.vdf."""
        from ddsaves import _common, undertale

        with tempfile.TemporaryDirectory(prefix="ut_native_") as td:
            base = Path(td)
            home = base / "home_deck"
            native_dir = home / ".config" / "UNDERTALE_linux_steamver"
            native_dir.mkdir(parents=True)
            save_file = native_dir / "file0"
            save_file.write_text(_synthetic_undertale_save(room_id=6, lv=2, gold=99), encoding="utf-8")

            # Also verify config/libraryfolders.vdf (without steamapps/libraryfolders.vdf)
            main_steam = home / ".local" / "share" / "Steam"
            (main_steam / "steamapps").mkdir(parents=True)
            (main_steam / "config").mkdir(parents=True)
            sd_lib = base / "SD_CFG"
            (sd_lib / "steamapps").mkdir(parents=True)
            (main_steam / "config" / "libraryfolders.vdf").write_text(
                f'"libraryfolders" {{ "1" {{ "path" "{str(sd_lib).replace(chr(92), chr(92) * 2)}" }} }}\n',
                encoding="utf-8",
            )

            env = {"CONTINUE_HOME": str(home), "LOCALAPPDATA": "", "USERPROFILE": ""}
            with mock.patch.dict(os.environ, env, clear=False), \
                 mock.patch.object(_common, "steam_roots", return_value=[main_steam]):
                self._reset_caches()
                self.assertIn(sd_lib, _common.steam_libraries())
                found = undertale.find(None)
                self.assertIsNotNone(found)
                self.assertEqual(found.resolve(), save_file.resolve())

    def test_undertale_russian_fan_room_names_and_english_fallback(self) -> None:
        from ddsaves import undertale

        with tempfile.TemporaryDirectory(prefix="ut_ru_") as td:
            save_file = Path(td) / "file0"
            save_file.write_text(_synthetic_undertale_save(room_id=134, lv=1, gold=203), encoding="utf-8")
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "ru"}, clear=False):
                ru_card = undertale.read(save_file)
            with mock.patch.dict(os.environ, {"CONTINUE_LANG": "en"}, clear=False):
                en_card = undertale.read(save_file)
            self.assertEqual(ru_card["place"], "Водопадье - Арена Андайн")
            self.assertEqual(en_card["place"], "Waterfall - Undyne Arena")


class CounterTests(unittest.TestCase):
    """God of War Ragnarök is the reference: every "x of y" looks alike and what is finished stands out."""

    def _counters(self, *facts):
        import deck_saves
        return [(f["value"], f.get("full", False)) for f in deck_saves._counters([dict(zip(("id", "value"), f)) for f in facts])]

    def test_every_reader_writes_counters_the_same_way(self) -> None:
        self.assertEqual(self._counters(("story_done", "27/36"), ("quests_completed", "0/66"), ("clues", "69 / 79")),
                         [("27 / 36", False), ("0 / 66", False), ("69 / 79", False)])

    def test_only_something_collected_can_be_finished(self) -> None:
        self.assertEqual(self._counters(("spiderbots_done", "42/42"), ("butterflies", "22 / 22")),
                         [("42 / 42", True), ("22 / 22", True)])
        for fact in ("hp", "hit_points", "lives", "episode", "chapter_num", "alive_count"):
            self.assertEqual(self._counters((fact, "5 / 5")), [("5 / 5", False)], fact)
        self.assertEqual(self._counters(("dlc_items", "1 / 1")), [("1 / 1", False)])

    def test_other_values_stay_as_the_reader_wrote_them(self) -> None:
        for value in ("70%", "Monoco 69, Lune 79", "10+16", "9" * 5000 + "/" + "9" * 5000, "1 / 2 / 3"):
            self.assertEqual(self._counters(("x", value)), [(value, False)])
        import deck_saves
        self.assertEqual(deck_saves._counters([{"id": "n", "value": 5}, "odd", {"id": "g", "groups": []}]),
                         [{"id": "n", "value": 5}, "odd", {"id": "g", "groups": []}])


if __name__ == "__main__":
    unittest.main()
