// Class predicates and nesting checked against the supplied text-free SH2/SM2 dumps.
config => {
  window.__tidyConfig = config;
  window.friendStore = config.selfName === null ? undefined : {self:{display_name:config.selfName || 'Me Player'}};
  if(config.noFeatured){
    document.querySelector('.fixture-ach-RightAchievementSection').remove();
    document.querySelector('.fixture-sec-Highlight').textContent='0 / '+config.achievements.length;
  }
  if(config.unknownDay)document.querySelector('#news-day').append(Object.assign(document.createElement('div'),{id:'unknown-day',textContent:'Native unknown event'}));
  if(config.unknownDayText)document.querySelector('#news-day').append(document.createTextNode('Native unknown text event'));
  if(config.sharedCommunity)document.querySelector('#community-wrap').append(Object.assign(document.createElement('div'),{id:'community-neighbor',textContent:'Native neighboring section'}));
  if(config.sharedCommunityText)document.querySelector('#community-wrap').append(document.createTextNode('Native neighboring text'));
  if(config.emptyCommunity)document.querySelector('#community').replaceChildren(Object.assign(document.createElement('div'),{className:'fixture-comm-NoContent',id:'empty-community',textContent:'Native empty community state'}));
  if(config.spotlightReview){
    const review=document.querySelector('.fixture-spot-ReviewContainer');
    const wrapper=document.createElement('div');wrapper.id='spotlight-review';wrapper.append(review);
    document.querySelector('.fixture-ov-Spotlights').append(wrapper);document.querySelector('#review').remove();
  }
  window.__tidyCalls = []; window.__achRequests = []; window.__navigations = [];window.__storeRequests=[];window.__iconProxyCalls=[];
  window.__achievementResolvers=new Map();window.__settingResolvers=[];
  window.__resolveAchievementFor=id=>window.__achievementResolvers.get(String(id))?.shift()?.();
  const definitions = {
    ov: 'Container Glassy ColumnContainer LeftColumn RightColumn SeekTarget Spotlights SpotlightLeftColumn',
    sec: 'AppDetailsSection AppDetailsSectionContainer RightColumnSection Body Highlight',
    links: 'LinksSection LinksSectionBody Links',
    ach: 'RightAchievementSection IconRow Featured HighlightDiv UnachievedSection',
    cards: 'CardsSection CardWrapper Card CardContainer BadgeSection Badge EmptyCircle BadgeInfo CardsLeft', dlc: 'DLCSection DLCArt Item',
    media: 'ScreenshotsSection Screenshots RecordingContainer',
    act: 'ActivityFeedContainer ViewLastNews',
    ev: 'AppActivityDay AppActivityDate Event EventBody EventHeadline ActorName PartnerEvent PartnerEventFeatured PartnerEventType MajorUpdateContentContainer ActivityAchievementUnlocked PartnerEventMediumImage PartnerEventTextOnly PartnerEventLargeImage_Container PartnerEventMediumImage_Container PartnerEventSmallImageAndTextOnly_Container PartnerEventTextOnly_Container PartnerEventUpdate PartnerEventLargeUpdate',
    spot: 'ReviewContainer SpotlightDLC', comm: 'CommunityContentContainer CommunityItem NoContent',
    ctrl: 'ControllerSectionBody ControllerSupportSectionHeader',
    head: 'SectionHeader LabelText',
  };
  const modules = config.missing ? [] : Object.entries(definitions).map(([key, names]) =>
    Object.fromEntries(names.split(' ').map(name => [name, `fixture-${key}-${name}`])));
  const push = window.webpackChunksteamui.push;
  window.webpackChunksteamui.push = ([a,b,cb]) => push([a,b,req => {
    const extra = Object.fromEntries(modules.map((m,i) => ['tidy'+i,m]));
    const wrapped = Object.assign(id => extra[id] || req(id), {m:{...req.m,...extra},c:req.c});
    cb(wrapped);
  }]);
  if(config.vite){
    // Vite clients: no webpack registry, only the names steam_vite.py recovers, and a few classes on other nodes.
    const maps={},found=[];
    push([[],{},req => { for(const id of Object.keys(req.m))found.push(req(id)); }]);
    const take=name => found.find(m => m[name]) || {};
    for(const [group,names] of Object.entries(config.vite))
      maps[group]=Object.fromEntries(names.map(name => [name,`fixture-${group}-${name}`]));
    window.__continueVite={ready:true,React:window.SP_REACT,ReactDOM:window.SP_REACTDOM,JSX:window.SP_JSX,Focusable:take('Focusable').Focusable,classes:{
      playSectionClasses:take('PlayBarDetailLabel'),appDetailsHeaderClasses:take('TopCapsule'),appDetailsClasses:take('HeaderLoaded'),
      appActionButtonClasses:take('PlayButton'),desktop:maps}};
    delete window.webpackChunksteamui;
    const move=(from,to,name) => { from?.classList.remove(name);to?.classList.add(name); };
    const section=id => document.querySelector(id+' .fixture-sec-AppDetailsSection');
    move(document.querySelector('.fixture-ach-RightAchievementSection'),document.querySelector('.fixture-ach-HighlightDiv'),'fixture-ach-RightAchievementSection');
    document.querySelector('.fixture-ach-HighlightDiv')?.classList.replace('fixture-ach-RightAchievementSection','fixture-ach-UnlockedSection');
    move(document.querySelector('.fixture-media-ScreenshotsSection'),section('#media'),'fixture-media-ScreenshotsSection');
    move(document.querySelector('.fixture-dlc-DLCSection'),section('#dlc'),'fixture-dlc-DLCSection');
    document.querySelector('#review .fixture-spot-ReviewContainer')?.classList.remove('fixture-spot-ReviewContainer');
    section('#review')?.classList.add('fixture-spot-ReviewSection');
    for(const event of document.querySelectorAll('.fixture-ev-Event')){
      const old=event.querySelector('.fixture-ev-PartnerEventFeatured,.fixture-ev-MajorUpdateContentContainer');
      if(old)old.className='fixture-ev-PartnerEventType';
    }
  }
  const win = window.SteamUIStore.WindowStore.SteamUIWindows[0];
  win.Navigate = path => window.__navigations.push(path);
  window.__tidyRoute = path => window.__navigate(path);
  window.SteamClient.Apps = {GetMyAchievementsForApp: async id => {
    window.__achRequests.push(id);
    const list=config.achievementsByApp?.[id] || config.achievements || [];
    if(config.delayed) await new Promise(resolve => {
      window.__resolveAchievements = resolve;
      const queue=window.__achievementResolvers.get(String(id))||[];queue.push(resolve);window.__achievementResolvers.set(String(id),queue);
    });
    if(config.reject) throw Error('Fixture API unavailable');
    return config.raw === undefined ? JSON.stringify({result:1,data:{rgAchievements:list}}) : config.raw;
  }};
  window.appDetailsStore.GetAchievements = id => {window.__storeRequests.push(id);return config.fallback || null;};
  const bridge = window.__ghBridge;
  window.__ghBridge = raw => {
    const {id,method,args,generation} = JSON.parse(raw);
    if(method==='set_setting') {
      window.__tidyCalls.push(args);
      const finish=()=>{
        const failed=(config.failSettings||[]).includes(args[0]),refused=(config.refuseSettings||[]).includes(args[0]);
        if(!failed&&!refused)config.settings[args[0]]=args[1];
        window.__ghPC.reply(id,true,{...config.settings,...(failed?{write_error:'Fixture write failure'}:{})},generation);
      };
      if(config.delayedSettings)window.__settingResolvers.push({key:args[0],resolve:finish});else Promise.resolve().then(finish);
    } else if(method==='get_settings') {
      Promise.resolve().then(()=>window.__ghPC.reply(id,true,{...config.settings},generation));
    } else if(method==='get_desktop_achievement_icons') {
      window.__iconProxyCalls.push(args);
      const result=Object.fromEntries(args[1].map(url=>[url,config.proxyImage || '']));
      Promise.resolve().then(()=>window.__ghPC.reply(id,true,result,generation));
    } else bridge(raw);
  };
  const cards = document.querySelector('.fixture-cards-CardsSection');
  for(let i=0;i<8;i++){
    const wrapper=Object.assign(document.createElement('div'), {className:'fixture-cards-CardWrapper'});
    wrapper.append(Object.assign(document.createElement('div'), {className:'fixture-cards-Card',textContent:String(i+1)}));cards.append(wrapper);
  }
  window.__appendNews = () => {
    const event=document.createElement('div');event.className='fixture-ev-Event';event.id='lazy-news';
    event.append(Object.assign(document.createElement('div'),{className:'fixture-ev-PartnerEventTextOnly',textContent:'Lazy news'}));
    document.querySelector('#news-day').append(event);
  };
}
