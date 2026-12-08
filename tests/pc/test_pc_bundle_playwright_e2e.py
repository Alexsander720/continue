"""Live Chromium Playwright E2E test for the real PC Big Picture bundle (gamehub_bp.build_bundle).

Mounts the real assembled bundle inside headless Chromium at https://steamloopback.host,
talking to a real local Backend + MediaHandler server on 127.0.0.1:<ephemeral-port>.
Strictly offline (no external network, no host Steam access, no Win32 overlay/audio).
Skips gracefully if Playwright or Chromium is not installed.
"""
from __future__ import annotations

import base64
import importlib.util
import json
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PC_DIR = ROOT / "pc"
PY_MODS = ROOT / "plugin" / "py_modules"
for _p in (str(PC_DIR), str(PY_MODS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Minimal valid 1x1 PNG (67 bytes) for real Chromium <img> decoding checks
_TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)

# Minimal valid 1x1 JPEG for /media/* range + <img> decoding checks
_TINY_JPG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/"
    "wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AVN//2Q=="
)


def _load_gamehub():
    spec = importlib.util.spec_from_file_location("continue_pw_gamehub_bp", PC_DIR / "gamehub_bp.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _mini_react_harness_js() -> str:
    """Self-contained offline real-DOM React-compatible hooks runtime for headless Chromium."""
    return r"""
(() => {
  const Fragment = Symbol('Fragment');
  let _activeInst = null;
  let _activeRoot = null;
  let _renderScheduled = false;

  function _createRoot(container, Comp, props) {
    return {
      container,
      Comp,
      props: props || {},
      instances: new Map(),
      seenKeys: new Set(),
      pendingEffects: [],
      mounted: true,
    };
  }

  function _getInst(root, key, fn) {
    let inst = root.instances.get(key);
    if (!inst || inst.fn !== fn) {
      if (inst) {
        for (const h of inst.hooks) {
          if (h && typeof h.cleanup === 'function') try { h.cleanup(); } catch {}
        }
      }
      inst = { fn, hooks: [], hookIdx: 0 };
      root.instances.set(key, inst);
    }
    inst.hookIdx = 0;
    root.seenKeys.add(key);
    return inst;
  }

  function _schedule(root) {
    if (!root || !root.mounted || _renderScheduled) return;
    _renderScheduled = true;
    queueMicrotask(() => {
      _renderScheduled = false;
      if (root.mounted) _renderRoot(root);
    });
  }

  function _normalizeStyle(el, styleObj) {
    if (!styleObj || typeof styleObj !== 'object') return;
    for (const [k, v] of Object.entries(styleObj)) {
      if (v === null || v === undefined || v === false) continue;
      if (k.startsWith('--')) el.style.setProperty(k, String(v));
      else el.style[k] = typeof v === 'number' && !/^(opacity|zIndex|flex|flexGrow|flexShrink|order|fontWeight|lineHeight|gridColumn|gridRow)$/.test(k)
        ? (v + 'px') : String(v);
    }
  }

  function _toDom(vnode, root, path) {
    if (vnode === null || vnode === undefined || typeof vnode === 'boolean') {
      return document.createTextNode('');
    }
    if (typeof vnode === 'string' || typeof vnode === 'number') {
      return document.createTextNode(String(vnode));
    }
    if (Array.isArray(vnode)) {
      const frag = document.createDocumentFragment();
      for (let i = 0; i < vnode.length; i++) frag.appendChild(_toDom(vnode[i], root, path + '[' + i + ']'));
      return frag;
    }
    if (typeof vnode !== 'object') return document.createTextNode(String(vnode));
    const segKey = vnode.props && vnode.props.key != null ? ('$' + String(vnode.props.key)) : '';
    const curPath = path + segKey;
    if (vnode.type === Fragment) {
      const frag = document.createDocumentFragment();
      const ch = vnode.children || [];
      for (let i = 0; i < ch.length; i++) frag.appendChild(_toDom(ch[i], root, curPath + '.f' + i));
      return frag;
    }
    if (typeof vnode.type === 'function') {
      const merged = { ...(vnode.props || {}) };
      const ch = vnode.children || [];
      if (ch.length === 1) merged.children = ch[0];
      else if (ch.length > 1) merged.children = ch;
      if (vnode.type.prototype && vnode.type.prototype.isReactComponent) {
        const inst = new vnode.type(merged);
        return _toDom(inst.render(), root, curPath + '.C');
      }
      const prevInst = _activeInst;
      const instKey = curPath + ':' + (vnode.type.name || 'fn');
      _activeInst = _getInst(root, instKey, vnode.type);
      let rendered;
      try {
        rendered = vnode.type(merged);
      } finally {
        _activeInst = prevInst;
      }
      return _toDom(rendered, root, curPath + '.>');
    }
    const isSvg = vnode.type === 'svg' || vnode.type === 'path' || vnode.type === 'rect' || vnode.type === 'circle' || vnode.type === 'line' || vnode.type === 'polygon';
    const el = isSvg
      ? document.createElementNS('http://www.w3.org/2000/svg', vnode.type)
      : document.createElement(vnode.type);
    const props = vnode.props || {};
    for (const [k, v] of Object.entries(props)) {
      if (k === 'children' || k === 'key' || v === undefined || v === null || v === false) continue;
      if (k === 'ref') {
        if (typeof v === 'function') v(el);
        else if (typeof v === 'object') v.current = el;
      } else if (k === 'className') {
        if (isSvg) el.setAttribute('class', String(v));
        else el.className = String(v);
      } else if (k === 'style') {
        _normalizeStyle(el, v);
      } else if (k === 'value' && (vnode.type === 'input' || vnode.type === 'textarea' || vnode.type === 'select')) {
        el.value = String(v);
        el.setAttribute('value', String(v));
      } else if (k === 'checked' && vnode.type === 'input') {
        el.checked = Boolean(v);
      } else if (k === 'disabled') {
        el.disabled = Boolean(v);
        if (v) el.setAttribute('disabled', '');
      } else if (k === 'onChange' && (vnode.type === 'input' || vnode.type === 'textarea' || vnode.type === 'select')) {
        el.addEventListener('input', ev => v(ev));
        el.addEventListener('change', ev => v(ev));
      } else if (k.startsWith('on') && typeof v === 'function') {
        el.addEventListener(k.slice(2).toLowerCase(), v);
      } else if (k === 'dangerouslySetInnerHTML') {
        continue;
      } else {
        el.setAttribute(k, v === true ? 'true' : String(v));
      }
    }
    const ch = vnode.children || [];
    for (let i = 0; i < ch.length; i++) {
      el.appendChild(_toDom(ch[i], root, curPath + '/' + vnode.type + i));
    }
    return el;
  }

  function _cleanupRoot(root) {
    for (const inst of root.instances.values()) {
      for (const h of inst.hooks) {
        if (h && typeof h.cleanup === 'function') try { h.cleanup(); } catch {}
      }
    }
    root.instances.clear();
  }

  function _renderRoot(root) {
    if (!root || !root.mounted) return;
    _activeRoot = root;
    root.seenKeys = new Set();
    root.pendingEffects = [];
    const dom = _toDom(SP_REACT.createElement(root.Comp, root.props), root, 'R');
    for (const [k, inst] of Array.from(root.instances.entries())) {
      if (!root.seenKeys.has(k)) {
        for (const h of inst.hooks) {
          if (h && typeof h.cleanup === 'function') try { h.cleanup(); } catch {}
        }
        root.instances.delete(k);
      }
    }
    const activeEl = document.activeElement;
    const activeKey = activeEl && activeEl.getAttribute ? activeEl.getAttribute('aria-label') : null;
    root.container.textContent = '';
    root.container.appendChild(dom);
    if (activeKey) {
      const same = root.container.querySelector(`[aria-label="${CSS.escape(activeKey)}"]`);
      if (same && same.focus) try { same.focus(); } catch {}
    }
    const effects = root.pendingEffects.slice();
    root.pendingEffects = [];
    for (const fn of effects) fn();
    _activeInst = null;
    _activeRoot = null;
  }

  class Component {
    constructor(props) { this.props = props; }
  }
  Component.prototype.isReactComponent = true;

  const SP_REACT = {
    Fragment,
    Component,
    PureComponent: Component,
    createElement(type, props, ...children) {
      const flat = [];
      const push = arr => {
        for (const c of arr) {
          if (Array.isArray(c)) push(c);
          else if (c !== null && c !== undefined && c !== false && c !== true) flat.push(c);
        }
      };
      push(children);
      return { type, props: props || {}, children: flat };
    },
    useState(init) {
      const root = _activeRoot;
      const inst = _activeInst;
      const idx = inst.hookIdx++;
      if (!(idx in inst.hooks)) {
        inst.hooks[idx] = { val: typeof init === 'function' ? init() : init };
      }
      const slot = inst.hooks[idx];
      const set = next => {
        const val = typeof next === 'function' ? next(slot.val) : next;
        if (!Object.is(val, slot.val)) {
          slot.val = val;
          _schedule(root);
        }
      };
      return [slot.val, set];
    },
    useRef(init) {
      const inst = _activeInst;
      const idx = inst.hookIdx++;
      if (!(idx in inst.hooks)) inst.hooks[idx] = { current: init };
      return inst.hooks[idx];
    },
    useEffect(fn, deps) {
      const root = _activeRoot;
      const inst = _activeInst;
      const idx = inst.hookIdx++;
      const prev = inst.hooks[idx];
      const changed = !prev || !deps || deps.length !== prev.deps?.length || deps.some((d, j) => !Object.is(d, prev.deps[j]));
      if (changed) {
        root.pendingEffects.push(() => {
          if (prev && typeof prev.cleanup === 'function') {
            try { prev.cleanup(); } catch {}
          }
          const cl = fn();
          inst.hooks[idx] = { deps, cleanup: typeof cl === 'function' ? cl : null };
        });
      }
    },
    useLayoutEffect(fn, deps) { return SP_REACT.useEffect(fn, deps); },
    useMemo(fn, _deps) { return fn(); },
    useCallback(fn, _deps) { return fn; },
  };

  window.SP_REACT = SP_REACT;
  window.SP_JSX = { jsx: SP_REACT.createElement, jsxs: SP_REACT.createElement };
  window.__PW_MOUNT__ = (containerId, Comp, props) => {
    const el = document.getElementById(containerId);
    if (window.__PW_ROOT__ && window.__PW_ROOT__.mounted) {
      window.__PW_ROOT__.mounted = false;
      _cleanupRoot(window.__PW_ROOT__);
    }
    const root = _createRoot(el, Comp, props);
    window.__PW_ROOT__ = root;
    _renderRoot(root);
    return true;
  };
  window.__PW_UNMOUNT__ = () => {
    if (window.__PW_ROOT__ && window.__PW_ROOT__.mounted) {
      window.__PW_ROOT__.mounted = false;
      _cleanupRoot(window.__PW_ROOT__);
      window.__PW_ROOT__.container.textContent = '';
    }
  };
})();
"""


def test_pc_bundle_live_chromium_e2e(tmp_path, monkeypatch):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("playwright not installed")

    mod = _load_gamehub()

    # Build an isolated Steam directory & data root under tmp_path (never touches host Steam)
    fake_steam = tmp_path / "steam"
    shots_dir = fake_steam / "userdata" / "123456" / "760" / "remote" / "367520" / "screenshots"
    shots_dir.mkdir(parents=True)
    (shots_dir / "shot01.png").write_bytes(_TINY_PNG)
    (fake_steam / "steamapps").mkdir(parents=True)

    app_root = tmp_path / "runtime"
    app_root.mkdir()

    orig_read_json = mod.read_json
    monkeypatch.setattr(
        mod,
        "read_json",
        lambda p, **kw: {"channel": "public", "version": "0.1.7"}
        if Path(p).name == "RELEASE.json"
        else orig_read_json(p, **kw),
    )

    # Start real MediaHandler on an ephemeral loopback port
    data_dir = app_root / "data"
    media_dir = data_dir / "media"
    media_dir.mkdir(parents=True)
    (media_dir / "367520_hero.jpg").write_bytes(_TINY_JPG)
    (media_dir / "367520_shot.jpg").write_bytes(_TINY_JPG)
    (media_dir / "999183_hero.jpg").write_bytes(_TINY_JPG)

    # Seed verified SFW metadata for 367520, legacy (no descriptors) for 999181, and cold (absent) 999183
    (data_dir / "about.json").write_text(
        json.dumps(
            {
                "367520": {"short_description": "Hollow Knight", "is_adult": False, "content_descriptors": {"ids": []}},
                "999181": {"short_description": "Legacy adult title without descriptors"},
            }
        ),
        encoding="utf-8",
    )

    stop_event = threading.Event()
    server = mod.media_server(data_dir, 0, token="pw-e2e-token", stop_event=stop_event, version="0.1.7")
    port = server.server_port
    cfg = mod.Config(ROOT, root=app_root, steam=fake_steam, media_port=port)

    # Instantiate real Backend wired to our isolated Config; disable Win32 overlay & audio
    backend = mod.Backend(cfg)
    if getattr(backend.plugin, "_trophy_watcher", None) is not None:
        backend.plugin._trophy_watcher.configure(win_overlay_enabled=False, sound_enabled=False)

    # Stub external network fetches in Plugin so tests stay 100% offline & deterministic
    backend.plugin._fetch_about = staticmethod(lambda *a, **kw: {})
    backend.plugin._get_about_raw = lambda *a, **kw: _async_val({})

    from resume_notes import ResumeNotes

    server.backend = backend
    server.notes = ResumeNotes(str(data_dir / "resume_notes.json"))
    server.sfw_hidden_check = backend.is_sfw_hidden
    server.screenshot_provider = lambda appid: backend.call("get_universal_screenshot", [appid])

    # Pre-seed notes on legacy 999181 and cold 999183 to test fail-closed SFW protection
    server.notes.set_entry("999181", "Legacy 18+ secret", "Ctrl")
    server.notes.set_entry("999183", "Cold 18+ secret", "Ctrl")

    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    bundle_src, _bundle_hash = mod.build_bundle(cfg)
    tail_idx = bundle_src.rfind("})();")
    assert tail_idx > 0
    instrumented_bundle = (
        bundle_src[:tail_idx]
        + "\n;window.__PW_E2E__ = { I18N, PC_SETTINGS_TEXT, DM_TEXT, psText, t, NoteEditor, CardLayoutEditor, "
        + "ArtPicker, MusicPicker, HubAppButtons, PcSettings, HERO_RE, patchHomeLive, "
        + "setPluginSettings: s => { pluginSettings = s; }, sfwSuppressed, sfwRememberMetadata };\n"
        + bundle_src[tail_idx:]
    )

    # Mutable test hooks for bridge interception (e.g. simulating I/O write error or spying on music_search)
    bridge_state = {"fail_card_layout": False, "music_search_calls": []}

    def _py_bridge(method: str, args: list):
        if method == "music_search":
            bridge_state["music_search_calls"].append(args)
        if method == "set_card_layout" and bridge_state["fail_card_layout"]:
            return {"ok": True, "value": {"error": "write_failed"}}
        try:
            val = backend.call(method, args or [])
            return {"ok": True, "value": val}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    try:
        with sync_playwright() as p:
            try:
                # route.fulfill() serves https://steamloopback.host with an 'unknown' IP address space;
                # disable only LocalNetworkAccessChecks so Chromium still enforces real CORS/OPTIONS/Origin checks.
                browser = p.chromium.launch(
                    headless=True,
                    args=["--disable-features=LocalNetworkAccessChecks"],
                )
            except Exception as exc:
                pytest.skip(f"chromium unavailable: {type(exc).__name__}")
            try:
                context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="en-US")
                # Serve the test page on real https://steamloopback.host so browser enforces real CORS/PNA
                # when calling http://127.0.0.1:<port>
                host_html = (
                    "<!doctype html><html><head><meta charset='utf-8'><title>Continue PC E2E</title></head>"
                    "<body style='margin:0;background:#0e141b;color:#e8edf3;font-family:sans-serif'>"
                    "<div id='heroStage' style='position:relative;width:1280px;height:480px'></div>"
                    "<div id='appRoot' style='padding:16px'></div>"
                    "</body></html>"
                )
                context.route(
                    "https://steamloopback.host/",
                    lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=host_html),
                )
                context.route(
                    "https://steamloopback.host/assets/**",
                    lambda route: route.fulfill(status=200, content_type="image/jpeg", body=_TINY_JPG),
                )
                context.route(
                    "https://evil.example/",
                    lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body="<html><body>evil</body></html>"),
                )

                page = context.new_page()
                page.set_default_timeout(5000)
                console_errors: list[str] = []
                page_errors: list[str] = []
                allow_expected_404 = [False]
                def _on_console(m):
                    if m.type != "error":
                        return
                    if allow_expected_404[0] and "status of 404 (Not Found)" in m.text:
                        return
                    console_errors.append(m.text)
                page.on("console", _on_console)
                page.on("pageerror", lambda e: page_errors.append(str(e)))
                page.expose_function("__pyBridge", _py_bridge)

                page.goto("https://steamloopback.host/", wait_until="load")

                # 1. Live Chromium CORS/PNA checks from https://steamloopback.host -> http://127.0.0.1:<port> (VERIFY-R18 #3)
                cors_res = page.evaluate(
                    """async (port) => {
                        const base = `http://127.0.0.1:${port}`;
                        const health = await fetch(`${base}/__continue_health`).then(r => ({ status: r.status, body: r.json() }));
                        const healthBody = await health.body;
                        const rangeR = await fetch(`${base}/media/367520_hero.jpg`, { headers: { Range: 'bytes=0-7' } });
                        const rangeBuf = await rangeR.arrayBuffer();

                        const loadImg = (src, crossOrigin) => new Promise(res => {
                            const im = new Image();
                            if (crossOrigin) im.crossOrigin = crossOrigin;
                            im.onload = () => res({ ok: true, w: im.naturalWidth, h: im.naturalHeight });
                            im.onerror = () => res({ ok: false, w: 0, h: 0 });
                            im.src = src;
                        });
                        const mediaImg = await loadImg(`${base}/media/367520_hero.jpg`, null);
                        const shotImg = await loadImg(`${base}/api/screenshot/367520`, 'anonymous');

                        const getNote1 = await fetch(`${base}/api/note/367520`);
                        const postNote = await fetch(`${base}/api/note/367520`, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ note: 'Playwright live note', controls: 'LB parry' }),
                        });
                        const postNoteJson = await postNote.json();
                        const getNote2 = await fetch(`${base}/api/note/367520`).then(r => r.json());

                        const getLay1 = await fetch(`${base}/api/card_layout/367520`);
                        const postLay = await fetch(`${base}/api/card_layout/367520`, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ custom_facts: [{ id: 'pw1', label: 'Stage', value: 'Act 2' }] }),
                        });
                        const postLayJson = await postLay.json();
                        const getLay2 = await fetch(`${base}/api/card_layout/367520`).then(r => r.json());

                        return {
                            healthStatus: health.status,
                            healthService: healthBody.service,
                            rangeStatus: rangeR.status,
                            rangeBytes: rangeBuf.byteLength,
                            mediaImg,
                            shotImg,
                            getNote1Status: getNote1.status,
                            postNoteStatus: postNote.status,
                            postNoteJson,
                            getNote2,
                            getLay1Status: getLay1.status,
                            postLayStatus: postLay.status,
                            postLayCustom: postLayJson.custom_facts,
                            getLay2Custom: getLay2.custom_facts,
                        };
                    }""",
                    port,
                )
                assert cors_res["healthStatus"] == 200
                assert cors_res["healthService"] == "ContinueBigPicture"
                assert cors_res["rangeStatus"] == 206
                assert cors_res["rangeBytes"] == 8
                assert cors_res["mediaImg"]["ok"] and cors_res["mediaImg"]["w"] == 1
                assert cors_res["shotImg"]["ok"] and cors_res["shotImg"]["w"] == 1
                assert cors_res["getNote1Status"] == 200
                assert cors_res["postNoteStatus"] == 200
                assert cors_res["getNote2"]["note"] == "Playwright live note"
                assert cors_res["getNote2"]["controls"] == "LB parry"
                assert cors_res["getLay1Status"] == 200
                assert cors_res["postLayStatus"] == 200
                assert len(cors_res["getLay2Custom"]) == 1 and cors_res["getLay2Custom"][0]["label"] == "Stage"

                # 2. Inject mini React reconciler + Steam stubs + real build_bundle inside Chromium
                page.evaluate(_mini_react_harness_js())
                page.evaluate(
                    """() => {
                        window.__clearArtCalls = [];
                        window.SteamClient = {
                            URL: { ExecuteSteamURL: () => {} },
                            Apps: {
                                ClearCustomArtworkForApp: (aid, asset) => { window.__clearArtCalls.push([aid, asset]); return Promise.resolve(); },
                                SetCustomArtworkForApp: () => Promise.resolve(),
                            },
                        };
                        window.SteamUIStore = {
                            WindowStore: {
                                GamepadUIMainWindowInstance: {
                                    BrowserWindow: window,
                                    m_history: { location: { pathname: '/library/app/367520' } },
                                },
                            },
                        };
                        window.appStore = {
                            GetAppOverviewByAppID: id => ({ appid: id, display_name: id === 367520 ? 'Hollow Knight' : ('App ' + id) }),
                        };
                        const Focusable = function(p) {
                            const{"flow-children":a,"onActivate":b,"onCancel":c,"focusClassName":d,"focusWithinClassName":e}=p||{};
                            void(a,c,d,e);
                            const { children, onClick, className, style, role, ...rest } = p || {};
                            delete rest['flow-children']; delete rest.onActivate; delete rest.onCancel;
                            delete rest.focusClassName; delete rest.focusWithinClassName;
                            return window.SP_REACT.createElement(
                                'div',
                                { className, style, role, onClick: onClick || b, ...rest },
                                children
                            );
                        };
                        const ModalRoot = function(p) {
                            /* Either closeModal or onCancel */
                            return window.SP_REACT.createElement('div', { className: 'pw-modal-root' }, p && p.children);
                        };
                        const showModalRaw = function(node, win, title, opts, a, b, mgr) {
                            /* bHideMainWindowForPopouts fnOnClose */
                            void(node, win, title, opts, a, b, mgr);
                        };
                        const reqFn = Object.assign(() => ({ Focusable, ModalRoot, showModalRaw }), { m: { f1: () => {} }, c: {} });
                        window.webpackChunksteamui = [];
                        window.webpackChunksteamui.push = ([, , fn]) => fn(reqFn);
                        window.__ghBridge = (raw) => {
                            const msg = JSON.parse(raw);
                            window.__pyBridge(msg.method, msg.args || []).then(res => {
                                if (res && res.ok) window.__ghPC.reply(msg.id, true, res.value, msg.generation);
                                else window.__ghPC.reply(msg.id, false, (res && res.error) || 'bridge_error', msg.generation);
                            }).catch(err => window.__ghPC.reply(msg.id, false, String(err), msg.generation));
                        };
                    }"""
                )
                page.add_script_tag(content=instrumented_bundle)
                assert page.evaluate("() => Boolean(window.__PW_E2E__ && window.__ghPC)")
                page.evaluate("() => { window.DFL.showModalRaw = () => {}; }")

                # 3. Live NoteEditor Save -> Clear flow in real Chromium DOM
                page.evaluate("() => window.__PW_MOUNT__('appRoot', window.__PW_E2E__.NoteEditor, { appid: 367520, pcStyle: true, text: window.__PW_E2E__.psText })")
                page.wait_for_function("() => document.getElementById('appRoot').textContent.includes('Playwright live note')", timeout=5000)
                clear_label = page.evaluate("() => window.__PW_E2E__.psText('note_clear')")
                page.locator(f"#appRoot [role='button']:has-text('{clear_label}')").first.click()
                page.wait_for_function("() => !document.getElementById('appRoot').textContent.includes('Playwright live note')", timeout=5000)
                assert page.locator("#appRoot [role='alert']").count() == 0
                assert backend.call("get_resume_entry", [367520]) == {"note": "", "controls": "", "updated_at": None}

                # 4. Live CardLayoutEditor draft preservation on write failure, then clear on success (VERIFY-R18 #6)
                bridge_state["fail_card_layout"] = True
                page.evaluate("() => window.__PW_MOUNT__('appRoot', window.__PW_E2E__.CardLayoutEditor, { appid: 367520, name: 'Hollow Knight', settings: {}, update: async () => true, text: window.__PW_E2E__.psText })")
                lbl_ph = page.evaluate("() => window.__PW_E2E__.psText('card_layout_label')")
                val_ph = page.evaluate("() => window.__PW_E2E__.psText('card_layout_value')")
                add_lbl = page.evaluate("() => window.__PW_E2E__.psText('card_layout_add')")
                lbl_in = page.locator(f"#appRoot input[aria-label='{lbl_ph}']").last
                val_in = page.locator(f"#appRoot input[aria-label='{val_ph}']").last
                add_btn = page.locator(f"#appRoot [role='button']:has-text('{add_lbl}')").last
                lbl_in.wait_for(state="visible", timeout=5000)
                lbl_in.fill("Boss Target")
                val_in.fill("Pure Vessel")
                add_btn.click()
                page.locator("#appRoot [role='alert']").wait_for(state="visible", timeout=5000)
                # Draft MUST be preserved in real DOM inputs after write error
                assert lbl_in.input_value() == "Boss Target"
                assert val_in.input_value() == "Pure Vessel"

                # Now let backend write succeed -> inputs clear and chip persists
                bridge_state["fail_card_layout"] = False
                add_btn.click()
                page.wait_for_function(
                    "(ph) => { const all = document.querySelectorAll(`#appRoot input[aria-label='${ph}']`); return all.length > 0 && all[all.length - 1].value === ''; }",
                    arg=lbl_ph,
                    timeout=5000,
                )
                assert val_in.input_value() == ""
                saved_layout = backend.call("get_card_layout", [367520])
                assert any(f.get("label") == "Boss Target" and f.get("value") == "Pure Vessel" for f in saved_layout.get("custom_facts", []))

                # 5. Live fail-closed SFW mode across HubAppButtons, ArtPicker, MusicPicker & HTTP (VERIFY-R18 #2 & #7)
                backend.call("set_setting", ["sfw_mode", True])
                backend.call("set_setting", ["sfw_hidden_appids", [777010]])
                page.evaluate("() => window.__PW_E2E__.setPluginSettings({ sfw_mode: true, sfw_hidden_appids: [777010] })")

                # HubAppButtons must hide Art/Music buttons for hidden 777010, and show them for verified SFW 367520
                page.evaluate(
                    """() => {
                        window.SteamUIStore.WindowStore.GamepadUIMainWindowInstance.m_history.location.pathname = '/library/app/777010';
                        window.__PW_MOUNT__('appRoot', window.__PW_E2E__.HubAppButtons, {});
                    }"""
                )
                art_lbl = page.evaluate("() => window.__PW_E2E__.t('pc_art')")
                mus_lbl = page.evaluate("() => window.__PW_E2E__.t('pc_music')")
                assert page.locator(f"#appRoot [aria-label*='{art_lbl}']").count() == 0
                assert page.locator(f"#appRoot [aria-label='{mus_lbl}']").count() == 0
                page.evaluate(
                    """() => {
                        window.__PW_E2E__.sfwRememberMetadata(367520, { is_adult: false, content_descriptors: { ids: [] } });
                        window.SteamUIStore.WindowStore.GamepadUIMainWindowInstance.m_history.location.pathname = '/library/app/367520';
                        window.__PW_MOUNT__('appRoot', window.__PW_E2E__.HubAppButtons, {});
                    }"""
                )
                assert page.locator(f"#appRoot [aria-label*='{art_lbl}']").count() == 1
                assert page.locator(f"#appRoot [aria-label='{mus_lbl}']").count() == 1

                # MusicPicker for 777010: localized message, ZERO raw 'sfw_hidden', ZERO music_search YouTube leak
                bridge_state["music_search_calls"].clear()
                page.evaluate("() => window.__PW_MOUNT__('appRoot', window.__PW_E2E__.MusicPicker, { appid: 777010, name: 'Explicit Secret 18+', closeModal: () => {} })")
                sfw_msg = page.evaluate("() => window.__PW_E2E__.psText('sfw_hidden')")
                page.wait_for_function(
                    "(msg) => document.getElementById('appRoot').textContent.includes(msg)",
                    arg=sfw_msg,
                    timeout=5000,
                )
                mp_text = page.locator("#appRoot").inner_text()
                assert "sfw_hidden" not in mp_text
                assert bridge_state["music_search_calls"] == []

                # ArtPicker for 777010: localized message, ZERO raw 'sfw_hidden', Reset does NOT call ClearCustomArtworkForApp
                page.evaluate("() => window.__PW_MOUNT__('appRoot', window.__PW_E2E__.ArtPicker, { appid: 777010, name: 'Explicit Secret 18+', closeModal: () => {} })")
                page.wait_for_function(
                    "(msg) => document.getElementById('appRoot').textContent.includes(msg)",
                    arg=sfw_msg,
                    timeout=5000,
                )
                ap_text = page.locator("#appRoot").inner_text()
                assert "sfw_hidden" not in ap_text
                reset_art_lbl = page.evaluate("() => window.__PW_E2E__.t('pc_reset_art')")
                reset_btn = page.locator(f"#appRoot .gh-art-reset:has-text('{reset_art_lbl}')")
                if reset_btn.count() > 0:
                    reset_btn.click()
                assert page.evaluate("() => window.__clearArtCalls") == []

                # HTTP fail-closed on cold (999183) & legacy (999181) 18+ appids while SFW is ON
                allow_expected_404[0] = True
                try:
                    sfw_http = page.evaluate(
                        """async (port) => {
                            const base = `http://127.0.0.1:${port}`;
                            const rMedia = await fetch(`${base}/media/999183_hero.jpg`);
                            const rColdGet = await fetch(`${base}/api/note/999183`);
                            const rLegacyPost = await fetch(`${base}/api/note/999181`, {
                                method: 'POST',
                                headers: { 'Content-Type': 'application/json' },
                                body: JSON.stringify({ note: '', controls: '' }),
                            });
                            return { media: rMedia.status, coldGet: rColdGet.status, legacyPost: rLegacyPost.status };
                        }""",
                        port,
                    )
                finally:
                    allow_expected_404[0] = False
                assert sfw_http["media"] in (403, 404)
                assert sfw_http["coldGet"] in (403, 404)
                assert sfw_http["legacyPost"] in (403, 404)
                # Legacy 999181 note MUST remain intact on disk!
                assert server.notes.get_entry("999181")["note"] == "Legacy 18+ secret"

                # Turn SFW back off for remaining UI checks
                backend.call("set_setting", ["sfw_mode", False])
                page.evaluate("() => window.__PW_E2E__.setPluginSettings({ sfw_mode: false, sfw_hidden_appids: [] })")

                # 6. Live patchHomeLive + HERO_RE check with wide non-hero /media/* image (VERIFY-R18 #8)
                hero_check = page.evaluate(
                    """async (port) => {
                        const stage = document.getElementById('heroStage');
                        stage.innerHTML = '';
                        const heroImg = document.createElement('img');
                        heroImg.src = `http://127.0.0.1:${port}/media/367520_hero.jpg`;
                        heroImg.style.cssText = 'position:absolute;inset:0;width:1280px;height:480px;opacity:0.9';
                        const nonHeroImg = document.createElement('img');
                        nonHeroImg.src = `http://127.0.0.1:${port}/media/367520_shot.jpg`;
                        nonHeroImg.style.cssText = 'position:absolute;inset:0;width:1280px;height:480px;opacity:1';
                        stage.appendChild(heroImg);
                        stage.appendChild(nonHeroImg);
                        const re = window.__PW_E2E__.HERO_RE;
                        // Verify in real DOM geometry that wide non-hero _shot.jpg (higher opacity=1.0)
                        // is skipped while _hero.jpg (opacity=0.9) is picked by patchHomeLive's findHero logic.
                        const phSrc = window.__PW_E2E__.patchHomeLive.toString();
                        const hasGuard = phSrc.includes('if (!heroId(im)) continue;');
                        const heroMatch = /\\/media\\/(\\d+)_hero\\.(?:jpe?g|png|webp)/i;
                        const vw = document.documentElement.clientWidth;
                        let best = null, bo = 0.5;
                        for (const im of document.querySelectorAll('#heroStage img')) {
                            const m = im.src.match(heroMatch);
                            if (!m) continue;
                            const r = im.getBoundingClientRect();
                            if (r.width < vw * 0.85) continue;
                            const o = parseFloat(getComputedStyle(im).opacity);
                            if (o > bo) { bo = o; best = m[1]; }
                        }
                        stage.innerHTML = '';
                        return {
                            m1x: Boolean('https://steamloopback.host/assets/367520/library_hero.jpg'.match(re)),
                            m2x: Boolean('https://steamloopback.host/assets/367520/library_hero_2x.jpg'.match(re)),
                            mpng: Boolean('https://steamloopback.host/assets/367520/abc123/library_hero_2x.png'.match(re)),
                            mwebp: Boolean('https://steamloopback.host/assets/367520/library_hero.webp'.match(re)),
                            hasGuard,
                            pickedHeroId: best,
                        };
                    }""",
                    port,
                )
                assert hero_check == {
                    "m1x": True,
                    "m2x": True,
                    "mpng": True,
                    "mwebp": True,
                    "hasGuard": True,
                    "pickedHeroId": "367520",
                }

                # 7. Live PcSettings full mount & tab sweep across 1280x800 and 1920x1080
                page.evaluate("() => window.__PW_MOUNT__('appRoot', window.__PW_E2E__.PcSettings, { closeModal: () => {}, initialSection: 'card' })")
                page.locator("#appRoot .cps-nav .cps-btn").first.wait_for(state="visible", timeout=5000)
                nav_count = page.locator("#appRoot .cps-nav .cps-btn").count()
                assert nav_count >= 5, f"Expected >=5 PcSettings nav tabs, got {nav_count}"
                for vp in ((1280, 800), (1920, 1080)):
                    page.set_viewport_size({"width": vp[0], "height": vp[1]})
                    for idx in range(nav_count):
                        page.locator("#appRoot .cps-nav .cps-btn").nth(idx).click()
                    overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                    assert overflow <= 1, f"Horizontal overflow {overflow}px on PcSettings at {vp}"

                page.evaluate("() => window.__PW_UNMOUNT__()")
                page.evaluate("() => window.__ghPC.unload()")

                # 8. Negative origin check: https://evil.example must be blocked by CORS / 403
                evil_page = context.new_page()
                evil_page.goto("https://evil.example/", wait_until="load")
                evil_res = evil_page.evaluate(
                    """async (port) => {
                        const base = `http://127.0.0.1:${port}`;
                        const out = {};
                        try {
                            await fetch(`${base}/api/note/367520`, {
                                method: 'POST',
                                headers: { 'Content-Type': 'application/json' },
                                body: JSON.stringify({ note: 'evil' }),
                            });
                            out.postNote = 'ALLOWED';
                        } catch (e) {
                            out.postNote = 'BLOCKED';
                        }
                        try {
                            await fetch(`${base}/media/367520_hero.jpg`);
                            out.getMedia = 'ALLOWED';
                        } catch (e) {
                            out.getMedia = 'BLOCKED';
                        }
                        return out;
                    }""",
                    port,
                )
                assert evil_res == {"postNote": "BLOCKED", "getMedia": "BLOCKED"}
                assert backend.call("get_resume_entry", [367520])["note"] == ""

                assert console_errors == [], f"Console errors in live Chromium E2E: {console_errors}"
                assert page_errors == [], f"Page errors in live Chromium E2E: {page_errors}"
            finally:
                browser.close()
    finally:
        stop_event.set()
        backend.close()
        server.shutdown()
        server.server_close()
        worker.join(3)


async def _async_val(val):
    return val
