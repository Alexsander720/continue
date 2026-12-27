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
  setTimeout:fn=>{bridge.expire=fn;}});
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
