// The 300 px Quick Access panel: no inline field buttons, sections in order, folded card fields, notices beside their control.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync((process.argv[2]||'.')+'/plugin/dist/index.js','utf8').replace(/\r\n/g,'\n');
const cut=(a,b)=>{const i=source.indexOf(a),j=source.indexOf(b,i);assert(i>=0&&j>i,a);return source.slice(i,j);};

// 1. Steam widens an inline button to 160 px: every ButtonItem of the Deck panel sits below its label.
const deckOnly=[cut('function ScenePacks(','function GameBgPicker('),cut('function CollectSaveBundle(','// END SAVE REQUEST UX'),
  cut('function DeckMusicSection(','// Shared Deck / PC controls.'),cut('function CardLayoutEditor(','function CustomCardFactEditor('),
  cut('function TekkenWavuSettings(','function QamContent()'),cut('function QamContent()','function HubIcon()'),cut('function ReviewDialog(','// Music: setup of the downloader')];
for(const part of deckOnly)for(const m of part.matchAll(/h\(DFL\.ButtonItem,\s*\{([^}]*)/g))assert(/layout:\s*['"]below['"]/.test(m[1]),'inline button: '+m[0]);

// 2. Render the panel.
const slots=[];let cursor=0;const effects=[];
const h=(type,props,...children)=>({type,props:props||{},children:children.flat(Infinity)});
const DFL={PanelSection:'section',PanelSectionRow:'row',ButtonItem:'button',DialogButton:'dialogbutton',ToggleField:'toggle',DropdownItem:'dropdown',Focusable:'focusable'};
const noop=()=>null,settings={standalone:true};
const c={h,DFL,React:{Fragment:'fragment'},t:k=>k,withUnit:(n, unit) => Number(n).toLocaleString('ru-RU', { style: 'unit', unit, unitDisplay: 'short', maximumFractionDigits: 1 }),useLanguage:noop,useViewing:()=>({appid:42,name:'Fixture'}),viewing:{appid:42,name:'Fixture'},IS_LINUX:true,
  otherTabMaster:()=>false,otherBrightnessBar:()=>false,settingsListeners:new Set(),sourceListeners:new Set(),homeLiveRefresh:noop,applyHomeLiveSetting:noop,
  useState(v){const i=cursor++;if(!(i in slots))slots[i]=v;return [slots[i],x=>slots[i]=typeof x==='function'?x(slots[i]):x];},
  useRef(v){const i=cursor++;return slots[i]??={current:v};},useEffect(fn){const i=cursor++;if(!effects[i]){effects[i]=1;fn();}},
  call:async m=>m==='get_settings'?{...settings}:m==='clear_media_cache'?{ok:false}:m==='preview_tester_report'?{ok:false,error:'fixture'}:{standalone:true,deck_readers:[],save_games:1}};
for(const n of ['NowPlaying','GameBgPicker','NoteEditor','CollectSaveBundle','CardLayoutEditor','NonSteamAndCommunityControls','CommunityCatalogControls','UpdateRow','StartupMovieToggle','ProfileSyncControls','TrophySettingsControls','DeckMusicSection','TekkenWavuSettings','PanelFold','ReviewDialog'])c[n]=()=>null;
vm.createContext(c);vm.runInContext(cut('function QamContent()','function HubIcon()'),c);
const all=n=>!n||typeof n!=='object'?[]:[n,...n.children.flatMap(all)];
const render=()=>{cursor=0;return c.QamContent();},tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
  render();await tick();let tree=render();
  const titles=all(tree).filter(n=>n.type==='section'||n.type===c.DeckMusicSection).map(n=>n.type===c.DeckMusicSection?'music':n.props.title).filter(Boolean);
  assert.deepEqual(titles,['group_look','group_backgrounds','music','trophy_alerts_title','group_help']);
  assert(all(tree).some(n=>n.props.rgOptions?.some(o=>/^2\sГБ$/.test(o.label))),'sizes are written the way the language writes them');
  const fold=all(tree).find(n=>n.type===c.PanelFold);assert.equal(fold.props.title,'quick_saved_scope');assert.equal(fold.children[0].type,c.CardLayoutEditor);
  const at=where=>all(all(tree).find(n=>n.type==='section'&&n.props.title===where)).some(n=>n.props.role==='status');
  const press=async label=>{await all(tree).find(n=>n.type==='button'&&n.children.includes(label)).props.onClick();await tick();tree=render();};
  await press('clear_cache');assert(at('group_backgrounds')&&!at('group_help'),'cache result must appear beside the button');
  await press('report_collect');assert(at('group_help')&&!at('group_backgrounds'),'report result must appear beside the button');

  // 3. Fold and compact row buttons.
  slots.length=effects.length=0;vm.runInContext(cut('function rowButton(','function CardLayoutEditor('),c);
  const draw=()=>{cursor=0;return c.PanelFold({title:'T',children:h('x')});};
  tree=draw();assert(!all(tree).some(n=>n.type==='x'));all(tree).find(n=>n.type==='button').props.onClick();assert(all(draw()).some(n=>n.type==='x'));
  const b=c.rowButton('\u2191',noop,true,{flex:'0 0 34px'},'Up');
  assert.equal(b.type,'dialogbutton');assert.equal(b.props.style.minWidth,0);assert.equal(b.props.style.flex,'0 0 34px');assert.equal(b.props['aria-label'],'Up');assert.equal(b.props.disabled,true);
  delete DFL.DialogButton;const pc=c.rowButton('\u2191',noop,false,null,'Up');assert.equal(pc.type,'button');assert.deepEqual(pc.children,['Up']);
  console.log('Deck panel layout: PASS');
})().catch(e=>{console.error(e);process.exitCode=1;});
