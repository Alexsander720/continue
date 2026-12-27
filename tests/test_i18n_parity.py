"""Strict parity and smoke tests for all 7 Continue? UI languages (EN/RU/UK/DE/ES/PT-BR/ZH-CN)."""
from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY_MODS = ROOT / "plugin" / "py_modules"
if str(PY_MODS) not in sys.path:
    sys.path.insert(0, str(PY_MODS))

LANGS = ("ru", "en", "uk", "de", "es", "pt-br", "zh-cn")
PLACEHOLDER_RE = re.compile(r"\{[A-Za-z0-9_]+\}")


class I18nParityTests(unittest.TestCase):
    def test_common_lang_accepts_all_seven_languages(self):
        from ddsaves import _common

        old = os.environ.get("CONTINUE_LANG")
        try:
            for code in LANGS:
                os.environ["CONTINUE_LANG"] = code
                self.assertEqual(_common.lang(), code)
            os.environ["CONTINUE_LANG"] = "fr"
            self.assertEqual(_common.lang(), "en")
            del os.environ["CONTINUE_LANG"]   # Steam's page has not told its language yet
            self.assertEqual(_common.lang(), "en")
        finally:
            if old is None:
                os.environ.pop("CONTINUE_LANG", None)
            else:
                os.environ["CONTINUE_LANG"] = old

    def test_labels_json_has_full_seven_language_parity(self):
        data = json.loads((PY_MODS / "ddsaves" / "data" / "_labels.json").read_text(encoding="utf-8"))
        for section in ("labels", "ui"):
            for key, mapping in data[section].items():
                self.assertEqual(set(mapping.keys()), set(LANGS), f"_labels.json {section}.{key}")
                en_ph = set(PLACEHOLDER_RE.findall(mapping["en"]))
                for code in LANGS:
                    text = mapping[code]
                    self.assertIsInstance(text, str)
                    self.assertTrue(text.strip(), f"Empty {section}.{key}.{code}")
                    self.assertEqual(set(PLACEHOLDER_RE.findall(text)), en_ph, f"Placeholder mismatch in {section}.{key}.{code}")

    def test_ui_i18n_has_full_seven_language_parity_and_formatters(self):
        import ui_i18n

        self.assertEqual(set(ui_i18n.I18N.keys()), set(LANGS))
        en_keys = set(ui_i18n.I18N["en"].keys())
        for code in LANGS:
            table = ui_i18n.I18N[code]
            self.assertEqual(set(table.keys()), en_keys, f"ui_i18n key mismatch for {code}")
            self.assertEqual(len(table["months"]), 12, f"ui_i18n months count for {code}")
            for k in en_keys:
                if k in ("months", "stamina_wheels"):
                    continue
                self.assertEqual(
                    set(PLACEHOLDER_RE.findall(table[k])),
                    set(PLACEHOLDER_RE.findall(ui_i18n.I18N["en"][k])),
                    f"Placeholder mismatch in ui_i18n.{code}.{k}",
                )

        old = os.environ.get("CONTINUE_LANG")
        try:
            for code in LANGS:
                os.environ["CONTINUE_LANG"] = code
                self.assertTrue(ui_i18n.t("where_left_off"))
                self.assertTrue(ui_i18n.date_text(1700000000))
        finally:
            if old is None:
                os.environ.pop("CONTINUE_LANG", None)
            else:
                os.environ["CONTINUE_LANG"] = old

    def test_authored_card_counts_use_language_plural_forms(self):
        import ui_i18n

        # Explicit expected forms cover zero, singular, Slavic few, and teens.
        cases = (0, 1, 2, 3, 4, 5, 11, 12, 21, 22, 25)
        templates = {
            "en": {"one": "{n} card", "few": "{n} cards", "other": "{n} cards"},
            "ru": {"one": "{n} карта", "few": "{n} карты", "other": "{n} карт"},
            "uk": {"one": "{n} карта", "few": "{n} карти", "other": "{n} карт"},
            "de": {"one": "{n} Karte", "few": "{n} Karten", "other": "{n} Karten"},
            "es": {"one": "{n} carta", "few": "{n} cartas", "other": "{n} cartas"},
            "pt-br": {"one": "{n} carta", "few": "{n} cartas", "other": "{n} cartas"},
            "zh-cn": {"one": "{n} 张牌", "few": "{n} 张牌", "other": "{n} 张牌"},
        }
        old = os.environ.get("CONTINUE_LANG")
        try:
            for code in LANGS:
                os.environ["CONTINUE_LANG"] = code
                for n in cases:
                    if code in ("ru", "uk"):
                        form = "one" if n % 10 == 1 and n % 100 != 11 else (
                            "few" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "other"
                        )
                    else:
                        form = "one" if n == 1 else "other"
                    expected = templates[code][form].format(n=n)
                    for ending in ("карт", "карта", "карты", "карти"):
                        source = f"{n} {ending}"
                        self.assertEqual(
                            ui_i18n.authored_value(source), expected,
                            f"{code} {source!r}",
                        )
        finally:
            if old is None:
                os.environ.pop("CONTINUE_LANG", None)
            else:
                os.environ["CONTINUE_LANG"] = old

    def test_plugin_set_lang_maps_all_steam_locales(self):
        old_decky = sys.modules.get("decky")
        old_hltb = sys.modules.get("hltb")
        old_lang = os.environ.get("CONTINUE_LANG")
        stub = types.ModuleType("decky")
        stub.DECKY_PLUGIN_RUNTIME_DIR = str(ROOT / "cache" / "_i18n_test")
        stub.logger = types.SimpleNamespace(info=lambda *a, **k: None, warning=lambda *a, **k: None, error=lambda *a, **k: None)
        sys.modules["decky"] = stub
        hltb_stub = types.ModuleType("hltb")
        hltb_stub.HLTB = type("HLTB", (), {"__init__": lambda self, *a, **k: None})
        sys.modules["hltb"] = hltb_stub
        try:
            import importlib.util

            spec = importlib.util.spec_from_file_location("_continue_main_i18n", ROOT / "plugin" / "main.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            plugin = mod.Plugin()
            cases = {
                "russian": "ru",
                "ukrainian": "uk",
                "english": "en",
                "german": "de",
                "de-DE": "de",
                "spanish": "es",
                "latam": "es",
                "es-MX": "es",
                "brazilian": "pt-br",
                "portuguese": "pt-br",
                "pt-BR": "pt-br",
                "schinese": "zh-cn",
                "tchinese": "zh-cn",
                "zh-CN": "zh-cn",
                "french": "en",
            }
            for raw, expected in cases.items():
                got = asyncio.run(plugin.set_lang(raw))
                self.assertEqual(got, expected, f"set_lang({raw!r}) -> {got!r} != {expected!r}")
        finally:
            if old_decky is None:
                sys.modules.pop("decky", None)
            else:
                sys.modules["decky"] = old_decky
            if old_hltb is None:
                sys.modules.pop("hltb", None)
            else:
                sys.modules["hltb"] = old_hltb
            if old_lang is None:
                os.environ.pop("CONTINUE_LANG", None)
            else:
                os.environ["CONTINUE_LANG"] = old_lang

    def test_frontend_and_pc_settings_seven_language_parity(self):
        node_check = r"""
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const root = process.argv[1];
const langs = ['ru', 'en', 'uk', 'de', 'es', 'pt-br', 'zh-cn'];

// 1. Inspect plugin/dist/index.js I18N, EMPTY_TEXT, steamLang, ago, dateRu, hours
const idx = fs.readFileSync(path.join(root, 'plugin/dist/index.js'), 'utf8');
const i18nChunk = idx.slice(idx.indexOf('const I18N = {'), idx.indexOf('// I18N_END'));
const emptyChunk = idx.slice(idx.indexOf('// BEGIN EMPTY STATE UX'), idx.indexOf('// END EMPTY STATE UX'));
const ctx = {};
vm.runInNewContext(i18nChunk + '\n' + emptyChunk + '\nthis.I18N = I18N; this.EMPTY_TEXT = EMPTY_TEXT; this.steamLang = steamLang; this.setL = l => { LANGUAGE = l; }; this.t = t; this.ago = ago; this.dateRu = dateRu; this.hours = hours; this.emptyMessage = emptyMessage;', ctx);

const enKeys = Object.keys(ctx.I18N.en).sort();
for (const l of langs) {
  if (!ctx.I18N[l]) throw new Error('Missing I18N.' + l);
  const ks = Object.keys(ctx.I18N[l]).sort();
  if (JSON.stringify(ks) !== JSON.stringify(enKeys)) {
    throw new Error('Key mismatch in index.js I18N.' + l);
  }
  if (!ctx.EMPTY_TEXT[l]) throw new Error('Missing EMPTY_TEXT.' + l);
  for (const st of ['no_save', 'save_not_found', 'unsupported', 'reader_error']) {
    if (!ctx.EMPTY_TEXT[l][st]) throw new Error('Empty EMPTY_TEXT.' + l + '.' + st);
  }
  ctx.setL(l);
  if (!ctx.t('achievements')) throw new Error('t failed for ' + l);
  if (!ctx.ago(Math.floor(Date.now() / 1000) - 5 * 86400)) throw new Error('ago failed for ' + l);
  if (!ctx.dateRu(1700000000)) throw new Error('dateRu failed for ' + l);
  if (!ctx.hours(12.5)) throw new Error('hours failed for ' + l);
  if (!ctx.emptyMessage({ progress_state: 'no_save' }, l)) throw new Error('emptyMessage failed for ' + l);
  if (ctx.emptyMessage({ progress_state: 'no_save', universal: { playtime_minutes: 90 } }, l) !== ctx.EMPTY_TEXT[l].save_not_found) {
    throw new Error('emptyMessage save_not_found mismatch for ' + l);
  }
}
for (const [inp, exp] of [['german','de'],['spanish','es'],['latam','es'],['brazilian','pt-br'],['pt-BR','pt-br'],['schinese','zh-cn'],['zh-CN','zh-cn'],['french','en']]) {
  if (ctx.steamLang(inp) !== exp) throw new Error(`steamLang(${inp})=${ctx.steamLang(inp)} != ${exp}`);
}

// 2. Inspect pc/bp_public_settings.js PC_SETTINGS_TEXT
const pcs = fs.readFileSync(path.join(root, 'pc/bp_public_settings.js'), 'utf8');
const pcsChunk = pcs.slice(0, pcs.indexOf('function pcControllerChoices()'));
const pctx = { LANGUAGE: 'en' };
vm.runInNewContext(pcsChunk + '\nthis.PC_SETTINGS_TEXT = PC_SETTINGS_TEXT;', pctx);
const enPcKeys = Object.keys(pctx.PC_SETTINGS_TEXT.en).sort();
for (const l of langs) {
  if (!pctx.PC_SETTINGS_TEXT[l]) throw new Error('Missing PC_SETTINGS_TEXT.' + l);
  const ks = Object.keys(pctx.PC_SETTINGS_TEXT[l]).sort();
  if (JSON.stringify(ks) !== JSON.stringify(enPcKeys)) {
    const missing = enPcKeys.filter(k => !ks.includes(k));
    const extra = ks.filter(k => !enPcKeys.includes(k));
    throw new Error(`PC_SETTINGS_TEXT.${l} mismatch missing=${missing} extra=${extra}`);
  }
}

// 3. Inspect full runtime I18N (index.js + post-I18N_END + bp_suffix.js + bp_public_controls.js)
//    and verify EVERY literal t("...") call resolves in all 7 languages!
const afterEnd = idx.slice(idx.indexOf('// I18N_END')).split('\n').filter(l => /^\s*Object\.assign\(I18N/.test(l)).join('\n');
const sfx = fs.readFileSync(path.join(root, 'pc/bp_suffix.js'), 'utf8');
const ctl = fs.readFileSync(path.join(root, 'pc/bp_public_controls.js'), 'utf8');
const dpage = fs.readFileSync(path.join(root, 'pc/desktop_page.js'), 'utf8');
const ddrv = fs.readFileSync(path.join(root, 'pc/desktop_drives.js'), 'utf8');
const dtidy = fs.readFileSync(path.join(root, 'pc/desktop_tidy.js'), 'utf8');
const pcAssigns = [sfx, ctl, ddrv, dtidy].flatMap(s => s.split('\n').filter(l => /^\s*Object\.assign\(I18N/.test(l))).join('\n');
const fullCtx = {};
vm.runInNewContext(i18nChunk + '\n' + afterEnd + '\n' + pcAssigns + '\nthis.I18N = I18N; this.setL = l => { LANGUAGE = l; }; this.t = t;', fullCtx);
const fullEnKeys = Object.keys(fullCtx.I18N.en).sort();
for (const l of langs) {
  const ks = Object.keys(fullCtx.I18N[l]).sort();
  if (JSON.stringify(ks) !== JSON.stringify(fullEnKeys)) {
    const missing = fullEnKeys.filter(k => !ks.includes(k));
    const extra = ks.filter(k => !fullEnKeys.includes(k));
    throw new Error(`PC/Full I18N.${l} mismatch missing=${missing} extra=${extra}`);
  }
}
const allFiles = [
  ['plugin/dist/index.js', idx],
  ['pc/bp_suffix.js', sfx],
  ['pc/bp_public_controls.js', ctl],
  ['pc/bp_public_settings.js', pcs],
  ['pc/desktop_page.js', dpage],
  ['pc/desktop_drives.js', ddrv],
  ['pc/desktop_tidy.js', dtidy],
];
const literalRe = /\bt\(\s*["']([a-z0-9_.-]+)["']/g;
for (const [fname, src] of allFiles) {
  let m;
  while ((m = literalRe.exec(src)) !== null) {
    const key = m[1];
    for (const l of langs) {
      fullCtx.setL(l);
      const val = fullCtx.t(key);
      if (val === undefined) throw new Error(`Missing t(${key}) in ${fname} for ${l}`);
    }
  }
}
console.log('JS_I18N_PARITY_OK', langs.length, enKeys.length, enPcKeys.length, fullEnKeys.length);
"""
        proc = subprocess.run(["node", "-e", node_check, str(ROOT)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("JS_I18N_PARITY_OK", proc.stdout)

    def test_fetch_about_supports_all_seven_steam_store_languages(self):
        import types
        from unittest import mock

        old_decky = sys.modules.get("decky")
        old_hltb = sys.modules.get("hltb")
        fake_decky = types.SimpleNamespace(DECKY_PLUGIN_RUNTIME_DIR=str(ROOT), logger=types.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None))
        fake_hltb = types.SimpleNamespace(HLTB=lambda *a, **kw: None)
        sys.modules["decky"] = fake_decky
        sys.modules["hltb"] = fake_hltb
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("main_about_lang_test", ROOT / "plugin/main.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)

            seen_urls = []
            class _FakeResp:
                def __enter__(self): return self
                def __exit__(self, *a): return False
                def read(self, n=-1): return b'{"123":{"success":false}}'

            def fake_urlopen(req, timeout=8, context=None):
                seen_urls.append(req.full_url)
                return _FakeResp()

            expected_map = {
                "en": "english",
                "ru": "russian",
                "uk": "ukrainian",
                "de": "german",
                "es": "spanish",
                "pt-br": "brazilian",
                "zh-cn": "schinese",
            }
            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                for code, steam_name in expected_map.items():
                    seen_urls.clear()
                    mod.Plugin._fetch_about(123, language=code)
                    self.assertEqual(len(seen_urls), 1)
                    self.assertIn(f"&l={steam_name}&", seen_urls[0], f"lang={code} url={seen_urls[0]}")
        finally:
            if old_decky is None:
                sys.modules.pop("decky", None)
            else:
                sys.modules["decky"] = old_decky
            if old_hltb is None:
                sys.modules.pop("hltb", None)
            else:
                sys.modules["hltb"] = old_hltb


if __name__ == "__main__":
    unittest.main()
