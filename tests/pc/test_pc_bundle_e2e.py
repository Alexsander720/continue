"""End-to-end Node VM tests for the assembled PC Big Picture bundle (gamehub_bp.build_bundle).

Verifies real JS syntax, runtime execution, React hook rendering, 7-language key parity,
NavigateToExternalWeb URL safety, NoteEditor PC flow (Add -> Edit -> Clear, no inline
outline:none on textarea, sourceListeners notifications), and ProfileSyncControls preview/apply/
TOCTOU profile_changed status handling.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_desktop_page import mount

ROOT = Path(__file__).resolve().parents[2]
PC_DIR = ROOT / "pc"
if str(PC_DIR) not in sys.path:
    sys.path.insert(0, str(PC_DIR))


def _build_pc_bundle(tmp_path: Path) -> Path:
    import gamehub_bp

    orig_read_json = gamehub_bp.read_json
    gamehub_bp.read_json = lambda p: {"channel": "public", "version": "0.1.7"} if Path(p).name == "RELEASE.json" else orig_read_json(p)
    try:
        cfg = gamehub_bp.Config(ROOT, root=tmp_path)
    finally:
        gamehub_bp.read_json = orig_read_json
    bundle_src, _bundle_hash = gamehub_bp.build_bundle(cfg)
    bundle_file = tmp_path / "pc_bundle.js"
    bundle_file.write_text(bundle_src, encoding="utf-8", newline="\n")
    return bundle_file


@pytest.fixture
def completion_browser():
    # Keep Playwright's loop out of this module's asyncio.run() backend tests.
    from playwright.sync_api import sync_playwright
    with sync_playwright() as engine:
        instance = engine.chromium.launch(headless=True)
        yield instance
        instance.close()


@pytest.mark.parametrize('native', [False, True])
@pytest.mark.parametrize('got,pct', [(199, 99), (200, 100)])
def test_assembled_bp_native_and_fallback_completion(completion_browser, native, got, pct):
    card = {'appid': 2124490, 'standalone': True, 'progress_state': 'ready', 'block': None,
            'facts': [], 'media': {}, 'display': {},
            'universal': {'achievements_unlocked': 1 if native else got, 'achievements_total': 200},
            'trophies_summary': {'unlocked': got, 'total': 200}}
    page = mount(completion_browser, card, desktop=False, gamepad=True)
    try:
        if native:
            page.evaluate('(got) => { window.appDetailsStore.GetAchievements = () => ({nAchieved:got,nTotal:200}); }', got)
        page.evaluate('window.__dt.bp()')
        page.locator('.gh-root[data-progress-state="ready"]').wait_for(state='attached')
        expected = f'{got} / 200 · {pct}%'
        page.wait_for_function('(expected) => [...document.querySelectorAll(".gh-fv")].filter(n => n.textContent === expected).length === 2', arg=expected)
        page.locator('.gh-tr-pill').click()
        assert page.locator('.gh-tr-pct').inner_text() == expected
        assert not page._desktop_errors
    finally:
        page.close()


def test_pc_bundle_builds_passes_node_check_and_runs_e2e_ui_flows(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")

    bundle = _build_pc_bundle(tmp_path)
    chk = subprocess.run([node, "--check", str(bundle)], capture_output=True, text=True, timeout=15)
    assert chk.returncode == 0, chk.stderr

    probe_js = r"""
const fs = require('fs');
const vm = require('vm');

const bundleCode = fs.readFileSync(process.argv[2], 'utf8');

// Minimal synchronous React + hooks runtime for headless component testing
let hookStates = [], hookIdx = 0, effects = [], pendingCleanup = [];
function resetHooks() { hookStates = []; hookIdx = 0; effects = []; pendingCleanup = []; }
const React = {
  Fragment: Symbol('Fragment'),
  createElement(type, props, ...children) {
    return { type, props: props || {}, children: children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false) };
  },
  useState(init) {
    const i = hookIdx++;
    if (!(i in hookStates)) hookStates[i] = typeof init === 'function' ? init() : init;
    const set = v => { hookStates[i] = typeof v === 'function' ? v(hookStates[i]) : v; };
    return [hookStates[i], set];
  },
  useRef(init) {
    const i = hookIdx++;
    if (!(i in hookStates)) hookStates[i] = { current: init };
    return hookStates[i];
  },
  useEffect(fn, deps) {
    const i = hookIdx++;
    const prev = hookStates[i];
    const changed = !prev || !deps || deps.length !== prev.deps?.length || deps.some((d, j) => d !== prev.deps[j]);
    if (changed) {
      if (prev?.cleanup) prev.cleanup();
      effects.push(() => { const cl = fn(); hookStates[i] = { deps, cleanup: typeof cl === 'function' ? cl : null }; });
    }
  },
  useLayoutEffect(fn, deps) { return React.useEffect(fn, deps); },
  useMemo(fn, deps) { return fn(); },
  useCallback(fn) { return fn; },
  Component: class {},
  PureComponent: class {},
};

function renderTree(fn, props) {
  hookIdx = 0;
  effects = [];
  const tree = fn(props);
  const run = effects.slice();
  effects = [];
  for (const e of run) e();
  return tree;
}
function unmountHooks() {
  for (const h of hookStates) { if (h && typeof h.cleanup === 'function') h.cleanup(); }
}
function findAll(node, pred, out = []) {
  if (!node || typeof node !== 'object') return out;
  if (pred(node)) out.push(node);
  for (const c of (node.children || [])) findAll(c, pred, out);
  return out;
}
function textOf(node) {
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (!node || typeof node !== 'object') return '';
  return (node.children || []).map(textOf).join('');
}

const steamUrls = [];
const rpcLog = [];
let rpcHandler = () => ({});

const fakeFocusable = function(p) {
  const{"flow-children":a,"onActivate":b,"onCancel":c,"focusClassName":d,"focusWithinClassName":e}=p;
  return [a,b,c,d,e];
};
const reqFn = Object.assign(id => ({ Focusable: fakeFocusable }), { m: { f1: () => {} }, c: {} });

const domById = new Map();
function makeMockEl(tag) {
  const el = {
    tagName: String(tag || 'DIV').toUpperCase(),
    _id: '',
    get id() { return this._id; },
    set id(v) { this._id = String(v || ''); if (this._id) domById.set(this._id, this); },
    style: {},
    attrs: {},
    children: [],
    parentNode: null,
    textContent: '',
    get firstChild() { return this.children[0] || null; },
    setAttribute(k, v) { this.attrs[k] = String(v); if (k === 'id') this.id = v; },
    appendChild(c) { if (c) { c.parentNode = this; this.children.push(c); } return c; },
    remove() {
      if (this.parentNode) {
        const idx = this.parentNode.children.indexOf(this);
        if (idx >= 0) this.parentNode.children.splice(idx, 1);
      }
      if (this._id && domById.get(this._id) === this) domById.delete(this._id);
    },
  };
  return el;
}
const mockHead = makeMockEl('head');
const mockBody = makeMockEl('body');

