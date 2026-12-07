"""Tests for v0.2.0 card polish (Tasks A-E):
- A: Steam overview time/playtime precedence + active account selection
- B: Single return_gap (>= 14 days) in .gh-universal, no duplicate last_played_text / playtime_text
- C: Actionable-only Save Radar pill (unsaved_play_minutes / auto_reader_ready) + Journal modal Radar button
- D: Honest empty state save_not_found (playtime > 0) vs no_save (playtime == 0) across all 7 languages
- E: SD-card / multi-library compatdata discovery for Undertale (391540) and native Linux dirs
"""
from __future__ import annotations

import json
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
    'this.steamOverviewLastPlayed = steamOverviewLastPlayed; this.resolveCardPlaytime = resolveCardPlaytime;' +
    'this.formatReturnGap = formatReturnGap; this.resolveCardReturnGap = resolveCardReturnGap;' +
    'this.saveRadarCardSignal = saveRadarCardSignal;',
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
    universal: { last_played_ts: NOW - 960 * 86400, return_gap_text: 'Спустя 32 мес.', playtime_minutes: 1, last_played_text: '32 мес. назад', playtime_text: '1 мин' },
  };
  if (ctx.steamOverviewLastPlayed(ovRecent) !== NOW - 3 * 86400) throw new Error(label + ': steamOverviewLastPlayed wrong');
  if (ctx.resolveCardPlaytime(ovRecent, staleCard) !== 912) throw new Error(label + ': resolveCardPlaytime should prefer ov');
  // Recent ov (3 days ago) MUST suppress stale 32-month backend return_gap_text
  if (ctx.resolveCardReturnGap(ovRecent, staleCard, NOW) !== '') throw new Error(label + ': recent ov must suppress stale return_gap');

  // Steam overview with 57 days ago -> renders 57-day gap, ignoring stale 32-month backend
  const ov57 = { app_type: 1, rt_last_time_played: NOW - 57 * 86400, minutes_playtime_forever: 144 };
  const gap57 = ctx.resolveCardReturnGap(ov57, staleCard, NOW);
  if (gap57 !== 'Спустя 57 дн.') throw new Error(label + ': expected Спустя 57 дн., got ' + gap57);

  // Steam overview explicitly unplayed (app_type=1, all 0) overrides stale backend
  const ovZero = { app_type: 1, rt_last_time_played: 0, rt_last_time_locally_played: 0, minutes_playtime_forever: 0 };
  if (ctx.resolveCardPlaytime(ovZero, staleCard) !== 0) throw new Error(label + ': unplayed steam ov must return 0');
  if (ctx.resolveCardReturnGap(ovZero, staleCard, NOW) !== '') throw new Error(label + ': unplayed steam ov must suppress gap');

  // --- Task B: Return gap threshold >= 14 days ---
  if (ctx.formatReturnGap(NOW - 13 * 86400, NOW) !== '') throw new Error(label + ': 13 days must be empty');
  if (ctx.formatReturnGap(NOW - 14 * 86400, NOW) !== 'Спустя 14 дн.') throw new Error(label + ': 14 days failed');
  if (ctx.formatReturnGap(NOW - 67 * 86400, NOW) !== 'Спустя 2 мес.') throw new Error(label + ': 67 days failed');

  // Source check: last_played_text and playtime_text must NOT be rendered in gh-universal
  const panelStart = src.indexOf('function GameHubPanel(');
  const panelEnd = src.indexOf('const DECK_H =', panelStart);
  const panelBody = src.slice(panelStart, panelEnd);
  if (panelBody.includes('card.universal?.last_played_text') || panelBody.includes('card.universal?.playtime_text')) {
    throw new Error(label + ': GameHubPanel still renders last_played_text or playtime_text');
  }
  if (panelBody.includes('save_radar_saved_short') || panelBody.includes('save_radar_files')) {
    throw new Error(label + ': GameHubPanel still renders plain Save Radar file/date text');
  }

  // --- Task C: Save Radar pill actionable-only ---
  const plainRadar = { save_files_count: 3, last_saved_text: '40 дн. назад', save_format: 'json', unsaved_play_minutes: 0, auto_reader_ready: false };
  if (ctx.saveRadarCardSignal(plainRadar) !== null) throw new Error(label + ': plain radar must return null');

  const unsavedRadar = { save_files_count: 2, last_saved_text: '1 дн. назад', unsaved_play_minutes: 25, auto_reader_ready: false };
  const unsavedSig = ctx.saveRadarCardSignal(unsavedRadar);
  if (!unsavedSig || unsavedSig.kind !== 'unsaved' || !unsavedSig.text.includes('25')) {
    throw new Error(label + ': unsaved radar signal wrong: ' + JSON.stringify(unsavedSig));
  }

  const autoRadar = { save_files_count: 2, last_saved_text: '1 дн. назад', unsaved_play_minutes: 0, auto_reader_ready: true, discovered_count: 4 };
  const autoSig = ctx.saveRadarCardSignal(autoRadar);
  if (!autoSig || autoSig.kind !== 'auto_reader' || !autoSig.text.includes('4')) {
    throw new Error(label + ': auto_reader signal wrong: ' + JSON.stringify(autoSig));
  }

  // PlaythroughJournalModal must expose Save Radar button
  const journalStart = src.indexOf('function PlaythroughJournalModal(');
  const journalEnd = src.indexOf('function SaveRadarModal(', journalStart);
  const journalBody = src.slice(journalStart, journalEnd);
  if (!journalBody.includes('onOpenRadar') || !journalBody.includes('save_radar_btn')) {
    throw new Error(label + ': PlaythroughJournalModal missing onOpenRadar / save_radar_btn');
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
    ctx.setL(lang);
    if (!ctx.t('save_radar_btn')) throw new Error(label + ': missing save_radar_btn for ' + lang);
    if (!ctx.formatReturnGap(NOW - 20 * 86400, NOW)) throw new Error(label + ': formatReturnGap failed for ' + lang);
  }
}

