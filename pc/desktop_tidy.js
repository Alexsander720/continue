// Opt-in desktop game-page tidy. Native nodes are only tagged, never moved or removed.
// Class discovery deliberately follows Steam's modules; unfamiliar content stays native.
if (typeof I18N !== "undefined") {
  Object.assign(I18N["en"] ||= {}, {"tidy_achievements":"Achievements", "tidy_count":"{0} of {1} ({2})", "tidy_perfect":"All unlocked", "tidy_locked":"Unachieved ({0})", "tidy_hidden":"Hidden achievements ({0})", "tidy_hidden_desc":"Details appear after unlocking or in Steam's achievement list.", "tidy_more":"{0} more", "tidy_open":"Open all achievements", "tidy_rare":"Rare · {0}", "tidy_news":"News", "tidy_community":"Community", "tidy_dlc":"DLC", "tidy_review":"Review"});
  Object.assign(I18N["ru"] ||= {}, {"tidy_achievements":"Достижения", "tidy_count":"{0} из {1} ({2})", "tidy_perfect":"Все получены", "tidy_locked":"Неполученные ({0})", "tidy_hidden":"Скрытые достижения ({0})", "tidy_hidden_desc":"Подробности откроются после получения или в списке достижений Steam.", "tidy_more":"Ещё {0}", "tidy_open":"Открыть все достижения", "tidy_rare":"Редкое · {0}", "tidy_news":"Новости", "tidy_community":"Сообщество", "tidy_dlc":"Дополнения", "tidy_review":"Обзор"});
  Object.assign(I18N["uk"] ||= {}, {"tidy_achievements":"Досягнення", "tidy_count":"{0} із {1} ({2})", "tidy_perfect":"Усі отримано", "tidy_locked":"Неотримані ({0})", "tidy_hidden":"Приховані досягнення ({0})", "tidy_hidden_desc":"Подробиці відкриються після отримання або в списку досягнень Steam.", "tidy_more":"Ще {0}", "tidy_open":"Відкрити всі досягнення", "tidy_rare":"Рідкісне · {0}", "tidy_news":"Новини", "tidy_community":"Спільнота", "tidy_dlc":"Доповнення", "tidy_review":"Огляд"});
  Object.assign(I18N["de"] ||= {}, {"tidy_achievements":"Errungenschaften", "tidy_count":"{0} von {1} ({2})", "tidy_perfect":"Alle freigeschaltet", "tidy_locked":"Nicht freigeschaltet ({0})", "tidy_hidden":"Versteckte Errungenschaften ({0})", "tidy_hidden_desc":"Details erscheinen nach dem Freischalten oder in Steams Errungenschaftsliste.", "tidy_more":"{0} weitere", "tidy_open":"Alle Errungenschaften öffnen", "tidy_rare":"Selten · {0}", "tidy_news":"Neuigkeiten", "tidy_community":"Community", "tidy_dlc":"DLC", "tidy_review":"Rezension"});
  Object.assign(I18N["es"] ||= {}, {"tidy_achievements":"Logros", "tidy_count":"{0} de {1} ({2})", "tidy_perfect":"Todos desbloqueados", "tidy_locked":"Sin conseguir ({0})", "tidy_hidden":"Logros ocultos ({0})", "tidy_hidden_desc":"Los detalles aparecen al desbloquearlos o en la lista de logros de Steam.", "tidy_more":"{0} más", "tidy_open":"Abrir todos los logros", "tidy_rare":"Raro · {0}", "tidy_news":"Noticias", "tidy_community":"Comunidad", "tidy_dlc":"DLC", "tidy_review":"Reseña"});
  Object.assign(I18N["pt-br"] ||= {}, {"tidy_achievements":"Conquistas", "tidy_count":"{0} de {1} ({2})", "tidy_perfect":"Todas desbloqueadas", "tidy_locked":"Não alcançadas ({0})", "tidy_hidden":"Conquistas ocultas ({0})", "tidy_hidden_desc":"Os detalhes aparecem após desbloquear ou na lista de conquistas do Steam.", "tidy_more":"Mais {0}", "tidy_open":"Abrir todas as conquistas", "tidy_rare":"Rara · {0}", "tidy_news":"Notícias", "tidy_community":"Comunidade", "tidy_dlc":"DLC", "tidy_review":"Análise"});
  Object.assign(I18N["zh-cn"] ||= {}, {"tidy_achievements":"成就", "tidy_count":"{0} / {1}（{2}）", "tidy_perfect":"全部解锁", "tidy_locked":"未获得（{0}）", "tidy_hidden":"隐藏成就（{0}）", "tidy_hidden_desc":"解锁后或在 Steam 成就列表中查看详情。", "tidy_more":"另有 {0} 项", "tidy_open":"打开全部成就", "tidy_rare":"稀有 · {0}", "tidy_news":"新闻", "tidy_community":"社区", "tidy_dlc":"DLC", "tidy_review":"评测"});
}

