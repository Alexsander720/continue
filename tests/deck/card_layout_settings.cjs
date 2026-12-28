// Execute the shipped shared editor with hooks and RPCs; no browser or network.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=process.argv[2]||'.',source=fs.readFileSync(root+'/plugin/dist/index.js','utf8');
const start=source.indexOf('function cardLayoutChange('),end=source.indexOf('function TekkenWavuSettings(',start);
let cursor=0,layout={details:null,hidden_facts:[],shown_facts:[],fact_order:[],sections:{place:true,objective:true,achievements:true,note:true,screenshot:true},custom_facts:[]};
const defaults=JSON.parse(JSON.stringify(layout)),slots=[],effects=[],requests=[],changes=[];
const context={h:(type,props,...children)=>({type,props:props||{},children}),t:k=>k,React:{Fragment:'fragment'},
 I18N:Object.fromEntries(['en','ru','uk','de','es','pt-br','zh-cn'].map(lang=>[lang,{}])),window:{},
 DFL:{ButtonItem:'button',ToggleField:'toggle',TextField:'input',DropdownItem:'dropdown',Focusable:'focusable'},sourceListeners:new Set(),
 useState(value){const i=cursor++;if(!(i in slots))slots[i]=value;return [slots[i],v=>slots[i]=v];},
 useRef(value){const i=cursor++;if(!(i in slots))slots[i]={current:value};return slots[i];},
 useEffect(fn,deps){const i=cursor++,old=effects[i];if(!old||deps.some((v,j)=>v!==old[j])){effects[i]=deps;fn();}},
 call:async(method,...args)=>{requests.push([method,...args]);
  if(method==='set_card_layout')layout=JSON.parse(JSON.stringify(args[1]));
  if(method==='reset_card_layout')layout=JSON.parse(JSON.stringify(defaults));
  if(method==='get_card')return {progress_state:'ready',available_facts:[{id:'silver',label:'Silver',value:'42',hidden:layout.hidden_facts.includes('silver')},
   {id:'playtime',label:'Playtime',value:'2h',hidden:!layout.shown_facts.includes('playtime')},...layout.custom_facts.map(f=>({...f,custom:true}))]};
  return layout;
 }};
