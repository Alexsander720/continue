const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const deck = fs.readFileSync('plugin/dist/index.js', 'utf8');
const part = (source, name, next) => source.slice(source.indexOf('function '+name+'('), source.indexOf('\nfunction '+next+'('));
const tick = () => new Promise(setImmediate);
function hooks(extra) {
  const states=[], refs=[], effects=[]; let pos=0, rpos=0;
  const ctx=vm.createContext({t:x=>x, React:{Fragment:'fragment'}, DFL:{ToggleField:'toggle'}, sourceListeners:new Set(), rowButton:()=>null,
    h:(type,props,...children)=>({type,props:props||{},children}),
    useState:init=>{const i=pos++;if(!(i in states))states[i]=init;return [states[i],v=>states[i]=typeof v==='function'?v(states[i]):v];},
    useRef:init=>refs[rpos++]??={current:init}, useEffect:fn=>effects.push(fn), ...extra});
  return {ctx,states,effects,render:fn=>{pos=rpos=0;effects.length=0;return fn();}};
}
function nodes(tree) { const out=[];function walk(n){if(Array.isArray(n))n.forEach(walk);else if(n&&typeof n==='object'){out.push(n);(n.children||[]).forEach(walk);}}walk(tree);return out; }
async function layout() {
  const jobs=[], writes=[], events=[];
  const ui=hooks({I18N:Object.fromEntries(['en','ru','uk','de','es','pt-br','zh-cn'].map(k=>[k,{}])),window:{},call:(method,id,arg)=>new Promise(resolve=>{jobs.push({method,id,arg,resolve});if(method==='set_card_layout')writes.push({id,arg});})});
  ui.ctx.sourceListeners.add(id=>events.push(id));
  vm.runInContext(deck.slice(deck.indexOf('// BEGIN CARD SETTINGS STATUS'),deck.indexOf('// END CARD SETTINGS STATUS')),ui.ctx);
  vm.runInContext(part(deck,'cardLayoutChange','rowButton')+'\n'+part(deck,'CardLayoutEditor','CustomCardFactEditor'),ui.ctx);
  const render=id=>ui.render(()=>ui.ctx.CardLayoutEditor({appid:id}));
  const settle=(id,method,value)=>{const j=jobs.find(j=>j.id===id&&j.method===method&&!j.settled);assert.ok(j,method);j.settled=true;j.resolve(value);};
  const card=id=>({available_facts:[{id:'fact_'+id,label:'fixture'}]});
  const data=id=>({sections:{},custom_facts:[],hidden_facts:[],shown_facts:[],fact_order:[],marker:id});
  render(100);let stop=ui.effects[0]();stop();
  render(200);stop=ui.effects[0]();
  settle(200,'get_card_layout',data(200));settle(200,'get_card',card(200));await tick();
  settle(100,'get_card_layout',data(100));settle(100,'get_card',card(100));await tick();
  let tree=render(200);
  nodes(tree).find(n=>n.type==='toggle'&&n.props.label==='fixture').props.onChange(false);
  assert.equal(writes[0].id,200);assert.equal(writes[0].arg.marker,200);
  // A pending write's follow-up card cannot replace the next game's state.
  settle(200,'set_card_layout',data(200));await tick();
  const staleControl=nodes(tree).find(n=>n.type==='toggle'&&n.props.label==='fixture');
  stop();tree=render(300);
  assert.equal(nodes(tree).filter(n=>n.type==='toggle').length,0);
  stop=ui.effects[0]();
  staleControl.props.onChange(true);assert.equal(writes.length,1);
  settle(300,'get_card_layout',data(300));settle(300,'get_card',card(300));await tick();
  settle(200,'get_card',card(200));await tick();
  assert.equal(ui.states[0].marker,300);assert.deepEqual(events,[]);
  tree=render(300);
  nodes(tree).find(n=>n.type==='toggle'&&n.props.label==='fixture').props.onChange(false);
  stop();render(400);stop=ui.effects[0]();
  settle(300,'set_card_layout',data(300));await tick();
  assert.equal(jobs.filter(j=>j.id===300&&j.method==='get_card').length,1,'stale write must not launch a follow-up');
  settle(400,'get_card_layout',data(400));settle(400,'get_card',card(400));await tick();
  // A second load for the same AppID supersedes the first load too.
  ui.ctx.sourceListeners.forEach(fn=>fn(null));
  ui.ctx.sourceListeners.forEach(fn=>fn(null));
  const later=jobs.filter(j=>j.id===400&&!j.settled);
  for(const j of later.slice(2)){j.settled=true;j.resolve(j.method==='get_card_layout'?{...data(400),marker:402}:card(400));}
  await tick();
  for(const j of later.slice(0,2)){j.settled=true;j.resolve(j.method==='get_card_layout'?{...data(400),marker:401}:card(400));}
  await tick();assert.equal(ui.states[0].marker,402);
  stop();
}
async function proton() {
  let active=100;const jobs=[];
  const ui=hooks({useLanguage:()=>{},currentAppId:()=>active,IS_LINUX:true,pdbPrefs:{pdb_button:true},pdbGet:id=>new Promise(resolve=>jobs.push({id,resolve}))});
  const begin=deck.indexOf('function HubAppButtons(');
  vm.runInContext(deck.slice(begin,deck.indexOf('\nfunction ',begin+1)),ui.ctx);
  ui.render(()=>ui.ctx.HubAppButtons());let stop=ui.effects[0]();stop?.();active=200;
  ui.render(()=>ui.ctx.HubAppButtons());stop=ui.effects[0]();
  jobs[1].resolve({tier:'gold'});await tick();jobs[0].resolve({tier:'borked'});await tick();
  assert.equal(ui.states[0].tier,'gold');stop?.();jobs[1].resolve({tier:'silver'});await tick();assert.equal(ui.states[0].tier,'gold');
}
async function media() {
  const source=fs.readFileSync('pc/bp_public_settings.js','utf8');
  for(const cancelAt of ['initial','job','status','sleep','listener']) {
    let alive=cancelAt!=='initial';const calls=[],events=[];
    const ctx=vm.createContext({sourceListeners:new Set([()=>{events.push('source');if(cancelAt==='listener')alive=false;},()=>events.push('second')]),homeLiveRefresh:()=>events.push('home'),
      setTimeout:fn=>{alive=false;fn();},call:async method=>{calls.push(method);if(cancelAt==='job'&&method==='media_job_status')alive=false;if(cancelAt==='status'&&method==='get_pc_media_status')alive=false;return method==='media_job_status'?{done:cancelAt==='job'||cancelAt==='listener',result:{ok:true}}:{};}});
    vm.runInContext('async '+part(source,'resolvePcMediaJob','PcCommunityCatalog'),ctx);
    const result=await ctx.resolvePcMediaJob({pending:true,job:'fixture'},()=>alive,400);
    assert.equal(result.deferred,'superseded');
    if(cancelAt==='initial')assert.deepEqual(calls,[]);
    if(['initial','job','status'].includes(cancelAt))assert.deepEqual(events,[]);
    if(cancelAt==='listener')assert.deepEqual(events,['source']);
    if(cancelAt==='sleep')assert.equal(calls.length,2);
  }
}
async function timers() {
  const pre=fs.readFileSync('pc/bp_prelude.js','utf8'),suffix=fs.readFileSync('pc/bp_suffix.js','utf8');
  const timers=new Map();let serial=0;
  const ctx=vm.createContext({window:{__ghBridge:()=>{}},__ghSeq:0,__ghGeneration:'fixture',__ghPending:new Map(),pcBridgeError:()=>new Error('fixture'),
    setTimeout:fn=>{timers.set(++serial,fn);return serial;},clearTimeout:id=>timers.delete(id)});
  vm.runInContext(pre.slice(pre.indexOf('const call = '),pre.indexOf('\nconst routerHook'))+';this.rpc=call;',ctx);
  const reply=suffix.slice(suffix.indexOf('  reply(id,'),suffix.indexOf('\n  debug:',suffix.indexOf('  reply(id,'))).trim().replace(/,$/,'');
  vm.runInContext('this.bridge={'+reply+'};',ctx);
  for(const ok of [true,false]){const p=ctx.rpc('fixture').catch(()=>null);ctx.bridge.reply(ctx.__ghSeq,ok,{},'old');assert.equal(timers.size,1);ctx.bridge.reply(ctx.__ghSeq,ok,{},'fixture');await p;assert.equal(timers.size,0);}
  ctx.window.__ghBridge=()=>{throw Error('closed');};await ctx.rpc('fixture').catch(()=>{});assert.equal(timers.size,0);
  ctx.window.__ghBridge=()=>{};const outstanding=[ctx.rpc('one').catch(()=>{}),ctx.rpc('two').catch(()=>{})];
  const cleanup=suffix.slice(suffix.indexOf('    __ghPending.forEach('),suffix.indexOf('\n',suffix.indexOf('    __ghPending.forEach(')));
  vm.runInContext(cleanup,ctx);await Promise.all(outstanding);assert.equal(timers.size,0);assert.equal(ctx.__ghPending.size,0);
}
({layout,proton,media,timers}[process.argv[2]])().catch(e=>{console.error(e);process.exitCode=1;});