function installDesktopTidy() {
  const UI = 'data-continue-tidy-ui', ROOT = 'data-continue-tidy';
  const guard = (fn, fallback = null) => { try { return fn() ?? fallback; } catch (_) { return fallback; } };
  const cls = pred => guard(() => __ghBoot.cls(pred), {});
  const C = {
    ov:cls(m=>m.ColumnContainer && m.LeftColumn && m.RightColumn),
    sec:cls(m=>m.AppDetailsSectionContainer && m.RightColumnSection),
    links:cls(m=>m.LinksSection && m.LinksSectionBody),
    ach:cls(m=>m.RightAchievementSection && m.IconRow),
    cards:cls(m=>m.CardsSection && m.CardWrapper && m.Card),
    dlc:cls(m=>m.DLCSection && m.DLCArt),
    media:cls(m=>m.ScreenshotsSection && m.Screenshots),
    act:cls(m=>m.ActivityFeedContainer && m.ViewLastNews),
    ev:cls(m=>m.AppActivityDay && m.AppActivityDate && m.PartnerEvent),
    spot:cls(m=>m.ReviewContainer && m.SpotlightDLC),
    comm:cls(m=>m.CommunityContentContainer && m.CommunityItem),
  };
  const partner = ['PartnerEvent','PartnerEventFeatured','PartnerEventMediumImage','PartnerEventTextOnly',
    'PartnerEventLargeImage_Container','PartnerEventMediumImage_Container','PartnerEventSmallImageAndTextOnly_Container',
    'PartnerEventTextOnly_Container','PartnerEventUpdate','PartnerEventLargeUpdate','MajorUpdateContentContainer','PartnerEventType'];
  const selector = value => value ? '.' + value.split(/\s+/).map(v=>doc.defaultView.CSS.escape(v)).join('.') : null;
  const all = (node, value) => value ? guard(()=>[...node.querySelectorAll(selector(value))],[]) : [];
  const first = (node, value) => all(node,value)[0] || null;
  const has = (node,value) => !!value && (guard(()=>node.matches(selector(value)),false) || !!first(node,value));
  // Whitespace/comments do not constitute neighboring content; meaningful text does.
  const soleChild = (parent,child) => {
    if(!parent)return false;
    const native=[...parent.children].filter(n=>!n.hasAttribute(UI));
    return native.length===1 && native[0]===child && [...parent.childNodes].every(n=>
      n===child || n.nodeType===8 || (n.nodeType===1 && n.hasAttribute(UI)) || (n.nodeType===3 && !n.textContent.trim()));
  };
  const warned = new Set(), original = new Map();
  const oldRequests=window.__continueDesktopTidy?.achievementRequests;
  const achievementRequests=oldRequests?.cache instanceof Map && oldRequests.inflight instanceof Map && oldRequests.listeners instanceof Set
    ? oldRequests : {cache:new Map(),inflight:new Map(),listeners:new Set()};
  const {cache,inflight}=achievementRequests;
  const choices=new Map(), iconCache=new Map(), iconInflight=new Set();
  let choiceSequence=0;
  let disposed=false, target=null, doc=null, root=null, observer=null, routeStop=null;
  let timer=0, pending=0, appid=0, card=null, signature='', pills=null, pillSignature='', style=null;
  let tip=null, tipOwner=null, tipSequence=0, pulseTimer=0, pulseNode=null, pulseOriginal=null, settings=pluginSettings || {}, removes=[];
  const enabled = () => settings.desktop_tidy===true && settings.desktop_page!==false;
  const withChoices = base => {const s={...base};for(const [key,choice] of choices)s[key]=choice.value;return s;};
  const warn = key => { if(!warned.has(key)){warned.add(key);console.info('[Continue? tidy]',key);} };
  const locale = () => ({'pt-br':'pt-BR','zh-cn':'zh-CN'})[LANGUAGE] || LANGUAGE;
  const num = n => new Intl.NumberFormat(locale()).format(n);
  const percent = (n,digits=0) => new Intl.NumberFormat(locale(),{style:'percent',maximumFractionDigits:digits}).format(n/100);
  const date = seconds => Number(seconds)>0 ? guard(()=>new Intl.DateTimeFormat(locale(),{dateStyle:'medium'}).format(new Date(Number(seconds)*1000)),'') : '';
  const rarity = a => Number.isFinite(a.rarity) ? percent(a.rarity,1) : '';
  const rare = a => Number.isFinite(a.rarity) && a.rarity<10;
  const el = (tag, name, text) => { const n=doc.createElement(tag);n.className=name;if(text!=null)n.textContent=String(text);return n; };
  const own = node => {node.setAttribute(UI,'1');return node;};
  const listen = (node,event,fn,opts) => {node.addEventListener(event,fn,opts);removes.push(()=>node.removeEventListener(event,fn,opts));};
  function tag(node,key,value) {
    if(!node)return;
    if(!original.has(node))original.set(node,new Map());
    const attrs=original.get(node);
    if(!attrs.has(key))attrs.set(key,node.getAttribute(key));
    const next=String(value);
    if(node.getAttribute(key)!==next)node.setAttribute(key,next);
  }
  function restore() {
    for(const [node,attrs] of original)for(const [key,value] of attrs) {
      if(value===null)node.removeAttribute(key);else node.setAttribute(key,value);
    }
    original.clear();
  }
  const windowId = () => guard(()=> {
    if(!target?.IsDesktopUIWindow?.() || target?.IsGamepadUIWindow?.())return 0;
    const path=target.m_history?.location?.pathname || target.BrowserWindow.location?.pathname || '';
    const routed=/^\/library\/app\/(\d+)\/?$/.exec(path);
    if(routed)return Number(routed[1]) || 0;
    if(path.startsWith('/library/') || (path.startsWith('/') && !['/','/library','/index.html'].includes(path)))return 0;
    // Same public fallback as desktop_page: some windows expose only the shell route.
    return first(doc,C.ov.Container) ? Number(window.uiStore?.currentGameListSelection?.nAppId) || 0 : 0;
  },0);
  function hideTip() {
    ++tipSequence;
    if(tipOwner)tipOwner.removeAttribute('aria-describedby');
    tipOwner=null;if(tip)tip.hidden=true;
  }
  function clearPage() {
    hideTip();clearPulse();
    card?.remove();pills?.remove();style?.remove();tip?.remove();
    card=pills=style=tip=null;signature=pillSignature='';restore();root=null;
  }
  function invalidateRoute() {
    const next=windowId();
    if(next!==appid){clearPage();appid=next;}
  }
  function css() {
    const s=value=>selector(value) || '.__continue_tidy_missing';
    return `
[${ROOT}] [data-continue-tidy-section="ach"]{min-width:0}
[${ROOT}] [data-continue-tidy-replaced="1"]>:not(.continue-tidy-ach){display:none!important}
[${ROOT}] [data-continue-tidy-hidden="1"],[${ROOT}] [data-continue-tidy-empty="1"]{display:none!important}
[${ROOT}] ${s(C.links.LinksSectionBody)}{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
[${ROOT}] ${s(C.ov.RightColumn)}{align-self:flex-start;min-width:0}
[${ROOT}] [data-continue-tidy-column="1"]{display:flex!important;flex-direction:column!important;gap:10px}
[${ROOT}] [data-continue-tidy-column="1"]>[data-continue-tidy-section="ach"]{order:-1}
[${ROOT}] [data-continue-tidy-section="cards"] ${s(C.cards.CardsSection)}{display:flex!important;flex-wrap:nowrap!important;gap:6px;overflow:hidden}
[${ROOT}] [data-continue-tidy-section="cards"] ${s(C.cards.CardWrapper)}{flex:1 1 0!important;min-width:0!important;width:auto!important;margin:0!important}
[${ROOT}] [data-continue-tidy-section="cards"] ${s(C.cards.Card)}{width:100%!important;max-width:100%;height:auto!important}
.continue-tidy-ach{box-sizing:border-box;width:100%;padding:16px 18px;background:rgba(21,29,40,.9);border:1px solid rgba(255,255,255,.09);border-radius:5px;color:#dbe2ea;cursor:pointer;outline-offset:3px}
.continue-tidy-ach:focus-visible,.continue-tidy-tile:focus-visible{outline:1px solid var(--cd-accent,#7ec0ff)}
.continue-tidy-head{display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:12px}
.continue-tidy-title{text-transform:uppercase;letter-spacing:.08em;font-weight:700}
.continue-tidy-count{color:#bfc9d3;font-variant-numeric:tabular-nums}
.continue-tidy-perfect{color:#ecd491;font-weight:600}
.continue-tidy-open{margin-left:auto;color:var(--cd-accent,#7ec0ff);font-size:11px}
.continue-tidy-bar{height:4px;background:rgba(255,255,255,.1);margin:12px 0;border-radius:2px;overflow:hidden}
.continue-tidy-bar>i{display:block;height:100%;background:var(--cd-accent,#7ec0ff)}
.continue-tidy-latest{display:flex;align-items:center;gap:10px;padding:9px;background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.05);border-radius:3px;margin-bottom:12px}
.continue-tidy-latest>img{width:44px;height:44px;flex:none;border-radius:3px}.continue-tidy-latest-text{min-width:0;flex:1}
.continue-tidy-name{font-size:13px;font-weight:600}.continue-tidy-desc{font-size:11px;color:#aebac6;line-height:1.4;margin-top:4px}
.continue-tidy-meta{font-size:10px;color:#a6b3bf;text-align:right;max-width:32%;line-height:1.6}
.continue-tidy-row{display:grid;grid-template-columns:repeat(var(--tidy-cols),minmax(0,44px));gap:5px;margin:8px 0;overflow:hidden}
.continue-tidy-locked{grid-template-columns:repeat(var(--tidy-cols),minmax(0,40px))}
.continue-tidy-tile{box-sizing:border-box;aspect-ratio:1;min-width:0;display:flex;align-items:center;justify-content:center;position:relative;border-radius:3px;background:rgba(255,255,255,.055);border:1px solid rgba(255,255,255,.13);font-size:12px;color:#abb6c3}
.continue-tidy-tile>img{width:100%;height:100%;object-fit:cover;border-radius:2px}.continue-tidy-locked .continue-tidy-tile>img{filter:grayscale(.85);opacity:.55}
.continue-tidy-got .continue-tidy-tile{border-color:#978050}.continue-tidy-rare{box-shadow:inset 0 0 0 1px #c8a95e,0 0 8px #c8a95e33}
.continue-tidy-sub{font-size:11px;color:#aab6c2;margin-top:12px}
.continue-tidy-pills{display:flex;align-items:center;gap:5px;margin-left:auto;flex-wrap:wrap}
.continue-tidy-pill{border:1px solid rgba(255,255,255,.12);background:rgba(12,18,25,.65);color:#b8c4d0;border-radius:3px;padding:3px 8px;font-size:11px;cursor:pointer;white-space:nowrap}
.continue-tidy-pill:hover,.continue-tidy-pill:focus-visible{color:#fff;border-color:var(--cd-accent,#7ec0ff)}
.continue-tidy-pill[aria-expanded="true"]{color:var(--cd-accent,#7ec0ff);background:rgba(126,192,255,.12);border-color:var(--cd-accent,#7ec0ff)}
.continue-tidy-tip{position:fixed;z-index:2147483600;box-sizing:border-box;width:320px;max-width:calc(100vw - 16px);max-height:calc(100vh - 16px);overflow:hidden;padding:14px;background:rgba(17,24,34,.97);backdrop-filter:blur(16px);color:#e5edf5;border:1px solid #66798c66;border-radius:6px;box-shadow:0 12px 40px #0009;pointer-events:none;font:12px/1.5 Arial}
.continue-tidy-tip[hidden]{display:none}.continue-tidy-tip>img{width:48px;height:48px;float:left;margin:0 12px 8px 0;border-radius:3px}.continue-tidy-tip .continue-tidy-meta{text-align:left;max-width:none;margin-top:8px}
[data-continue-tidy-pulse="1"]{animation:continue-tidy-pulse .75s ease-out}
@keyframes continue-tidy-pulse{from{box-shadow:0 0 0 2px var(--cd-accent,#7ec0ff)}to{box-shadow:0 0 0 2px transparent}}
@media(prefers-reduced-motion:reduce){[data-continue-tidy-pulse="1"]{animation:none}}
`;
  }
  function image(a) {
    const n=el('img','');n.alt=a.name || '';n.loading='lazy';
    n.src=localIcon(a.image) || localIcon(iconCache.get(a.image)?.src) || DATA+'icons/trophy.svg';
    // External URLs are data for the bridge, never assigned to browser image sources.
    if(typeof a.image==='string' && /^https:\/\//i.test(a.image) && !localIcon(a.image))n.setAttribute('data-continue-tidy-icon-url',a.image);
    return n;
  }
  function localIcon(raw) {
    if(typeof raw!=='string' || raw.length>131072)return '';
    if(/^data:image\/(?:png|jpeg|webp|svg\+xml);base64,[a-z0-9+/=]+$/i.test(raw))return raw;
    return guard(()=>{
      const base=new URL(DATA),url=new URL(raw);
      return url.origin===base.origin && url.href.startsWith(base.href) && /^(?:icons|media|trophies|game_icons)\//.test(url.href.slice(base.href.length)) ? url.href : '';
    },'');
  }
  function refreshIcons() {
    if(disposed || !enabled() || !doc || doc.visibilityState==='hidden')return;
    const images=[card,tip?.hidden?null:tip].filter(Boolean).flatMap(n=>[...n.querySelectorAll('img[data-continue-tidy-icon-url]')]);
    const missing=new Set();
    for(const node of images){
      const url=node.getAttribute('data-continue-tidy-icon-url'),entry=iconCache.get(url);
      if(entry?.src){if(node.getAttribute('src')!==entry.src)node.src=entry.src;}
      else if((!entry || Date.now()-entry.at>=60000) && !iconInflight.has(url))missing.add(url);
    }
    if(iconInflight.size)return; // One image RPC batch per module; the backend also shares a global limit.
    const urls=[...missing].slice(0,16);if(!urls.length)return;
    urls.forEach(url=>iconInflight.add(url));const id=appid;
    const finish=result=>{
      if(disposed)return;
      for(const url of urls)iconCache.set(url,{at:Date.now(),src:localIcon(result?.[url])});
      while(iconCache.size>256)iconCache.delete(iconCache.keys().next().value);
    };
    call('get_desktop_achievement_icons',id,urls).then(finish,()=>finish(null)).finally(()=>{
      urls.forEach(url=>iconInflight.delete(url));
      if(!disposed && enabled() && doc && doc.visibilityState!=='hidden' && windowId()===id)schedule();
    });
  }
  function positionTip(node) {
    const box=tip.getBoundingClientRect(),anchor=node.getBoundingClientRect(),w=doc.defaultView;
    const x=Math.max(8,Math.min(w.innerWidth-box.width-8,anchor.left+anchor.width/2-box.width/2));
    let y=anchor.bottom+10;if(y+box.height>w.innerHeight-8)y=anchor.top-box.height-10;
    tip.style.left=x+'px';tip.style.top=Math.max(8,Math.min(w.innerHeight-box.height-8,y))+'px';
  }
  const tipData=new WeakMap();
  function showTip(node) {
    const data=tipData.get(node);if(!data)return;
    hideTip();
    if(!tip){tip=own(el('div','continue-tidy-tip'));tip.id='continue-tidy-tooltip';tip.setAttribute('role','tooltip');doc.body.append(tip);}
    tip.replaceChildren();
    if(data.label==null)tip.append(image(data));
    tip.append(el('div','continue-tidy-name',data.name),el('div','continue-tidy-desc',data.desc || ''));
    const meta=[date(data.time),rarity(data)].filter(Boolean).join(' · ');
    if(meta)tip.append(el('div','continue-tidy-meta',rare(data)?t('tidy_rare',meta):meta));
    tip.append(el('div','continue-tidy-meta',t('tidy_open')));
    tip.hidden=false;tipOwner=node;node.setAttribute('aria-describedby',tip.id);positionTip(node);
    const sequence=tipSequence;
    tip.querySelector('img')?.addEventListener('load',()=>{if(tip && tipOwner===node && sequence===tipSequence)positionTip(node);},{once:true});
    refreshIcons();
  }
  function normalize(a,achieved) {
    const r=a.flAchieved;
    return {id:String(a.strID || ''),name:String(a.strName || ''),desc:String(a.strDescription || ''),
      image:a.strImage,time:Number(a.rtUnlocked)||0,hidden:!!a.bHidden,
      achieved:achieved ?? !!a.bAchieved,rarity:r==null || !Number.isFinite(Number(r)) ? NaN : Math.max(0,Math.min(100,Number(r)))};
  }
  function fromFull(result) {
    if(typeof result==='string')result=JSON.parse(result);
    const list=result?.result===1 && result.data?.rgAchievements;
    if(!Array.isArray(list))return undefined;
    if(!list.length)return null; // Successful empty response is authoritative, never a fallback trigger.
    if(list.some(a=>!a || typeof a!=='object' || !((typeof a.strID==='string' && a.strID) || (typeof a.strName==='string' && a.strName))))return undefined;
    const valid=list.map(a=>normalize(a));
    return {got:valid.filter(a=>a.achieved).sort((a,b)=>b.time-a.time),
      open:valid.filter(a=>!a.achieved&&!a.hidden).sort((a,b)=>(b.rarity||0)-(a.rarity||0)),
      hidden:valid.filter(a=>!a.achieved&&a.hidden).length,total:valid.length,count:valid.filter(a=>a.achieved).length};
  }
  function fromStore(store) {
    const total=Number(store?.nTotal),count=Number(store?.nAchieved);
    if(!Number.isInteger(total)||total<=0||!Number.isInteger(count)||count<0||count>total)return null;
    const seen=new Set(),unique=(list,achieved)=>(list||[]).filter(a=>a?.strID&&!seen.has(a.strID)&&seen.add(a.strID)).map(a=>normalize(a,achieved));
    const got=unique([...(store.vecHighlight||[]),...(store.vecAchievedHidden||[])],true).sort((a,b)=>b.time-a.time).slice(0,count);
    const locked=unique(store.vecUnachieved,false),open=locked.filter(a=>!a.hidden).slice(0,total-count);
    const hidden=Math.min(total-count-open.length,locked.filter(a=>a.hidden).length);
    return {got,open,total,count,hidden};
  }
  function loadAchievements(id) {
    if(!id || inflight.has(id))return;
    const previous=cache.get(id),fresh=previous && Date.now()-previous.at<60000;
    if(fresh && !previous.needsFallback)return;
    const task=(async()=>{
      let data,attempted=false;
      if(!fresh)try{data=fromFull(await window.SteamClient?.Apps?.GetMyAchievementsForApp?.(String(id)));}catch(_){}
      if(data===undefined && guard(()=>achievementRequests.active?.(id),false)){
        attempted=true;
        try{data=fromStore(await window.appDetailsStore?.GetAchievements?.(id));}catch(_){}
      }
      cache.set(id,{at:Date.now(),data:data??null,needsFallback:data===undefined&&!attempted});
      while(cache.size>32)cache.delete(cache.keys().next().value);
      // A newer instance can consume the originating instance's still-pending native request.
      for(const notify of achievementRequests.listeners)guard(()=>notify(id));
    })();
    inflight.set(id,task);task.finally(()=>inflight.delete(id));
  }
  function tile(data,extra='') {
    const n=el('span','continue-tidy-tile '+extra+(rare(data)?' continue-tidy-rare':''));
    n.tabIndex=0;n.setAttribute('role','button');n.setAttribute('aria-label',data.name||t('tidy_open'));
    if(data.label!=null)n.textContent=data.label;else n.append(image(data));
    tipData.set(n,data);return n;
  }
  function renderCard(host,data) {
    // Full width of the native right-column row, matching both supplied owner references.
    if(!host || !data){hideTip();card?.remove();card=null;signature='';return;}
    const padding=guard(()=>{const s=doc.defaultView.getComputedStyle(host);return (parseFloat(s.paddingLeft)||0)+(parseFloat(s.paddingRight)||0);},0);
    const width=Math.max(1,host.clientWidth-padding-38);
    const gotCols=Math.max(1,Math.floor((width+5)/49)),lockCols=Math.max(1,Math.floor((width+5)/45));
    const sig=JSON.stringify([appid,LANGUAGE,data,gotCols,lockCols]);
    if(card?.parentElement===host && signature===sig)return;
    hideTip();card?.remove();signature=sig;
    card=own(el('section','continue-tidy-ach'));card.dataset.appid=String(appid);card.tabIndex=0;
    card.setAttribute('role','button');card.setAttribute('aria-label',t('tidy_open'));
    const pct=Math.round(data.count*100/data.total),head=el('div','continue-tidy-head');
    head.append(el('span','continue-tidy-title',t('tidy_achievements')),
      el('span','continue-tidy-count',t('tidy_count',num(data.count),num(data.total),percent(pct))));
    if(data.count===data.total)head.append(el('span','continue-tidy-perfect',t('tidy_perfect')));
    head.append(el('span','continue-tidy-open',t('tidy_open')+' ↗'));card.append(head);
    const bar=el('div','continue-tidy-bar'),fill=el('i','');fill.style.width=pct+'%';bar.append(fill);card.append(bar);
    if(data.got.length){
      const a=data.got[0],latest=el('div','continue-tidy-latest'+(rare(a)?' continue-tidy-rare':''));
      latest.append(image(a));
      const text=el('div','continue-tidy-latest-text');text.append(el('div','continue-tidy-name',a.name),el('div','continue-tidy-desc',a.desc));
      latest.append(text,el('div','continue-tidy-meta',[date(a.time),rarity(a)].filter(Boolean).join(' · ')));card.append(latest);
    }
    const rest=data.got.slice(1),gotLeft=Math.max(0,data.count-(data.got.length?1:0));
    if(gotLeft){
      const row=el('div','continue-tidy-row continue-tidy-got');
      // At most two full rows, reserving a slot for the remainder. Never wrap one orphan icon.
      const cap=gotCols<3?gotCols:gotLeft<=gotCols?gotCols:gotCols*2;
      const shown=Math.min(rest.length,gotLeft>cap || rest.length<gotLeft?cap-1:cap);
      const cells=shown+(gotLeft>shown?1:0);
      // Balance a partial second row instead of leaving its last icon alone.
      row.style.setProperty('--tidy-cols',String(cells>gotCols?Math.ceil(cells/2):gotCols));
      rest.slice(0,shown).forEach(a=>row.append(tile(a)));
      const more=gotLeft-shown;if(more>0)row.append(tile({name:t('tidy_more',num(more)),label:'+'+num(more)},'is-more'));
      card.append(row);
    }
    const left=data.total-data.count;
    if(left>0){
      card.append(el('div','continue-tidy-sub',t('tidy_locked',num(left))));
      const row=el('div','continue-tidy-row continue-tidy-locked');row.style.setProperty('--tidy-cols',String(lockCols));
      const needsPlus=left>lockCols || data.hidden>3;
      const slots=Math.max(0,lockCols-(needsPlus?1:0)),hidden=Math.min(data.hidden,3,slots);
      const shown=Math.min(data.open.length,Math.max(0,slots-hidden));
      data.open.slice(0,shown).forEach(a=>row.append(tile(a)));
      for(let i=0;i<hidden;i++)row.append(tile({name:t('tidy_hidden',num(data.hidden)),desc:t('tidy_hidden_desc'),label:'?'},'is-hidden'));
      const more=left-shown-hidden;if(more>0)row.append(tile({name:t('tidy_more',num(more)),label:'+'+num(more)},'is-more'));
      card.append(row);
    }
    host.prepend(card);
  }
  function sectionKind(node) {
    const kinds=[];
    for(const [key,values] of [['media',[C.media.ScreenshotsSection,C.media.RecordingContainer]],['ach',[C.ach.RightAchievementSection,C.ach.UnachievedSection]],
      ['cards',[C.cards.CardsSection]],['dlc',[C.dlc.DLCSection]],['review',[C.spot.ReviewContainer]]])
      if(values.some(value=>has(node,value)))kinds.push(key);
    return kinds.length===1?kinds[0]:null;
  }
  function sectionRoot(node,kind) {
    const values={media:[C.media.ScreenshotsSection,C.media.RecordingContainer],ach:[C.ach.RightAchievementSection,C.ach.UnachievedSection],
      cards:[C.cards.CardsSection],dlc:[C.dlc.DLCSection],review:[C.spot.ReviewContainer]}[kind] || [];
    for(const value of values)if(has(node,value))return guard(()=>node.matches(selector(value)),false)?node:first(node,value);
    return null;
  }
  function promoteSection(node,boundary) {
    while(node.parentElement && node.parentElement!==boundary && soleChild(node.parentElement,node))node=node.parentElement;
    return node;
  }
  function reveal(kind) {
    if(!root?.isConnected)return;
    const node=kind==='news'?root.querySelector('[data-continue-tidy-news="1"]'):root.querySelector(`[data-continue-tidy-section="${kind}"]`);
    if(!node)return;
    clearPulse();pulseNode=node;pulseOriginal=node.getAttribute('data-continue-tidy-pulse');
    node.setAttribute('data-continue-tidy-pulse','1');
    guard(()=>node.scrollIntoView({behavior:'smooth',block:'nearest'}));
    pulseTimer=setTimeout(clearPulse,800);
  }
  function clearPulse() {
    clearTimeout(pulseTimer);pulseTimer=0;
    if(pulseNode){
      if(pulseOriginal===null)pulseNode.removeAttribute('data-continue-tidy-pulse');
      else pulseNode.setAttribute('data-continue-tidy-pulse',pulseOriginal);
    }
    pulseNode=null;pulseOriginal=null;
  }
  // Serialize writes: rapid clicks keep their last choice even if the backend is slow.
  const previousQueue=window.__continueDesktopTidy?.writeQueue;
  const writeQueue=previousQueue && typeof previousQueue.tail?.then==='function'?previousQueue:{tail:Promise.resolve()};
  const publishConfirmed=(key,value)=>{if(!disposed)return publishPcSettings({...pluginSettings,[key]:value});};
  writeQueue.publish=publishConfirmed;
  writeQueue.send=(key,value)=>call('set_setting',key,value);
  function choose(kind) {
    if(!enabled() || !root?.isConnected || windowId()!==appid || !first(root,C.links.LinksSectionBody)){clearPage();appid=windowId();return;}
    const key='desktop_show_'+kind,next=settings[key]!==true;
    const ticket=++choiceSequence;choices.set(key,{value:next,ticket});
    settings=withChoices(pluginSettings);sync();if(next)reveal(kind);
    writeQueue.tail=writeQueue.tail.then(async()=>{
      try{const saved=await writeQueue.send(key,next);
        if(!saved || typeof saved!=='object' || saved.write_error || saved[key]!==next)throw Error('setting-save');
        if(choices.get(key)?.ticket===ticket)choices.delete(key);
        // The latest instance publishes acknowledgements, keeping its newer pending choices private.
        await writeQueue.publish?.(key,next);
      }catch(_){if(!disposed){
        if(choices.get(key)?.ticket===ticket)choices.delete(key);
        settings=withChoices(pluginSettings);guard(sync);warn('setting-save-unavailable');
      }}
    });
  }
  function renderPills(host,counts) {
    if(!host)return;
    const sig=JSON.stringify([LANGUAGE,counts,...['news','community','dlc','review'].map(k=>settings['desktop_show_'+k]===true)]);
    if(pills?.parentElement===host && sig===pillSignature)return;
    const focused=doc.activeElement,focusKind=pills?.contains(focused)?focused.getAttribute('data-continue-tidy-pill'):null;
    pills?.remove();pillSignature=sig;pills=own(el('div','continue-tidy-pills'));
    const labels={news:t('tidy_news'),community:t('tidy_community'),dlc:t('tidy_dlc'),review:t('tidy_review')};
    for(const kind of ['news','community','dlc','review']){
      if(!counts[kind])continue;
      const on=settings['desktop_show_'+kind]===true;
      const label=labels[kind]+(['news','dlc'].includes(kind)?' ('+num(counts[kind])+')':'');
      const button=el('button','continue-tidy-pill',label+(on?' ▴':' ▾'));button.type='button';
      button.setAttribute('data-continue-tidy-pill',kind);button.setAttribute('aria-expanded',String(on));pills.append(button);
    }
    if(pills.children.length){
      host.append(pills);
      if(focusKind)[...pills.children].find(n=>n.getAttribute('data-continue-tidy-pill')===focusKind)?.focus({preventScroll:true});
    }
  }
  function sync() {
    if(disposed || !enabled() || !doc || doc.visibilityState==='hidden')return;
    invalidateRoute();if(!appid)return;
    const next=first(doc,C.ov.Container),right=first(next,C.ov.RightColumn),links=first(next,C.links.LinksSectionBody);
    if(!next || !right || !links){clearPage();warn('anchors-unavailable');return;}
    if(root && root!==next)clearPage();root=next;
    // Recompute from current class modules: React can reuse a section for another content type.
    restore();tag(root,ROOT,'1');
    if(!style){style=own(el('style','continue-tidy-style'));style.textContent=css();doc.head.append(style);}
    // Desktop page scopes its palette to the hero/playbar. Copy only its CSS variable to our own nodes.
    const accent=guard(()=>doc.defaultView.getComputedStyle(doc.querySelector('.continue-desktop-hero')).getPropertyValue('--cd-accent').trim(),'');
    const data=cache.get(appid)?.data,counts={news:0,community:0,dlc:0,review:0};let achHost=null;
    tag(right,'data-continue-tidy-column','1');
    const candidates=[...all(right,C.sec.AppDetailsSection),...[...right.children].filter(n=>!has(n,C.sec.AppDetailsSection))];
    const seenSections=new Set();
    for(const candidate of candidates){
      const kind=sectionKind(candidate);if(!kind)continue;
      const content=sectionRoot(candidate,kind);if(!content || seenSections.has(content))continue;seenSections.add(content);
      const confirmed=guard(()=>candidate.matches(selector(C.sec.AppDetailsSection)),false);
      const child=promoteSection(confirmed?candidate:content,right);
      if(kind==='ach' && !confirmed && child!==candidate){if(data)warn('achievement-section-unavailable');continue;}
      if(kind!=='ach' || data)tag(child,'data-continue-tidy-section',kind);
      if(kind==='ach' && data){achHost ||= child;tag(child,'data-continue-tidy-replaced','1');}
      if(kind==='dlc'){
        const count=all(candidate,C.dlc.Item).length || all(candidate,C.dlc.DLCArt).length;
        if(count){counts.dlc+=count;tag(child,'data-continue-tidy-hidden',settings.desktop_show_dlc===true?'0':'1');}
      }
      if(kind==='review'){counts.review++;tag(child,'data-continue-tidy-hidden',settings.desktop_show_review===true?'0':'1');}
    }
    renderCard(achHost,data);
    // Review prompts also live in the left Spotlight column (the supplied SM2 dump).
    // Hide a sole-child wrapper there too, without collapsing unrelated spotlights.
    for(const container of all(root,C.spot.ReviewContainer)){
      if(container.closest('[data-continue-tidy-section="review"]'))continue;
      const parent=container.parentElement;
      const wrapper=soleChild(parent,container) && guard(()=>parent.parentElement.matches(selector(C.ov.Spotlights)),false) ? parent : container;
      counts.review++;tag(wrapper,'data-continue-tidy-section','review');
      tag(wrapper,'data-continue-tidy-hidden',settings.desktop_show_review===true?'0':'1');
    }
    const left=first(root,C.ov.LeftColumn);
    for(const feed of all(left,C.act.ActivityFeedContainer)){
      const events=all(feed,C.ev.Event);
      for(const event of events){
        if(!partner.some(key=>has(event,C.ev[key])))continue;
        counts.news++;tag(event,'data-continue-tidy-news','1');tag(event,'data-continue-tidy-hidden',settings.desktop_show_news===true?'0':'1');
      }
      // Live Steam wraps events in unclassed layers, so look through wrappers: a day is empty only when
      // nothing but its date header and collapsed events carries text or media.
      const visibleContent=n=>{
        if(n.nodeType===3)return !!n.textContent.trim();
        if(n.nodeType!==1 || n.getAttribute('data-continue-tidy-hidden')==='1')return false;
        if(guard(()=>n.matches(selector(C.ev.AppActivityDate)),false))return false;
        if(/^(?:IMG|VIDEO|CANVAS|SVG|IFRAME|PICTURE|BUTTON|INPUT|A)$/i.test(n.tagName))return true;
        return [...n.childNodes].some(visibleContent);
      };
      for(const day of all(feed,C.ev.AppActivityDay)){
        const children=all(day,C.ev.Event);
        const unknown=[...day.childNodes].some(visibleContent);
        const empty=!unknown && children.length>0 && children.every(n=>n.getAttribute('data-continue-tidy-hidden')==='1' || !!n.closest('[data-continue-tidy-hidden="1"]'));
        tag(day,'data-continue-tidy-empty',empty?'1':'0');
      }
    }
    for(const container of all(root,C.comm.CommunityContentContainer)){
      if(has(container,C.comm.NoContent))continue;
      // Collapse the outer SeekTarget too, so its margins do not leave an empty strip.
      const outer=guard(()=>container.closest(selector(C.ov.SeekTarget)));
      let wrapper=container,ancestor=container;
      while(outer && ancestor!==outer && soleChild(ancestor.parentElement,ancestor))ancestor=ancestor.parentElement;
      if(ancestor===outer)wrapper=outer;
      counts.community++;tag(wrapper,'data-continue-tidy-section','community');tag(wrapper,'data-continue-tidy-hidden',settings.desktop_show_community===true?'0':'1');
    }
    renderPills(links,counts);
    for(const node of [card,pills,tip])if(node){if(accent)node.style.setProperty('--cd-accent',accent);else node.style.removeProperty('--cd-accent');}
    refreshIcons();
    loadAchievements(appid);
  }
  function schedule() {
    if(disposed || !doc || doc.visibilityState==='hidden')return;
    invalidateRoute();if(!pending)pending=setTimeout(()=>{pending=0;guard(sync);},40);
  }
  function detach() {
    clearTimeout(pending);pending=0;observer?.disconnect();observer=null;
    guard(()=>routeStop?.());routeStop=null;removes.splice(0).forEach(stop=>guard(stop));
    clearPage();target=doc=null;appid=0;
  }
  function tick() {
    if(disposed || !enabled())return;
    const next=guard(()=>[...(window.SteamUIStore?.WindowStore?.SteamUIWindows||[])].find(w=>w?.IsDesktopUIWindow?.()&&!w?.IsGamepadUIWindow?.()&&w.BrowserWindow?.document));
    if(next!==target){
      detach();if(!next)return;target=next;doc=next.BrowserWindow.document;
      // A single throttled observer; our data attributes and style changes cannot trigger it.
      observer=guard(()=>new doc.defaultView.MutationObserver(mutations=>{
        if(doc.visibilityState==='hidden')return;
        if(mutations.some(m=>!m.target.closest?.(`[${UI}]`) &&
          !(m.type==='childList' && [...m.addedNodes,...m.removedNodes].every(n=>n.nodeType===1&&n.hasAttribute(UI)))))schedule();
      }));
      observer?.observe(doc.body,{subtree:true,childList:true,attributes:true,attributeFilter:['class']});
      routeStop=guard(()=>target.m_history?.listen?.(schedule));
      listen(doc,'visibilitychange',()=>{hideTip();if(doc.visibilityState!=='hidden')schedule();});
      listen(doc.defaultView,'resize',()=>{hideTip();schedule();});
      listen(doc,'scroll',hideTip,true);
      listen(doc,'click',event=>{
        const button=event.target.closest?.('[data-continue-tidy-pill]');
        if(button && pills?.contains(button)){event.preventDefault();choose(button.getAttribute('data-continue-tidy-pill'));return;}
        if(card?.contains(event.target)){hideTip();if(windowId()===appid)guard(()=>target.Navigate?.(`/library/app/${appid}/achievements/my/individual`));}
      });
      listen(doc,'keydown',event=>{
        if(event.key==='Escape')hideTip();
        if((event.key==='Enter'||event.key===' ')&&card?.contains(event.target)){event.preventDefault();event.target.click();}
      });
      listen(doc,'pointerover',event=>{const node=event.target.closest?.('.continue-tidy-tile');if(node&&card?.contains(node)&&node!==tipOwner)showTip(node);});
      listen(doc,'pointerout',event=>{if(tipOwner&&!tipOwner.contains(event.relatedTarget))hideTip();});
      listen(doc,'focusin',event=>{if(tipData.has(event.target))showTip(event.target);});
      listen(doc,'focusout',hideTip);
    }
    if(doc?.visibilityState!=='hidden')guard(sync);
  }
  const onSettings=value=>{
    settings=withChoices(value||{});
    if(enabled()){
      if(!C.ov.Container||!C.sec.AppDetailsSection||!C.sec.AppDetailsSectionContainer||!C.links.LinksSectionBody){warn('modules-unavailable');return;}
      if(!timer)timer=setInterval(tick,750);tick();
    }else{clearInterval(timer);timer=0;detach();}
  };
  const onLanguage=()=>{signature=pillSignature='';hideTip();if(enabled())tick();};
  const canConsume=id=>!disposed && enabled() && doc && doc.visibilityState!=='hidden' && root?.isConnected && id===windowId();
  achievementRequests.active=canConsume;
  const onAchievements=id=>{if(canConsume(id))schedule();};
  achievementRequests.listeners.add(onAchievements);
  settingsListeners.add(onSettings);languageListeners.add(onLanguage);onSettings(settings);
  return {writeQueue,achievementRequests,get active(){return !!observer;},dispose(){
    if(disposed)return;disposed=true;clearInterval(timer);timer=0;detach();choices.clear();iconCache.clear();iconInflight.clear();
    achievementRequests.listeners.delete(onAchievements);
    if(achievementRequests.active===canConsume)achievementRequests.active=null;
    if(writeQueue.publish===publishConfirmed)writeQueue.publish=null;
    settingsListeners.delete(onSettings);languageListeners.delete(onLanguage);
  }};
}
try{window.__continueDesktopTidy?.dispose?.();}catch(_){}
window.__continueDesktopTidy=installDesktopTidy();
const __tidyOriginalUnload=window.__ghPC.unload;
window.__ghPC.unload=function(...args){try{window.__continueDesktopTidy.dispose();}catch(_){}return __tidyOriginalUnload.apply(this,args);};
