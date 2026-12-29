import shutil
import subprocess
from pathlib import Path
import pytest

from test_desktop_page import CARD, mount


@pytest.mark.parametrize('platform', ['deck', 'pc'])
def test_startup_movie_prerequisites_abort_before_native_writes(platform):
    """Execute each shipped adapter against failed persistence/preparation RPCs, entirely in memory."""
    script = r'''
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const platform=process.argv[1], deck=platform==='deck';
const source=fs.readFileSync(deck?'plugin/dist/index.js':'pc/bp_public_controls.js','utf8');
const start=source.indexOf('function startupMovieOn()');
const end=source.indexOf(deck?'// ───────────── launch screen':'async function restorePcStartupMovie()',start);
const adapter=source.slice(start,end);
const localized='LOCALIZED SAVE ERROR';
async function run(fault) {
  const original={id:'42',path:'/previous.webm',shuffle:true}, blank='/blank.webm';
  const cs={startup_movie_id:original.id,startup_movie_local_path:original.path,startup_movie_shuffle:original.shuffle};
  let persisted={}, writes=[], calls=[], uiError='';
  const api={store:{m_ClientSettings:cs},set:async(k,v)=>{writes.push([k,v]);cs[k]=v;}};
  const ctx={NO_MOVIE:blank,PC_NO_MOVIE:blank,pcMoviePrevious:null,steamSettingsApi:()=>api,
    t:key=>key==='settings_save_error'?localized:key,log(){},useLanguage(){},DFL:{ToggleField:'toggle'},
    useState:()=>[true,v=>{uiError=v;}],h:(type,props)=>props,
    call:async(method,key,value)=>{
      calls.push(method);
      if(method==='set_setting') {
        if(fault==='throw_write')throw Error('ENOSPC');
        if(fault==='null_write')return null;
        if(fault==='write_error')return {startup_movie_prev:value,write_error:'ENOSPC'};
        if(fault==='empty_write_error')return {startup_movie_prev:value,write_error:''};
        if(fault==='missing_previous')return {};
        persisted={startup_movie_prev:{...value}};
        return persisted;
      }
      if(method==='get_settings') {
        if(fault==='throw_read')throw Error('EIO');
        if(fault==='read_error')return {...persisted,write_error:'EIO'};
        if(fault==='readback_mismatch')return {startup_movie_prev:{...original,id:'43'}};
        return persisted;
      }
      if(method==='ensure_blank_movie')return fault==='blank_false'?false:fault==='blank_truthy'?'true':true;
      throw Error(method);
    }};
  vm.createContext(ctx);
  vm.runInContext(adapter+';this.toggle=setStartupMovie;'+(deck?'this.component=StartupMovieToggle;':''),ctx);
  if(fault) {
    await assert.rejects(ctx.toggle(false));
    assert.deepEqual(writes,[],fault+' wrote native settings');
    assert.deepEqual(cs,{startup_movie_id:'42',startup_movie_local_path:'/previous.webm',startup_movie_shuffle:true});
    if(fault==='write_error'||fault==='blank_false'||fault==='read_error'||fault==='readback_mismatch')
      await assert.rejects(ctx.toggle(false),e=>e.message===localized);
    if(!deck)assert.equal(ctx.pcMoviePrevious,null,'failed prerequisite changed restore cache');
    if(deck) {
      await ctx.component().onChange(false);
      assert.equal(uiError,localized,'Deck toggle did not show localized feedback');
      assert.deepEqual(writes,[]);
    }
    return;
  }
  assert.equal(await ctx.toggle(false),false);
  assert.equal(writes.length,3);
  assert.equal(cs.startup_movie_local_path,blank);
  assert(calls.indexOf('set_setting')<calls.indexOf('ensure_blank_movie'));
  assert(calls.includes('get_settings'),'previous selection was not read back');
  // Repeated disabling must preserve the original selection.
  const disabledWrites=writes.length;
  await ctx.toggle(false);
  assert.equal(writes.length,disabledWrites,'already disabled should leave native settings alone');
  assert.deepEqual(persisted.startup_movie_prev,original);
  writes=[];
  assert.equal(await ctx.toggle(true),true);
  assert.equal(writes.length,3);
  assert.deepEqual(cs,{startup_movie_id:'42',startup_movie_local_path:'/previous.webm',startup_movie_shuffle:true});
  writes=[];
  await ctx.toggle(true);
  assert.deepEqual(writes,[],'already enabled should leave native settings alone');
  // A lost or unreadable previous selection must not reset Steam to defaults.
  cs.startup_movie_local_path=blank;persisted={};writes=[];
  await assert.rejects(ctx.toggle(true),e=>e.message===localized);
  assert.deepEqual(writes,[]);
}
(async()=>{
  for(const fault of ['write_error','empty_write_error','null_write','missing_previous','read_error','readback_mismatch',
                       'throw_write','throw_read','blank_false','blank_truthy',null])await run(fault);
})().catch(e=>{console.error(e);process.exitCode=1;});
'''
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(['node', '-e', script, platform], cwd=root, capture_output=True,
                            text=True, encoding='utf-8', timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr


def wave_bundle(monkeypatch):
    """Expose shipped components and count only bundle-owned resources, offline."""
    import test_desktop_page
    original = test_desktop_page.bundle
    def bundle():
        source, version = original()
        tracker = r"""
window.__intervals = new Map(); window.__events = new Map();
const realInterval = window.setInterval, realClear = window.clearInterval;
window.setInterval = (fn, ms, ...args) => {
  const id = realInterval(fn, ms, ...args); window.__intervals.set(id, ms); return id;
};
window.clearInterval = id => { window.__intervals.delete(id); realClear(id); };
const add = EventTarget.prototype.addEventListener, remove = EventTarget.prototype.removeEventListener;
EventTarget.prototype.addEventListener = function(type, fn, options) {
  if (this === window || this === document) {
    const key = (this === window ? 'window:' : 'document:') + type;
    if (!window.__events.has(key)) window.__events.set(key, new Set());
    window.__events.get(key).add(fn);
  }
  return add.call(this, type, fn, options);
};
EventTarget.prototype.removeEventListener = function(type, fn, options) {
  window.__events.get((this === window ? 'window:' : 'document:') + type)?.delete(fn);
  return remove.call(this, type, fn, options);
};
"""
        extra = r"""
DFL.ModalRoot = p => h('div', null, p.children);
window.__closed = 0; window.__modalCalls = 0;
DFL.showModalRaw = (node, host, title, options, unused, actions, manager) => {
  window.__modalCalls++;
  if (window.__independentDialogs) {
    // Steam modals have their own root: mounting one must leave PcPage alive.
    const pageRoot = window.__PW_ROOT__, container = document.createElement('div');
    container.id = 'steam-modal'; document.body.append(container);
    window.__PW_ROOT__ = null;
    let root;
    const closeModal = () => {
      window.__closed++;
      const previous = window.__PW_ROOT__; window.__PW_ROOT__ = root;
      window.__PW_UNMOUNT__(); window.__PW_ROOT__ = previous; container.remove();
    };
    window.__PW_MOUNT__(container.id, node.type, {...node.props, closeModal});
    root = window.__PW_ROOT__; window.__PW_ROOT__ = pageRoot;
    const win = bpGamepadWindow();
    window.__hostArgs = {origin:host === win.BrowserWindow, title, options, actions, manager:manager === win.m_ModalManager};
    return {Close:closeModal};
  }
  const closeModal = () => window.__closed++;
  window.__PW_MOUNT__('bp', node.type, {...node.props, closeModal});
  return {Close: closeModal};
};
const bridge = window.__ghBridge;
window.__ghBridge = raw => {
  const request = JSON.parse(raw);
  if (request.method !== 'get_trophies') return bridge(raw);
  Promise.resolve().then(() => window.__ghPC.reply(request.id, true, {
    ok:true, unlocked:199, total:200, items:[
      {id:'earned', name:'Fixture earned', unlocked:true}, {id:'locked', name:'Fixture locked', unlocked:false}
    ]
  }, request.generation));
};
const pageInner = PcPageInner;
PcPageInner = props => h(React.Fragment, null, h(pageInner, props), window.__buttons ? h(HubAppButtons) : null);
window.__wave = {
  dialogs: () => __pcDialogs.size,
  timers: () => __pcDialogTimers.size,
  subscribers: () => [settingsListeners.size, languageListeners.size, sourceListeners.size,
    cardFieldFeedbackListeners.size, bpFieldListeners.size, viewListeners.size],
  buttons() { window.__buttons = true; window.__independentDialogs = true; window.__dt.bp(); },
  menu() {
    const items = withThemesItem([{...h('div', {route:'/settings'}),key:'settings'}, {...h('div', {action(){}}),key:'chat'}]);
    items.find(item => item.key === 'continue-themes' || item.props.key === 'continue-themes').props.action();
  },
  music: () => openMusicPicker(2124490),
  close: () => [...__pcDialogs][0]?.(),
  swap: () => window.__ghPC.unload(() => h('div', {id:'replacement'}, 'replacement')),
  open(kind) {
    const element = kind === 'settings' ? h(PcSettings, {initialSection:'backgrounds'})
      : kind === 'art' ? h(ArtPicker, {appid:2124490, name:'Fixture'})
      : h(TrophyModal, {appid:2124490, summary:{unlocked:199,total:200}});
    showPcDialog(element, kind);
  },
  dossier: () => window.__PW_MOUNT__('bp', Sh2DossierModal, {
    dossier:{health:5,weapons:[{name:'Fixture weapon',total_ammo:3}],pocket:[{name:'Fixture key',qty:1}]}, onClose() {}
  })
};
"""
        return tracker + source.rsplit('})();', 1)[0] + extra + '})();', version
    monkeypatch.setattr(test_desktop_page, 'bundle', bundle)


@pytest.mark.parametrize('replacement', [False, True])
def test_bp_unload_unmounts_page_effects_without_external_unmount(art_browser, monkeypatch, replacement):
    wave_bundle(monkeypatch)
    page = mount(art_browser, desktop=False, gamepad=True)
    try:
        page.evaluate('window.__dt.bp()')
        page.locator('.gh-root[data-progress-state="ready"]').wait_for(state='attached')
        assert page.evaluate('window.__dt.listeners().some(n => n > 0)')
        page.evaluate('window.__wave.swap()' if replacement else 'window.__ghPC.unload()')
        page.locator('.gh-root').wait_for(state='detached')
        if replacement:
            assert page.locator('#replacement').inner_text() == 'replacement'
        page.wait_for_function('window.__intervals.size === 0', timeout=10000)
        assert page.evaluate('window.__dt.listeners()') == [0, 0, 0]
        assert page.evaluate('[...window.__events].filter(([key, fns]) => fns.size).map(([key]) => key)') == []
        assert not page._desktop_errors
    finally:
        page.close()


def test_desktop_curtain_unload_leaves_zero_listeners_and_timers(art_browser, monkeypatch):
    wave_bundle(monkeypatch)
    page = mount(art_browser, settings={'launch_curtain':True,'desktop_page':True,'live_bg':'off'})
    try:
        page.locator('.continue-desktop-overlay').wait_for()
        page.evaluate("""() => {
          window.__unregistered=0;
          SteamClient.GameSessions={RegisterForAppLifetimeNotifications:()=>({unregister:()=>window.__unregistered++})};
          window.__dt.curtainRefresh();
        }""")
        assert page.evaluate("window.__events.get('document:click').size") > 0
        assert page.evaluate("window.__events.get('document:keydown').size") > 0
        page.evaluate('window.__ghPC.unload()')
        page.wait_for_function('window.__intervals.size===0')
        assert page.evaluate('__unregistered') == 1
        assert page.evaluate('window.__dt.listeners()') == [0, 0, 0]
        assert page.evaluate('[...window.__events].filter(([key,fns])=>fns.size).map(([key])=>key)') == []
        assert not page._desktop_errors
    finally:
        page.close()


@pytest.mark.parametrize('kind,selector', [('settings', '.cps'), ('art', '.gh-art'), ('trophy', '.gh-tr-overlay')])
@pytest.mark.parametrize('close_mode', ['unload', 'close', 'unmount'])
def test_bp_dialogs_close_and_unregister_then_unload(art_browser, monkeypatch, kind, selector, close_mode):
    wave_bundle(monkeypatch)
    page = mount(art_browser, desktop=False, gamepad=True)
    try:
        page.evaluate('(kind) => window.__wave.open(kind)', kind)
        page.locator(selector).wait_for(state='attached')
        assert page.evaluate('window.__wave.dialogs()') == 1
        expected_closes = 0 if close_mode == 'unmount' else 1
        if close_mode != 'unload':
            page.evaluate('window.__PW_UNMOUNT__()' if close_mode == 'unmount' else 'window.__wave.close()')
            page.locator(selector).wait_for(state='detached')
            assert page.evaluate('[window.__wave.dialogs(), window.__closed]') == [0, expected_closes]
        page.evaluate('window.__ghPC.unload()')
        page.locator(selector).wait_for(state='detached')
        assert page.evaluate('[window.__wave.dialogs(), window.__closed]') == [0, expected_closes]
        page.wait_for_function('window.__intervals.size === 0', timeout=10000)
        assert page.evaluate('window.__dt.listeners()') == [0, 0, 0]
        assert page.evaluate('[...window.__events.values()].every(fns => fns.size === 0)')
        assert not page._desktop_errors
    finally:
        page.close()


@pytest.mark.parametrize('kind', ['field', 'scene'])
def test_bp_field_and_scene_buttons_track_independent_dialogs_on_unload(art_browser, monkeypatch, kind):
    wave_bundle(monkeypatch)
    card = {**CARD, 'media': {'scene_packs': [{'name': 'Fixture', 'scenes': [
        {'mode': 'scene:day', 'name': 'Day'}, {'mode': 'scene:night', 'name': 'Night'}]}]}}
    page = mount(art_browser, card, desktop=False, gamepad=True)
    try:
        page.evaluate('window.__wave.buttons()')
        ready = page.locator('.gh-root[data-progress-state="ready"]')
        ready.wait_for(state='attached')
        title = page.evaluate("window.__dt.text('card_layout_title')" if kind == 'field'
                              else "window.__dt.text('scene_change') + ' (F8)'")
        button = page.get_by_role('button', name=title, exact=True)
        button.wait_for()
        before = page.evaluate('window.__wave.subscribers()')
        button.click()
        page.locator('#steam-modal .cb-options').wait_for(state='attached')
        assert ready.count() == 1  # The host root is independent of the page.
        assert page.evaluate('window.__wave.dialogs()') == 1
        assert page.evaluate('window.__hostArgs') == {
            'origin': True, 'title': title, 'options': {'strTitle': title},
            'actions': {'bHideActions': False}, 'manager': True}
        after = page.evaluate('window.__wave.subscribers()')
        for index in ([2, 3, 4] if kind == 'field' else [5]):
            assert after[index] == before[index] + 1
        page.evaluate('window.__ghPC.unload()')
        page.locator('.cb-options,.gh-root').wait_for(state='detached')
        assert page.evaluate('[window.__wave.dialogs(), window.__closed]') == [0, 1]
        assert page.evaluate('window.__wave.subscribers()') == [0] * 6
        assert page.evaluate('[...window.__events.values()].every(fns => fns.size === 0)')
        assert not page._desktop_errors
    finally:
        page.close()


@pytest.mark.parametrize('opener', ['themes', 'menu', 'music', 'disposed'])
def test_delayed_dialog_openers_cancel_on_unload_and_reject_disposed_calls(art_browser, monkeypatch, opener):
    wave_bundle(monkeypatch)
    page = mount(art_browser, desktop=False, gamepad=True)
    try:
        if opener == 'music':
            page.evaluate("""() => {
                const bridge = window.__ghBridge;
                window.__ghBridge = raw => {
                    const r = JSON.parse(raw);
                    if (r.method !== 'music_search') return bridge(raw);
                    Promise.resolve().then(() => window.__ghPC.reply(r.id,true,{consent_required:true},r.generation));
                };
                window.__wave.music();
            }""")
            page.locator('.gh-mu-setup .cps-btn').wait_for()
        page.evaluate("""opener => {
            if (opener === 'themes') window.__ghPC.debug.themes();
            if (opener === 'menu') window.__wave.menu();
            if (opener === 'music') document.querySelector('.gh-mu-setup .cps-btn').click();
            window.__pendingBefore = window.__wave.timers();
            window.__ghPC.unload();
            window.__ghPC.debug.themes(); window.__ghPC.debug.settings();
            window.__ghPC.debug.art(2124490); window.__ghPC.debug.music(2124490);
            window.__wave.menu();
        }""", opener)
        assert page.evaluate('window.__pendingBefore') == (0 if opener == 'disposed' else 1)
        assert page.evaluate('window.__wave.timers()') == 0
        page.wait_for_timeout(500)
        assert page.locator('.gh-th,.cps,.gh-art,.gh-mu').count() == 0
        assert page.evaluate('window.__modalCalls') == (1 if opener == 'music' else 0)
        assert page.evaluate('window.__wave.dialogs()') == 0
        assert page.evaluate('window.__wave.subscribers()') == [0] * 6
        assert page.evaluate('[...window.__events.values()].every(fns => fns.size === 0)')
        assert not page._desktop_errors
    finally:
        page.close()


@pytest.mark.parametrize('kind', ['trophy', 'dossier'])
@pytest.mark.parametrize('language', ['en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn'])
def test_dialog_tabs_connect_selected_state_to_localized_panels(art_browser, monkeypatch, kind, language):
    wave_bundle(monkeypatch)
    page = mount(art_browser, desktop=False, gamepad=True)
    try:
        page.evaluate('(language) => window.__dt.language(language)', language)
        page.evaluate('window.__wave.dossier()' if kind == 'dossier' else 'window.__wave.open("trophy")')
        if kind == 'trophy':
            page.locator('.gh-tr-list .gh-tr-row').wait_for()
            assert page.locator('.gh-tr-pct').inner_text().endswith('99%')
        tablist = page.get_by_role('tablist')
        key = 'sh2_dossier_label' if kind == 'dossier' else 'trophies_label'
        assert tablist.get_attribute('aria-label') == page.evaluate('(key) => window.__dt.text(key)', key)
        tabs = tablist.get_by_role('tab')
        assert tabs.count() == 2
        ids = [tabs.nth(i).get_attribute('id') for i in range(2)]
        assert ids[0] and ids[1] and ids[0] != ids[1]
        for selected in [0, 1, 0]:
            tabs.nth(selected).click()
            assert [tabs.nth(i).get_attribute('aria-selected') for i in range(2)] == [str(i == selected).lower() for i in range(2)]
            assert [tabs.nth(i).get_attribute('id') for i in range(2)] == ids
            panel = page.get_by_role('tabpanel')
            assert panel.get_attribute('aria-labelledby') == ids[selected]
            assert all(tabs.nth(i).get_attribute('aria-controls') == panel.get_attribute('id') for i in range(2))
        assert not page._desktop_errors
    finally:
        page.close()


def test_sh2_text_contrast_and_reduced_motion_in_dialog(art_browser, monkeypatch):
    wave_bundle(monkeypatch)
    page = mount(art_browser, desktop=False, gamepad=True)
    try:
        page.evaluate('window.__wave.dossier()')
        path = page.locator('.sh2-ecg-svg path')
        assert path.evaluate('n => getComputedStyle(n).animationName') == 'sh2EcgPulse'
        for selector in ['.sh2-dos-val', '.sh2-dos-sec']:
            assert page.locator(selector).first.evaluate(r"""el => {
                const rgb = value => value.match(/[\d.]+/g).slice(0,3).map(Number).map(v => v/255);
                const lum = color => rgb(color).map(v => v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4)
                  .reduce((sum,v,i) => sum+v*[.2126,.7152,.0722][i],0);
                const fg = lum(getComputedStyle(el).color), bg = lum(getComputedStyle(el.closest('.sh2-dos-box')).backgroundColor);
                return (Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05) >= 4.5;
            }""")
        page.emulate_media(reduced_motion='reduce')
        assert path.evaluate('n => getComputedStyle(n).animationName') == 'none'
        assert path.evaluate('n => n.getAnimations().length') == 0
        page.emulate_media(reduced_motion='no-preference')
        assert path.evaluate('n => getComputedStyle(n).animationName') == 'sh2EcgPulse'
        assert not page._desktop_errors
    finally:
        page.close()


@pytest.fixture
def art_browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as engine:
        instance = engine.chromium.launch(headless=True)
        yield instance
        instance.close()


@pytest.mark.parametrize('scenario', ['reset', 'unmount', 'reset_error', 'apply_write', 'reset_write'])
def test_artwork_operations_cancel_stale_downloads_and_serialize_writes(art_browser, monkeypatch, scenario):
    import test_desktop_page

    original = test_desktop_page.bundle

    def bundle():
        source, version = original()
        extra = r"""
DFL.ModalRoot = p => h('div', null, p.children);
window.__art = {open: () => window.__PW_MOUNT__('bp', ArtPicker, {
  appid: 2124490, name: 'Fixture', closeModal: () => { window.__closed++; window.__PW_UNMOUNT__(); }
})};
"""
        return source.rsplit('})();', 1)[0] + extra + '})();', version

    monkeypatch.setattr(test_desktop_page, 'bundle', bundle)
    page = mount(art_browser, desktop=False, gamepad=True)
    try:
        page.evaluate(r"""() => {
          window.__writes = []; window.__closed = 0;
          const bridge = window.__ghBridge;
          window.__ghBridge = raw => {
            const r = JSON.parse(raw), reply = value => window.__ghPC.reply(r.id, true, value, r.generation);
            if (r.method === 'sgdb_list') return Promise.resolve().then(() => reply({items:[{id:7,thumb:'fixture.png'}]}));
            if (r.method === 'sgdb_image') { window.__image = () => reply({b64:'fixture',fmt:'png'}); return; }
            return bridge(raw);
          };
          window.SteamClient.Apps = {
            SetCustomArtworkForApp: () => { window.__writes.push('set'); return new Promise(r => window.__finishWrite = r); },
            ClearCustomArtworkForApp: () => {
              window.__writes.push('clear');
              if (window.__failReset) return Promise.reject(Error('EACCES'));
              if (window.__deferReset) return new Promise(r => window.__finishWrite = r);
              return Promise.resolve();
            }
          };
          window.__art.open();
        }""")
        tile = page.locator('.gh-art-it')
        reset = page.locator('.gh-art-reset').last
        tile.wait_for()
        if scenario == 'reset_write':
            page.evaluate('window.__deferReset = true')
            reset.click()
        else:
            tile.click()
            page.wait_for_function('!!window.__image')
            if scenario in ('reset', 'reset_error'):
                page.evaluate('window.__failReset = ' + ('true' if scenario == 'reset_error' else 'false'))
                reset.click()
            elif scenario == 'unmount':
                page.evaluate('window.__PW_UNMOUNT__()')
            else:
                page.evaluate('window.__image()')
                page.wait_for_function('!!window.__finishWrite')

        if scenario.endswith('_write'):
            # Force raw events even when aria-disabled: handlers must serialize writes as well.
            reset.dispatch_event('click')
            tile.dispatch_event('click')
            assert page.evaluate('window.__writes') == (['set'] if scenario == 'apply_write' else ['clear'])
            page.evaluate('window.__finishWrite()')
            page.wait_for_function('window.__closed === 1')
        else:
            if scenario == 'reset_error':
                alert = page.get_by_role('alert')
                alert.wait_for(state='visible')
                assert page.evaluate("window.__dt.text('pc_art_failed')") in alert.inner_text()
                assert 'EACCES' not in alert.inner_text()
            page.evaluate('window.__image()')
            page.wait_for_timeout(80)
            assert page.evaluate('window.__writes') == ([] if scenario == 'unmount' else ['clear'])
            assert page.evaluate('window.__closed') == (1 if scenario == 'reset' else 0)
        assert page._desktop_errors == []
    finally:
        page.close()


@pytest.mark.parametrize('desktop', [True, False], ids=['desktop', 'big_picture'])
def test_artwork_reset_after_reopen_waits_for_inflight_set(art_browser, monkeypatch, desktop):
    import test_desktop_page

    original = test_desktop_page.bundle

    def bundle():
        source, version = original()
        extra = r"""
DFL.ModalRoot = p => h('div', null, p.children);
window.__art = {open: () => window.__PW_MOUNT__('bp', ArtPicker, {
  appid: 2124490, name: 'Fixture', closeModal: () => { window.__closed++; window.__PW_UNMOUNT__(); }
})};
"""
        return source.rsplit('})();', 1)[0] + extra + '})();', version

    monkeypatch.setattr(test_desktop_page, 'bundle', bundle)
    page = mount(art_browser, desktop=desktop, gamepad=not desktop)
    try:
        page.evaluate(r"""() => {
          window.__writes = []; window.__closed = 0; window.__artState = 'default';
          const bridge = window.__ghBridge;
          window.__ghBridge = raw => {
            const r = JSON.parse(raw), reply = value => window.__ghPC.reply(r.id, true, value, r.generation);
            if (r.method === 'sgdb_list') return Promise.resolve().then(() => reply({items:[{id:7,thumb:'fixture.png'}]}));
            if (r.method === 'sgdb_image') return Promise.resolve().then(() => reply({b64:'fixture',fmt:'png'}));
            return bridge(raw);
          };
          window.SteamClient.Apps = {
            SetCustomArtworkForApp: () => {
              window.__writes.push('set');
              return new Promise(resolve => window.__finishSet = () => {
                window.__artState = 'custom'; window.__writes.push('set-complete'); resolve();
              });
            },
            ClearCustomArtworkForApp: () => {
              window.__writes.push('clear'); window.__artState = 'default'; return Promise.resolve();
            }
          };
          window.__art.open();
        }""")
        page.locator('.gh-art-it').click()
        page.wait_for_function('!!window.__finishSet')
        page.evaluate('window.__PW_UNMOUNT__(); window.__art.open()')
        page.locator('.gh-art-it').wait_for()
        page.locator('.gh-art-reset').last.click()
        # Drain queued promise callbacks while the old Steam write is still blocked.
        page.evaluate('async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); }')
        assert page.evaluate('window.__writes') == ['set']
        assert page.evaluate('window.__closed') == 0
        page.evaluate('window.__finishSet()')
        page.wait_for_function('window.__closed === 1')
        assert page.evaluate('window.__writes') == ['set', 'set-complete', 'clear']
        assert page.evaluate('window.__artState') == 'default'
        assert page._desktop_errors == []
    finally:
        page.close()


def test_artwork_write_queue_isolates_keys_recovers_and_cleans_up():
    script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('pc/bp_public_controls.js','utf8');
const c=vm.createContext({Promise,Map});
vm.runInContext(source.slice(source.indexOf('const artworkWrites ='),source.indexOf('const ART_SVG ='))+
  ';this.pending=artworkWrites;',c);
const flush=async()=>{for(let i=0;i<20;i++)await Promise.resolve();};
(async()=>{
  const calls=[];let finishFirst,finishLast;
  const first=c.queueArtworkWrite(1,0,()=>new Promise(resolve=>{calls.push('first');finishFirst=resolve;}));
  const last=c.queueArtworkWrite(1,0,()=>new Promise(resolve=>{calls.push('last');finishLast=resolve;}));
  await c.queueArtworkWrite(1,1,()=>calls.push('other asset'));
  await c.queueArtworkWrite(2,0,()=>calls.push('other app'));
  assert.deepEqual(calls,['first','other asset','other app']);
  assert.equal(c.pending.size,1);
  finishFirst();await first;await flush();
  assert.equal(calls.at(-1),'last');
  assert.equal(c.pending.size,1,'settled predecessor must retain the pending tail');
  finishLast();await last;
  assert.equal(c.pending.size,0,'fulfilled tail must be removed');

  const failed=c.queueArtworkWrite(1,0,()=>Promise.reject(Error('fixture')));
  const observed=assert.rejects(failed,/fixture/);
  const recovered=c.queueArtworkWrite(1,0,()=>calls.push('recovered'));
  await observed;await recovered;
  assert.equal(calls.at(-1),'recovered','rejected predecessor must not block the next write');
  assert.equal(c.pending.size,0);
  await assert.rejects(c.queueArtworkWrite(1,0,()=>{throw Error('sync fixture');}),/sync fixture/);
  assert.equal(c.pending.size,0,'rejected tail must be removed');
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
    result = subprocess.run(['node', '-e', script], cwd=Path(__file__).resolve().parents[2],
                            capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_deck_and_pc_playback_gates_observe_target_motion_and_cleanup():
    script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const deck=fs.readFileSync('plugin/dist/index.js','utf8'),pc=fs.readFileSync('pc/bp_suffix.js','utf8');
for(const code of [deck.slice(deck.indexOf('function usePlaybackGate('),deck.indexOf('function useReducedMotion(')),
                  'let usePlaybackGate;'+pc.slice(pc.indexOf('usePlaybackGate = function'),pc.indexOf('// Reuse the production settings'))]) {
  const changes=new Set(), events=new Map();let cleanup, intervals=0;
  const motion={matches:true,addEventListener:(n,f)=>{assert.equal(n,'change');changes.add(f);},
    removeEventListener:(n,f)=>changes.delete(f)};
  const video={paused:false,ownerDocument:{defaultView:{matchMedia:q=>{assert.equal(q,'(prefers-reduced-motion: reduce)');return motion;}}},
    pause(){this.paused=true;},play(){this.paused=false;return Promise.resolve();},
    addEventListener:(n,f)=>events.set(n,f),removeEventListener:n=>events.delete(n)};
  const c=vm.createContext({useEffect:fn=>cleanup=fn(),gameRunning:()=>false,pcBusy:()=>false,
    watchUIActivity:fn=>{fn();return ()=>{};},setInterval:()=>++intervals,clearInterval:()=>--intervals,video});
  vm.runInContext(code+';usePlaybackGate({current:video},true);',c);
  assert.equal(video.paused,true);assert.equal(changes.size,1);
  motion.matches=false;for(const f of changes)f();assert.equal(video.paused,false);
  motion.matches=true;for(const f of changes)f();assert.equal(video.paused,true);
  video.paused=false;events.get('play')();assert.equal(video.paused,true);
  cleanup();assert.equal(changes.size,0);assert.equal(events.size,0);assert.equal(intervals,0);
}
{
  const changes=new Set();let cleanup,state,pauses=0;
  const motion={matches:false,addEventListener:(n,f)=>changes.add(f),removeEventListener:(n,f)=>changes.delete(f)};
  const c=vm.createContext({useState:init=>[state=init(),v=>state=v],useEffect:fn=>cleanup=fn(),
    uiDocument:()=>({defaultView:{matchMedia:()=>motion}}),ref:{current:{pause:()=>pauses++}}});
  vm.runInContext(deck.slice(deck.indexOf('function useReducedMotion('),deck.indexOf('// BEGIN SCENE PACKS'))+
    ';useReducedMotion(ref);',c);
  assert.equal(state,false);assert.equal(changes.size,1);
  motion.matches=true;for(const f of changes)f();assert.equal(state,true);assert.equal(pauses,1);
  cleanup();assert.equal(changes.size,0);
}
"""
    result = subprocess.run(['node', '-e', script], cwd=Path(__file__).resolve().parents[2],
                            capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_saved_fields_feedback_preserves_serial_latest_changes():
    source = r"""
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const source=fs.readFileSync('pc/bp_public_controls.js','utf8');
let release,calls=[],layout={sections:{},details:'main',hidden_facts:[],shown_facts:[]};
const c=vm.createContext({Promise,Map,Set,Error,String,Math,sourceListeners:new Set(),
 cardLayoutChange:(old,action,id,value)=>({...old,details:value}),
 call:async(method,appid,value)=>{
   if(method==='get_card_layout')return layout;
   if(method==='set_card_layout'){calls.push(value.details);return new Promise(resolve=>release=v=>{if(v.sections)layout=v;resolve(v);});}
 }});
vm.runInContext(source.slice(source.indexOf('let cardFieldChanges ='),source.indexOf('// Desktop Steam interface strings'))+
 ';this.feedback=cardFieldFeedback;this.listeners=cardFieldFeedbackListeners;',c);
const flush=async()=>{for(let i=0;i<25;i++)await Promise.resolve();};
(async()=>{
 let notices=0;c.listeners.add(()=>notices++);
 const first=c.changeCardFields(1,'details',null,'few').catch(()=>false);
 const last=c.changeCardFields(1,'details',null,'all');await flush();
 assert.deepEqual(calls,['few']);assert.equal(c.feedback.get('1').pending,2);
 release({write_error:'fixture'});await first;await flush();
 assert.deepEqual(calls,['few','all']);assert.equal(c.feedback.get('1').pending,1);
 release({sections:{},details:'all'});await last;
 assert.equal(c.feedback.get('1').pending,0);assert.equal(c.feedback.get('1').error,false);
 const failed=c.changeCardFields(1,'details',null,'main').catch(()=>false);await flush();
 release({error:'fixture'});await failed;
 assert.equal(c.feedback.get('1').error,true);assert.equal(c.feedback.get('1').pending,0);
 assert(notices>=6);
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
    result = subprocess.run(['node', '-e', source], cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stdout + result.stderr


def test_bp_quick_menu_grouping_reset_scope_and_pad_dedupe():
    script = r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('pc/bp_suffix.js','utf8');
let slot=0,writes=[],viewResets=0,closed=0;
const closeModal=()=>closed++;
const c=vm.createContext({String,Number,Date,Promise,Map,Set,JSON,
 React:{Fragment:'fragment'},DFL:{ModalRoot:'modal',Focusable:'focusable'},
 h:(type,props,...children)=>({type,props:props||{},children:children.flat(Infinity)}),
 t:k=>k,bpFieldText:()=>({title:'title',failed:'failed'}),useBpChanges(){},
 bpPreferences:()=>({}),bpFieldCatalog:new Map([['1',[{key:'part.1',label:'Place'}]]]),
 useState:initial=>[slot++===0?{card_details:'main'}:slot===3?{pending:1,error:true}:initial,()=>{}],
 useRef:initial=>({current:initial}),useEffect(){},cardFieldFeedback:new Map(),cardFieldFeedbackListeners:new Set(),
 bpGamepadWindow:()=>({BrowserWindow:{localStorage:{removeItem:()=>viewResets++}}}),bpStorageKey:id=>id,bpBroadcast(){},
 cardFieldRows:()=>[{id:'x',label:'Fixture fact',on:true}],cardDetailChoices:()=>[['few','Few'],['main','Main']],
 changeCardFields:(...args)=>{writes.push(args);return Promise.resolve();}
});
vm.runInContext(source.slice(source.indexOf('const BP_DIALOG_CSS'),source.indexOf('let bpFieldOpenAt')),c);
const tree=c.BpFieldDialog({appid:1,closeModal});
const nodes=[];const walk=n=>{if(n&&typeof n==='object'){nodes.push(n);n.children?.forEach(walk);}};walk(tree);
const field=id=>nodes.find(n=>n.props['data-field']===id);
assert(nodes.some(n=>n.children?.includes('quick_saved_scope')));
assert(nodes.some(n=>n.children?.includes('quick_view_scope')));
assert(nodes.some(n=>n.children?.includes('quick_preset_hint')));
assert(nodes.some(n=>n.props.role==='status'));
assert(nodes.some(n=>n.props.role==='alert'));
field('fact.x').props.onClick();field('fact.x').props.onActivate();
assert.equal(writes.length,1,'one pad activation must write once');
field('reset-view').props.onClick();assert.equal(viewResets,1);assert.equal(writes.length,1);
field('reset-fields').props.onClick();assert.deepEqual(writes[1],[1,'details',null,null]);
assert(field('details.few')&&field('details.main'),'presets keep stable focus IDs');
tree.props.onCancel();assert.equal(closed,1,'B uses the Steam modal close route');
"""
    result = subprocess.run(['node', '-e', script], cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stdout + result.stderr

def test_native_pc_controls_and_achievement_history():
    node=shutil.which('node')
    if not node:
        pytest.skip('Node is required for the frontend VM')
    result=subprocess.run([node,str(Path(__file__).with_name('frontend_controls.cjs'))],capture_output=True,text=True,encoding='utf-8')
    assert result.returncode==0,result.stdout+result.stderr


def test_semantic_field_migration_and_localized_bridge_errors():
    source = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const deck=fs.readFileSync('plugin/dist/index.js','utf8');
const suffix=fs.readFileSync('pc/bp_suffix.js','utf8');
const prelude=fs.readFileSync('pc/bp_prelude.js','utf8');
const languages=['en','ru','uk','de','es','pt-br','zh-cn'];
const h=(type,props,...children)=>({type,props:{...props,children}});
const c=vm.createContext({console:{warn(){}},h,React:{cloneElement:(n,p,...children)=>h(n.type,{...n.props,...p},...children)}});
vm.runInContext(deck.slice(deck.indexOf('const I18N ='),deck.indexOf('let LANGUAGE ='))+';this.words=I18N;',c);
vm.runInContext(suffix.slice(suffix.indexOf('function bpChooseFields('),suffix.indexOf('function PcFieldPanel(')),c);
const hash=text=>{let n=5381;for(const ch of text.replace(/\d+/g,'#'))n=(n*33^ch.charCodeAt(0))>>>0;return 'field.'+n+'.0';};
for(const oldLanguage of languages) {
  const prefs={[hash(c.words[oldLanguage].achievements)]:false,'part.3':false};
  for(const language of languages) {
    const tree=h('div',{className:'gh-root'},h('div',{className:'gh-factbar'},
      h('div',{'data-bp-field':'achievements'},h('div',{className:'gh-fl'},c.words[language].achievements)),
      h('div',{'data-bp-field':'last_achievement'},h('div',{className:'gh-fl'},c.words[language].last_achievement))));
    const fields=[];
    const result=c.bpChooseFields(tree,prefs,fields,{});
    assert.equal(prefs['field.achievements'],false);
    assert.equal(prefs['part.3'],false);
    assert.deepEqual(fields.map(f=>f.key),['field.achievements','field.last_achievement']);
    assert.equal(result.props.children[0].props.children.length,1);
  }
}
const logs=[];
const bridge=vm.createContext({console:{warn:(...args)=>logs.push(args)},window:{},Promise,Map,Error,Date,Math,JSON,
  setTimeout:fn=>{bridge.expire=fn;},clearTimeout() {}});
vm.runInContext('const __ghPending=new Map(); const __ghGeneration="test"; let __ghSeq=0; let LANGUAGE="en";'+
  prelude.slice(prelude.indexOf('function pcBridgeError('),prelude.indexOf('const routerHook ='))+
  '; this.rpc=call;',bridge);
(async()=>{
 for(const language of languages) {
  vm.runInContext('LANGUAGE='+JSON.stringify(language),bridge);
  for(const mode of ['reject','timeout','throw']) {
   bridge.window.__ghBridge=mode==='timeout'?()=>{}:mode==='throw'?()=>{throw Error('raw RPC detail');}:undefined;
   const result=bridge.rpc('preview_tester_report').then(()=>null,e=>e.message);
   if(mode==='timeout')bridge.expire();
   const message=await result;
   assert(message && !message.includes('preview_tester_report'));
   assert(!/no answer in time|not connected/.test(message));
   if(language!=='en')assert(!message.includes('Try again'));
  }
 }
 assert.equal(logs.length,21);
 console.log('semantic field migration: 49 language transitions PASS; bridge reject/timeout/throw: 21 PASS');
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
    result = subprocess.run(['node', '-e', source], cwd=Path(__file__).resolve().parents[2],
                            capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stdout + result.stderr


def test_artwork_tiles_have_distinct_accessible_names():
    source = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const deck=fs.readFileSync('plugin/dist/index.js','utf8');
const c=vm.createContext({console,Map,Set,Date,window:{},DATA:'/',LANGUAGE:'en',
 React:{Fragment:'fragment'},DFL:{Focusable:'focusable',ModalRoot:'modal'},useLanguage(){},useEffect(){},
 useRef:()=>({current:null}),useState:init=>[init?.items===null?{items:[{id:10,thumb:'a',author:{name:'A'}},{id:20,thumb:'b',author:{name:'B'}}]}:init,()=>{}],
 h:(type,props,...children)=>({type,props:props||{},children:children.flat(Infinity)})});
vm.runInContext(deck.slice(deck.indexOf('const I18N ='),deck.indexOf('let LANGUAGE ='))+';this.t=k=>I18N[LANGUAGE][k]||k;',c);
const art=fs.readFileSync('pc/bp_public_controls.js','utf8');
vm.runInContext(art.split('\n').filter(line=>line.startsWith('Object.assign(I18N')).join('\n'),c);
vm.runInContext(art.slice(art.indexOf('const ART_TABS ='),art.indexOf('// Big Picture has its own')),c);
const nodes=[];const walk=node=>{if(node&&typeof node==='object'){nodes.push(node);for(const child of node.children||[])walk(child);}};
walk(c.ArtPicker({appid:1,name:'Fixture',closeModal(){}}));
const tiles=nodes.filter(n=>n.props.className?.startsWith('gh-art-it '));
assert.equal(tiles.length,2);
assert.notEqual(tiles[0].props['aria-label'],tiles[1].props['aria-label']);
for(const tile of tiles){assert.equal(tile.props.role,'button');assert(tile.props['aria-label'].includes('Cover'));assert.equal(tile.children[0].props.alt,'');}
console.log('Artwork accessible names and decorative image alternatives: PASS');
"""
    result = subprocess.run(['node', '-e', source], cwd=Path(__file__).resolve().parents[2],
                            capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stdout + result.stderr


def test_backend_failure_is_distinct_from_bridge_disconnection():
    source = r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const prelude=fs.readFileSync('pc/bp_prelude.js','utf8');
const suffix=fs.readFileSync('pc/bp_suffix.js','utf8');
const c=vm.createContext({console:{warn(){}},window:{},Promise,Map,Error,Date,Math,JSON,setTimeout(){},clearTimeout(){}});
vm.runInContext('const __ghPending=new Map(); const __ghGeneration="test"; let __ghSeq=0; let LANGUAGE="en"; const _pcReleaseCurtain=()=>{};'+
 prelude.slice(prelude.indexOf('function pcBridgeError('),prelude.indexOf('const routerHook ='))+
 ';this.rpc=call; this.reply={'+suffix.match(/  reply\(id, ok, value, generation\) \{[\s\S]*?\n  \},/)[0]+'};',c);
(async()=>{
 const messages=new Set();
 for(const language of ['en','ru','uk','de','es','pt-br','zh-cn']) {
  vm.runInContext('LANGUAGE='+JSON.stringify(language),c);
  delete c.window.__ghBridge;
  const disconnected=await c.rpc('fixture').catch(e=>e.message);
  c.window.__ghBridge=raw=>{
   const request=JSON.parse(raw);
   c.reply.reply(request.id,true,'stale reply', 'stale');
   c.reply.reply(request.id,false,'private backend detail',request.generation);
  };
  const failed=await c.rpc('fixture').catch(e=>e.message);
  assert.notEqual(failed,disconnected,language+': backend failure must not claim disconnection');
  assert.equal(failed,c.pcBridgeError('failed').message);
  assert.notEqual(failed,c.pcBridgeError('timeout').message);
  assert(!failed.includes('private backend detail'));
  if(language==='ru') assert(failed.includes('Попробуй'));
  if(language==='uk') assert(failed.includes('Спробуй'));
  messages.add(failed);
  c.window.__ghBridge=raw=>{const r=JSON.parse(raw);c.reply.reply(r.id,true,{saved:true},r.generation);};
  assert.equal((await c.rpc('fixture')).saved,true);
 }
 assert.equal(messages.size,7,'all seven failure messages must be localized');
 console.log('backend failure / disconnected bridge / stale reply / successful reply: 7 languages PASS');
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
    result = subprocess.run(['node', '-e', source], cwd=Path(__file__).resolve().parents[2],
                            capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('tab,tile_width,max_columns', [(0, 116, 7), (1, 330, 3), (2, 240, 4), (3, 240, 4)])
def test_artwork_rows_fit_after_resize(tab, tile_width, max_columns):
    from test_pc_bundle_playwright_e2e import _mini_react_harness_js

    pw = pytest.importorskip('playwright.sync_api')
    root = Path(__file__).resolve().parents[2]
    art = (root / 'pc/bp_public_controls.js').read_text(encoding='utf-8')
    source = """
const React=window.SP_REACT, h=React.createElement;
const {useState,useRef,useEffect}=React;
const LANGUAGE='en', I18N={en:{}}, DATA='/', pluginSettings={};
const t=k=>I18N.en[k]||k, useLanguage=()=>{}, sfwSuppressed=()=>false;
const DFL={Focusable:p=>h('div',p,p.children),ModalRoot:p=>h('div',p,p.children)};
const call=async()=>({items:Array.from({length:28},(_,id)=>({id,thumb:'fixture.png'}))});
""" + '\n'.join(line for line in art.splitlines() if line.startswith('Object.assign(I18N.en'))
    source += art[art.index('const ART_TABS ='):art.index('// Big Picture has its own')]
    source += ";window.__PW_MOUNT__('root',ArtPicker,{appid:1,name:'Fixture'});"
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1280, 'height': 800})
        try:
            page.route('**/*', lambda route: route.fulfill(status=200, body=''))
            page.set_content('<div id="root"></div>')
            page.evaluate(_mini_react_harness_js())
            page.add_script_tag(content=source)
            page.locator('.gh-art-it').first.wait_for()
            page.locator('.gh-art-tab').nth(tab).click()
            for width, height in [(1280, 800), (853, 533), (1920, 1080), (3440, 1440), (853, 533)]:
                page.set_viewport_size({'width': width, 'height': height})
                page.wait_for_function("""({tileWidth,maxColumns}) => {
                    const grid=document.querySelector('.gh-art-grid');
                    const tiles=[...grid.querySelectorAll('.gh-art-it')];
                    const columns=Math.min(maxColumns,Math.floor(grid.clientWidth/(tileWidth+12)));
                    const firstRow=tiles.filter(n=>n.offsetTop===tiles[0]?.offsetTop);
                    return grid.scrollWidth <= grid.clientWidth && tiles.length===28 &&
                        tiles.every(n=>n.getBoundingClientRect().width===tileWidth) && firstRow.length===columns;
                }""", arg={'tileWidth': tile_width, 'maxColumns': max_columns}, timeout=2500)
                geometry = page.locator('.gh-art-grid').evaluate("""grid => ({
                    width:grid.clientWidth, scroll:grid.scrollWidth,
                    tiles:[...grid.querySelectorAll('.gh-art-it')].map(n=>{
                        const r=n.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,right:r.right};
                    }), left:grid.getBoundingClientRect().left, right:grid.getBoundingClientRect().right
                })""")
                assert geometry['scroll'] <= geometry['width'], (width, tab, geometry)
                tiles = geometry['tiles']
                assert len(tiles) == 28
                columns = min(max_columns, (geometry['width'] // (tile_width + 12)))
                rows = {}
                for tile in tiles:
                    assert tile['width'] == tile_width, (width, tab, geometry)
                    assert geometry['left'] <= tile['x'] < tile['right'] <= geometry['right']
                    rows.setdefault(tile['y'], []).append(tile)
                assert all(len(row) == columns for row in list(rows.values())[:-1]), (width, tab, rows)
            page.evaluate('window.__PW_UNMOUNT__()')
        finally:
            browser.close()


def test_bp_global_style_timer_tracks_target_window_visibility():
    root = Path(__file__).resolve().parents[2]
    suffix = (root / 'pc/bp_suffix.js').read_text(encoding='utf-8')
    fn_start = suffix.index('function pcTargetWindowVisible()')
    timer_end = suffix.index('\nlet __pcMounted', fn_start)
    snippet = suffix[fn_start:timer_end]
    script = """
const assert = require('node:assert/strict');
const vm = require('node:vm');
let styles = 0, glyphs = 0, tick = null;
const sharedDoc = { hidden: true };
const bpDoc = { hidden: false };
const sandbox = {
  document: sharedDoc,
  window: { SteamUIStore: { WindowStore: { GamepadUIMainWindowInstance: { BrowserWindow: { document: bpDoc } } } } },
  uiDocument: () => bpDoc,
  ensureGlobalStyle: () => { styles++; },
  pcRefreshControllerGlyphs: () => { glyphs++; },
  setInterval: (fn) => { tick = fn; return 1; },
};
vm.runInNewContext(process.argv[1], sandbox);
assert.equal(typeof tick, 'function');
tick();
assert.equal(styles, 1, 'visible BP window must refresh even when SharedJSContext is hidden');
assert.equal(glyphs, 1);
bpDoc.hidden = true;
tick();
assert.equal(styles, 1, 'hidden BP window must pause style refresh');
assert.equal(glyphs, 1);
bpDoc.hidden = false;
tick();
assert.equal(styles, 2, 're-shown BP window must resume refresh on next tick');
assert.equal(glyphs, 2);
"""
    result = subprocess.run(['node', '-e', script, snippet], capture_output=True, text=True, encoding='utf-8')
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize('case', ['media', 'timers'])
def test_night_media_cancellation_and_rpc_timers(case):
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(['node', str(root / 'tests/deck/reliability.cjs'), case],
                            cwd=root, capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_hero_reveal_css_respects_reduced_motion():
    import re
    from playwright.sync_api import sync_playwright
    source = (Path(__file__).resolve().parents[2] / 'plugin/dist/index.js').read_text(encoding='utf-8')
    css = source[source.index('const CSS ='):source.index('// The row with Play')]
    # Exercise every shipped hero reveal selector, so a sibling cannot escape the guard.
    selectors = re.findall(r'([^{}\n]+)\{[^{}]*animation:gh-(?:fade|in)\b', css)
    assert set(selectors) == {'.gh-bg', '.gh-panel', '.gh-factbar', '.gh-shot'}
    with sync_playwright() as engine:
        browser = engine.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.set_content(''.join(f'<div class="{selector[1:]}"></div>' for selector in selectors))
            page.evaluate("const DFL={}, GAME_RAIL_CSS='', playBarCss=()=>'';" + css + ";document.head.appendChild(Object.assign(document.createElement('style'),{textContent:CSS('#7ec0ff',false)}));")
            for motion in ('no-preference', 'reduce', 'no-preference'):
                page.emulate_media(reduced_motion=motion)
                animations = page.locator('body>div').evaluate_all('els=>els.map(el=>getComputedStyle(el).animationName)')
                assert animations == (['none'] * 4 if motion == 'reduce' else ['gh-fade', 'gh-in', 'gh-in', 'gh-in'])
        finally:
            browser.close()