vm.createContext(context);
vm.runInContext(source.slice(source.indexOf('// BEGIN CARD SETTINGS STATUS'),source.indexOf('// END CARD SETTINGS STATUS')),context);
const completionStart=source.indexOf('const completionPercent ='),completionEnd=source.indexOf('let cardTabSerial =',completionStart);
assert(completionStart>=0&&completionEnd>completionStart,'complete completion helper section');
vm.runInContext(source.slice(completionStart,completionEnd),context);
vm.runInContext(source.slice(start,end),context);
const plain=x=>JSON.parse(JSON.stringify(x));
// Execute the hero's real chip assembly: layout-filtered chips must survive
// even when they are playtime or custom text matching the location title.
const heroStart=source.indexOf('  const isUniversalCard = '),heroEnd=source.indexOf('  const logo = logoFailed',heroStart);
assert(heroStart>=0&&heroEnd>heroStart);
for(const hideAchievements of [false,true]) {
 const card={layout_sections:{achievements:!hideAchievements},block:{title:'Checkpoint'},facts:[
  {id:'play_seconds',icon:'clock',label:'Playtime',value:'2h'},
  {id:'custom_1',custom:true,label:'Next stop',value:'Checkpoint'}]};
 const shown=vm.runInNewContext(source.slice(heroStart,heroEnd)+'\nfacts;',{card,block:card.block,appid:42,name:'Fixture',ach:{got:1,total:2},t:k=>k,completionPercent:vm.runInContext('completionPercent',context)});
 assert.equal(shown.length,hideAchievements?2:3);
 assert.deepEqual(plain(shown.slice(0,2)),card.facts);   // the save speaks first, Steam's counter follows
}
let l=plain(layout),change=context.cardLayoutChange;
l=change(l,'toggle','silver',false);assert.deepEqual(plain([l.hidden_facts,l.shown_facts]),[['silver'],[]]);
l=change(l,'toggle','silver',true);assert.deepEqual(plain([l.hidden_facts,l.shown_facts]),[[],['silver']]);
l=change(l,'toggle','playtime',false);
l=change(l,'details',null,'all');assert.deepEqual(plain([l.details,l.hidden_facts,l.shown_facts]),['all',[],[]]);   // starts anew
l=change({...l,shown_facts:undefined},'toggle','silver',true);assert.deepEqual(plain(l.shown_facts),['silver']);   // stored by an older version
l=change(l,'move','playtime',-1,['silver','playtime']);assert.deepEqual(plain(l.fact_order),['playtime','silver']);
l=change(l,'move','playtime',-1,['playtime','silver']);assert.deepEqual(plain(l.fact_order),['playtime','silver']);
l=change(l,'add',null,{label:'<script>test</script>',value:'9007199254740993'});
l=change(l,'increment','custom_1',1);assert.equal(l.custom_facts[0].value,'9007199254740994');
l=change(l,'increment','custom_1',-1);assert.equal(l.custom_facts[0].value,'9007199254740993');
l=change(l,'edit','custom_1',{label:'Runs',value:'word'});l=change(l,'increment','custom_1',1);assert.equal(l.custom_facts[0].value,'word');
l=change(l,'section','achievements',false);assert.equal(l.sections.achievements,false);
l=change(change(l,'toggle','custom_1',false),'remove','custom_1');assert.equal(l.custom_facts.length,0);assert.deepEqual(plain(l.hidden_facts),[]);
assert.equal(defaults.sections.achievements,true);
function nodes(tree,type){if(!tree||typeof tree!=='object')return [];return [tree,...tree.children.flat(Infinity).flatMap(c=>nodes(c,type))].filter(n=>n.type===type);}
function render(){cursor=0;return context.CardLayoutEditor({appid:4294967295,settings:{},update:async(k,v)=>changes.push([k,v])});}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 render();await tick();let tree=render();
 assert.equal(requests[0][0],'get_card_layout');assert.equal(requests[0][1],4294967295);
 await nodes(tree,'toggle').find(n=>n.props.label==='Silver: 42').props.onChange(false);
 tree=render();assert.equal(nodes(tree,'toggle').find(n=>n.props.label==='Silver: 42').props.checked,false);
 await nodes(tree,'toggle').find(n=>n.props.label==='Silver: 42').props.onChange(true);
 tree=render();assert.equal(nodes(tree,'toggle').find(n=>n.props.label==='Silver: 42').props.checked,true);
 assert.equal(nodes(tree,'toggle').find(n=>n.props.label==='Playtime: 2h').props.checked,false);   // off by default is still offered
 const [all,own]=nodes(tree,'dropdown');
 assert.deepEqual(plain([all,own].map(d=>[d.props.label,d.props.selectedOption,d.props.rgOptions.map(o=>o.data)])),
  [['card_details','main',['few','main','all']],['card_details_game','same',['same','few','main','all']]]);
 await all.props.onChange({data:'few'});assert.deepEqual(changes,[['card_details','few']]);
 await own.props.onChange({data:'all'});assert.equal(layout.details,'all');
 tree=render();assert.equal(nodes(tree,'dropdown')[1].props.selectedOption,'all');
 await nodes(tree,'dropdown')[1].props.onChange({data:'same'});assert.equal(layout.details,null);
 tree=render();
 const inputs=nodes(tree,'input');inputs[0].props.onChange({target:{value:'<b>Runs</b>'}});inputs[1].props.onChange({target:{value:'0'}});
 tree=render();await nodes(tree,'button').find(n=>n.children[0]==='card_layout_add').props.onClick();await tick();
 assert.equal(layout.custom_facts[0].label,'<b>Runs</b>');assert.equal(layout.custom_facts[0].value,'0');
 tree=render();await nodes(tree,'button').find(n=>n.children[0]==='quick_reset_fields').props.onClick();await tick();
 assert.deepEqual(layout,defaults);
 console.log('Card layout shared Deck/PC handlers: PASS');
})().catch(e=>{console.error(e);process.exitCode=1;});
