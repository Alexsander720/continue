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
            self.assertEqual(_common.lang(), "ru")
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
                self.assertTrue(ui_i18n.stamina_value(1))
                self.assertTrue(ui_i18n.stamina_value(3))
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
  for (const st of ['no_save', 'unsupported', 'reader_error']) {
    if (!ctx.EMPTY_TEXT[l][st]) throw new Error('Empty EMPTY_TEXT.' + l + '.' + st);
  }
  ctx.setL(l);
  if (!ctx.t('achievements')) throw new Error('t failed for ' + l);
  if (!ctx.ago(Math.floor(Date.now() / 1000) - 5 * 86400)) throw new Error('ago failed for ' + l);
  if (!ctx.dateRu(1700000000)) throw new Error('dateRu failed for ' + l);
  if (!ctx.hours(12.5)) throw new Error('hours failed for ' + l);
  if (!ctx.emptyMessage({ progress_state: 'no_save' }, l)) throw new Error('emptyMessage failed for ' + l);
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
console.log('JS_I18N_PARITY_OK', langs.length, enKeys.length, enPcKeys.length);
"""
        proc = subprocess.run(["node", "-e", node_check, str(ROOT)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("JS_I18N_PARITY_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
