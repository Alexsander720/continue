// Desktop Steam adapter. Runs in SharedJSContext; all DOM belongs to an explicitly desktop window.
// No page redesign, remote lookups, audio, local storage, or changes to Steam actions.

function installDesktopPage() {
  let disposed = false, target = null, doc = null, routeStop = null, observer = null, timer = null;
  let frame = null, appid = 0, generation = 0, card = null, hltb = null, settings = null;
  let power = {ac:false}, powerAt = 0, powerPending = false, requestedAt = 0, loading = false;
  let view = null, focused = true, intersecting = false, rendered = '';
  const warned = new Set(), removers = [], nativeLabels = new Map();
  const cls = predicate => { try { return __ghBoot.cls(predicate); } catch (_) { return {}; } };
  const header = cls(m => m.TopCapsule && m.TitleImageContainer);
  const play = cls(m => m.PlayBarDetailLabel && m.GameStatsSection);
  const action = cls(m => m.PlayButtonContainer && m.ButtonText);
  const selector = name => name ? '.' + name.split(/\s+/).map(x => doc.defaultView.CSS.escape(x)).join('.') : null;
  const query = (root, name) => { try { return name && root?.querySelector(selector(name)); } catch (_) { return null; } };
  const all = (root, name) => { try { return name ? [...root.querySelectorAll(selector(name))] : []; } catch (_) { return []; } };
  const guard = (fn, fallback = null) => { try { return fn() ?? fallback; } catch (_) { return fallback; } };
  const warn = key => { if (!warned.has(key)) { warned.add(key); console.info('[Continue? desktop]', key); } };
  const locale = () => ({'pt-br':'pt-BR','zh-cn':'zh-CN'})[LANGUAGE] || LANGUAGE;
  const number = (n, digits = 1) => new Intl.NumberFormat(locale(), {maximumFractionDigits:digits}).format(n);
  // Only relative bridge media paths are permitted, even if metadata is malformed.
  const mediaUrl = rel => typeof rel === 'string' && rel && !/^(?:[a-z]+:|\/|\\)/i.test(rel)
    && !rel.split(/[\\/]/).includes('..') ? DATA + rel : null;
  const element = (tag, className, text) => {
    const node = doc.createElement(tag); node.className = className;
    if (text != null) node.textContent = String(text);
    return node;
  };
  const listen = (node, event, fn) => { node.addEventListener(event, fn); removers.push(() => node.removeEventListener(event, fn)); };
  const currentId = () => guard(() => {
    if (!target?.IsDesktopUIWindow?.() || target?.IsGamepadUIWindow?.()) return 0;
    // A known route takes precedence over selection, which can lag one render behind.
    const path = target.m_history?.location?.pathname || target.BrowserWindow?.location?.pathname;
    const routed=/^\/library\/app\/(\d+)(?:\/|$)/.exec(path || '');
    if (routed) return Number(routed[1]) || 0;
    if (path?.startsWith('/library/') || (path?.startsWith('/') && !['/','/library','/index.html'].includes(path))) return 0;
    return query(doc, header.TopCapsule) ? Number(window.uiStore?.currentGameListSelection?.nAppId) || 0 : 0;
  }, 0);
  function restoreLabels() {
    for (const [node, value] of nativeLabels) if (node.textContent === value.applied) node.textContent = value.original;
    nativeLabels.clear();
  }
  function clearView() {
    rendered = '';
    if (view) {
      view.intersection?.disconnect();
      if (view.video) {
        view.video.pause(); view.video.removeAttribute('src'); view.video.load();
      }
      for (const stop of view.cleanup) stop();
      view.overlay.remove(); view.stats.forEach(n => n.remove()); view.style.remove();
      view.hero.classList.remove('continue-desktop-hero');
      view.logo?.classList.remove('continue-desktop-dark-logo');
      view = null;
    }
    restoreLabels();
  }
  function resetRoute() {
    const next = currentId();
    if (next !== appid) {
      // Route callbacks and observer microtasks clear stale content before the next paint.
      ++generation; appid = next; card = hltb = null; loading = false; requestedAt = 0;
      clearView();
    }
  }
  function playback() {
    const video = view?.video;
    if (!video) return;
    const visible = doc.visibilityState !== 'hidden' && focused && intersecting;
    if (!visible) video.pause();
    else if (video.paused) {
      limitVideoWindow(video, card?.media, view.videoRel, true);
      try { video.play()?.catch(() => {}); } catch (_) {}
    }
  }
  function factsFor(c) {
    // get_card already applies layout, per-field visibility, hidden IDs and maximum facts.
    const facts = [], u = c.universal || {}, display = c.display || {}, sections = c.layout_sections || {};
    const universal = !c.block?.title && !(c.facts || []).length;
    const native=guard(()=>window.appDetailsStore?.GetAchievements?.(appid));
    const nativeValid=Number(native?.nTotal)>0 && Number.isFinite(Number(native?.nAchieved));
    const got=nativeValid ? Number(native.nAchieved) : Number(u.achievements_unlocked);
    const total=nativeValid ? Number(native.nTotal) : Number(u.achievements_total);
    if (display.achievements !== false && sections.achievements !== false && total>0 && (nativeValid || got>0)) {
      facts.push({icon:c.ach_icon || 'trophy', label:t('achievements'),
        value:`${number(got,0)} / ${number(total,0)} · ${number(got*100/total,0)}%`});
    }
    if (display.latest_achievement !== false && sections.achievements !== false && u.last_achievement_name)
      facts.push({icon:'trophy',label:t('last_achievement'),value:u.last_achievement_name});
    if (universal && display.achievements !== false && sections.achievements !== false && u.next_achievement_name)
      facts.push({icon:'target',label:t('fact_next_goal'),value:u.next_achievement_name + (u.next_achievement_progress ? ` · ${u.next_achievement_progress}` : '')});
    if (universal && u.last_recording_marker) facts.push({icon:'camera',label:t('fact_recording'),value:u.last_recording_marker});
    if (display.achievements !== false && sections.achievements !== false && c.trophies_summary?.total > 0) {
      const summary=c.trophies_summary;
      facts.push({icon:'trophy',label:t('trophies_label'),value:`${number(summary.unlocked,0)} / ${number(summary.total,0)} · ${number(summary.unlocked*100/summary.total,0)}%`});
    }
    if (display.facts !== false) {
      for (const fact of c.facts || []) {
        if (!fact) continue;
        if (fact.groups) for (const group of fact.groups) facts.push({icon:fact.icon || 'book',label:group.label,people:group.people || []});
        else if (fact.value != null || fact.people?.length) facts.push(fact);
      }
    }
    if (c.sh2_dossier) {
      const hp=c.sh2_dossier.health, meta=sh2VitalMeta(hp);
      facts.push({icon:'heart',label:t('sh2_condition_label'),value:hp != null ? `${number(hp)}% · ${t(meta.key)}` : t(meta.key)});
    }
    const limits = [c.layout_max_facts, settings?.max_visible_facts].map(Number).filter(n => n > 0);
    return limits.length ? facts.slice(0, Math.min(...limits)) : facts;
  }
  function appendIcon(parent, name) {
    if (typeof name === 'string' && name.startsWith('img:') && mediaUrl(name.slice(4))) {
      const img = element('img','continue-desktop-icon'); img.alt=''; img.crossOrigin='anonymous'; img.src=mediaUrl(name.slice(4)); parent.append(img);
    } else {
      const svg = doc.createElementNS('http://www.w3.org/2000/svg','svg');
      svg.setAttribute('viewBox','0 0 24 24'); svg.setAttribute('fill','currentColor'); svg.setAttribute('aria-hidden','true');
      const path = doc.createElementNS(svg.namespaceURI,'path'); path.setAttribute('fill-rule','evenodd');
      path.setAttribute('d',BUILTIN_ICONS[name] || BUILTIN_ICONS.check); svg.append(path); parent.append(svg);
    }
  }
  function diskInfo() {
    return guard(() => {
      const details = window.appDetailsStore?.GetAppData?.(appid)?.details || {};
      for (const folder of window.installFolderStore?.AllInstallFolders || []) {
        const app = (folder.vecApps || []).find(a => Number(a.nAppID) === appid);
        if (!app) continue;
        const drive = /^([a-z]:)/i.exec(folder.strDriveName || folder.strFolderPath || details.strInstallFolder || '')?.[1]?.toUpperCase();
        const bytes = Number(app.nUsedSize);
        if (!drive || !Number.isFinite(bytes) || bytes < 0) continue;
        const size = new Intl.NumberFormat(locale(), {style:'unit',unit:'gigabyte',unitDisplay:'short',maximumFractionDigits:1}).format(bytes / 1e9);
        return `${t('desktop_disk')} ${drive} · ${size}`;
      }
      return null;
    });
  }
  function addPlaybar(resume) {
    view.stats.forEach(n=>n.remove()); view.stats=[];
    restoreLabels();
    if (resume) {
      for (const container of all(doc, action.PlayButtonContainer)) for (const label of all(container, action.ButtonText)) {
        if (!PC_PLAY_LABELS.has(label.textContent.trim())) continue;
        const original = label.textContent, applied = t('pc_continue');
        nativeLabels.set(label,{original,applied}); label.textContent = applied;
      }
    }
    const hoursText = v => Number.isFinite(Number(v)) && Number(v)>0 ? t('desktop_hours',number(Number(v))) : '';
    const tooltip = ['main','extra','complete'].map((key,i) => hoursText(hltb?.[key]) ? `${t(['desktop_story','desktop_extra','desktop_complete'][i])}: ${hoursText(hltb[key])}` : '').filter(Boolean).join(' · ');
    const items = [];
    if (card.display?.playtime !== false) {
      if (hoursText(hltb?.main)) items.push(['story',`${t('desktop_story')} ${hoursText(hltb.main)}`,tooltip]);
      if (hoursText(hltb?.complete)) items.push(['complete',`${t('desktop_complete')} ${hoursText(hltb.complete)}`,tooltip]);
    }
    const disk = diskInfo(); if (disk) items.push(['disk',disk,'']);
    view.statsHosts=all(doc,play.GameStatsSection);
    for (const host of view.statsHosts) {
      if (!items.length) continue;
      const strip = element('div','continue-desktop-stats');
      for (const [key,text,tip] of items) {
        const node = element('span','continue-desktop-stat',text); node.dataset.desktopStat=key;
        if (tip) { node.title=tip; node.tabIndex=0; }
        strip.append(node);
      }
      host.append(strip); view.stats.push(strip);
    }
  }
  function render() {
    if (!doc || !settings || settings.desktop_page === false || !appid || !card || card.sfw_pending || sfwSuppressed(appid,card,settings)) { clearView(); return; }
    const hero = query(doc,header.TopCapsule), logoHost = query(hero,header.TitleImageContainer);
    if (!hero || !logoHost) { clearView(); warn('anchors-unavailable'); return; }
    const display = card.display || {}, block = card.block || {}, state = emptyState(card);
    const resume = display.story !== false && card.layout_sections?.place !== false && !state && !!String(block.title || '').trim();
    const facts = factsFor(card), message = display.story !== false && state !== 'unsupported' ? emptyMessage(card,LANGUAGE) : '';
    const note = card.note || '';
    if (!resume && !facts.length && !message && !note) { clearView(); return; }
    const videoRel = settings.desktop_video !== false && settings.live_bg !== 'off' && settings.preset !== 'light' && power.ac === true
      ? pickVideo(card.media,card.bg_mode,settings.live_bg,power.ac,true) : null;
    const signature = JSON.stringify([appid,card,hltb,facts,LANGUAGE,settings,videoRel,diskInfo()]);
    if (view?.hero === hero && view.logo === logoHost.querySelector('img') && view.overlay.isConnected && rendered === signature) {
      addMissingLabels(resume);
      const hosts=all(doc,play.GameStatsSection);
      if (view.stats.some(n=>!n.isConnected) || hosts.length!==view.statsHosts.length || hosts.some(host=>!view.statsHosts.includes(host)))
        addPlaybar(resume);
      return;
    }
    clearView(); rendered = signature;
    const overlay = element('section','continue-desktop-overlay'); overlay.dataset.appid=String(appid);
    overlay.setAttribute('aria-label',t('card_layout_place'));
    if (resume) {
      overlay.append(element('div','continue-desktop-kicker',t('card_layout_place')),
        element('div','continue-desktop-title',block.title));
      if (block.sub) overlay.append(element('div','continue-desktop-subtitle',block.sub));
      if (display.description !== false && block.detail && !SAVE_DATE.test(block.detail)) overlay.append(element('div','continue-desktop-detail',block.detail));
    }
    if (message) { const empty = element('div','continue-desktop-empty',message); empty.setAttribute('role','status'); empty.dataset.state=state; overlay.append(empty); }
    if (note) overlay.append(element('div','continue-desktop-note',note));
    if (facts.length) {
      const strip = element('div','continue-desktop-facts');
      for (const fact of facts) {
        const chip = element('div','continue-desktop-fact'); appendIcon(chip,fact.icon);
        const text = element('div','continue-desktop-fact-text');
        text.append(element('div','continue-desktop-fact-label',fact.label),element('div','continue-desktop-fact-value',fact.value)); chip.append(text); strip.append(chip);
        if (fact.people?.length) {
          const people=element('div','continue-desktop-people');
          for (const person of fact.people) {
            const item=element('span','continue-desktop-person',person.name + (person.value != null ? ` ${person.value}` : ''));
            if (person.alive === false) item.classList.add('is-dead');
            if (person.icon) appendIcon(item,person.icon);
            people.append(item);
          }
          text.append(people);
        }
      }
      overlay.append(strip);
    }
    const style = element('style','continue-desktop-style'); style.textContent = `
.continue-desktop-hero{position:relative!important;isolation:isolate}
.continue-desktop-hero ${selector(header.TitleImageContainer)}{bottom:var(--continue-desktop-logo-bottom)!important;top:auto!important;z-index:4!important;max-height:100px!important;filter:drop-shadow(0 0 6px #ffffff66) drop-shadow(0 3px 8px #000)}
.continue-desktop-dark-logo{filter:invert(1) drop-shadow(0 2px 4px #000)!important}
.continue-desktop-overlay{position:absolute;left:28px;right:28px;bottom:18px;z-index:4;color:#f2f4f6;pointer-events:none;text-shadow:0 2px 6px #000;line-height:1.25}
.continue-desktop-kicker{font-size:10px;font-weight:700;letter-spacing:.17em;text-transform:uppercase;color:#c7d2de;margin-bottom:3px}
.continue-desktop-title{font:700 clamp(20px,2.3vw,34px)/1.1 Georgia,serif;max-width:85%;overflow-wrap:anywhere}
.continue-desktop-subtitle{font-style:italic;font-size:15px;line-height:1.3;margin-top:3px;color:#d6dee5}
.continue-desktop-detail,.continue-desktop-note,.continue-desktop-empty{font-size:14px;max-width:720px;margin-top:6px;white-space:pre-wrap}
.continue-desktop-facts{display:flex;gap:22px;flex-wrap:wrap;margin-top:12px}
.continue-desktop-fact{display:flex;gap:8px;align-items:center;max-width:260px}
.continue-desktop-fact svg,.continue-desktop-icon{width:23px;height:23px;object-fit:contain;flex:none;color:#ced8e2}
.continue-desktop-fact-label{font-size:9px;letter-spacing:.1em;text-transform:uppercase;color:#c2cdd7}
.continue-desktop-fact-value{font-size:13px;font-weight:600;overflow-wrap:anywhere}
.continue-desktop-people{display:flex;gap:10px;flex-wrap:wrap;font-size:12px}.continue-desktop-person{display:inline-flex;align-items:center;gap:4px}.continue-desktop-person.is-dead{text-decoration:line-through;opacity:.55}
.continue-desktop-stats{display:flex;flex-wrap:wrap;gap:18px;font-size:13px;color:#d5e0eb;align-items:center}
.continue-desktop-stat{white-space:nowrap}.continue-desktop-stat:focus{outline:1px solid currentColor}
.continue-desktop-video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:1;opacity:0;transition:opacity .65s;pointer-events:none}
.continue-desktop-video.is-playing{opacity:1}
.continue-desktop-shade{position:absolute;inset:0;z-index:2;pointer-events:none;background:linear-gradient(90deg,#09101988,transparent 85%),linear-gradient(0deg,#091019ed,transparent 85%)}
@media(prefers-reduced-motion:reduce){.continue-desktop-video{transition:none}}
`;
    view = {hero,overlay,style,stats:[],statsHosts:[],cleanup:[],video:null};
    doc.head.append(style); hero.classList.add('continue-desktop-hero'); hero.append(overlay);
    const sizeLogo = () => {
      if (view?.overlay === overlay) style.sheet.cssRules[0].style.setProperty('--continue-desktop-logo-bottom', `${overlay.getBoundingClientRect().height+34}px`);
    };
    sizeLogo();
    const resize = guard(() => new target.BrowserWindow.ResizeObserver(() => {
      sizeLogo();
    }));
    resize?.observe(overlay); if (resize) view.cleanup.push(() => resize.disconnect());
    const shade = element('div','continue-desktop-shade'); hero.insertBefore(shade,hero.firstChild); view.cleanup.push(()=>shade.remove());
    const logo = logoHost.querySelector('img'); view.logo=logo;
    const rescueLogo = () => {
      if (!logo || !logo.naturalWidth || view?.overlay !== overlay) return;
      guard(() => {
        const canvas = doc.createElement('canvas'); canvas.width=48; canvas.height=24;
        const ctx = canvas.getContext('2d',{willReadFrequently:true}); ctx.drawImage(logo,0,0,48,24);
        const pixels = ctx.getImageData(0,0,48,24).data; let light=0,count=0;
        for(let i=0;i<pixels.length;i+=4) if(pixels[i+3]>85) { light+=.2126*pixels[i]+.7152*pixels[i+1]+.0722*pixels[i+2]; ++count; }
        logo.classList.toggle('continue-desktop-dark-logo',count>10 && light/count<56);
      });
    };
    if (logo) { logo.addEventListener('load',rescueLogo); view.cleanup.push(()=>logo.removeEventListener('load',rescueLogo)); rescueLogo(); }
    if (mediaUrl(videoRel)) {
      const video = element('video','continue-desktop-video'); view.video=video; view.videoRel=videoRel;
      video.crossOrigin='anonymous'; video.muted=true; video.defaultMuted=true; video.volume=0; video.loop=true; video.playsInline=true; video.preload='metadata';
      const trim = () => limitVideoWindow(video,card?.media,videoRel,true);
      video.addEventListener('loadedmetadata',trim); video.addEventListener('timeupdate',trim);
      video.addEventListener('playing',()=>video.classList.add('is-playing'));
      video.addEventListener('error',()=>video.classList.remove('is-playing'));
      video.src=mediaUrl(videoRel); hero.insertBefore(video,hero.firstChild);
      view.cleanup.push(()=>video.remove());
      intersecting=false;
      const IO = target.BrowserWindow.IntersectionObserver;
      view.intersection=guard(()=>new IO(entries=>{intersecting=entries.some(e=>e.isIntersecting);playback();}));
      if (view.intersection) view.intersection.observe(hero);
      // If observation is unavailable keep Steam art instead of playing offscreen.
      playback();
    }
    addPlaybar(resume);
  }
  function addMissingLabels(resume) {
    // Steam may replace native play labels independently from the hero.
    if (!resume) return;
    for (const node of nativeLabels.keys()) if (!node.isConnected) nativeLabels.delete(node);
    for (const host of all(doc,action.PlayButtonContainer)) for (const label of all(host,action.ButtonText)) {
      if (PC_PLAY_LABELS.has(label.textContent.trim())) {
        nativeLabels.set(label,{original:label.textContent,applied:t('pc_continue')}); label.textContent=t('pc_continue');
      }
    }
  }
  async function loadCard() {
    if (!appid || loading || !settings || settings.desktop_page === false) return;
    const id=appid, ticket=generation; loading=true; requestedAt=Date.now();
    const name=guard(()=>window.appStore?.GetAppOverviewByAppID?.(id)?.display_name,'');
    try {
      const next=await localizedCall('get_card',id,name);
      if (disposed || ticket!==generation || currentId()!==id) return;
      card=next;
      if (card?.sfw_pending) {
        const about=await localizedCall('get_about',id);
        if (disposed || ticket!==generation || currentId()!==id) return;
        sfwRememberMetadata(id,about);
        if (about?.is_adult === false && !sfwSuppressed(id,about,settings)) {
          const verified=await localizedCall('get_card',id,name);
          if (disposed || ticket!==generation || currentId()!==id) return;
          card=verified;
        }
      }
      hltb=card?.hltb || hltb; render();
      if (card && !card.sfw_pending && !sfwSuppressed(id,card,settings) && !hltb) {
        const data=await localizedCall('get_hltb',id,name);
        if (disposed || ticket!==generation || currentId()!==id) return;
        hltb=data; render();
      }
    } catch (_) { /* An unavailable bridge must leave Steam native. */ }
    finally { if (ticket===generation) loading=false; }
  }
  function refreshPower() {
    if (!doc || powerPending || Date.now()-powerAt<60000) return;
    powerPending=true; powerAt=Date.now();
    call('get_power').then(value=>{if(!disposed){power=value||{ac:false};render();}}).catch(()=>{}).finally(()=>{powerPending=false;});
  }
  function detach() {
    ++generation; clearView(); observer?.disconnect(); observer=null;
    guard(()=>routeStop?.()); routeStop=null;
    removers.splice(0).forEach(stop=>guard(stop));
    if (frame != null) guard(()=>target.BrowserWindow.cancelAnimationFrame(frame)); frame=null;
    target=doc=null; appid=0; card=hltb=null; loading=false;
  }
  function tick() {
    if (disposed) return;
    const next=guard(()=>[...(window.SteamUIStore?.WindowStore?.SteamUIWindows || [])].find(w=>w?.IsDesktopUIWindow?.() && !w?.IsGamepadUIWindow?.() && w.BrowserWindow?.document));
    if (next!==target) {
      detach();
      if (!next) return;
      target=next; doc=next.BrowserWindow.document; focused=guard(()=>doc.hasFocus(),true);
      const schedule=()=>{
        resetRoute(); // Immediate invalidation, heavy DOM work coalesced to one animation frame.
        if(frame==null) frame=target.BrowserWindow.requestAnimationFrame(()=>{frame=null;if(!disposed){resetRoute();render();loadIfNeeded();}});
      };
      observer=guard(()=>new target.BrowserWindow.MutationObserver(schedule));
      observer?.observe(doc.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:['class','src']});
      routeStop=guard(()=>target.m_history?.listen?.(schedule));
      listen(doc,'visibilitychange',()=>{playback();if(doc.visibilityState!=='hidden')refreshPower();});
      listen(target.BrowserWindow,'blur',()=>{focused=false;playback();});
      listen(target.BrowserWindow,'focus',()=>{focused=true;playback();refreshPower();});
    }
    resetRoute(); refreshPower(); render(); loadIfNeeded();
  }
  function loadIfNeeded() { if (!card && Date.now()-requestedAt>5000 || card && Date.now()-requestedAt>15000) loadCard(); }
  const onSettings = value => {
    settings=value||{}; ++generation; loading=false; requestedAt=0; clearView();
    // Re-read after policy/layout changes; never briefly show cached adult/hidden fields.
    card=hltb=null; tick();
  };
  const onLanguage = () => { ++generation; card=hltb=null; loading=false; requestedAt=0; clearView(); tick(); };
  const onSource = id => { if(id==null || Number(id)===appid) onLanguage(); };
  settingsListeners.add(onSettings); languageListeners.add(onLanguage); sourceListeners.add(onSource);
  // Suffix already fetches settings. Awaiting its publication prevents a default-on flash.
  if (Object.keys(pluginSettings || {}).length) onSettings(pluginSettings);
  timer=setInterval(tick,750); tick();
  return {dispose() {
    if(disposed) return; disposed=true; clearInterval(timer); detach();
    settingsListeners.delete(onSettings); languageListeners.delete(onLanguage); sourceListeners.delete(onSource);
  }};
}
guardDesktopDisposal();
function guardDesktopDisposal() { try { window.__continueDesktopPage?.dispose?.(); } catch (_) {} }
window.__continueDesktopPage=installDesktopPage();
// Bundle reload invokes the old suffix unload first; chain cleanup without changing BP's implementation.
const __desktopOriginalUnload=window.__ghPC.unload;
window.__ghPC.unload=function(...args) { window.__continueDesktopPage.dispose(); return __desktopOriginalUnload.apply(this,args); };
