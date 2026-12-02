// Real shared Deck/PC Wavu component, synthetic input and RPCs, no browser/network.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=process.argv[2]||'.';
const source=fs.readFileSync(root+'/plugin/dist/index.js','utf8');
const start=source.indexOf('function TekkenWavuSettings('),end=source.indexOf('\nfunction QamContent()',start);
assert(start>=0&&end>start);
let settings={tekken_wavu_enabled:false,tekken_id:''},cursor=0;
const slots=[],effects=[],requests=[],changes=[];
const h=(type,props,...children)=>({type,props:props||{},children});
const context={h,t:k=>k,DFL:{ToggleField:'toggle',TextField:'input',ButtonItem:'button'},
  useState(value){const i=cursor++;if(!(i in slots))slots[i]=value;return [slots[i],v=>slots[i]=v];},
  useEffect(fn,deps){const i=cursor++,old=effects[i];if(!old||deps.some((v,j)=>v!==old[j])){effects[i]=deps;fn();}},
  viewing:{appid:1778820},sourceListeners:new Set(),
  call:async(method,...args)=>{requests.push([method,...args]);return {ok:false};}};
vm.createContext(context);vm.runInContext(source.slice(start,end),context);
const update=async(key,value)=>{changes.push([key,value]);settings={...settings,[key]:key==='tekken_id'?value.replace(/[- ]/g,''):value};};
function render(){cursor=0;return context.TekkenWavuSettings({settings,update});}
function nodes(tree,type){return [tree,...tree.children.flatMap(c=>c&&typeof c==='object'?nodes(c,type):[])].filter(n=>n.type===type);}
function refresh(tree){return nodes(tree,'button').find(n=>n.children[0]==='tekken_wavu_refresh');}
function save(tree){return nodes(tree,'button').find(n=>n.children[0]==='resume_note_save');}
(async()=>{
  let tree=render();assert.equal(nodes(tree,'toggle')[0].props.checked,false);assert(refresh(tree).props.disabled);
  await nodes(tree,'toggle')[0].props.onChange(true);tree=render();assert(refresh(tree).props.disabled);
  nodes(tree,'input')[0].props.onChange({target:{value:'TEST/1234ABCD'}});tree=render();assert(save(tree).props.disabled);assert(refresh(tree).props.disabled);
  nodes(tree,'input')[0].props.onChange({target:{value:'TEST-1234-ABCD'}});tree=render();assert.equal(save(tree).props.disabled,false);assert(refresh(tree).props.disabled);
  assert.equal(requests.length,0);await save(tree).props.onClick();render();tree=render();assert.equal(settings.tekken_id,'TEST1234ABCD');assert.equal(refresh(tree).props.disabled,false);
  await refresh(tree).props.onClick();tree=render();assert.deepEqual(requests,[['refresh_tekken_wavu']]);
  assert(tree.children.some(n=>n&&n.props&&n.props.role==='status'&&n.children[0]==='tekken_wavu_unavailable'));
  await nodes(tree,'toggle')[0].props.onChange(false);tree=render();assert(refresh(tree).props.disabled);
  nodes(tree,'input')[0].props.onChange({target:{value:''}});tree=render();await save(tree).props.onClick();assert.equal(settings.tekken_id,'');
  assert.equal(requests.length,1);assert(changes.some(([key,value])=>key==='tekken_wavu_enabled'&&value===false));
  console.log('TEKKEN Wavu shared Deck/PC controls: PASS');
})().catch(error=>{console.error(error);process.exitCode=1;});
