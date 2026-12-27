// Offline lifecycle regressions executing shipped plain JS; no browser or network.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const src = fs.readFileSync(process.argv[2], 'utf8');
const section = (a, b) => {
  const i = src.indexOf(a), j = src.indexOf(b, i + a.length);
  assert(i >= 0 && j > i, a);
  return src.slice(i, j);
};
let host;
class Host {
  constructor(fn) { this.fn = fn; this.slots = []; this.effects = []; }
  render() {
    host = this; this.i = 0; this.todo = []; this.tree = this.fn(); host = null;
    for (const f of this.todo) f();
    return this.tree;
  }
  unmount() { for (const e of this.effects) e?.cleanup?.(); }
}
const useRef = v => { const i = host.i++; return host.slots[i] || (host.slots[i] = {current:v}); };
const useState = v => {
  const o = host, i = host.i++;
  if (!(i in o.slots)) o.slots[i] = typeof v === 'function' ? v() : v;
  return [o.slots[i], n => o.slots[i] = typeof n === 'function' ? n(o.slots[i]) : n];
};
function useEffect(fn, deps) {
  const o = host, i = host.i++, old = o.effects[i];
  if (!old || !deps || deps.some((v, j) => !Object.is(v, old.deps[j])))
    o.todo.push(() => { old?.cleanup?.(); o.effects[i] = {deps, cleanup:fn()}; });
}
const noop = () => {}, h = (type, props, ...children) => ({type, props:props || {}, children:children.flat(Infinity)});
const flush = async () => { for (let i = 0; i < 40; i++) await Promise.resolve(); };
function find(tree, pred) {
  if (!tree || typeof tree !== 'object') return null;
  if (pred(tree)) return tree;
  for (const x of tree.children || []) { const r = find(x, pred); if (r) return r; }
  return null;
}
const button = (o, label) => find(o.tree, x => x.children?.[0] === label && typeof x.props?.onClick === 'function');
function context(extra = {}) {
  const c = vm.createContext({console, Promise, Map, Set, Math, Number, JSON, Error, Date, setTimeout, clearTimeout,
    useRef, useState, useEffect, h, React:{Fragment:'Fragment'}, DFL:new Proxy({}, {get:(_, k) => k}),
    t:(k, ...args) => [k, ...args].join('|'), useLanguage:noop, log:noop, sourceListeners:new Set(), ...extra});
  vm.runInContext(section('function rowButton(', 'function CardLayoutEditor('), c);   // buttons and folds shared by every section
  return c;
}
async function noteRace() {
  for (const action of ['save', 'clear']) for (const reply of ['ok', 'error', 'reject']) for (const returnToA of [false, true]) {
    let appid = 1, resolve, reject;
    const c = context({useViewing:() => ({appid}), call:async (method, id) => {
      if (method === 'get_resume_entry') return {note:'original ' + id, controls:''};
      return new Promise((a, b) => { resolve = a; reject = b; });
    }});
    vm.runInContext(section('function NoteEditor(', '// Updates: the backend'), c);
    const o = new Host(() => c.NoteEditor()); o.render(); await flush(); o.render();
    let pending;
    if (action === 'save') {
      button(o, 'resume_note_edit').props.onClick(); o.render();
      find(o.tree, x => x.type === 'textarea').props.onChange({target:{value:'edited A'}}); o.render();
      pending = button(o, 'resume_note_save').props.onClick();
    } else pending = button(o, 'resume_note_clear').props.onClick();
    appid = 2; o.render(); await flush(); o.render();
    assert.equal(button(o, 'resume_note_clear').props.disabled, false, 'target change must reset busy');
    if (returnToA) { appid = 1; o.render(); await flush(); o.render(); }
    if (reply === 'reject') reject(Error('offline fixture'));
    else resolve(reply === 'ok' ? {note:'edited A', controls:''} : {error:'fixture'});
    await pending; await flush(); o.render();
    const expected = 'original ' + appid;
    assert.equal(find(o.tree, x => x.children?.includes(expected))?.children[0], expected, 'late A reply changed another editor generation');
    assert(!find(o.tree, x => x.props?.role === 'alert'), 'late error changed B');
    o.unmount(); assert.equal(c.sourceListeners.size, 0);
  }
}
async function hltbIndependent() {
  const calls = [];
  const c = context({window:{}, useAchievements:noop, useAchievementList:() => ({}), namesAchievements:() => false, useStandaloneMusic:noop, sfwSuppressed:() => false,
    IS_LINUX:false, uiBusy:() => false, cardWithinDeadline:load => load(), activeInterval:() => noop,
    localizedCall:async m => { calls.push(m); return m === 'get_card' ? {standalone:true} : m === 'get_hltb' ? new Promise(noop) : {}; },
    call:async m => m === 'get_power' ? {ac:true} : {standalone:true}, refreshMediaLatest:async () => { calls.push('media'); return {}; }});
  // Execute the actual initial page effect without unrelated layout/DOM effects.
  const initial = section('function GameHubPanel(', '\n  useEffect(() => {\n    let alive = true, busy = false;');
  vm.runInContext(initial + '\nreturn null; }', c);
  const o = new Host(() => c.GameHubPanel({appid:42})); o.render(); await flush();
  assert(calls.includes('get_about') && calls.includes('media'), 'pending HLTB blocked description/media: ' + calls);
  o.unmount();
}
async function playbackReplacement() {
  let activity, pauses = 0, running = true;
  const video = () => ({ownerDocument:{}, paused:false, pause() { pauses++; this.paused = true; },
    play:async function() { this.paused = false; }, listeners:new Map(),
    addEventListener(k, fn) { this.listeners.set(k, fn); }, removeEventListener(k) { this.listeners.delete(k); }});
  const ref = {current:video()};
  const c = context({watchUIActivity:fn => { activity = fn; fn(); return noop; }, uiBusy:() => running, gameRunning:() => running});
  vm.runInContext(section('function usePlaybackGate(', '// Which video to play:'), c);
  const o = new Host(() => c.usePlaybackGate(ref, true)); o.render(); assert.equal(pauses, 1);
  ref.current = video(); o.render(); activity();
  assert.equal(pauses, 2, 'replacement autoplay video was never paused');
  ref.current.paused = false; ref.current.listeners.get('play')?.();
  assert.equal(ref.current.paused, true, 'play event must recheck gate');
  running = false; activity(); assert.equal(ref.current.paused, false, 'video must resume after game exit');
  o.unmount(); assert.equal(ref.current.listeners.size, 0);
}
async function homePower() {
  let start, tick, plugged = false, powerCalls = 0, heroScans = 0;
  const settings = {standalone:true, preset:'balanced', home_live:true, home_music:false};
  const doc = {body:{}, querySelectorAll:() => { heroScans++; return []; }, documentElement:{clientWidth:1280}};
  const c = context({IS_LINUX:true, window:{SteamUIStore:{WindowStore:{GamepadUIMainWindowInstance:{BrowserWindow:{document:doc}, m_history:{location:{pathname:'/library/home'}}}}}},
    call:async m => m === 'get_settings' ? settings : m === 'get_power' ? (powerCalls++, {ac:plugged}) : null,
    continueMusicAllowed:() => true, watchMediaContext:() => noop, uiBusy:() => false, uiDocument:() => doc,
    activeInterval:fn => { tick = fn; return noop; }, setInterval:fn => { start = fn; return 1; }, clearInterval:noop,
    settingsListeners:new Set(), homeLiveCache:new Map(), sfwSuppressed:() => false});
  vm.runInContext(section('function livePolicy(', 'function limitVideoWindow('), c);
  vm.runInContext(section('function patchHomeLive()', 'let unpatchHomeLive'), c);
  const close = c.patchHomeLive(); start(); await flush(); plugged = true;
  for (let i = 0; i < 150; i++) { tick(); await flush(); }
  assert(powerCalls >= 2, 'charger never refreshed; calls=' + powerCalls);
  assert(heroScans > 0, 'Home video policy did not enable after connecting the charger');
  assert.equal(c.window.__ghHomeLive().settings.preset, 'balanced'); close();
}
async function cacheFeedback() {
  for (const result of [{ok:true}, {ok:false, deferred:'busy'}, {ok:false, error:'fixture'}, null]) {
    const calls = [];
    const c = context({LANGUAGE:'en',useViewing:() => null, viewing:null, IS_LINUX:true, otherTabMaster:() => false, otherBrightnessBar:() => false,
      NowPlaying:noop, GameBgPicker:noop, NoteEditor:noop, CollectSaveBundle:noop, CardLayoutEditor:noop,
      NonSteamAndCommunityControls:noop, CommunityCatalogControls:noop, UpdateRow:noop, StartupMovieToggle:noop, ProfileSyncControls:noop,
      TrophySettingsControls:noop, DeckMusicSection:noop, TekkenWavuSettings:noop, applyHomeLiveSetting:noop,
      homeLiveRefresh:() => calls.push('refresh'), call:async m => {
        if (m === 'clear_media_cache') { if (!result) throw Error('fixture'); return result; }
        return m === 'get_settings' ? {standalone:true} : {standalone:true, deck_readers:[]};
      }});
    vm.runInContext(section('const intlLocale =', 'const withUnit =') + section('const withUnit =', '\n'), c);
    vm.runInContext(section('function QamContent()', 'function HubIcon()'), c);
    const o = new Host(() => c.QamContent()); o.render(); await flush(); o.render();
    await button(o, 'clear_cache').props.onClick(); await flush(); o.render();
    const expected = result?.ok ? 'clear_cache_done' : result?.deferred === 'busy' ? 'clear_cache_busy' : 'clear_cache_failed';
    assert(find(o.tree, x => x.props?.role === 'status' && x.children?.includes(expected)), 'missing result ' + expected);
    assert.equal(calls.includes('refresh'), !!result?.ok); o.unmount();
  }
}
async function lanExpiry() {
  for (const pcStyle of [false, true]) {
    let refresh, active = true;
    const share = () => active ? {ok:true, active:true, address:'127.0.0.1:54321', pin:'482913', expires_in:3} : {active:false};
    const c = context({safeCount:v => Number(v) || 0, safeProfileName:v => v, safeProfileLoc:v => v,
      call:async () => share(), setInterval:fn => { refresh = fn; return 1; }, clearInterval:noop});
    vm.runInContext(section('function safeLanAddr(', '// END PROFILE SYNC UX'), c);
    const o = new Host(() => c.ProfileSyncControls({pcStyle})); o.render(); await flush(); o.render(); await flush(); o.render();
    assert(button(o, 'lan_stop'), 'active share should stop');
    assert(refresh, 'visible share has no status refresh');
    active = false; await refresh(); await flush(); o.render();
    assert(button(o, 'lan_share'), 'expired/used share must offer a new share');
    assert(!JSON.stringify(o.tree).includes('482913'), 'stale PIN remains visible');
    o.unmount();
  }
}
async function lanPendingExpiry() {
  let timer, now = 0, hang = false, resolveOld;
  class Clock extends Date { static now() { return now; } }
  const share = {ok:true, active:true, address:'127.0.0.1:54321', pin:'482913', expires_in:3};
  const c = context({Date:Clock, safeCount:v => Number(v) || 0,
    call:async () => hang ? new Promise(resolve => { resolveOld = resolve; }) : share,
    setInterval:fn => { timer = fn; return 1; }, clearInterval:noop});
  vm.runInContext(section('function safeLanAddr(', '// END PROFILE SYNC UX'), c);
  const o = new Host(() => c.ProfileSyncControls()); o.render(); await flush(); o.render(); await flush(); o.render();
  hang = true; now = 1000; const pending = timer(); await flush();
  now = 4000; await timer(); o.render();
  assert(button(o, 'lan_share'), 'local deadline must expire a hung status RPC');
  resolveOld(share); await pending; await flush(); o.render();
  assert(!JSON.stringify(o.tree).includes('482913'), 'late status resurrected the expired PIN'); o.unmount();
}
async function unsupported() {
  const c = context(); vm.runInContext(section('// BEGIN EMPTY STATE UX', '// END EMPTY STATE UX'), c);
  for (const lang of ['en', 'ru', 'uk', 'de', 'es', 'pt-br', 'zh-cn']) {
    // Product decision: unsupported games keep a clean page; the localized text stays available for other surfaces.
    assert.equal(c.renderEmptyState({progress_state:'unsupported'}, lang, h), null, lang + ': unsupported page must stay clean');
    assert.ok(c.emptyMessage({progress_state:'unsupported'}, lang), lang + ': unsupported text missing');
  }
}
async function trophyIdle() {
  let timer, timerMs, activity, running = false, now = 0, calls = 0;
  class Clock extends Date { static now() { return now; } }
  const c = context({Date:Clock, pluginSettings:{}, gameRunning:() => running,
    watchUIActivity:fn => { activity = fn; fn(); return noop; }, setInterval:(fn, ms) => { timer = fn; timerMs = ms; return 1; }, clearInterval:noop,
    call:async () => { calls++; return []; }, dispatchLiveTrophyToast:noop});
  vm.runInContext(section('function startTrophyToastPoller()', 'function TrophySettingsControls('), c);
  const stop = c.startTrophyToastPoller(); await flush(); calls = 0;
  assert.equal(timerMs, 15000, 'idle poll timer must back off too');
  for (let i = 0; i < 40; i++) { now += 1500; await timer(); }
  assert(calls <= 4, 'idle RPC/min=' + calls + ', expected <=4');
  console.log('idle RPC/min=' + calls);
  const beforeLaunch = calls;
  running = true; activity?.(); await flush();
  assert.equal(calls, beforeLaunch + 1, 'game launch must poll immediately'); calls = 0;
  assert.equal(timerMs, 1500, 'in-game timer cadence changed');
  for (let i = 0; i < 40; i++) { now += 1500; await timer(); }
  assert.equal(calls, 40, 'in-game RPC cadence changed'); stop();
  console.log('in-game RPC/min=' + calls);
}
async function cardSettings() {
  for (const state of ['ready','no_save','unsupported','reader_error','hidden','sfw_hidden','sfw_pending','unavailable']) {
    let reads=0, reject=state==='unavailable';
    let card={appid:1,progress_state:state==='hidden'?'ready':state,block:{title:'SECRET PLACE',sub:'SECRET QUEST'},
      available_facts:[{id:'x',label:'SECRET FACT',value:'SECRET FILE'}],media:{wall:'SECRET ART'},note:'SECRET NOTE'};
    if(state.startsWith('sfw_'))card={...card,progress_state:'ready',[state]:true};
    if(state==='hidden')card={...card,display:{story:false,facts:false}};
    const c=context({window:{appStore:{GetAppOverviewByAppID:()=>({local_per_client_data:{installed:true}})}},
      I18N:Object.fromEntries(['en','ru','uk','de','es','pt-br','zh-cn'].map(k=>[k,{}])),
      call:async method=>{if(reject||(state==='sfw_pending'&&method==='get_card_layout'))throw Error('bridge');if(method==='get_card'){reads++;return card;}
        return {sections:{},custom_facts:[],hidden_facts:[],shown_facts:[],fact_order:[]};}});
    vm.runInContext(section('// BEGIN SFW POLICY','// END SFW POLICY'),c);
    vm.runInContext(section('// BEGIN CARD SETTINGS STATUS','// END CARD SETTINGS STATUS'),c);
    vm.runInContext(section('function CardLayoutEditor(','function CustomCardFactEditor('),c);
    const o=new Host(()=>c.CardLayoutEditor({appid:1,settings:{}}));o.render();await flush();o.render();
    const status=find(o.tree,n=>n.type===c.CardSettingsStatus);
    const expected=state.startsWith('sfw_')?'sfw':state==='no_save'?'play':state;
    assert.equal(status.props.state,expected);
    if(expected==='sfw') {
      assert(!JSON.stringify(o.tree).includes('SECRET'),'SFW leaked fields or artwork');
      assert.equal(o.tree.type,c.CardSettingsStatus,'SFW must show only generic status');
    }
    if(['reader_error','unavailable'].includes(state)) {
      reject=false;card={...card,progress_state:'ready'};
      status.props.retry();await flush();o.render();
      assert.equal(find(o.tree,n=>n.type===c.CardSettingsStatus).props.state,'ready');
      assert(reads>0);
    }
    if(expected==='ready') {
      assert(find(o.tree,n=>n.props['data-field']==='details'),'preset has stable focus ID');
      assert(find(o.tree,n=>n.props.description==='quick_preset_hint'),'preset warns about clearing custom toggles');
      assert(button(o,'quick_reset_fields'),'reset names saved fields');
    }
    o.unmount();assert.equal(c.sourceListeners.size,0);
  }
}
const cases = {noteRace, hltbIndependent, playbackReplacement, homePower, cacheFeedback, lanExpiry, lanPendingExpiry, unsupported, trophyIdle, cardSettings};
cases[process.argv[3]]().then(() => console.log(process.argv[3] + ' PASS')).catch(e => { console.error(e); process.exitCode = 1; });
