// The library tabs of Continue?: both on the Deck, only "Installed" on Windows (there is no other PC to show there).
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync((process.argv[2]||'.')+'/plugin/dist/index.js','utf8');
const start=source.indexOf('const CONTINUE_PC_TAB ='),end=source.indexOf('function patchLibraryDefaultTab(',start);
assert(start>0&&end>start);
const app=(appid,local,remote)=>({appid,app_type:1,display_name:'Game '+appid,local_per_client_data:{installed:local},
  remote_per_client_data:remote?[{installed:true}]:[]});
const games=[app(1,true,false),app(2,false,true),app(3,true,true),app(4,false,false),{...app(5,true,false),display_name:'Proton 11.0'}];
function library(linux,settings={library_tabs:true},path='/library/tab/AllGames',plugins=[]){
  const base={allApps:games,visibleApps:games};
  const context={IS_LINUX:linux,pluginSettings:settings,pcCopies:()=>new Set(),t:k=>k,Map,Set,
    React:{cloneElement:(el,props)=>({...el,props:{...el.props,...props}})},
    window:{DeckyPluginLoader:{plugins},collectionStore:{allGamesCollection:base},
      SteamUIStore:{WindowStore:{GamepadUIMainWindowInstance:{m_history:{location:{pathname:path}}}}}}};
  vm.createContext(context);vm.runInContext(source.slice(start,end),context);
  const content={type:'Grid',props:{collection:base}};
  return context.continueLibraryProps({activeTab:'AllGames',tabs:[{id:'AllGames',title:'All',content},{id:'Installed',title:'Steam installed',content},{id:'Favorites',title:'Fav',content}]});
}
const ids=p=>[...p.tabs].map(t=>t.id),apps=(p,id)=>[...p.tabs.find(t=>t.id===id).content.props.collection.visibleApps].map(a=>a.appid);
const deck=library(true),windows=library(false);
assert.deepEqual(ids(deck),['Installed','ContinueFromPC','AllGames','Favorites']);
assert.deepEqual(apps(deck,'Installed'),[1,3]);
assert.deepEqual(apps(deck,'ContinueFromPC'),[2,3]);
assert.deepEqual(ids(windows),['Installed','AllGames','Favorites']);
assert.deepEqual(apps(windows,'Installed'),[1,3]);
// A remembered address of the tab opens it on the Deck and falls back to Steam's own choice on Windows.
assert.equal(library(true,{library_tabs:true},'/library/tab/ContinueFromPC').activeTab,'ContinueFromPC');
assert.equal(library(false,{library_tabs:true},'/library/tab/ContinueFromPC').activeTab,'AllGames');
// Off by default, and never next to TabMaster.
assert.deepEqual(ids(library(true,{})),['AllGames','Installed','Favorites']);
assert.deepEqual(ids(library(true,{library_tabs:true},'/library/home',[{name:'TabMaster'}])),['AllGames','Installed','Favorites']);
console.log('Library tabs: PASS');
