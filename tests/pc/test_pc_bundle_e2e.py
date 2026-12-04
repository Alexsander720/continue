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

const bundleCode = fs.readFileSync(process.argv[1], 'utf8');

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

const sandbox = {
  window: {
    SP_REACT: React,
    SP_JSX: { jsx: React.createElement, jsxs: React.createElement },
    SteamClient: { URL: { ExecuteSteamURL: u => steamUrls.push(u) } },
    webpackChunksteamui: [],
    document: { createElement: () => ({ style: {}, setAttribute() {} }), head: { appendChild() {} }, body: { appendChild() {} }, querySelector: () => null, querySelectorAll: () => [] },
    location: { href: 'https://steamloopback.host/' },
    addEventListener() {},
    removeEventListener() {},
    __ghBridge(raw) {
      const msg = JSON.parse(raw);
      rpcLog.push(msg);
      Promise.resolve().then(() => {
        try {
          const val = rpcHandler(msg.method, msg.args);
          sandbox.window.__ghPC.reply(msg.id, true, val);
        } catch (err) {
          sandbox.window.__ghPC.reply(msg.id, false, String(err));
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
  setTimeout,
  clearTimeout,
  setInterval: () => 0,
  clearInterval() {},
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
  + '\n;window.__E2E__ = { I18N, PC_SETTINGS_TEXT, psText, t, NoteEditor, ProfileSyncControls, sourceListeners, LANGUAGE };\n'
  + bundleCode.slice(tailIdx);
vm.runInNewContext(instrumented, sandbox);

const E = sandbox.window.__E2E__;
if (!E) throw new Error('E2E export missing');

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
  for (const k of ['resume_note_add', 'resume_note_edit', 'profile_changed', 'profile_failed']) {
    if (!E.I18N[lg]?.[k]) throw new Error(`Missing I18N.${lg}.${k}`);
  }
}
if (E.PC_SETTINGS_TEXT.uk.resume_notes !== 'Нотатка') throw new Error('UK resume_notes mismatch');
if (E.I18N.uk.resume_note_label !== 'Моя нотатка') throw new Error('UK resume_note_label mismatch');

(async () => {
  const flush = () => new Promise(r => setTimeout(r, 15));

  // 3. NoteEditor PC E2E: initial "Add note" -> open editor (textarea without outline:none) -> Save -> sourceListeners([413150]) -> "Edit" + "Clear"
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
  if (JSON.stringify(initialLabels) !== JSON.stringify(['Add note'])) {
    throw new Error('Expected initial ["Add note"], got ' + JSON.stringify(initialLabels));
  }

  // Click "Add note" -> enters editing mode with two textareas and NO inline outline:none/background
  btns[0].props.onClick();
  tree = renderTree(E.NoteEditor, { appid: 413150, pcStyle: true, text: k => E.PC_SETTINGS_TEXT.en[k] || k });
  const textareas = findAll(tree, n => n.type === 'textarea');
  if (textareas.length !== 2) throw new Error('Expected 2 textareas in edit mode');
  for (const ta of textareas) {
    if (ta.props.style?.outline !== undefined || ta.props.style?.background !== undefined) {
      throw new Error('pcStyle textarea must not set inline outline/background: ' + JSON.stringify(ta.props.style));
    }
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
  unmountHooks();
  E.sourceListeners.delete(listener);
  console.log('PC_BUNDLE_E2E_OK');
  process.exit(0);
})().catch(err => { console.error(err); process.exit(1); });
"""
    proc = subprocess.run([node, "-e", probe_js, str(bundle)], capture_output=True, text=True, timeout=20)
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "PC_BUNDLE_E2E_OK" in proc.stdout
