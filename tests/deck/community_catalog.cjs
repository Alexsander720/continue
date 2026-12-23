// The switch for games added by the community: what it asks for, what it says, and that a late answer changes nothing.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync((process.argv[2]||'.')+'/plugin/dist/index.js','utf8').replace(/\r\n/g,'\n');
const cut=(a,b)=>{const i=source.indexOf(a),j=source.indexOf(b,i);assert(i>=0&&j>i,a);return source.slice(i,j);};
const h=(type,props,...children)=>({type,props:props||{},children:children.flat(Infinity)});
const all=n=>!n||typeof n!=='object'?[]:[n,...n.children.flatMap(all)];
const tick=()=>new Promise(r=>setImmediate(r));

function mount(answers,{enabled=false,save=true}={}){
  let cursor=0;const slots=[],effects=[],cleanups=[],asked=[],cards=[],settings={community_catalog:enabled};
  const c={h,t:(k,...a)=>[k,...a].join(' '),dateRu:s=>'day'+s,DFL:{ToggleField:'toggle',ButtonItem:'button'},React:{Fragment:'fragment'},useLanguage(){},
    viewing:{appid:42},sourceListeners:new Set([id=>cards.push(id)]),
    useState(v){const i=cursor++;if(!(i in slots))slots[i]=v;return [slots[i],x=>slots[i]=typeof x==='function'?x(slots[i]):x];},
    useRef(v){const i=cursor++;return slots[i]??={current:v};},
    useEffect(fn,deps){const i=cursor++;if(!effects[i]||deps.some((v,k)=>v!==effects[i][k])){cleanups[i]?.();effects[i]=deps;cleanups[i]=fn();}},
    call(method){asked.push(method);return answers[method]();}};
  vm.createContext(c);vm.runInContext(cut('function useCommunityCatalog(','function NonSteamAndCommunityControls('),c);
  const update=async(k,v)=>{assert.equal(k,'community_catalog');if(!save)return false;settings[k]=v;return true;};
  const draw=()=>{cursor=0;return c.CommunityCatalogControls({settings,update});};
  const ui=()=>{draw();const tree=draw();return {toggle:all(tree).find(n=>n.type==='toggle'),button:all(tree).find(n=>n.type==='button'),
    note:all(tree).find(n=>n.props.role)};};
  return {ui,asked,cards,settings,leave:()=>cleanups.forEach(f=>f?.())};
}
const later=()=>{let done;const p=new Promise(r=>done=r);return {p,done};};

(async()=>{
  // Off: one toggle, nothing asked, nothing shown.
  const wait=later(),fresh={enabled:true,games:12,checked:7,error:null};
  let m=mount({refresh_community_catalog:()=>wait.p,get_community_catalog:async()=>({enabled:true,games:0,checked:null,error:null})});
  let v=m.ui();assert.equal(v.toggle.props.checked,false);assert(!v.button&&!v.note);assert.deepEqual(m.asked,[]);
  assert.equal(v.toggle.props.description,'catalog_desc');

  // On: the list is fetched at once; until it is here nothing can be pressed twice.
  const switching=v.toggle.props.onChange(true);await tick();v=m.ui();await tick();v=m.ui();
  assert.equal(v.toggle.props.checked,true);assert.equal(v.note.children[0],'catalog_checking');
  assert(v.button.props.disabled&&v.toggle.props.disabled);
  await v.toggle.props.onChange(false);assert.equal(m.settings.community_catalog,true);
  wait.done(fresh);await switching;v=m.ui();
  assert.equal(v.note.children[0],'catalog_state 12 day7');assert.equal(v.note.props.role,'status');assert.deepEqual(m.cards,[42]);
  assert.deepEqual(m.asked.filter(x=>x[0]==='r'),['refresh_community_catalog']);

  // Off again: the card is redrawn without the list.
  await v.toggle.props.onChange(false);v=m.ui();assert(!v.button&&!v.note);assert.deepEqual(m.cards,[42,42]);

  // Failures say what still works.
  for(const [answer,text] of [[async()=>({games:0,checked:null,error:'missing'}),'catalog_failed'],[async()=>({games:3,checked:5,error:'network'}),'catalog_kept 3'],
    [async()=>{throw Error('gone');},'catalog_kept 3'],[async()=>({games:0,checked:9,error:null}),'catalog_empty']]){
    m=mount({refresh_community_catalog:answer,get_community_catalog:async()=>({games:3,checked:5,error:null})},{enabled:true});
    m.ui();await tick();v=m.ui();assert.equal(v.note.children[0],'catalog_state 3 day5');
    await v.button.props.onClick();v=m.ui();assert.equal(v.note.children[0],text);assert.equal(v.note.props.role,text==='catalog_empty'?'status':'alert');
  }

  // A setting that could not be saved starts nothing; an answer that comes after the panel closed is ignored.
  m=mount({},{save:false});await m.ui().toggle.props.onChange(true);assert.deepEqual(m.asked,[]);
  const slow=later();m=mount({get_community_catalog:()=>slow.p},{enabled:true});m.ui();m.leave();slow.done(fresh);await tick();assert(!m.ui().note);
  console.log('Community catalogue controls: PASS');
})().catch(e=>{console.error(e);process.exitCode=1;});
