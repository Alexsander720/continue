"""Tests for SILENT HILL 2 (2124490) Live SVG ECG & Survival Dossier public port."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "plugin"
INDEX_JS = PLUGIN_DIR / "dist" / "index.js"
DECK_JS_TEST = ROOT / "tests" / "deck" / "sh2_ecg_dossier.cjs"

LOCALES = ("en", "ru", "uk", "de", "es", "pt-br", "zh-cn")


def test_every_group_counter_has_proven_source(tmp_path, monkeypatch):
    sys.path.insert(0, str(PLUGIN_DIR / 'py_modules'))
    from ddsaves import silent_hill_2 as sh2
    path = tmp_path / 'fixture.sav'
    path.write_bytes(b'fixture')
    monkeypatch.setattr(sh2, 'find', lambda *args: path)
    monkeypatch.setattr(sh2.reader, 'state', lambda *args: {
        'items': {'HealthDrink': 1, 'Syringe': 1, 'Pistol': 1, 'HandgunAmmo': 2,
                  'ShotgunAmmo': 4, 'LetterFromMary': 1},
        'health': 65, 'location_tag': '', 'ammo_loaded': {'Pistol': 3},
    })
    card = sh2.read(path)
    counters = {person['key']: person for fact in card['facts']
                for group in fact.get('groups', []) for person in group.get('people', [])}
    assert {'sh2:health', 'sh2:drinks', 'sh2:syringes', 'sh2:w:Pistol',
            'sh2:a:ShotgunAmmo', 'sh2:item:LetterFromMary'} <= counters.keys()
    assert counters['sh2:w:Pistol']['value'] == '3+2'
    for key in counters:
        assert card['fact_sources'].get(key) in card['proven'], key
    source = card['fact_sources']['sh2:w:Pistol']
    weapon = card['progress'][source]['weapons'][0]
    assert (weapon['id'], weapon['loaded'], weapon['reserve']) == ('Pistol', 3, 2)

SH2_KEYS = (
    "sh2_vital_fine",
    "sh2_vital_caution",
    "sh2_vital_danger",
    "sh2_vital_critical",
    "sh2_vital_unknown",
    "sh2_condition_label",
    "sh2_dossier_label",
    "sh2_vitals_tab",
    "sh2_pocket_tab",
    "sh2_drinks_label",
    "sh2_syringes_label",
    "sh2_weapons_label",
    "sh2_pocket_label",
    "sh2_photos_label",
    "sh2_memos_label",
    "sh2_maps_label",
    "sh2_glimpses_label",
    "sh2_kills_label",
    "sh2_distance_label",
)


from contextlib import contextmanager


@contextmanager
def _load_plugin_main(runtime_dir: Path):
    fake_decky = types.ModuleType("decky")
    fake_decky.DECKY_PLUGIN_RUNTIME_DIR = str(runtime_dir)
    fake_decky.DECKY_PLUGIN_DIR = str(PLUGIN_DIR)
    fake_decky.DECKY_USER_HOME = str(runtime_dir)
    fake_decky.logger = types.SimpleNamespace(
        info=lambda *a, **k: None,
        warning=lambda *a, **k: None,
        error=lambda *a, **k: None,
        debug=lambda *a, **k: None,
    )
    old_decky = sys.modules.get("decky")
    old_aiohttp = sys.modules.get("aiohttp")
    py_mods = str(PLUGIN_DIR / "py_modules")
    added_path = py_mods not in sys.path
    if added_path:
        sys.path.insert(0, py_mods)
    sys.modules["decky"] = fake_decky
    if "aiohttp" not in sys.modules:
        fake_aiohttp = types.ModuleType("aiohttp")
        fake_aiohttp.ClientSession = object
        fake_aiohttp.ClientTimeout = lambda **kw: None
        sys.modules["aiohttp"] = fake_aiohttp
    try:
        spec = importlib.util.spec_from_file_location("test_sh2_plugin_main", PLUGIN_DIR / "main.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        yield mod
    finally:
        if added_path and py_mods in sys.path:
            sys.path.remove(py_mods)
        if old_decky is None:
            sys.modules.pop("decky", None)
        else:
            sys.modules["decky"] = old_decky
        if old_aiohttp is None:
            sys.modules.pop("aiohttp", None)
        else:
            sys.modules["aiohttp"] = old_aiohttp


class Sh2EcgDossierTests(unittest.TestCase):
    def test_strip_icons_removes_all_filesystem_paths_recursively(self):
        with tempfile.TemporaryDirectory() as tmp, _load_plugin_main(Path(tmp)) as mod:
            raw = {
                "health": 88,
                "drinks": 4,
                "drinks_icon_rel": "ddsaves/data/silent_hill_2_icons/drink.png",
                "syringes_icon_rel": "ddsaves/data/silent_hill_2_icons/syringe.png",
                "equipment": {
                    "flashlight": True,
                    "flashlight_icon_rel": "ddsaves/data/silent_hill_2_icons/flash.png",
                    "radio": True,
                    "radio_icon_rel": "ddsaves/data/silent_hill_2_icons/radio.png",
                },
                "weapons": [
                    {"id": "Pistol", "name": "Handgun", "total_ammo": 22, "icon_rel": "ddsaves/data/silent_hill_2_icons/pistol.png"}
                ],
                "pocket": [
                    {"id": "PhotoOfMary", "name": "Mary's Photo", "qty": 1, "icon_rel": "a.png", "icon_hi": "b.png"}
                ],
            }
            clean = mod._sh2_strip_icons(raw)
            dumped = json.dumps(clean)
            for forbidden in ("icon_rel", "icon_hi", "drinks_icon_rel", "syringes_icon_rel", "radio_icon_rel", "flashlight_icon_rel", ".png"):
                self.assertNotIn(forbidden, dumped)
            self.assertEqual(clean["health"], 88)
            self.assertEqual(clean["weapons"][0]["name"], "Handgun")
            self.assertEqual(clean["pocket"][0]["name"], "Mary's Photo")

    def test_get_card_exposes_sanitized_sh2_dossier_and_respects_sfw(self):
        with tempfile.TemporaryDirectory() as tmp, _load_plugin_main(Path(tmp)) as mod:
            plugin = mod.Plugin()
            sample_dossier = {
                "health": 100,
                "drinks": 3,
                "syringes": 1,
                "drinks_icon_rel": "secret/path.png",
                "weapons": [{"id": "IronPipe", "name": "Steel Pipe", "kind": "melee", "icon_rel": "pipe.png"}],
                "pocket": [{"id": "LetterFromMary", "name": "Letter from Mary", "qty": 1, "icon_hi": "mary.png"}],
                "photos": {"got": 5, "total": 26},
                "glimpses": {"got": 2, "total": 26},
                "memos": {"got": 12},
                "maps": {"got": 2},
                "stats": {"kills_total": 14, "distance_km": 1.4},
            }
            fake_local = {
                "facts": [],
                "save": {"place": "Wood Side Apartments", "progress": {"sh2_dossier": sample_dossier}},
            }

            async def _save(appid, places=None):   # never the save of the person who runs the tests
                return fake_local if int(appid) == 2124490 else None

            plugin._read_card_save = _save
            plugin._hub_card = lambda appid, name="": None

            async def _settings_default():
                return dict(mod.DEFAULTS)

            async def _settings_sfw():
                return {**mod.DEFAULTS, "sfw_mode": True, "sfw_hidden_appids": [2124490]}

            # Normal SH2 card gets sanitized sh2_dossier + available_facts sh2_ecg toggle
            plugin.get_settings = _settings_default
            card = asyncio.run(plugin.get_card(2124490, "SILENT HILL 2"))
            self.assertIn("sh2_dossier", card)
            self.assertEqual(card["sh2_dossier"]["health"], 100)
            self.assertTrue(any(f.get("id") == "sh2_ecg" and not f.get("hidden") for f in card.get("available_facts", [])))
            self.assertNotIn("icon_rel", json.dumps(card["sh2_dossier"]))
            self.assertNotIn("icon_hi", json.dumps(card["sh2_dossier"]))
            self.assertNotIn("drinks_icon_rel", json.dumps(card["sh2_dossier"]))

            # Hiding sh2_ecg via Per-Game Card Customizer suppresses sh2_dossier while keeping available_facts entry
            asyncio.run(plugin.set_card_layout(2124490, {"hidden_facts": ["sh2_ecg"]}))
            hidden_card = asyncio.run(plugin.get_card(2124490, "SILENT HILL 2"))
            self.assertNotIn("sh2_dossier", hidden_card)
            self.assertTrue(any(f.get("id") == "sh2_ecg" and f.get("hidden") for f in hidden_card.get("available_facts", [])))
            asyncio.run(plugin.reset_card_layout(2124490))

            # SFW hidden suppresses sh2_dossier
            plugin.get_settings = _settings_sfw
            sfw_card = asyncio.run(plugin.get_card(2124490, "SILENT HILL 2"))
            self.assertTrue(sfw_card.get("sfw_hidden"))
            self.assertNotIn("sh2_dossier", sfw_card)

            # Non-SH2 game does not receive sh2_dossier
            plugin.get_settings = _settings_default
            other_card = asyncio.run(plugin.get_card(504230, "Celeste"))
            self.assertNotIn("sh2_dossier", other_card)

    def test_frontend_and_i18n_seven_locale_parity(self):
        js = INDEX_JS.read_text(encoding="utf-8")
        for symbol in ("Sh2EcgSvg", "Sh2DossierModal", "Sh2EcgPill", "SH2_ECG_CSS", "sh2VitalMeta"):
            self.assertIn(symbol, js)
        for loc in LOCALES:
            self.assertIn(f'Object.assign(I18N["{loc}"]', js)
        for key in SH2_KEYS:
            self.assertGreaterEqual(js.count(f'"{key}"'), len(LOCALES), f"{key} missing from some JS locales")

    def test_node_deck_sh2_ecg_dossier_smoke(self):
        res = subprocess.run(["node", str(DECK_JS_TEST)], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, msg=res.stdout + "\n" + res.stderr)


if __name__ == "__main__":
    unittest.main()


def test_modal_viewport_focus_portal_and_native_fallback():
    import pytest
    pw = pytest.importorskip('playwright.sync_api')
    source = INDEX_JS.read_text(encoding='utf-8')
    sh2 = source[source.index('// SH2 ECG vital monitor and survival dossier'):source.index('function GameHubPanel(')]
    harness = r"""
