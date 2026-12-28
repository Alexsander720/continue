// Execute the shipped standalone PC controls with native UI stubs and no Steam.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const pc=path.resolve(__dirname,'../../pc');
let modal;
let nextTimer = 0;
const timers = new Map();
const manager={fixture:true},win={BrowserWindow:{document:{}},m_ModalManager:manager};
const h=(type,props,...children)=>({type,props:{...props,children}});
const context=vm.createContext({URL,Map,Set,Date,console,
  I18N:{en:{},ru:{},uk:{}},LANGUAGE:'en',React:{Fragment:'fragment'},h,
  t(key){return context.I18N[context.LANGUAGE][key]||key;},
  Icon:()=>null,fitBar:()=>42,useAchievements:()=>({got:1,total:2}),useStandaloneMusic:()=>{},HubAppButtons:()=>null,
  sfwSuppressed:()=>false,pluginSettings:{},
  __PC_ICON_NAMES__:fs.readdirSync(path.resolve(__dirname,'../../plugin/assets/icons')).filter(n=>n.endsWith('.svg')).map(n=>n.slice(0,-4)),
  currentAppId:()=>42,DFL:{Focusable:'NativeFocus',ModalRoot:'NativeModal',showModalRaw(...args){modal=args;}},
  window:{SteamUIStore:{WindowStore:{GamepadUIMainWindowInstance:win}},appStore:{GetAppOverviewByAppID:()=>({display_name:'Fixture'})}},
  __PC_GAME_STYLES__:{},
  setTimeout(fn){const id=++nextTimer;timers.set(id,fn);return id;},clearTimeout(id){timers.delete(id);},log(){},DATA:'http://127.0.0.1/',
});
vm.runInContext(fs.readFileSync(path.join(pc,'bp_public_controls.js'),'utf8'),context);
for(const name of ['openArtPicker','openMusicPicker','openThemes']) {
  modal=null;
  vm.runInContext(name+'(42)',context);
  assert.equal(timers.size,name==='openThemes'?1:0,'Only Themes waits for the menu animation');
  assert.equal(vm.runInContext('__pcDialogTimers.size',context),timers.size);
  for(const [id,fn] of [...timers]) {timers.delete(id);fn();}
  assert.equal(vm.runInContext('__pcDialogTimers.size',context),0,'Fired dialog timers unregister');
  assert.equal(modal[6],manager,'Control must use the native Big Picture modal manager');
}
// The ordinary Steam window: the dialog opens inside it, never in the overlay window of a running game.
const store=context.window.SteamUIStore.WindowStore,desktop={IsMainDesktopWindow:()=>true,BrowserWindow:{document:{}}};
store.GamepadUIMainWindowInstance=undefined;
store.SteamUIWindows=[{IsMainDesktopWindow:()=>false,BrowserWindow:{overlay:true}},desktop];
modal=null;vm.runInContext('openArtPicker(42)',context);
assert.equal(modal.length,2);assert.equal(modal[1],desktop.BrowserWindow);
store.SteamUIWindows=[];modal=null;vm.runInContext('openArtPicker(42)',context);assert.equal(modal,null,'No window, no dialog and no error');
store.GamepadUIMainWindowInstance=win;
const walk=x=>Array.isArray(x)?x.flatMap(walk):x?.props?[x,...walk(x.props.children)]:[];
const buttons=walk(vm.runInContext('HubAppButtons()',context)).filter(x=>x.props.role==='button');
assert.equal(buttons.length,2);assert.ok(buttons.every(x=>typeof x.props.onActivate==='function'&&x.props.onActivate===x.props.onClick));
context.summary={nAchieved:1,vecHighlight:[{strID:'A',strName:'Fixture',bAchieved:true,rtUnlocked:100}]};
assert.equal(vm.runInContext('pcLatestAchievement(summary).name',context),'Fixture');
// Steam's own picture: from its CDN before December 2026, from its local cache on the Vite client. Anything else is a trophy.
const hash='a4'.repeat(20);
for(const [image,own] of [
  [`https://community.fastly.steamstatic.com/steamcommunity/public/images/apps/42/${hash}.jpg`,true],
  [`https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps/42/${hash}.jpg`,true],
  [`https://steamloopback.host/clientassets/achievements/42/${hash}.jpg`,true],
  [`https://steamloopback.host/routes/${hash}.jpg`,false],
  [`https://steamloopback.host/clientassets/achievements/42/${hash}.svg`,false],
  [`https://steamstatic.com.example/42/${hash}.jpg`,false],
  [`http://steamloopback.host/clientassets/achievements/42/${hash}.jpg`,false],
  [undefined,false],
]) {
  context.summary.vecHighlight[0].strImage=image;
  assert.equal(vm.runInContext('pcLatestAchievement(summary).icon',context),own?'steamimg:'+image:'trophy',String(image));
}
context.summary.nAchieved=2;assert.equal(vm.runInContext('pcLatestAchievement(summary)',context),null);
for(const lang of ['en','ru','uk']) {
  context.LANGUAGE=lang;
  for(const key of ['pc_art','pc_music','pc_themes','pc_key_setup','pc_music_failed']) assert.ok(context.t(key)!==key);
}
console.log('Public PC native controls and conservative achievement history passed');
