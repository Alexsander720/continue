import shutil
import subprocess
from pathlib import Path
import pytest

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
vm.runInContext('const __ghPending=new Map(); const __ghGeneration="test"; let __ghSeq=0; let LANGUAGE="en";'+
 prelude.slice(prelude.indexOf('function pcBridgeError('),prelude.indexOf('const routerHook ='))+
 ';this.rpc=call; this.reply={'+suffix.match(/  reply\(id, ok, value, generation\).*\},/)[0]+'};',c);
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