let effects=[], cleanups=[];
const useRef=value=>({current:value});
const useState=value=>[value,()=>{}];
const useEffect=fn=>effects.push(fn);
const DFL={Focusable:'div'};
const t=k=>k, log=()=>{}, call=()=>new Promise(()=>{});
const withUnit=n=>String(n), intlLocale=()=> 'en-US';
const h=(type,props,...children)=>{
 if(typeof type==='function')return type(props||{});
 const node=document.createElement(type); props=props||{};
 for(const [key,value] of Object.entries(props)) {
  if(key==='ref')value.current=node;
  else if(key==='style')Object.assign(node.style,value);
  else if(key==='onClick')node.onclick=value;
  else if(key==='onCancel')node.oncancel=value;
  else if(key==='className')node.className=value;
  else if(key==='tabIndex')node.tabIndex=value;
  else if(key==='role'||key.startsWith('aria-'))node.setAttribute(key,value);
 }
 for(const child of children.flat(Infinity))if(child!=null&&child!==false)node.append(child instanceof Node?child:String(child));
 return node;
};
"""
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(headless=True)
        page = browser.new_page()
        for width, height in ((1280, 800), (853, 533), (3440, 1440)):
            page.set_viewport_size({'width': width, 'height': height})
            for portal in (False, True):
                for modal in ('TrophyModal', 'Sh2DossierModal'):
                    page.set_content('<button id="opener">Open</button><div class="gh-factbar" style="transform:scale(.7);width:400px;height:40px;overflow:hidden"></div>')
                    result = page.evaluate("(() => {" + harness + sh2 + r"""