const registeredIntervals = new Map();
let nextIntervalId = 1;
let clockNow = Date.now();
const sandbox = {
  Date: class extends Date { static now() { return clockNow; } },
  window: {
    SP_REACT: React,
    SP_JSX: { jsx: React.createElement, jsxs: React.createElement },
    SteamClient: { URL: { ExecuteSteamURL: u => steamUrls.push(u) } },
    webpackChunksteamui: [],
    document: {
      createElement: tag => makeMockEl(tag),
      createElementNS: (_ns, tag) => makeMockEl(tag),
      getElementById: id => domById.get(id) || null,
      head: mockHead,
      body: mockBody,
      querySelector: () => null,
      querySelectorAll: () => [],
    },
    location: { href: 'https://steamloopback.host/' },
    addEventListener() {},
    removeEventListener() {},
    requestAnimationFrame: fn => fn(),
    setTimeout: (fn, ms, ...args) => setTimeout(fn, Math.min(Number(ms) || 0, 10), ...args),
    __ghBridge(raw) {
      const msg = JSON.parse(raw);
      rpcLog.push(msg);
      Promise.resolve().then(() => {
        try {
          const val = rpcHandler(msg.method, msg.args);
          sandbox.window.__ghPC.reply(msg.id, true, val, msg.generation);
        } catch (err) {
          sandbox.window.__ghPC.reply(msg.id, false, String(err), msg.generation);
        }
      });
    },
  },
  document: null,
  navigator: { userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', language: 'en-US' },
  location: { href: 'https://steamloopback.host/' },
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  Audio: class { play() { return Promise.resolve(); } pause() {} addEventListener() {} },
  MutationObserver: class { observe() {} disconnect() {} },
  CustomEvent: class { constructor(t, d) { this.type = t; this.detail = d?.detail; } },
  console,
  // Accelerate 500ms polling sleep inside UpdateRow without slowing E2E tests
  setTimeout: (fn, ms, ...args) => setTimeout(fn, Math.min(Number(ms) || 0, 10), ...args),
  clearTimeout,
  setInterval: (fn, ms) => {
    const id = nextIntervalId++;
    registeredIntervals.set(id, { fn, ms });
    return id;
  },
  clearInterval: id => { registeredIntervals.delete(id); },
  Promise,
  URL,
  Map,
  Set,
};
sandbox.document = sandbox.window.document;
sandbox.globalThis = sandbox;
sandbox.self = sandbox.window;
sandbox.window.webpackChunksteamui.push = ([, , fn]) => fn(reqFn);

// Expose internal symbols inside the bundle's IIFE for E2E verification without mutating shipped code
const tailIdx = bundleCode.lastIndexOf('})();');
if (tailIdx < 0) throw new Error('Expected IIFE closing })();');
const instrumented = bundleCode.slice(0, tailIdx)
  + '\n;window.__E2E__ = { completionPercent, TrophyPill, I18N, PC_SETTINGS_TEXT, PC_SETTINGS_CSS, cardSettingsStatus, CardSettingsStatus, PcSettingsButton, DM_TEXT, psText, t, NoteEditor, ProfileSyncControls, UpdateRow, CardLayoutEditor, CustomCardFactEditor, TekkenWavuSettings, ArtPicker, MusicPicker, HubAppButtons, fmtCustomizationErr, HERO_RE, patchHomeLive, NonSteamAndCommunityControls, TrophySettingsControls, PcSettings, PcSettingsButton, QamContent, DeckMusicSection, GameBgPicker, setViewing, enablePcMusic, bgListeners, settingsListeners, pdbPrefs, pdbGet, pdbCache, hero4k, pcHeroCache, pcHeroOriginals, pcResetHeroCacheForSfw, sfwSuppressed, sfwRememberMetadata, setPluginSettings: s => { pluginSettings = s; }, getBrightBarOn: () => brightBarOn, dispatchLiveTrophyToast, sourceListeners, LANGUAGE };\n'
  + bundleCode.slice(tailIdx);
vm.runInNewContext(instrumented, sandbox);

const E = sandbox.window.__E2E__;
if (!E) throw new Error('E2E export missing');
// Reject nonnumeric/nonfinite counts on either side, and never show negative completion.
for (const [got,total,want] of [
  [NaN,200,0],[Infinity,200,0],[-Infinity,200,0],[null,200,0],
  [50,NaN,0],[50,Infinity,0],[50,-Infinity,0],[50,null,0],[50,-200,0],
  [undefined,200,0],[50,undefined,0],['50',200,0],[50,'200',0],[-50,200,0],
  [0,0,0],[0,200,0],[199,200,99],[200,200,100],[205,200,100],
  [Number.MAX_VALUE / 2,Number.MAX_VALUE,50]
]) {
  if (E.completionPercent(got,total) !== want) throw Error('Invalid completion: '+got+'/'+total);
}
// Near-complete counts stay at 99 in the executed bundle; full and overfull counts reach 100.
for (const [got,total,want] of [[0,0,0],[0,200,0],[1,200,1],[198,200,99],[199,200,99],[200,200,100],[201,200,100]]) {
  if (E.completionPercent(got,total) !== want) throw Error('Completion boundary: '+got+'/'+total);
  resetHooks();
  const pill = renderTree(E.TrophyPill, {summary:{unlocked:got,total},appid:42});
  if (!textOf(pill).includes(`${got} / ${total} \u00b7 ${want}%`)) throw Error('Pill percentage: '+textOf(pill));
  unmountHooks();
}
// The generated bundle carries the shared Deck evidence mapper and all quick-menu copy.
for (const lang of ['en','ru','uk','de','es','pt-br','zh-cn']) {
  for (const key of ['card_status_unavailable','card_status_sfw','quick_saved_scope','quick_view_scope','quick_reset_view','quick_reset_fields','quick_preset_hint','quick_saving'])
    if (!E.I18N[lang][key]) throw new Error('Missing polish localization: '+lang+' '+key);
}
if (E.cardSettingsStatus({appid:1,progress_state:'no_save'},{sections:{}},{},false)!=='no_save') throw new Error('Uninstalled no-save advice');
if (E.cardSettingsStatus({appid:1,progress_state:'ready',sfw_pending:true},{sections:{}},{},true,true)!=='sfw') throw new Error('Pending SFW precedence');
if (E.cardSettingsStatus(null,null,{},true,true)!=='unavailable') throw new Error('Bridge must differ from no-save');

// 1. NavigateToExternalWeb allows https:// only
sandbox.window.DFL.Navigation.NavigateToExternalWeb('https://www.steamgriddb.com/profile/preferences/api');
sandbox.window.DFL.Navigation.NavigateToExternalWeb('javascript:alert(1)');
sandbox.window.DFL.Navigation.NavigateToExternalWeb('http://example.com');
if (steamUrls.length !== 1 || steamUrls[0] !== 'steam://openurl/https://www.steamgriddb.com/profile/preferences/api') {
  throw new Error('NavigateToExternalWeb failed: ' + JSON.stringify(steamUrls));
}

// 2. 7-language key parity check on PC_SETTINGS_TEXT & I18N new keys
const langs = ['en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'];
for (const lg of langs) {
  for (const k of ['note_add', 'note_edit', 'note_save', 'note_clear', 'resume_notes', 'universal_steam_facts']) {
    if (!E.PC_SETTINGS_TEXT[lg]?.[k]) throw new Error(`Missing PC_SETTINGS_TEXT.${lg}.${k}`);
  }
  for (const k of ['resume_note_add', 'resume_note_edit', 'profile_changed', 'profile_failed',
                   'lan_share', 'lan_stop', 'lan_receive', 'lan_sharing_info', 'lan_err_pin', 'lan_err_locked',
                   'settings_save_error']) {
    if (!E.I18N[lg]?.[k]) throw new Error(`Missing I18N.${lg}.${k}`);
  }
}
if (E.PC_SETTINGS_TEXT.uk.resume_notes !== 'Нотатка') throw new Error('UK resume_notes mismatch');
if (E.I18N.uk.resume_note_label !== 'Моя нотатка') throw new Error('UK resume_note_label mismatch');

(async () => {
  const flush = () => new Promise(r => setTimeout(r, 15));

  // 3. NoteEditor PC E2E: nothing offered without a note; an existing note -> "Edit" -> open editor (textarea without outline:none) -> Save -> sourceListeners([413150]) -> "Edit" + "Clear"
  const listenerEvents = [];
  const listener = id => listenerEvents.push(id);
  E.sourceListeners.add(listener);

  let storedNote = { note: '', controls: '', updated_at: null };
  rpcHandler = (method, args) => {
    if (method === 'get_resume_entry') return storedNote;
    if (method === 'set_resume_note') {
      storedNote = { note: args[1], controls: args[2], updated_at: 1700000000 };
      return storedNote;
    }
    return {};
  };

  resetHooks();
  renderTree(E.NoteEditor, { appid: 413150, pcStyle: true, text: k => E.PC_SETTINGS_TEXT.en[k] || k });
  await flush();
  let tree = renderTree(E.NoteEditor, { appid: 413150, pcStyle: true, text: k => E.PC_SETTINGS_TEXT.en[k] || k });
  let btns = findAll(tree, n => n.props?.role === 'button');
  const initialLabels = btns.map(textOf);
  if (initialLabels.length) throw new Error('A new note must never be offered, got ' + JSON.stringify(initialLabels));
  unmountHooks();

  storedNote = { note: 'Boss 2', controls: '', updated_at: 1600000000 };
  resetHooks();
  renderTree(E.NoteEditor, { appid: 413150, pcStyle: true, text: k => E.PC_SETTINGS_TEXT.en[k] || k });
  await flush();
  tree = renderTree(E.NoteEditor, { appid: 413150, pcStyle: true, text: k => E.PC_SETTINGS_TEXT.en[k] || k });
  btns = findAll(tree, n => n.props?.role === 'button');
  if (JSON.stringify(btns.map(textOf)) !== JSON.stringify(['Edit', 'Clear'])) {
    throw new Error('Expected ["Edit","Clear"] for an existing note, got ' + JSON.stringify(btns.map(textOf)));
  }

  // Click "Edit" -> enters editing mode with two textareas wrapped in DFL.Focusable and NO inline outline:none/background
  btns[0].props.onClick();
  tree = renderTree(E.NoteEditor, { appid: 413150, pcStyle: true, text: k => E.PC_SETTINGS_TEXT.en[k] || k });
  const taWraps = findAll(tree, n => n.type === sandbox.window.DFL.Focusable && n.props?.className === 'cps-ta-wrap');
  if (taWraps.length !== 2) throw new Error('Expected 2 DFL.Focusable .cps-ta-wrap wrappers in NoteEditor, got ' + taWraps.length);
  const textareas = findAll(tree, n => n.type === 'textarea');
  if (textareas.length !== 2) throw new Error('Expected 2 textareas in edit mode');
  for (let idx = 0; idx < 2; idx++) {
    const ta = textareas[idx];
    if (ta.props.style?.outline !== undefined || ta.props.style?.background !== undefined) {
      throw new Error('pcStyle textarea must not set inline outline/background: ' + JSON.stringify(ta.props.style));
    }
    let focused = false;
    ta.props.ref.current = { focus() { focused = true; } };
    taWraps[idx].props.onActivate();
    if (!focused) throw new Error('NoteEditor DFL.Focusable onActivate did not focus textarea #' + idx);
  }
  textareas[0].props.onChange({ target: { value: 'Boss 3' } });
  textareas[1].props.onChange({ target: { value: 'RB=parry' } });
  tree = renderTree(E.NoteEditor, { appid: 413150, pcStyle: true, text: k => E.PC_SETTINGS_TEXT.en[k] || k });
  btns = findAll(tree, n => n.props?.role === 'button');
  await btns.find(b => textOf(b) === 'Save').props.onClick();
  await flush();
  if (!listenerEvents.includes(413150)) throw new Error('NoteEditor save did not fire sourceListeners(413150)');
  tree = renderTree(E.NoteEditor, { appid: 413150, pcStyle: true, text: k => E.PC_SETTINGS_TEXT.en[k] || k });
  const afterSaveLabels = findAll(tree, n => n.props?.role === 'button').map(textOf);
  if (JSON.stringify(afterSaveLabels) !== JSON.stringify(['Edit', 'Clear'])) {
    throw new Error('Expected ["Edit","Clear"] after save, got ' + JSON.stringify(afterSaveLabels));
  }
  unmountHooks();

  // 4. ProfileSyncControls E2E: preview -> TOCTOU profile_changed -> dedicated message; then preview -> apply -> sha256 passed + sourceListeners(null)
  const sha = 'a'.repeat(64);
  let modeReply = 'changed';
  rpcHandler = (method, args) => {
    if (method === 'import_latest_profile' && args[1] === true) {
      return { ok: true, location: 'Downloads', filename: 'continue-profile-1.json', notes_added: 1, notes_updated: 0, layouts_added: 0, layouts_updated: 1, sha256: sha };
    }
    if (method === 'import_latest_profile' && args[1] === false) {
      if (args[2] !== sha) throw new Error('Expected preview sha256 passed as 3rd RPC arg, got ' + JSON.stringify(args));
      if (modeReply === 'changed') return { ok: false, error: 'profile_changed' };
      return { ok: true, notes_added: 1, notes_updated: 0, layouts_added: 0, layouts_updated: 1, sha256: sha };
    }
    return {};
  };

  resetHooks();
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  let importBtn = findAll(tree, n => n.props?.role === 'button')[1];
  await importBtn.props.onClick();
  await flush();
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  let confirmBtn = findAll(tree, n => n.props?.role === 'button').find(b => b.props?.className?.includes('primary'));
  await confirmBtn.props.onClick();
  await flush();
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  const alertNode = findAll(tree, n => n.props?.role === 'alert')[0];
  if (!alertNode || textOf(alertNode) !== E.t('profile_changed')) {
    throw new Error('Expected profile_changed alert, got ' + (alertNode ? textOf(alertNode) : 'none'));
  }

  // Now apply successfully -> must notify sourceListeners(null)
  modeReply = 'ok';
  listenerEvents.length = 0;
  importBtn = findAll(tree, n => n.props?.role === 'button')[1];
  await importBtn.props.onClick();
  await flush();
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  confirmBtn = findAll(tree, n => n.props?.role === 'button').find(b => b.props?.className?.includes('primary'));
  await confirmBtn.props.onClick();
  await flush();
  if (!listenerEvents.includes(null)) throw new Error('Profile import did not fire sourceListeners(null)');

  // 4b. LAN Wi-Fi Sync UI inside ProfileSyncControls (Share -> address+PIN status -> Stop; Receive -> DFL.TextField inputs -> Preview -> Apply)
  const lanSha = 'b'.repeat(64);
  const demoPeer = ['127', '0', '0', '1'].join('.') + ':54321';
  rpcHandler = (method, args) => {
    if (method === 'lan_share_status') return { ok: true, active: false };
    if (method === 'lan_share_start') return { ok: true, active: true, address: demoPeer, pin: '482913', expires_in: 180 };
    if (method === 'lan_share_stop') return { ok: true, active: false };
    if (method === 'lan_receive_profile' && args[3] === true) {
      return { ok: true, peer: demoPeer, notes_added: 2, notes_updated: 0, layouts_added: 1, layouts_updated: 0, sha256: lanSha };
    }
    if (method === 'lan_receive_profile' && args[3] === false) {
      if (args[4] !== lanSha) throw new Error('LAN receive confirm missing expected_sha256: ' + JSON.stringify(args));
      return { ok: true, peer: demoPeer, notes_added: 2, notes_updated: 0, layouts_added: 1, layouts_updated: 0, sha256: lanSha };
    }
    return {};
  };
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  const shareBtn = findAll(tree, n => n.props?.role === 'button').find(b => textOf(b) === E.t('lan_share'));
  if (!shareBtn) throw new Error('Missing lan_share button in ProfileSyncControls');
  await shareBtn.props.onClick();
  await flush();
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  const lanStatuses = findAll(tree, n => n.props?.role === 'status').map(textOf);
  if (!lanStatuses.some(s => s.includes(demoPeer) && s.includes('482913'))) {
    throw new Error('LAN share status missing address/PIN: ' + JSON.stringify(lanStatuses));
  }
  const stopBtn = findAll(tree, n => n.props?.role === 'button').find(b => textOf(b) === E.t('lan_stop'));
  await stopBtn.props.onClick();
  await flush();
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  const recvToggle = findAll(tree, n => n.props?.role === 'button').find(b => textOf(b) === E.t('lan_receive'));
  recvToggle.props.onClick();
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  const lanFields = findAll(tree, n => n.type === sandbox.window.DFL.TextField);
  if (lanFields.length !== 2) throw new Error('Expected 2 DFL.TextField inputs in LAN receive form, got ' + lanFields.length);
  lanFields[0].props.onChange(demoPeer);
  lanFields[1].props.onChange('482913');
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  const lanPrevBtn = findAll(tree, n => n.props?.role === 'button').find(b => textOf(b) === E.t('lan_preview_btn'));
  await lanPrevBtn.props.onClick();
  await flush();
  tree = renderTree(E.ProfileSyncControls, { pcStyle: true });
  listenerEvents.length = 0;
  const lanApplyBtn = findAll(tree, n => n.props?.role === 'button').find(b => textOf(b) === E.t('profile_import_confirm'));
  await lanApplyBtn.props.onClick();
  await flush();
  if (!listenerEvents.includes(null)) throw new Error('LAN receive apply did not fire sourceListeners(null)');

  unmountHooks();
  E.sourceListeners.delete(listener);

  // 5. UpdateRow PC 1-click self-update E2E (R5 Bug 1): must invoke apply_pc_update -> pc_update_status -> update_restart
  function expandStateless(node) {
    if (!node || typeof node !== 'object') return node;
    if (typeof node.type === 'function' && node.type !== fakeFocusable && node.type !== sandbox.window.DFL.TextField) {
      return expandStateless(node.type({ ...node.props, children: node.children?.length === 1 ? node.children[0] : node.children }));
    }
    return { ...node, children: (node.children || []).map(expandStateless) };
  }
  const updateCalls = [];
  let statusPolls = 0;
  rpcHandler = (method, args) => {
    updateCalls.push([method, args]);
    if (method === 'check_update') {
      return { platform: 'pc', available: true, current: '0.1.7', latest: '0.2.0', dev: false, error: null, notes: '1-click updater' };
    }
    if (method === 'apply_pc_update') return { pending: true, ok: false };
    if (method === 'pc_update_status') {
      statusPolls += 1;
      return statusPolls < 2 ? { pending: true, ok: false } : { pending: false, ok: true };
    }
    return {};
  };
  resetHooks();
  renderTree(E.UpdateRow, {});
  await flush();
  let uTree = expandStateless(renderTree(E.UpdateRow, {}));
  const uBtns = findAll(uTree, n => n.props?.role === 'button');
  if (uBtns.length !== 1 || !textOf(uBtns[0]).includes('0.2.0') || !textOf(uBtns[0]).includes(E.t('install_update'))) {
    throw new Error('UpdateRow PC must show install_update button, got: ' + JSON.stringify(uBtns.map(textOf)));
  }
  await uBtns[0].props.onClick();
  await flush();
  await flush();
  if (!updateCalls.some(c => c[0] === 'apply_pc_update')) {
    throw new Error('UpdateRow click did not call apply_pc_update: ' + JSON.stringify(updateCalls));
  }
  if (statusPolls < 2) {
    throw new Error('UpdateRow did not poll pc_update_status until pending=false, polls=' + statusPolls);
  }
  uTree = expandStateless(renderTree(E.UpdateRow, {}));
  const uStatus = findAll(uTree, n => n.props?.role === 'status')[0];
  if (!uStatus || textOf(uStatus) !== E.t('update_restart')) {
    throw new Error('Expected update_restart status after apply_pc_update, got: ' + (uStatus ? textOf(uStatus) : 'none'));
  }
  unmountHooks();

  // 5b. UpdateRow recheck branch (available: false -> click triggers check_update(true))
  const recheckCalls = [];
  rpcHandler = (method, args) => {
    recheckCalls.push([method, args]);
    if (method === 'check_update') {
      return { platform: 'pc', available: false, current: '0.1.7', latest: '0.1.7', dev: false, error: null };
    }
    return {};
  };
  resetHooks();
  renderTree(E.UpdateRow, {});
  await flush();
  const urTree = expandStateless(renderTree(E.UpdateRow, {}));
  const urBtn = findAll(urTree, n => n.props?.role === 'button')[0];
  if (!urBtn) throw new Error('Expected UpdateRow recheck button when available=false');
  await urBtn.props.onClick();
  await flush();
  if (!recheckCalls.some(c => c[0] === 'check_update' && c[1]?.[0] === true)) {
    throw new Error('UpdateRow recheck click did not call check_update(true): ' + JSON.stringify(recheckCalls));
  }
  unmountHooks();

  // 6. DFL.TextField + gamepad focusability for CardLayoutEditor, CustomCardFactEditor & TekkenWavuSettings (R5 Bug 4)
  if (typeof sandbox.window.DFL.TextField !== 'function') {
    throw new Error('DFL.TextField must be defined on PC for gamepad focusability');
  }
  resetHooks();
  const tfTree = renderTree(sandbox.window.DFL.TextField, { label: 'Tekken ID', value: '1234', onChange() {} });
  const tfWrap = findAll(tfTree, n => n.type === fakeFocusable && n.props?.className === 'cps-input-wrap')[0];
  const tfInput = findAll(tfTree, n => n.type === 'input')[0];
  if (!tfWrap || !tfInput) throw new Error('DFL.TextField must render <input> inside DFL.Focusable .cps-input-wrap');
  let tfFocused = false;
  tfInput.props.ref.current = { focus() { tfFocused = true; } };
  tfWrap.props.onActivate();
  if (!tfFocused) throw new Error('DFL.TextField DFL.Focusable onActivate did not focus <input>');
  unmountHooks();

  resetHooks();
  const twTree = renderTree(E.TekkenWavuSettings, { settings: { tekken_id: '', tekken_wavu_enabled: false }, update: async () => {}, text: E.psText });
  const twFields = findAll(twTree, n => n.type === sandbox.window.DFL.TextField);
  if (twFields.length !== 1) throw new Error('TekkenWavuSettings must render DFL.TextField, got ' + twFields.length);
  unmountHooks();

  rpcHandler = (method) => {
    if (method === 'get_card_layout') return { hidden_facts: [], fact_order: [], sections: {}, custom_facts: [{ id: 'c1', label: 'Goal', value: '5' }] };
    if (method === 'get_card') return { available_facts: [{ id: 'day', label: 'Day', value: '12' }] };
    return {};
  };
  resetHooks();
  renderTree(E.CardLayoutEditor, { appid: 413150, name: 'Stardew Valley', settings: {}, update: async () => {}, text: E.psText });
  await flush();
  const clTree = renderTree(E.CardLayoutEditor, { appid: 413150, name: 'Stardew Valley', settings: {}, update: async () => {}, text: E.psText });
  const clFields = findAll(clTree, n => n.type === sandbox.window.DFL.TextField);
  if (clFields.length !== 2) throw new Error('CardLayoutEditor must render 2 DFL.TextField inputs, got ' + clFields.length);
  unmountHooks();

  resetHooks();
  const cfTree = renderTree(E.CustomCardFactEditor, { fact: { id: 'c1', label: 'Goal', value: '5' }, busy: false, text: E.psText, save() {}, remove() {}, increment() {} });
  const cfFields = findAll(cfTree, n => n.type === sandbox.window.DFL.TextField);
  if (cfFields.length !== 2) throw new Error('CustomCardFactEditor must render 2 DFL.TextField inputs, got ' + cfFields.length);
  unmountHooks();

  if (!E.PC_SETTINGS_CSS.includes('.cps-ta-wrap.gpfocus') || !E.PC_SETTINGS_CSS.includes('.cps-input-wrap.gpfocus')) {
    throw new Error('PC_SETTINGS_CSS missing .gpfocus rules for .cps-ta-wrap / .cps-input-wrap');
  }
  if (!E.PC_SETTINGS_CSS.includes('.cps-btn[aria-disabled=true]')) {
    throw new Error('PC_SETTINGS_CSS missing disabled control style (R6-Bug 4)');
  }

  // 7. R6-Bug 4: disabled DFL.ButtonItem / ToggleField / DropdownItem set aria-disabled=true and block activation
  let fired = 0;
  const disBtn = expandStateless(React.createElement(sandbox.window.DFL.ButtonItem, { disabled: true, onClick: () => { fired++; } }, 'X'));
  const disBtnCtrl = findAll(disBtn, n => n.props?.role === 'button')[0];
  if (!disBtnCtrl || disBtnCtrl.props['aria-disabled'] !== true || disBtnCtrl.props.onClick !== undefined) {
    throw new Error('Disabled ButtonItem must set aria-disabled=true and omit onClick');
  }
  const disDd = expandStateless(React.createElement(sandbox.window.DFL.DropdownItem, {
    disabled: true, label: 'L', selectedOption: 'a', rgOptions: [{ data: 'a', label: 'A' }, { data: 'b', label: 'B' }], onChange: () => { fired++; }
  }));
  const disDdCtrl = findAll(disDd, n => n.props?.role === 'button')[0];
  if (!disDdCtrl || disDdCtrl.props['aria-disabled'] !== true || disDdCtrl.props.onClick !== undefined) {
    throw new Error('Disabled DropdownItem must set aria-disabled=true and block onChange');
  }
  if (fired !== 0) throw new Error('Disabled control callback fired');

  // 8. R6-Bug 6: UpdateRow stops polling pc_update_status cleanly on unmount
  let unmountPolls = 0;
  rpcHandler = (method) => {
    if (method === 'check_update') return { platform: 'pc', available: true, current: '0.1.7', latest: '0.2.0', dev: false, error: null };
    if (method === 'apply_pc_update') return { pending: true, ok: false };
    if (method === 'pc_update_status') { unmountPolls++; return { pending: true, ok: false }; }
    return {};
  };
  resetHooks();
  renderTree(E.UpdateRow, {});
  await flush();
  const uuTree = expandStateless(renderTree(E.UpdateRow, {}));
  const uuBtn = findAll(uuTree, n => n.props?.role === 'button')[0];
  const installPromise = uuBtn.props.onClick();
  await flush();
  unmountHooks();
  const pollsAtUnmount = unmountPolls;
  await installPromise;
  await flush();
  if (unmountPolls > pollsAtUnmount + 1) {
    throw new Error(`UpdateRow kept polling after unmount: ${pollsAtUnmount} -> ${unmountPolls}`);
  }

  // 9. R6-Bug 3: ArtPicker setup_required renders .gh-art-key-row, .gh-art-inw, .gh-art-in + dark/gpfocus styles
  rpcHandler = (method) => method === 'sgdb_list' ? { setup_required: true, items: [] } : {};
  resetHooks();
  renderTree(E.ArtPicker, { appid: 413150, name: 'Stardew Valley', closeModal() {} });
  await flush();
  const apTree = renderTree(E.ArtPicker, { appid: 413150, name: 'Stardew Valley', closeModal() {} });
  const apStyle = findAll(apTree, n => n.type === 'style').map(textOf).join('\n');
  if (!apStyle.includes('.gh-art-key-row') || !apStyle.includes('.gh-art-inw.gpfocus') || !apStyle.includes('.gh-art-in{')) {
    throw new Error('ArtPicker <style> missing .gh-art-key-row / .gh-art-inw.gpfocus / .gh-art-in rules');
  }
  const apRow = findAll(apTree, n => n.props?.className === 'gh-art-key-row');
  const apInWrap = findAll(apTree, n => n.props?.className === 'gh-art-inw');
  const apInput = findAll(apTree, n => n.type === 'input' && n.props?.className === 'gh-art-in');
  if (apRow.length !== 1 || apInWrap.length !== 1 || apInput.length !== 1) {
    throw new Error(`ArtPicker setup_required structure mismatch: row=${apRow.length} wrap=${apInWrap.length} input=${apInput.length}`);
  }
  if (textOf(apTree).includes('sgdb_key') || findAll(apTree, n => n.props?.role === 'alert').length) {
    throw new Error('A missing key is not an error, the row for it is enough');
  }
  unmountHooks();

  // A key SteamGridDB does not accept: said in words, and the row to replace it is right there.
  // Anything the program says for itself (an HTTP status, an exception) never reaches the player.
  for (const [answer, words, keyRow] of [
    [{ items: [], error: 'sgdb_key_rejected', setup_required: true }, 'pc_key_rejected', 1],
    [{ items: [], error: 'nothing_found' }, 'pc_empty', 0],
    [{ items: [], error: 'sgdb_unavailable' }, 'pc_try_again', 0],
    [{ items: [], error: 'RuntimeError: SteamGridDB HTTP 500' }, 'error', 0]]) {
    rpcHandler = method => method === 'sgdb_list' ? answer : {};
    resetHooks();
    renderTree(E.ArtPicker, { appid: 413150, name: 'Stardew Valley', closeModal() {} });
    await flush();
    const tree = renderTree(E.ArtPicker, { appid: 413150, name: 'Stardew Valley', closeModal() {} });
    const said = findAll(tree, n => n.props?.role === 'alert').map(textOf).join('');
    if (said !== (E.I18N.en[words] || E.PC_SETTINGS_TEXT.en[words])) throw new Error(`ArtPicker for ${answer.error} says: ${said}`);
    if (findAll(tree, n => n.props?.className === 'gh-art-key-row').length !== keyRow) throw new Error('key row for ' + answer.error);
    unmountHooks();
  }
  rpcHandler = method => { if (method === 'sgdb_set_key') throw new Error('ValueError: request failed'); return { setup_required: true, items: [], error: 'sgdb_key_missing' }; };
  resetHooks();
  renderTree(E.ArtPicker, { appid: 413150, name: 'Stardew Valley', closeModal() {} });
  await flush();
  const badKeyTree = renderTree(E.ArtPicker, { appid: 413150, name: 'Stardew Valley', closeModal() {} });
  findAll(badKeyTree, n => n.props?.className === 'gh-art-reset' && textOf(n) === E.I18N.en.pc_key_save)[0].props.onClick();
  await flush();
  if (!textOf(renderTree(E.ArtPicker, { appid: 413150, name: 'Stardew Valley', closeModal() {} })).includes(E.I18N.en.pc_key_rejected)) {
    throw new Error('A key that cannot be saved must not fail silently');
  }
  unmountHooks();

  // 10. VERIFY-R10 #5 & VERIFY-R11 #5: NonSteamAndCommunityControls preserves reader_appid on Save link,
  //     persists emulator='custom' on addCustomFolder without wiping old title_id/ra_game_id on typo,
  //     surfaces alert on invalid TitleID, shows limit_reached error cleanly, and clearCustomFolders shows distinct status.
  let savedLink = { reader_appid: 367520, emulator: 'dolphin', title_id: 'GALE01', ra_game_id: 5555 };
  let customLimitFail = false;
  rpcHandler = (method, args) => {
    if (method === 'get_non_steam_link') return { ok: true, link: savedLink ? { ...savedLink } : {}, resolved: {} };
    if (method === 'get_custom_emu_roots') return { ok: true, count: 0, names: [] };
    if (method === 'set_custom_emu_roots') {
      if (customLimitFail) return { ok: false, error: 'limit_reached' };
      const arr = Array.isArray(args[0]) ? args[0] : [];
      return { ok: true, count: arr.length, names: arr.map(() => 'MyCustomSaves') };
    }
    if (method === 'set_non_steam_link') {
      const payload = args[1];
      if (payload && payload.title_id && String(payload.title_id).length < 4) {
        return { ok: false, error: 'save_failed' };
      }
      savedLink = payload ? { ...payload, ...(payload.ra_game_id ? { ra_game_id: Number(payload.ra_game_id) } : {}) } : null;
      return { ok: true, appid: args[0], link: savedLink || {} };
    }
    return {};
  };
  resetHooks();
  renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  await flush();
  let nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  // (a) Save link must preserve existing reader_appid (367520)
  const saveLinkBtn = findAll(nsTree, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.t('non_steam_save_btn'))[0];
  await saveLinkBtn.props.onClick();
  await flush();
  if (!savedLink || savedLink.reader_appid !== 367520 || savedLink.title_id !== 'GALE01') {
    throw new Error('saveLink wiped reader_appid or existing fields: ' + JSON.stringify(savedLink));
  }
  // (b) Switch to Custom Emulator, type invalid TitleID 'AB', click Add save folder:
  //     client pre-validation blocks partial write (0 custom folders added, savedLink untouched, role='alert' shown).
  const emuDd = findAll(nsTree, n => n.type === sandbox.window.DFL.DropdownItem)[0];
  emuDd.props.onChange({ data: 'custom' });
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  await flush();
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  const nsFields = findAll(nsTree, n => n.type === sandbox.window.DFL.TextField);
  nsFields[0].props.onChange('C:\\Saves\\MyCustomSaves');
  nsFields[1].props.onChange('AB');
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  await findAll(nsTree, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.t('non_steam_custom_add_btn'))[0].props.onClick();
  await flush();
  if (!savedLink || savedLink.emulator !== 'dolphin' || savedLink.reader_appid !== 367520 || savedLink.title_id !== 'GALE01' || savedLink.ra_game_id !== 5555) {
    throw new Error('addCustomFolder with invalid TitleID mutated previous valid link: ' + JSON.stringify(savedLink));
  }
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  const typoAlerts = findAll(nsTree, n => n.props?.role === 'alert').map(textOf);
  if (!typoAlerts.includes(E.t('non_steam_err_msg'))) {
    throw new Error('Expected role="alert" non_steam_err_msg on invalid TitleID, got ' + JSON.stringify(typoAlerts));
  }
  // (b2) Regression (VERIFY-R13 #6): valid TitleID + invalid RA Game ID also refuses partial disk mutation (0 UI/disk desync)
  const nsFieldsBadRa = findAll(nsTree, n => n.type === sandbox.window.DFL.TextField);
  nsFieldsBadRa[1].props.onChange('GALE01');
  nsFieldsBadRa[2].props.onChange('abc');
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  await findAll(nsTree, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.t('non_steam_custom_add_btn'))[0].props.onClick();
  await flush();
  if (savedLink.emulator !== 'dolphin' || savedLink.ra_game_id !== 5555) {
    throw new Error('addCustomFolder with invalid RA ID caused partial disk mutation: ' + JSON.stringify(savedLink));
  }
  // (c) Fix TitleID to valid 'GALE01' and RA ID to '5555' and add folder -> green status non_steam_custom_added_msg
  const nsFields2 = findAll(nsTree, n => n.type === sandbox.window.DFL.TextField);
  nsFields2[0].props.onChange('C:\\Saves\\MyCustomSaves2');
  nsFields2[1].props.onChange('GALE01');
  nsFields2[2].props.onChange('5555');
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  await findAll(nsTree, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.t('non_steam_custom_add_btn'))[0].props.onClick();
  await flush();
  if (savedLink.emulator !== 'custom' || savedLink.reader_appid !== 367520 || savedLink.title_id !== 'GALE01' || savedLink.ra_game_id !== 5555) {
    throw new Error('Valid addCustomFolder did not persist expected custom link: ' + JSON.stringify(savedLink));
  }
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  const nsStatusAfterAdd = findAll(nsTree, n => n.props?.role === 'status').map(textOf);
  if (!nsStatusAfterAdd.includes(E.t('non_steam_custom_added_msg'))) {
    throw new Error('Expected non_steam_custom_added_msg after valid addCustomFolder, got ' + JSON.stringify(nsStatusAfterAdd));
  }
  // Limit error surfaces non_steam_custom_dirs_limit
  customLimitFail = true;
  findAll(nsTree, n => n.type === sandbox.window.DFL.TextField)[0].props.onChange('C:\\Saves\\Folder17');
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  await findAll(nsTree, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.t('non_steam_custom_add_btn'))[0].props.onClick();
  await flush();
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  const nsLimitErr = findAll(nsTree, n => n.props?.role === 'alert').map(textOf);
  if (!nsLimitErr.includes(E.t('non_steam_custom_dirs_limit'))) {
    throw new Error('Expected non_steam_custom_dirs_limit alert, got ' + JSON.stringify(nsLimitErr));
  }
  // Clear custom folders shows dedicated cleared status
  customLimitFail = false;
  await findAll(nsTree, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.t('non_steam_custom_clear_btn'))[0].props.onClick();
  await flush();
  nsTree = renderTree(E.NonSteamAndCommunityControls, { appid: 2900000111, name: 'Homebrew Game', pcStyle: true });
  const nsCleared = findAll(nsTree, n => n.props?.role === 'status').map(textOf);
  if (!nsCleared.includes(E.t('non_steam_custom_cleared_msg'))) {
    throw new Error('Expected non_steam_custom_cleared_msg, got ' + JSON.stringify(nsCleared));
  }
  unmountHooks();

  // 11. VERIFY-R10 #8: TrophySettingsControls respects trophy_toast_enabled=false & avoids Win32+DOM double toast
  const countDomToasts = () => (domById.get('continue-trophy-toast-host')?.children.length || 0);
  const clearDomToasts = () => { const h = domById.get('continue-trophy-toast-host'); if (h) h.children.length = 0; };
  clearDomToasts();

  // (a) When trophy_toast_enabled=false: button is disabled and sendTest does NOT draw DOM toast
  rpcHandler = (method) => method === 'test_trophy_toast' ? { ok: true, toast: null, disabled: true } : {};
  resetHooks();
  let tsTree = renderTree(E.TrophySettingsControls, { settings: { trophy_toast_enabled: false, trophy_sound_enabled: false }, update() {}, pcStyle: true });
  const testBtnOff = findAll(tsTree, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.t('trophy_test_btn'))[0];
  if (!testBtnOff || testBtnOff.props.disabled !== true) {
    throw new Error('Test trophy button must be disabled when trophy_toast_enabled=false');
  }
  await testBtnOff.props.onClick();
  await flush();
  if (countDomToasts() !== 0) {
    throw new Error('DOM toast must not appear when trophy_toast_enabled=false');
  }
  unmountHooks();

  // (b) When backend reports win_shown=true (Windows GDI overlay displayed): NO duplicate DOM toast
  clearDomToasts();
  rpcHandler = (method) => method === 'test_trophy_toast'
    ? { ok: true, toast: { id: 'test_trophy', name: 'First Steps', desc: 'Ready', grade: 'gold', header: 'Trophy Unlocked', win_shown: true } }
    : {};
  resetHooks();
  tsTree = renderTree(E.TrophySettingsControls, { settings: { trophy_toast_enabled: true, trophy_sound_enabled: false }, update() {}, pcStyle: true });
  const testBtnOn = findAll(tsTree, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.t('trophy_test_btn'))[0];
  await testBtnOn.props.onClick();
  await flush();
  if (countDomToasts() !== 0) {
    throw new Error('DOM toast must not duplicate native Windows Win32 overlay (win_shown=true)');
  }
  unmountHooks();

  // (c) When win_shown=false and DFL.toaster.toast exists (Deck Gamescope): native toaster gets grade+cup, 0 DOM toasts
  clearDomToasts();
  const nativeToasts = [];
  sandbox.window.DFL.toaster = { toast: payload => nativeToasts.push(payload) };
  E.dispatchLiveTrophyToast({ name: 'First Steps', desc: 'Ready', grade: 'gold', header: 'Trophy Unlocked', win_shown: false });
  if (nativeToasts.length !== 1 || !nativeToasts[0].title.includes('🏆') || !nativeToasts[0].title.includes('First Steps')) {
    throw new Error('Native Decky toaster did not receive formatted grade+cup toast: ' + JSON.stringify(nativeToasts));
  }
  if (countDomToasts() !== 0) {
    throw new Error('DOM toast duplicated native Decky toaster');
  }
  delete sandbox.window.DFL.toaster;

  // (d) Fallback when win_shown=false and no DFL.toaster: exactly 1 DOM toast rendered
  clearDomToasts();
  E.dispatchLiveTrophyToast({ name: 'First Steps', desc: 'Ready', grade: 'gold', header: 'Trophy Unlocked', win_shown: false });
  if (countDomToasts() !== 1) {
    throw new Error('Expected exactly 1 fallback DOM toast, got ' + countDomToasts());
  }

  // 12. VERIFY-R11 #1: assembled PC bundle registers startTrophyToastPoller() on mount,
  //     ticks poll_trophy_toasts, updates sourceListeners & DOM (when win_shown=false), and stops on unload.
  clearDomToasts();
  let pollRpcCalls = 0;
  let pollerRefreshes = 0;
  const pollerListener = () => { pollerRefreshes++; };
  E.sourceListeners.add(pollerListener);
  rpcHandler = (method) => {
    if (method === 'poll_trophy_toasts') {
      pollRpcCalls++;
      return [{ id: '99', name: 'Live Polled Trophy', desc: 'From PC poller', grade: 'platinum', header: 'Trophy Unlocked', win_shown: false }];
    }
    return {};
  };
  // An idle poll is due after 15 virtual seconds; firing timer callbacks alone
  // must not bypass the production battery-saving cadence.
  clockNow += 15000;
  for (const entry of registeredIntervals.values()) {
    try { await entry.fn(); } catch {}
  }
  await flush();
  E.sourceListeners.delete(pollerListener);
  if (pollRpcCalls < 1) {
    throw new Error(`PC bundle did not invoke poll_trophy_toasts on registered intervals (count=${registeredIntervals.size})`);
  }
  if (pollerRefreshes < 1) {
    throw new Error('PC bundle trophy poller did not notify sourceListeners on new trophy');
  }
  if (countDomToasts() !== 1) {
    throw new Error('PC bundle trophy poller did not render fallback DOM toast when win_shown=false, got ' + countDomToasts());
  }

  // 12b. Regression (VERIFY-R16 #6): enabling sfw_mode (while mounted) clears pcHeroCache/pdbCache and restores original hero img.src
  const origHeroSrc = 'https://steamloopback.host/assets/999180/library_hero.jpg';
  const mockImg = { src: origHeroSrc, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k] || null; } };
  const savedUiStore16 = sandbox.window.SteamUIStore;
  sandbox.window.SteamUIStore = {
    WindowStore: { GamepadUIMainWindowInstance: { BrowserWindow: { document: { querySelectorAll: () => [mockImg] } } } },
  };
  let sfwNow = false;
  E.setPluginSettings({ sfw_mode: false, sfw_hidden_appids: [] });
  rpcHandler = (method, args) => {
    if (method === 'get_hero4k' && args[0] === 999180) return sfwNow ? { file: null, pending: false } : { file: 'media/999180_hero.jpg', pending: false };
    if (method === 'get_protondb' && args[0] === 999180) return sfwNow ? null : { tier: 'platinum', total: 42 };
    return {};
  };
  E.hero4k(origHeroSrc);
  await flush();
  if (!mockImg.src.includes('media/999180_hero.jpg')) {
    throw new Error('Expected hero4k to swap img.src while sfw_mode=false, got ' + mockImg.src);
  }
  const pdbBefore = await E.pdbGet(999180);
  if (pdbBefore?.tier !== 'platinum') throw new Error('Expected cached platinum pdb while sfw_mode=false');
  // Toggle sfw_mode ON (auto-detected 18+ game NOT in sfw_hidden_appids)
  sfwNow = true;
  const sfwSettings = { sfw_mode: true, sfw_hidden_appids: [] };
  E.setPluginSettings(sfwSettings);
  E.settingsListeners.forEach(f => { try { f(sfwSettings); } catch {} });
  if (mockImg.src !== origHeroSrc) {
    throw new Error('Enabling sfw_mode did not restore original hero img.src: ' + mockImg.src);
  }
  const heroAfter = E.hero4k(origHeroSrc);
  await flush();
  if (heroAfter !== null || mockImg.src !== origHeroSrc) {
    throw new Error('hero4k leaked stale media URL after sfw_mode enabled: ' + heroAfter + ' / ' + mockImg.src);
  }
  const pdbAfter = await E.pdbGet(999180);
  if (pdbAfter !== null) {
    throw new Error('pdbGet returned stale cached badge after sfw_mode enabled: ' + JSON.stringify(pdbAfter));
  }
  sandbox.window.SteamUIStore = savedUiStore16;

  const intervalsBeforeUnload = registeredIntervals.size;
  sandbox.window.__ghPC.unload();
  if (registeredIntervals.size >= intervalsBeforeUnload) {
    throw new Error(`PC bundle unload did not clear trophy poller interval (${intervalsBeforeUnload} -> ${registeredIntervals.size})`);
  }
  // A service stopped and restarted with the same build while Steam keeps running must inject again.
  if (sandbox.window.__ghPC.ver !== null) {
    throw new Error('PC bundle unload left its version marker: ' + sandbox.window.__ghPC.ver);
  }

  // 13. Regression (VERIFY-R14 #8a): PcSettings.update & QamContent.upd surface errors on write_error
  rpcHandler = (method, args) => {
    if (method === 'get_settings') return { sfw_mode: false, home_installed_first: false, library_tabs: false, universal_steam_facts: true };
    if (method === 'get_card_preferences') return { global: {}, effective: {} };
    if (method === 'get_pc_media_status') return { bytes: 0, capabilities: {}, runtime: {} };
    if (method === 'themes_list') return [];
    if (method === 'sgdb_status') return { configured: false };
    if (method === 'set_setting') return { sfw_mode: false, home_installed_first: false, write_error: 'PermissionError' };
    return {};
  };
  resetHooks();
  renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'library' });
  await flush();
  let psTree = renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'library' });
  const sfwBtn = findAll(psTree, n => n.type === E.PcSettingsButton && String(n.props?.label || '').includes(E.psText('sfw_mode')))[0];
  if (!sfwBtn) throw new Error('PcSettings SFW toggle button not found');
  await sfwBtn.props.onClick();
  await flush();
  psTree = renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'library' });
  const psAlerts = findAll(psTree, n => n.props?.role === 'alert').map(textOf);
  if (psAlerts.length === 0) {
    throw new Error('PcSettings.update swallowed set_setting write_error (no role="alert" rendered)');
  }
  unmountHooks();

  // Also check QamContent.upd sets localized notice on write_error and does not leave unsaved state active
  rpcHandler = (method, args) => {
    if (method === 'get_status') return { standalone: true, save_games: 1, cached_backgrounds: 0, deck_readers: [], hltb_cached: 0 };
    if (method === 'get_settings') return { standalone: true, sfw_mode: false, home_installed_first: false, hide_launch_notice: false };
    if (method === 'set_setting') return { standalone: true, sfw_mode: false, home_installed_first: false, hide_launch_notice: false, write_error: 'PermissionError' };
    return {};
  };
  resetHooks();
  renderTree(E.QamContent, {});
  await flush();
  let qTree = renderTree(E.QamContent, {});
  const qSfwToggle = findAll(qTree, n => n.type === sandbox.window.DFL.ToggleField && n.props?.label === E.t('sfw_mode'))[0];
  if (!qSfwToggle) throw new Error('QamContent SFW toggle not found');
  await qSfwToggle.props.onChange(true);
  await flush();
  qTree = renderTree(E.QamContent, {});
  const qNotices = findAll(qTree, n => n.props?.role === 'status').map(textOf).filter(Boolean);
  if (!qNotices.some(txt => txt.includes(E.I18N.en.settings_save_error))) {
    throw new Error('QamContent.upd swallowed set_setting write_error: ' + JSON.stringify(qNotices));
  }
  unmountHooks();

  // 14. Regression (VERIFY-R15 #8): set_game_bg null error -> alert + no bgListeners; enablePcMusic write_error;
  //     QamContent globals not mutated before save; DM_TEXT 7-language parity.
  const enDmKeys = Object.keys(E.DM_TEXT.en).sort();
  for (const lg of langs) {
    const curKeys = Object.keys(E.DM_TEXT[lg] || {}).sort();
    if (JSON.stringify(curKeys) !== JSON.stringify(enDmKeys)) {
      throw new Error(`DM_TEXT.${lg} key mismatch`);
    }
  }
  // 14a. PcSettings set_game_bg returning null must render role="alert" and NOT fire bgListeners
  const savedStore = sandbox.window.SteamUIStore;
  const savedAppStore = sandbox.window.appStore;
  sandbox.window.SteamUIStore = { WindowStore: { GamepadUIMainWindowInstance: { m_history: { location: { pathname: '/library/app/367520' } } } } };
  sandbox.window.appStore = { GetAppOverviewByAppID: id => ({ appid: id, display_name: 'Hollow Knight' }) };
  const bgEvents = [];
  const bgSpy = (aid, mode) => bgEvents.push([aid, mode]);
  E.bgListeners.add(bgSpy);
  rpcHandler = (method, args) => {
    if (method === 'get_settings') return { live_bg: 'always', home_live: true, media_quality: 1080, disk_limit_gb: 2, game_bg: {} };
    if (method === 'get_card_preferences') return { global: {}, effective: {} };
    if (method === 'get_pc_media_status') return { bytes: 0, background: { state: 'ready' }, capabilities: {}, runtime: {} };
    if (method === 'themes_list') return [];
    if (method === 'sgdb_status') return { configured: false };
    if (method === 'set_game_bg') return null;
    return {};
  };
  resetHooks();
  renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'backgrounds' });
  await flush();
  let bgTree = renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'backgrounds' });
  const stillBtn = findAll(bgTree, n => n.type === E.PcSettingsButton && textOf(n) === E.PC_SETTINGS_TEXT.en.still)[0];
  if (!stillBtn) throw new Error('PcSettings set_game_bg still button not found');
  await stillBtn.props.onClick();
  await flush();
  bgTree = renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'backgrounds' });
  const bgAlerts = findAll(bgTree, n => n.props?.role === 'alert').map(textOf);
  E.bgListeners.delete(bgSpy);
  sandbox.window.SteamUIStore = savedStore;
  sandbox.window.appStore = savedAppStore;
  if (bgAlerts.length === 0) throw new Error('PcSettings set_game_bg swallowed null failure (no role="alert")');
  if (bgEvents.length !== 0) throw new Error('PcSettings set_game_bg fired bgListeners on failed save: ' + JSON.stringify(bgEvents));
  unmountHooks();

  // 14b. enablePcMusic must return {ok:false} when set_setting fails with write_error
  let settingsPublished = 0;
  const sSpy = () => { settingsPublished++; };
  E.settingsListeners.add(sSpy);
  rpcHandler = (method) => {
    if (method === 'install_ytdlp') return { ok: true };
    if (method === 'set_setting') return { hub_music: false, home_music: false, write_error: 'PermissionError' };
    return {};
  };
  const enRes = await E.enablePcMusic();
  E.settingsListeners.delete(sSpy);
  if (enRes?.ok !== false) throw new Error('enablePcMusic ignored set_setting write_error: ' + JSON.stringify(enRes));
  if (settingsPublished !== 0) throw new Error('enablePcMusic published unsaved settings on write_error');

  // 14c. DeckMusicSection.change must NOT publish settings on write_error
  settingsPublished = 0;
  E.settingsListeners.add(sSpy);
  rpcHandler = (method) => {
    if (method === 'get_settings') return { standalone: true, theme_music_consent: true, hub_music: true, home_music: true, music_volume: 0.4 };
    if (method === 'get_deck_music_status') return { state: 'ready', runtime: { ready: true } };
    if (method === 'set_setting') return { standalone: true, theme_music_consent: true, hub_music: true, home_music: true, music_volume: 0.4, write_error: 'PermissionError' };
    return {};
  };
  resetHooks();
  renderTree(E.DeckMusicSection, {});
  await flush();
  let dmTree = renderTree(E.DeckMusicSection, {});
  const dmCardToggle = findAll(dmTree, n => n.type === sandbox.window.DFL.ToggleField && n.props?.label === E.DM_TEXT.en.card)[0];
  if (!dmCardToggle) throw new Error('DeckMusicSection card toggle not found');
  await dmCardToggle.props.onChange(false);
  await flush();
  dmTree = renderTree(E.DeckMusicSection, {});
  const dmNotices = findAll(dmTree, n => n.props?.role === 'status').map(textOf).filter(Boolean);
  E.settingsListeners.delete(sSpy);
  if (settingsPublished !== 0) throw new Error('DeckMusicSection.change published unsaved settings on write_error');
  if (!dmNotices.some(txt => txt.includes(E.I18N.en.settings_save_error))) {
    throw new Error('DeckMusicSection.change did not surface settings_save_error: ' + JSON.stringify(dmNotices));
  }
  unmountHooks();

  // 15. Regression (VERIFY-R16 #5 + VERIFY-R17 #1): NoteEditor Save -> Clear -> Edit empty -> Save succeeds cleanly on real empty-dict contract, while write failure ({error:'write_failed'} / null) keeps editor open and preserves draft
  let noteSourceNotified = 0;
  const noteSrcSpy = () => { noteSourceNotified++; };
  E.sourceListeners.add(noteSrcSpy);
  let liveEntry = { note: 'Existing note', controls: 'RB attack', updated_at: 1700000000 };
  let failWriteMode = null;
  rpcHandler = (method, args) => {
    if (method === 'get_resume_entry') return { ...liveEntry };
    if (method === 'set_resume_note') {
      if (failWriteMode === 'null') return null;
      if (failWriteMode === 'err') return { error: 'write_failed' };
      const n = String(args[1] || '').trim();
      const c = String(args[2] || '').trim();
      liveEntry = (n || c) ? { note: n, controls: c, updated_at: 1700000001 } : { note: '', controls: '', updated_at: null };
      return { ...liveEntry };
    }
    return {};
  };
  resetHooks();
  renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  await flush();
  let neTree = renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  // 15a: Normal Clear button must delete note, fire sourceListeners, and show ZERO alerts
  const clearNoteBtn = findAll(neTree, n => n.props?.role === 'button' && textOf(n) === E.PC_SETTINGS_TEXT.en.note_clear)[0];
  if (!clearNoteBtn) throw new Error('NoteEditor clear button not found');
  await clearNoteBtn.props.onClick();
  await flush();
  neTree = renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  if (findAll(neTree, n => n.props?.role === 'alert').length !== 0) {
    throw new Error('NoteEditor.clear showed false alert on normal clear');
  }
  if (textOf(neTree).includes('Existing note')) {
    throw new Error('NoteEditor.clear left deleted note visible in UI');
  }
  if (noteSourceNotified !== 1) {
    throw new Error('NoteEditor.clear did not notify sourceListeners: ' + noteSourceNotified);
  }
  // 15b: nothing offers a new note after clearing; an existing one -> Edit -> erase text -> Save closes the editor with 0 alerts
  if (findAll(neTree, n => n.props?.role === 'button').length !== 0) throw new Error('NoteEditor offered a new note after clear');
  const reopenNote = async () => {
    liveEntry = { note: 'Temp note', controls: '', updated_at: 1700000002 };
    unmountHooks(); resetHooks();
    renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
    await flush();
    neTree = renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  };
  await reopenNote();
  findAll(neTree, n => n.props?.role === 'button' && textOf(n) === E.PC_SETTINGS_TEXT.en.note_edit)[0].props.onClick();
  neTree = renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  let neAreas15 = findAll(neTree, n => n.type === 'textarea');
  neAreas15[0].props.onChange({ target: { value: '' } });
  neAreas15[1].props.onChange({ target: { value: '' } });
  neTree = renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  await findAll(neTree, n => n.props?.role === 'button' && textOf(n) === E.PC_SETTINGS_TEXT.en.note_save)[0].props.onClick();
  await flush();
  neTree = renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  if (findAll(neTree, n => n.type === 'textarea').length !== 0) {
    throw new Error('NoteEditor stayed stuck open after saving empty note');
  }
  if (findAll(neTree, n => n.props?.role === 'alert').length !== 0) {
    throw new Error('NoteEditor showed false alert after saving empty note');
  }
  // 15c: Simulated write failure ({error:'write_failed'}) must keep editor open, preserve draft, show alert, skip sourceListeners
  const notifiedBeforeFail = noteSourceNotified;
  failWriteMode = 'err';
  await reopenNote();
  findAll(neTree, n => n.props?.role === 'button' && textOf(n) === E.PC_SETTINGS_TEXT.en.note_edit)[0].props.onClick();
  neTree = renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  const noteAreas = findAll(neTree, n => n.type === 'textarea');
  if (noteAreas.length !== 2) throw new Error('Expected 2 textareas in NoteEditor, got ' + noteAreas.length);
  noteAreas[0].props.onChange({ target: { value: 'Unsaved crucial progress note' } });
  noteAreas[1].props.onChange({ target: { value: 'LB parry' } });
  neTree = renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  const saveNoteBtn = findAll(neTree, n => n.props?.role === 'button' && textOf(n) === E.PC_SETTINGS_TEXT.en.note_save)[0];
  await saveNoteBtn.props.onClick();
  await flush();
  neTree = renderTree(E.NoteEditor, { appid: 367520, pcStyle: true, text: E.psText });
  const postFailAreas = findAll(neTree, n => n.type === 'textarea');
  const postFailAlerts = findAll(neTree, n => n.props?.role === 'alert').map(textOf);
  E.sourceListeners.delete(noteSrcSpy);
  if (postFailAreas.length !== 2) throw new Error('NoteEditor closed on failed save (lost user draft)');
  if (postFailAreas[0].props.value !== 'Unsaved crucial progress note' || postFailAreas[1].props.value !== 'LB parry') {
    throw new Error('NoteEditor mutated/lost draft text on failed save');
  }
  if (postFailAlerts.length === 0) throw new Error('NoteEditor did not render role="alert" on failed save');
  if (noteSourceNotified !== notifiedBeforeFail) throw new Error('NoteEditor fired sourceListeners on failed save');
  unmountHooks();

  // 16. Regression (VERIFY-R16 #8): MusicPicker localizes theme_file_busy (no raw code) & CardLayoutEditor skips sourceListeners when update returns false
  rpcHandler = (method, args) => {
    if (method === 'music_current') return 'Abc123_XYZ9';
    if (method === 'music_search') return [];
    if (method === 'music_choose') return { job: 'busy_job_1', done: true, result: null, error: 'theme_file_busy' };
    if (method === 'customization_job') return { done: true, result: null, error: 'theme_file_busy' };
    return {};
  };
  resetHooks();
  renderTree(E.MusicPicker, { appid: 367520, name: 'Hollow Knight', closeModal: () => {} });
  await flush();
  let mpTree = renderTree(E.MusicPicker, { appid: 367520, name: 'Hollow Knight', closeModal: () => {} });
  const autoMusicBtn = findAll(mpTree, n => String(n.props?.className || '').includes('gh-mu-btn') && textOf(n) === E.t('pc_auto'))[0];
  if (!autoMusicBtn) throw new Error('MusicPicker auto button not found');
  await autoMusicBtn.props.onClick();
  await flush();
  mpTree = renderTree(E.MusicPicker, { appid: 367520, name: 'Hollow Knight', closeModal: () => {} });
  const mpText = textOf(mpTree);
  if (mpText.includes('theme_file_busy')) {
    throw new Error('MusicPicker leaked raw theme_file_busy code to user: ' + mpText);
  }
  if (!mpText.includes(E.PC_SETTINGS_TEXT.en.theme_file_busy)) {
    throw new Error('MusicPicker did not display localized theme_file_busy message: ' + mpText);
  }
  unmountHooks();

  let clSrcCalls = 0;
  const clSrcSpy = () => { clSrcCalls++; };
  E.sourceListeners.add(clSrcSpy);
  rpcHandler = (method) => {
    if (method === 'get_card_layout') return { hidden_facts: [], fact_order: [], sections: { place: true, objective: true, achievements: true, note: true, screenshot: true }, custom_facts: [] };
    if (method === 'get_card') return { available_facts: [] };
    return {};
  };
  resetHooks();
  renderTree(E.CardLayoutEditor, { appid: 367520, name: 'Hollow Knight', settings: {}, update: async () => false, text: E.t });
  await flush();
  let clTree16 = renderTree(E.CardLayoutEditor, { appid: 367520, name: 'Hollow Knight', settings: {}, update: async () => false, text: E.t });
  const levels16 = findAll(clTree16, n => n.type === sandbox.window.DFL.DropdownItem && n.props?.label === E.t('card_details'))[0];
  if (!levels16) throw new Error('CardLayoutEditor has no choice of how much to show');
  await levels16.props.onChange({ data: 'all' });
  await flush();
  E.sourceListeners.delete(clSrcSpy);
  if (clSrcCalls !== 0) throw new Error('CardLayoutEditor fired sourceListeners when update returned false');
  unmountHooks();

  // 17. Regression (VERIFY-R17 #7): PcSettings.run returns false on write_error (so CardLayoutEditor skips sourceListeners),
  //     MusicPicker setup button formats error codes via fmtMusicErr, and GameBgPicker ignores null set_game_bg/set_game_source
  let pcCardSrcCalls = 0;
  const pcCardSrcSpy = () => { pcCardSrcCalls++; };
  E.sourceListeners.add(pcCardSrcSpy);
  rpcHandler = (method, args) => {
    if (method === 'get_settings') return { standalone: true, card_details: 'main', sfw_mode: false, live_bg: 'always' };
    if (method === 'set_setting') return { standalone: true, card_details: 'main', write_error: 'PermissionError' };
    if (method === 'get_card_preferences') return { global: {}, game: {}, effective: {} };
    if (method === 'get_pc_media_status') return { music: {}, video: {}, runtime: {} };
    if (method === 'themes_list') return [];
    if (method === 'sgdb_status') return { has_key: false };
    if (method === 'get_card_layout') return { hidden_facts: [], fact_order: [], sections: { place: true, objective: true, achievements: true, note: true, screenshot: true }, custom_facts: [] };
    if (method === 'get_card') return { available_facts: [] };
    return {};
  };
  const savedStore17 = sandbox.window.SteamUIStore;
  const savedAppStore17 = sandbox.window.appStore;
  sandbox.window.SteamUIStore = { WindowStore: { GamepadUIMainWindowInstance: { m_history: { location: { pathname: '/library/app/367520' } } } } };
  sandbox.window.appStore = { GetAppOverviewByAppID: () => ({ display_name: 'Hollow Knight' }) };
  resetHooks();
  renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'card' });
  await flush();
  let psTree17 = renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'card' });
  const button17 = label => findAll(psTree17, n => n.type === E.PcSettingsButton && (textOf(n) === label || String(n.props.label || '').startsWith(label)))[0];
  button17(E.psText('defaults')).props.onClick();
  psTree17 = renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'card' });
  await button17(E.psText('card_details_all')).props.onClick();
  await flush();
  psTree17 = renderTree(E.PcSettings, { closeModal: () => {}, initialSection: 'card' });
  if (!textOf(psTree17).includes(E.psText('error'))) throw new Error('PcSettings kept silent about a failed write');
  E.sourceListeners.delete(pcCardSrcSpy);
  sandbox.window.SteamUIStore = savedStore17;
  sandbox.window.appStore = savedAppStore17;
  if (pcCardSrcCalls !== 0) throw new Error('PcSettings.update fired sourceListeners on write_error: ' + pcCardSrcCalls);
  unmountHooks();

  // 17b: MusicPicker search & setup error paths format known error codes via fmtMusicErr (no raw codes)
  if (/setErr\(\s*String\s*\(/.test(E.MusicPicker.toString())) {
    throw new Error('MusicPicker still has unformatted setErr(String(...)) bypassing fmtMusicErr');
  }
  rpcHandler = (method) => {
    if (method === 'music_current') return 'auto';
    if (method === 'music_search') return { job: 's17', done: true, result: null, error: 'theme_file_busy' };
    if (method === 'customization_job') return { done: true, result: null, error: 'theme_file_busy' };
    return {};
  };
  resetHooks();
  renderTree(E.MusicPicker, { appid: 367520, name: 'Hollow Knight', closeModal: () => {} });
  await flush();
  let mpSetupTree = renderTree(E.MusicPicker, { appid: 367520, name: 'Hollow Knight', closeModal: () => {} });
  const mpSetupTxt = textOf(mpSetupTree);
  if (mpSetupTxt.includes('theme_file_busy') || !mpSetupTxt.includes(E.PC_SETTINGS_TEXT.en.theme_file_busy)) {
    throw new Error('MusicPicker search error leaked raw code or missed localized error: ' + mpSetupTxt);
  }
  unmountHooks();

  // 17c: GameBgPicker.pick & pickSource ignore null write failures (0 listener events)
  let gbgBgCalls = 0, gbgSrcCalls = 0;
  const gbgBgSpy = () => { gbgBgCalls++; };
  const gbgSrcSpy = () => { gbgSrcCalls++; };
  E.bgListeners.add(gbgBgSpy);
  E.sourceListeners.add(gbgSrcSpy);
  E.setViewing({ appid: 367520, name: 'Hollow Knight', mode: 'auto', source: 'steam', standalone: true, media: { trl: 'a.mp4', wall: 'w.jpg' } });
  rpcHandler = (method) => {
    if (method === 'set_game_bg' || method === 'set_game_source') return null;
    return {};
  };
  resetHooks();
  let gbgTree = renderTree(E.GameBgPicker, {});
  const gbgDrops = findAll(gbgTree, n => n.type === sandbox.window.DFL.DropdownItem);
  if (gbgDrops.length < 2) throw new Error('Expected 2 DropdownItems in GameBgPicker, got ' + gbgDrops.length);
  await gbgDrops[0].props.onChange({ data: 'image' });
  await gbgDrops[1].props.onChange({ data: 'youtube' });
  await flush();
  E.bgListeners.delete(gbgBgSpy);
  E.sourceListeners.delete(gbgSrcSpy);
  E.setViewing(null);
  if (gbgBgCalls !== 0 || gbgSrcCalls !== 0) {
    throw new Error(`GameBgPicker fired listeners on null write failure: bg=${gbgBgCalls} src=${gbgSrcCalls}`);
  }
  unmountHooks();

  // 18. Regression (VERIFY-R18 #2, #6, #7, #8):
  //     (a) CardLayoutEditor preserves label/value draft on failed set_card_layout & clears on success;
  //         loadLayout rejects {error:'sfw_hidden'} cleanly.
  let failCardLayoutWrite = true;
  rpcHandler = (method, args) => {
    if (method === 'get_card_layout') return { hidden_facts: [], fact_order: [], sections: { place: true, objective: true, achievements: true, note: true, screenshot: true }, custom_facts: [] };
    if (method === 'get_card') return { available_facts: [] };
    if (method === 'set_card_layout') return failCardLayoutWrite ? { error: 'write_failed' } : { hidden_facts: [], fact_order: [], sections: { place: true, objective: true, achievements: true, note: true, screenshot: true }, custom_facts: args[1]?.custom_facts || [] };
    return {};
  };
  resetHooks();
  renderTree(E.CardLayoutEditor, { appid: 367520, name: 'Hollow Knight', settings: {}, update: async () => true, text: E.psText });
  await flush();
  let cl18 = renderTree(E.CardLayoutEditor, { appid: 367520, name: 'Hollow Knight', settings: {}, update: async () => true, text: E.psText });
  let cl18Fields = findAll(cl18, n => n.type === sandbox.window.DFL.TextField);
  cl18Fields[0].props.onChange('Boss Goal');
  cl18Fields[1].props.onChange('Radiant NKG');
  cl18 = renderTree(E.CardLayoutEditor, { appid: 367520, name: 'Hollow Knight', settings: {}, update: async () => true, text: E.psText });
  let cl18AddBtn = findAll(cl18, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.psText('card_layout_add'))[0];
  await cl18AddBtn.props.onClick();
  await flush();
  cl18 = renderTree(E.CardLayoutEditor, { appid: 367520, name: 'Hollow Knight', settings: {}, update: async () => true, text: E.psText });
  cl18Fields = findAll(cl18, n => n.type === sandbox.window.DFL.TextField);
  if (cl18Fields[0].props.value !== 'Boss Goal' || cl18Fields[1].props.value !== 'Radiant NKG') {
    throw new Error(`CardLayoutEditor wiped draft on write failure: ${cl18Fields[0].props.value} / ${cl18Fields[1].props.value}`);
  }
  if (findAll(cl18, n => n.props?.role === 'alert').length === 0) {
    throw new Error('CardLayoutEditor did not render role="alert" on write failure');
  }
  // Now succeed -> draft clears cleanly
  failCardLayoutWrite = false;
  cl18AddBtn = findAll(cl18, n => n.type === sandbox.window.DFL.ButtonItem && textOf(n) === E.psText('card_layout_add'))[0];
  await cl18AddBtn.props.onClick();
  await flush();
  cl18 = renderTree(E.CardLayoutEditor, { appid: 367520, name: 'Hollow Knight', settings: {}, update: async () => true, text: E.psText });
  cl18Fields = findAll(cl18, n => n.type === sandbox.window.DFL.TextField);
  if (cl18Fields[0].props.value !== '' || cl18Fields[1].props.value !== '') {
    throw new Error(`CardLayoutEditor did not clear draft on success: ${cl18Fields[0].props.value} / ${cl18Fields[1].props.value}`);
  }
  unmountHooks();

  //     (b) sfw_hidden localized in all 7 languages (PC_SETTINGS_TEXT & DM_TEXT),
  //         ArtPicker & MusicPicker never display raw 'sfw_hidden', MusicPicker has no dead duplicate btn('setup'),
  //         and HubAppButtons hides Art/Music buttons when sfwSuppressed is true.
  for (const lg of langs) {
    if (!E.PC_SETTINGS_TEXT[lg]?.sfw_hidden || E.PC_SETTINGS_TEXT[lg].sfw_hidden === 'sfw_hidden') {
      throw new Error(`Missing localized PC_SETTINGS_TEXT.${lg}.sfw_hidden`);
    }
    if (!E.DM_TEXT[lg]?.sfw_hidden || E.DM_TEXT[lg].sfw_hidden === 'sfw_hidden') {
      throw new Error(`Missing localized DM_TEXT.${lg}.sfw_hidden`);
    }
  }
  if (E.MusicPicker.toString().includes("btn('setup'") || E.MusicPicker.toString().includes('btn("setup"')) {
    throw new Error('Dead unreachable btn("setup") block still present in MusicPicker');
  }
  E.setPluginSettings({ sfw_mode: true, sfw_hidden_appids: [777010] });
  const leakedYoutubeCalls = [];
  rpcHandler = (method, args) => {
    if (method === 'music_search') leakedYoutubeCalls.push(args);
    if (method === 'sgdb_list') return { items: [], error: 'sfw_hidden' };
    return {};
  };
  const savedStore18 = sandbox.window.SteamUIStore;
  const savedModalRaw18 = sandbox.window.DFL.showModalRaw;
  sandbox.window.DFL.showModalRaw = () => {};
  // Hidden 18+ appid 777010: HubAppButtons must NOT render gh-art or gh-music
  sandbox.window.SteamUIStore = { WindowStore: { GamepadUIMainWindowInstance: { m_history: { location: { pathname: '/library/app/777010' } } } } };
  resetHooks();
  const hbHidden = expandStateless(renderTree(E.HubAppButtons, {}));
  const hbHiddenArtMus = findAll(hbHidden, n => n.props?.key === 'gh-art' || n.props?.key === 'gh-music');
  if (hbHiddenArtMus.length !== 0) {
    throw new Error('HubAppButtons rendered Art/Music buttons for SFW-hidden appid 777010');
  }
  unmountHooks();
  // Verified SFW appid 367520: HubAppButtons MUST render gh-art and gh-music
  E.sfwRememberMetadata(367520, { is_adult: false, content_descriptors: { ids: [] } });
  sandbox.window.SteamUIStore = { WindowStore: { GamepadUIMainWindowInstance: { m_history: { location: { pathname: '/library/app/367520' } } } } };
  resetHooks();
  const hbOk = expandStateless(renderTree(E.HubAppButtons, {}));
  const hbOkArtMus = findAll(hbOk, n => n.props?.key === 'gh-art' || n.props?.key === 'gh-music');
  if (hbOkArtMus.length !== 2) {
    throw new Error('HubAppButtons missing Art/Music buttons for SFW-safe appid 367520: ' + hbOkArtMus.length);
  }
  unmountHooks();
  sandbox.window.SteamUIStore = savedStore18;
  sandbox.window.DFL.showModalRaw = savedModalRaw18;

  resetHooks();
  renderTree(E.ArtPicker, { appid: 777010, name: 'Hidden 18+ Game', closeModal: () => {} });
  await flush();
  const apSfwTree = renderTree(E.ArtPicker, { appid: 777010, name: 'Hidden 18+ Game', closeModal: () => {} });
  const apSfwTxt = textOf(apSfwTree);
  if (apSfwTxt.includes('sfw_hidden') || !apSfwTxt.includes(E.PC_SETTINGS_TEXT.en.sfw_hidden)) {
    throw new Error('ArtPicker leaked raw sfw_hidden or missed localized message: ' + apSfwTxt);
  }
  unmountHooks();

  resetHooks();
  renderTree(E.MusicPicker, { appid: 777010, name: 'Hidden 18+ Game', closeModal: () => {} });
  await flush();
  const mpSfwTree = renderTree(E.MusicPicker, { appid: 777010, name: 'Hidden 18+ Game', closeModal: () => {} });
  const mpSfwTxt = textOf(mpSfwTree);
  if (leakedYoutubeCalls.length !== 0) {
    throw new Error('MusicPicker leaked hidden 18+ game title to music_search: ' + JSON.stringify(leakedYoutubeCalls));
  }
  if (mpSfwTxt.includes('sfw_hidden') || !mpSfwTxt.includes(E.PC_SETTINGS_TEXT.en.sfw_hidden)) {
    throw new Error('MusicPicker leaked raw sfw_hidden or missed localized message: ' + mpSfwTxt);
  }
  unmountHooks();
  E.setPluginSettings({ sfw_mode: false, sfw_hidden_appids: [] });

  //     (c) HERO_RE matches 1x/2x jpg/jpeg/png/webp and hashed assets; patchHomeLive.findHero skips non-hero /media/*
  for (const goodUrl of [
    'https://steamloopback.host/assets/367520/library_hero.jpg',
    'https://steamloopback.host/assets/367520/library_hero_2x.jpg',
    'https://steamloopback.host/assets/367520/abcdef0123/library_hero_2x.png',
    'https://steamloopback.host/assets/367520/library_hero.webp',
  ]) {
    const m = goodUrl.match(E.HERO_RE);
    if (!m || m[1] !== '367520') throw new Error(`HERO_RE failed to match ${goodUrl}`);
  }
  if (!E.patchHomeLive.toString().includes('if (!heroId(im)) continue;')) {
    throw new Error('patchHomeLive.findHero missing if (!heroId(im)) continue; guard');
  }

  console.log('PC_BUNDLE_E2E_OK');
  process.exit(0);
})().catch(err => { console.error(err); process.exit(1); });
"""
    probe_file = tmp_path / "pc_bundle_probe.cjs"
    probe_file.write_text(probe_js, encoding="utf-8", newline="\n")
    proc = subprocess.run([node, str(probe_file), str(bundle)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "PC_BUNDLE_E2E_OK" in proc.stdout


def test_the_question_whether_steam_is_ready_is_a_whole_script(tmp_path):
    """The service cuts the start of bp_prelude.js at a comment: a reworded comment once left it without its first question."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    import gamehub_bp

    script = gamehub_bp.component_ready_js((ROOT / "pc/bp_prelude.js").read_text(encoding="utf-8"))
    assert "__ghBridge" not in script and "Focusable" in script
    path = tmp_path / "ready.js"
    path.write_text(script + ";", encoding="utf-8")
    assert subprocess.run([node, "--check", str(path)], capture_output=True, timeout=15).returncode == 0
    # Without Steam around it the answer is no, not an error.
    asked = subprocess.run([node, "-e", "global.window={};console.log(eval(require('fs').readFileSync(process.argv[1],'utf8')))", str(path)],
                           capture_output=True, text=True, timeout=15)
    assert asked.stdout.strip() == "false", asked.stderr


