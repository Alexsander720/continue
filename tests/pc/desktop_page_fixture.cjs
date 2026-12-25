// In-memory Steam API/bridge fixture; evaluated inside a separate Chromium page.
config => {
  window.__fixture = config;
  window.__played = 0; window.__plays = 0; window.__hidden = false; window.__cardReplies = 0;
  window.__activeMO = new Set(); window.__activeIO = new Set();
  const NativeMO=window.MutationObserver;
  window.MutationObserver=class extends NativeMO {
    observe(...args){window.__activeMO.add(this);return super.observe(...args);}
    disconnect(){window.__activeMO.delete(this);return super.disconnect();}
  };
  document.querySelector('#play').onclick = () => window.__played++;
  Object.defineProperty(document, 'visibilityState', {get:()=>window.__hidden?'hidden':'visible'});
  document.hasFocus = () => true;
  // Deterministic media state for lifecycle tests. A separate test decodes a real synthetic WebM.
  if (!config.realMedia) {
  Object.defineProperty(HTMLMediaElement.prototype, 'paused', {get(){return this.__paused!==false;}});
  Object.defineProperty(HTMLMediaElement.prototype, 'duration', {get:()=>60});
  HTMLMediaElement.prototype.play = function(){this.__paused=false;window.__plays++;this.dispatchEvent(new Event('playing'));return Promise.resolve();};
  HTMLMediaElement.prototype.pause = function(){this.__paused=true;};
  HTMLMediaElement.prototype.load = function(){};
  }
  window.IntersectionObserver = class {
    constructor(cb){this.cb=cb;window.__intersection=value=>cb([{isIntersecting:value}]);}
    observe(el){window.__activeIO.add(this);this.cb([{isIntersecting:true,target:el}]);}
    disconnect(){window.__activeIO.delete(this);}
  };
  const listeners = new Set();
  window.__routeListeners=listeners;
  const win = {BrowserWindow:window, IsDesktopUIWindow:()=>config.desktop,
    IsGamepadUIWindow:()=>config.gamepad,
    m_history:{location:{pathname:config.route || '/library/app/2124490'},listen:f=>{listeners.add(f);return()=>listeners.delete(f);}}};
  window.__navigate = path => {
    win.m_history.location.pathname=path;
    window.uiStore.currentGameListSelection={nAppId:Number(path.split('/').pop())||0};
    for(const f of listeners)f({pathname:path});
    document.body.dataset.route=path;
  };
  window.SteamUIStore={WindowStore:{SteamUIWindows:[win],...(config.gamepad?{GamepadUIMainWindowInstance:win}:{})}};
  window.uiStore={currentGameListSelection:{nAppId:2124490}};
  window.appStore={GetAppOverviewByAppID:id=>({appid:id,app_type:1,display_name:'Fixture game',minutes_playtime_forever:0,
    local_per_client_data:{installed:config.installed!==false}})};
  window.appDetailsStore={GetAppData:()=>({details:{strInstallFolder:'E:\\Library\\steamapps\\common\\Fixture'}})};
  window.installFolderStore={AllInstallFolders:[{strDriveName:'E:',vecApps:[{nAppID:2124490,nUsedSize:34e9}]}]};
  window.SteamClient={Settings:{GetCurrentLanguage:()=>Promise.resolve('english')}};
  const Focusable = function(p){const{"flow-children":a,"onActivate":b,"onCancel":c,"focusClassName":d,"focusWithinClassName":e}=p||{};return window.SP_REACT.createElement('div',p,p?.children);};
  const classes = [
    {TopCapsule:'fixture_TopCapsule',TitleImageContainer:'fixture_TitleImageContainer',HeaderBackgroundImage:'fixture_HeaderBackgroundImage'},
    {PlayBarDetailLabel:'fixture_PlayBarDetailLabel',PlayBar:'fixture_PlayBar',GameStatsSection:'fixture_GameStatsSection'},
    {PlayButton:'fixture_PlayButton',PlayButtonContainer:'fixture_PlayButtonContainer',ButtonText:'fixture_ButtonText'},
    {HeaderLoaded:'fixture_HeaderLoaded',InnerContainer:'fixture_InnerContainer'},
  ];
  const modules=[{Focusable},...classes];
  const req=Object.assign(id=>modules[id],{m:Object.fromEntries(modules.map((_,i)=>[i,()=>{}])),c:{}});
  window.webpackChunksteamui=[];window.webpackChunksteamui.push=([,,cb])=>cb(req);
  // The fields of the save as card_layout.py hands them out: `extra` ones wait for the player.
  window.__layout={details:null,hidden_facts:[],shown_facts:[],fact_order:[],sections:{},custom_facts:[]};
  const laidOut=card=>{
    if(!Array.isArray(card?.facts)||card.available_facts)return card;
    const l=window.__layout,details=l.details||'main',named=card.facts.map((f,i)=>({...f,id:f.id||'fact_'+i}));
    const off=f=>l.hidden_facts.includes(f.id)||!!f.extra&&details!=='all'&&!l.shown_facts.includes(f.id);
    return {...card,card_details:details,facts:named.filter(f=>!off(f)),
      available_facts:named.map(f=>({id:f.id,label:f.label||f.groups?.[0]?.label,value:f.groups?'':f.value,hidden:off(f)}))};
  };
  window.__ghBridge=raw=>{
    const {id,method,args,generation}=JSON.parse(raw);
    let value=null;
    if(method==='get_settings')value=config.settings;
    if(method==='get_power')value=config.power;
    if(method==='get_card')value=args[0]===999?{...config.card,block:{title:'NEW GAME'}}:config.verified&&config.resolvedCard?config.resolvedCard:config.card;
    if(method==='get_card')value=laidOut(value);
    if(method==='get_card_layout')value=window.__layout;
    if(method==='set_card_layout')value=window.__failLayout?{error:'write_failed'}:window.__layout=args[1];
    if(method==='get_hltb')value=config.hltb || {main:16,extra:24,complete:32};
    if(method==='get_about'){value=config.about || {};if(value.is_adult===false)config.verified=true;}
    if(method==='get_trophies')value={};
    if(method==='themes_list')value=[];
    Promise.resolve().then(()=>{
      window.__ghPC.reply(id,true,value,generation);
      if(method==='get_card')window.__cardReplies++;
    });
  };
}