return (() => {
 const opener=document.querySelector('#opener');opener.focus();
 window.SP_REACTDOM=PORTAL ? {createPortal(node,host){host.append(node);return document.createComment('portal');}} : undefined;
 const close=()=>{for(const fn of cleanups.reverse())fn?.();document.querySelector('dialog')?.remove();};
 const node=MODAL({appid:1,name:'Fixture',summary:{unlocked:1,total:2},dossier:{health:85},onClose:close});
 document.querySelector('.gh-factbar').append(node);
 for(const effect of effects)cleanups.push(effect());
 const dialog=document.querySelector('dialog'),box=dialog.querySelector('[class$="-box"]');
 const rect=n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width,height:r.height};};
 const first=dialog.querySelector('[tabindex="0"]');
 return {overlay:rect(dialog),box:rect(box),focused:document.activeElement===first,
  modal:dialog.getAttribute('aria-modal'),role:dialog.getAttribute('role'),portal:dialog.parentElement===document.body};
})()
})()
""".replace('PORTAL', str(portal).lower()).replace('MODAL', modal))
                    assert result['role'] == 'dialog' and result['modal'] == 'true'
                    assert result['focused']
                    assert result['portal'] == portal
                    assert abs(result['overlay']['width'] - width) < 1
                    assert abs(result['overlay']['height'] - height) < 1
                    assert 0 <= result['box']['x'] and result['box']['right'] <= width
                    assert 0 <= result['box']['y'] and result['box']['bottom'] <= height
                    assert page.evaluate("document.elementFromPoint(1,1).matches('dialog')")
                    page.keyboard.press('Shift+Tab')
                    assert page.evaluate("document.querySelector('dialog').contains(document.activeElement)")
                    page.keyboard.press('Tab')
                    assert page.evaluate("document.querySelector('dialog [tabindex=\"0\"]') === document.activeElement")
                    page.keyboard.press('Escape')
                    assert page.locator('dialog').count() == 0
                    assert page.locator('#opener').evaluate('node => document.activeElement === node')
        browser.close()