console.log('CARD_POLISH_FRONTEND_OK');
"""
        with tempfile.TemporaryDirectory() as td:
            pc_file = Path(td) / "pc_bundle.js"
            pc_file.write_text(pc_bundle, encoding="utf-8", newline="\n")
            out = self._run_node(probe, str(ROOT / "plugin" / "dist" / "index.js"), str(pc_file))
        self.assertIn("CARD_POLISH_FRONTEND_OK", out)

    def test_playthrough_journal_modal_opens_save_radar(self) -> None:
        """Render PlaythroughJournalModal in Node VM and verify clicking Save Radar invokes onOpenRadar."""
        probe = r"""
const fs = require('fs');
const vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8');

const i18nChunk = src.slice(src.indexOf('const I18N = {'), src.indexOf('// I18N_END'));
const metaChunk = src.slice(src.indexOf('// BEGIN CARD META HELPERS'), src.indexOf('// END CARD META HELPERS'));
const jStart = src.indexOf('function PlaythroughJournalModal(');
const jEnd = src.indexOf('function SaveRadarModal(', jStart);
const journalChunk = src.slice(jStart, jEnd);

let states = [], idx = 0;
const React = {
  createElement(type, props, ...children) {
    return { type, props: props || {}, children: children.flat(Infinity).filter(Boolean) };
  },
};
const ctx = {
  h: React.createElement,
  useLanguage: () => 'ru',
  useState: init => { const i = idx++; if (!(i in states)) states[i] = typeof init === 'function' ? init() : init; return [states[i], v => { states[i] = v; }]; },
  useEffect: () => {},
  localizedCall: () => Promise.resolve({ sessions: [] }),
  window: { addEventListener() {}, removeEventListener() {}, appStore: { GetAppOverviewByAppID: () => ({ rt_last_time_played: 0 }) } },
  DFL: undefined,
};
vm.runInNewContext(i18nChunk + '\nLANGUAGE = "ru";\n' + metaChunk + '\n' + journalChunk + '\nthis.PlaythroughJournalModal = PlaythroughJournalModal;', ctx);

let opened = 0;
const tree = ctx.PlaythroughJournalModal({ appid: 391540, name: 'Undertale', onClose: () => {}, onOpenRadar: () => { opened += 1; } });

function find(node, pred) {
  if (!node || typeof node !== 'object') return null;
  if (pred(node)) return node;
  for (const c of (node.children || [])) { const r = find(c, pred); if (r) return r; }
  return null;
}
const btn = find(tree, n => n.props && n.props.className === 'gh-journal-radar-btn');
if (!btn) throw new Error('Save Radar button not found in PlaythroughJournalModal');
if (btn.children[0] !== 'Радар сейвов') throw new Error('Unexpected RU button label: ' + JSON.stringify(btn.children));
btn.props.onClick({ stopPropagation() {} });
if (opened !== 1) throw new Error('onOpenRadar not called on click');
btn.props.onActivate();
if (opened !== 2) throw new Error('onOpenRadar not called onActivate');
console.log('JOURNAL_RADAR_BUTTON_OK');
"""
        out = self._run_node(probe, str(ROOT / "plugin" / "dist" / "index.js"))
        self.assertIn("JOURNAL_RADAR_BUTTON_OK", out)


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

    def test_save_radar_fallback_reaches_third_sd_card_library(self) -> None:
        """Task E: save_radar._discover_local_fallback_by_name must not truncate proton_user at [:2]."""
        import save_radar
        from ddsaves import _common

        with tempfile.TemporaryDirectory(prefix="sr_sd_") as td:
            base = Path(td)
            p1 = base / "lib1" / "steamuser"
            p2 = base / "lib2" / "steamuser"
            p3 = base / "SD32G" / "steamuser"
            game_dir = p3 / "Saved Games" / "Hollow Test Game"
            game_dir.mkdir(parents=True)
            save_file = game_dir / "slot0.sav"
            save_file.write_bytes(b'{"level": 5}')

            found: list[Path] = []
            with mock.patch.object(_common, "proton_user", return_value=[p1, p2, p3]), \
                 mock.patch.object(_common, "documents_dirs", return_value=[]), \
                 mock.patch.object(_common, "deck_home", return_value=base / "empty_home"), \
                 mock.patch("save_radar.sys.platform", "linux"):
                save_radar._discover_local_fallback_by_name(
                    "391540",
                    "Hollow Test Game",
                    lambda path, *_: found.append(path),
                )
            self.assertEqual([p.resolve() for p in found], [save_file.resolve()])


if __name__ == "__main__":
    unittest.main()