def test_media_status_offloads_io_and_reuses_cache_snapshot(monkeypatch):
    import ast
    import asyncio
    import threading
    import types
    import public_media_policy as policy
    tree = ast.parse((ROOT / 'pc/gamehub_bp.py').read_text(encoding='utf-8'))
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == 'get_pc_media_status')
    namespace = {'asyncio': asyncio}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), 'media_status_fixture', 'exec'), namespace)
    entered, release = threading.Event(), threading.Event()
    loop_thread = threading.get_ident()
    cache_reads = []
    settings = {'live_bg': 'on', 'game_bg': {}}
    def size():
        assert threading.get_ident() != loop_thread
        cache_reads.append(1)
        entered.set()
        assert release.wait(3)
        return 123
    def assert_worker(*a, **kw):
        assert threading.get_ident() != loop_thread
        return {}
    manager = types.SimpleNamespace(_cache_bytes=size, _asset=lambda *a: None,
        music_files=lambda **kw: {}, active=None, _state=assert_worker, tool=lambda *a: None,
        runtime=types.SimpleNamespace(status=assert_worker))
    def capabilities(snapshot, **kw):
        assert_worker()
        assert snapshot['game_bg'] == {}, 'settings must be copied before submitting disk work'
        return {}
    monkeypatch.setattr(policy, 'get_media_capabilities', capabilities)
    class Host:
        def _media(self):
            assert threading.get_ident() == loop_thread
            return manager
        async def get_settings(self):
            assert threading.get_ident() == loop_thread
            return settings
        def _sfw_hidden(self, *a):
            return False
    async def run():
        task = asyncio.create_task(namespace['get_pc_media_status'](Host(), 400))
        try:
            # A blocking implementation cannot reach this heartbeat before the worker times out.
            for _ in range(100):
                if entered.is_set():
                    break
                await asyncio.sleep(.01)
            assert entered.is_set() and not task.done()
            settings['game_bg']['400'] = 'image'
        finally:
            release.set()
            result = await task
        assert result['bytes'] == 123 and result['background']['state'] == 'unavailable'
        assert cache_reads == [1]
    asyncio.run(run())
