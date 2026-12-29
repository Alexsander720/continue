// Desktop Steam adapter. Runs in SharedJSContext; all DOM belongs to an explicitly desktop window.
// Look: sharp edge-to-edge hero art, one bottom-left stack
// (logo -> where you left off -> save facts), a game-tinted accent and native-looking play bar stats.
// No page re-layout, remote lookups, audio, or changes to what Steam buttons do.

function installDesktopPage() {
  let disposed = false, target = null, doc = null, routeStop = null, observer = null, timer = null;
  let frame = null, appid = 0, generation = 0, card = null, hltb = null, settings = null;
  let power = {ac:false}, powerAt = 0, powerPending = false, requestedAt = 0, loading = false;
  let achievements = null, achievementsAt = 0, achievementsStop = null;   // see watchAchievements
  let view = null, focused = true, intersecting = false, rendered = '', menu = null;
  const warned = new Set(), removers = [], nativeLabels = new Map();
  const cls = predicate => { try { return __ghBoot.cls(predicate); } catch (_) { return {}; } };
  const header = cls(m => m.TopCapsule && m.TitleImageContainer);
  const play = cls(m => m.PlayBarDetailLabel && m.GameStatsSection);
  const action = cls(m => m.PlayButtonContainer && m.ButtonText);
  const selector = name => name ? '.' + name.split(/\s+/).map(x => doc.defaultView.CSS.escape(x)).join('.') : null;
  const sel = name => name ? selector(name) : '.continue-desktop-missing';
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
      for (const stop of view.cleanup) guard(stop);
      view.overlay.remove(); view.stats.forEach(n => n.remove()); view.style.remove(); view.palette.remove();
      view.hero.classList.remove('continue-desktop-hero', 'continue-desktop-own-logo');
      for (const bar of view.playbars) bar.classList.remove('continue-desktop-playbar');
      view = null;
    }
    restoreLabels();
  }
  function forgetAchievements() { achievementsStop?.(); achievementsStop = achievements = null; achievementsAt = 0; }
  function askAchievements() {   // once a minute: one can be unlocked while the page is open
    if (!namesAchievements(card?.facts) || Date.now() - achievementsAt < 60000) return;
    achievementsStop?.(); achievementsAt = Date.now();
    achievementsStop = watchAchievements(appid,list => { achievements = list; render(); });
  }
  const achievementCells = people => people.map(person => {
    const own = person?.ach_key && achievements?.[person.ach_key];
    return own ? {...person,name:own.name,icon:'steamimg:' + own.image,locked:!own.done} : person;
  });
  function resetRoute() {
    const next = currentId();
    if (next !== appid) {
      if (typeof __stopLaunchCurtain !== 'undefined') __stopLaunchCurtain.route?.(doc,next);
      // Route callbacks and observer microtasks clear stale content before the next paint.
      ++generation; appid = next; card = hltb = null; loading = false; requestedAt = 0; forgetAchievements();
      clearView(); menu = null;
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
    // get_card already comes without the fields that are off; `saved` marks what the player switches in the card layout.
    // What the save says comes first. Steam's play bar and achievements block show its count and the latest one on this
    // same page, so beside a reader's own facts the count stays off until the player switches it on.
    const facts = [], u = c.universal || {}, display = c.display || {}, sections = c.layout_sections || {};
    const universal = !c.block?.title && !(c.facts || []).length;
    const native=guard(()=>window.appDetailsStore?.GetAchievements?.(appid));
    const nativeValid=Number(native?.nTotal)>0 && Number.isFinite(Number(native?.nAchieved));
    const got=nativeValid ? Number(native.nAchieved) : Number(u.achievements_unlocked);
    const total=nativeValid ? Number(native.nTotal) : Number(u.achievements_total);
    const counted=total>0 && got>0;   // "0 / 43 · 0%" tells nothing about where you are
    if (display.facts !== false) for (const fact of c.facts || []) {
      if (!fact || (counted && fact.id === 'achievements')) continue;   // a reader's save-based count would repeat Steam's
      if (fact.groups) for (const [index,group] of fact.groups.entries()) {
        if (!achievements && namesAchievements([{groups:[group]}])) continue;   // until Steam has sent the pictures
        facts.push({id:(fact.id || 'group') + '.' + index,saved:true,kind:'group',icon:fact.icon || 'book',label:group.label,people:achievementCells(group.people || [])});
      }
      else if (fact.value != null || fact.people?.length) facts.push({...fact,saved:true});
    }
    const count = counted && display.achievements !== false && sections.achievements !== false
      ? {id:'achievements',icon:c.ach_icon || 'trophy',label:t('achievements'),quiet:facts.length > 0 || cardFieldRows(c).length > 0,full:got >= total,
        value:`${number(got,0)} / ${number(total,0)} · ${number(completionPercent(got,total),0)}%`} : null;
    if (count && !count.quiet) facts.push(count);
    if (universal && display.achievements !== false && sections.achievements !== false && u.next_achievement_name)
      facts.push({id:'next_goal',icon:'target',label:t('fact_next_goal'),value:u.next_achievement_name + (u.next_achievement_progress ? ` · ${u.next_achievement_progress}` : '')});
    if (universal && u.last_recording_marker) facts.push({id:'recording',icon:'camera',label:t('fact_recording'),value:u.last_recording_marker});
    if (display.achievements !== false && sections.achievements !== false && c.trophies_summary?.total > 0) {
      const summary=c.trophies_summary;
      facts.push({id:'trophies',icon:'trophy',label:t('trophies_label'),value:`${number(summary.unlocked,0)} / ${number(summary.total,0)} · ${number(completionPercent(summary.unlocked,summary.total),0)}%`});
    }
    if (display.facts !== false && c.sh2_dossier) {
      // The SH2 reader already reports condition as a group; never show the same health twice.
      const label=t('sh2_condition_label'), same=facts.some(f=>String(f.label || '').trim().toLowerCase()===label.toLowerCase());
      const hp=c.sh2_dossier.health, meta=sh2VitalMeta(hp);
      if (!same) facts.push({id:'health_status',saved:true,icon:'heart',label,value:hp != null ? `${number(hp)}% · ${t(meta.key)}` : t(meta.key)});
    }
    if (count?.quiet) facts.push(count);
    return facts;
  }
  const svgIcon = (className, paths, viewBox = '0 0 24 24', stroke = false) => {
    const svg = doc.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox',viewBox); svg.setAttribute('aria-hidden','true'); svg.setAttribute('class',className);
    if (stroke) { svg.setAttribute('fill','none'); svg.setAttribute('stroke','currentColor'); svg.setAttribute('stroke-width','1.35'); svg.setAttribute('stroke-linecap','round'); svg.setAttribute('stroke-linejoin','round'); }
    else svg.setAttribute('fill','currentColor');
    for (const d of paths) {
      const path = doc.createElementNS(svg.namespaceURI,'path'); path.setAttribute('d',d);
      if (!stroke) path.setAttribute('fill-rule','evenodd');
      svg.append(path);
    }
    return svg;
  };
  function shotNode() {
    // The picture some games keep with the save itself; Steam's own screenshots have their place further down the page.
    const url = mediaUrl(card.media?.shot);
    if (!url) return null;
    const box = element('figure','continue-desktop-shot'), img = element('img',''), note = element('figcaption','');
    img.alt = ''; img.crossOrigin = 'anonymous'; img.src = url;
    img.addEventListener('error',()=>box.remove(),{once:true});
    note.append(svgIcon('',[BUILTIN_ICONS.camera]),element('span','',t('save_frame')));
    box.append(img,note);
    return box;
  }
  const STAT_ICONS = {
    story: ['M4 2h8M4 14h8M5 2v2.4c0 1.2 1.2 2.2 3 3.6-1.8 1.4-3 2.4-3 3.6V14M11 2v2.4c0 1.2-1.2 2.2-3 3.6 1.8 1.4 3 2.4 3 3.6V14'],
    complete: ['M4.5 2.5h7v3.8a3.5 3.5 0 0 1-7 0V2.5zM4.5 4H2.5a1.5 1.5 0 0 0 1.5 2.5h.5M11.5 4h2A1.5 1.5 0 0 1 12 6.5h-.5M8 9.8v2.7M5.5 13.5h5'],
    disk: ['M3.55 3h8.9a1.8 1.8 0 0 1 1.8 1.8v6.4a1.8 1.8 0 0 1-1.8 1.8h-8.9a1.8 1.8 0 0 1-1.8-1.8V4.8A1.8 1.8 0 0 1 3.55 3zM1.75 9.25h12.5M4.2 11.2h3M11.2 11.2h.01'],
  };
  function imageNode(className, name) {
    const steam = typeof name === 'string' && name.startsWith('steamimg:') && pcSteamImage(name.slice(9));
    const url = steam ? name.slice(9) : typeof name === 'string' && name.startsWith('img:') ? mediaUrl(name.slice(4)) : null;
    if (!url) return null;
    const img = element('img',className); img.alt=''; if (!steam) img.crossOrigin='anonymous'; img.src=url;
    return img;
  }
  function iconNode(name) {
    const img = imageNode('continue-desktop-fact-img',name);
    if (img) {
      img.addEventListener('error',()=>img.remove(),{once:true});
      return img;
    }
    // The label is a more accurate fallback than an unrelated checkmark.
    return Object.hasOwn(BUILTIN_ICONS,name) ? svgIcon('continue-desktop-fact-svg',[BUILTIN_ICONS[name]]) : null;
  }
  function factNode(fact) {
    const box = element('div','continue-desktop-fact');
    if (fact.quiet) box.dataset.quiet = '1';
    if (fact.kind === 'group' || fact.people?.length) {
      // Groups read as icon + value counters (inventory, condition); names stay in tooltips.
      const group = fact.kind === 'group', text = element('div','continue-desktop-fact-text');
      text.append(element('div','continue-desktop-fact-label',!group && fact.value != null ? `${fact.label} · ${fact.value}` : fact.label));
      const row = element('div',group ? 'continue-desktop-ic-row' : 'continue-desktop-people');
      for (const person of fact.people) {
        if (!person) continue;
        const hasValue = person.value != null && person.value !== '';
        const item = element('span',group ? 'continue-desktop-ic' : 'continue-desktop-person');
        // A counter without a number is a picture of a thing that is found (bright) or still missing (dim).
        const total = group ? Number(person.total) || 0 : 0;
        if (group && (hasValue || total)) {
          if (!Number(person.done)) item.classList.add('is-zero');
          else if (hasValue && total && Number(person.done) >= total) item.classList.add('is-full');
        }
        if (person.alive === false) item.classList.add('is-dead');
        if (person.ach_key) item.classList.add('is-achievement');
        if (person.locked) item.classList.add('is-locked');
        const img = imageNode('continue-desktop-ic-img',person.icon);
        if (img) item.append(img);
        else if (person.icon && BUILTIN_ICONS[person.icon]) item.append(svgIcon('continue-desktop-ic-svg',[BUILTIN_ICONS[person.icon]]));
        const full = [person.name, hasValue ? String(person.value) : ''].filter(Boolean).join(' ');
        const counter = element('span','continue-desktop-ic-text',group && img ? (hasValue ? person.value : '') : full);
        if (counter.textContent) item.append(counter);
        if (person.name) {
          const count = hasValue ? person.value : total ? `${Number(person.done) || 0}/${total}` : '';
          const label = count ? `${person.name} · ${count}` : person.name;
          if (group && img) {
            item.setAttribute('role','group');
            item.setAttribute('aria-label',label);
            item.tabIndex = 0;
          } else item.title = label;
        }
        if (img) img.addEventListener('error',()=>{
          img.remove();
          counter.textContent = full;
          if (!counter.parentNode) item.append(counter);
          item.removeAttribute('tabindex');
          item.removeAttribute('role');
          item.removeAttribute('aria-label');
        },{once:true});
        row.append(item);
      }
      text.append(row); box.append(text);
      return box;
    }
    const icon = iconNode(fact.icon);
    if (icon) box.append(icon);
    const text = element('div','continue-desktop-fact-text');
    text.append(element('div','continue-desktop-fact-label',fact.label),
      element('div','continue-desktop-fact-value' + (fact.full ? ' is-full' : ''),fact.value));
    box.title = fact.title || [fact.label,fact.value].filter(v=>v != null).join(' · ');
    box.append(text);
    return box;
  }
  function factsRail(facts) {
    // Size against the actual library column, including a resized Steam sidebar.
    const rail = element('div','continue-desktop-rail');
    const strip = element('div','continue-desktop-facts');
    const controls = element('div','continue-desktop-paging');
    const prev = element('button','continue-desktop-prev','‹');
    const next = element('button','continue-desktop-next','›');
    for (const [button, key] of [[prev,'desktop_facts_previous'],[next,'desktop_facts_next']]) {
      button.type = 'button';
      button.title = t(key);
      button.setAttribute('aria-label',button.title);
    }
    for (const fact of facts) strip.append(factNode(fact));
    controls.append(prev,next);
    // A sibling of the scroll area keeps names legible outside its clipping box.
    const hint = element('div','continue-desktop-hint');
    hint.hidden = true;
    hint.setAttribute('aria-hidden','true');
    rail.append(strip,controls,hint);
    let active = null;
    function positionHint() {
      if (!active) return;
      const bounds = strip.getBoundingClientRect(), box = active.getBoundingClientRect();
      hint.hidden = !active.hasAttribute('aria-label') || box.right <= bounds.left || box.left >= bounds.right;
      if (hint.hidden) return;
      const x = box.left - bounds.left + (box.width - hint.offsetWidth) / 2;
      hint.style.left = Math.max(0,Math.min(x,strip.clientWidth - hint.offsetWidth))+'px';
    }
    function showHint(item) {
      active = item;
      if (!item) { hint.hidden = true; return; }
      hint.textContent = item.getAttribute('aria-label');
      positionHint();
    }
    for (const item of strip.querySelectorAll('.continue-desktop-ic[aria-label]')) {
      item.addEventListener('mouseenter',()=>showHint(item));
      item.addEventListener('mouseleave',()=>showHint(strip.querySelector('.continue-desktop-ic:focus-visible')));
      item.addEventListener('focus',()=>showHint(item));
      item.addEventListener('blur',()=>showHint(null));
    }

    function update() {
      if (!rail.isConnected) return;
      // Compare to the full width, not the area left after showing the controls.
      const overflow = strip.scrollWidth > rail.clientWidth + 1;
      controls.hidden = !overflow;
      if (overflow) strip.tabIndex = 0;
      else strip.removeAttribute('tabindex');
      prev.disabled = strip.scrollLeft <= 1;
      next.disabled = strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 1;
      rail.dataset.left = String(overflow && !prev.disabled);
      rail.dataset.right = String(overflow && !next.disabled);
      positionHint();
    }
    function move(direction) {
      // Align to a counter, even inside an inventory wider than a whole page.
      const left = strip.getBoundingClientRect().left + 18;
      const step = Math.max(1,strip.clientWidth - 28);
      const limits = [...strip.querySelectorAll('.continue-desktop-fact,.continue-desktop-ic,.continue-desktop-person')]
        .map(item => (item.getBoundingClientRect().left-left)*direction)
        .filter(x => x > 1 && x <= step);
      const edge = direction > 0 ? strip.scrollWidth - strip.clientWidth - strip.scrollLeft : strip.scrollLeft;
      const distance = edge <= step + 28 ? edge : (limits.length ? Math.max(...limits) : step);
      strip.scrollBy({left:direction*distance});
    }
    prev.addEventListener('click',()=>move(-1));
    next.addEventListener('click',()=>move(1));
    rail.addEventListener('keydown',event=>{
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      switch (event.key) {
        case 'Escape': if (hint.hidden) return; showHint(null); break;
        case 'ArrowLeft': move(-1); break;
        case 'ArrowRight': move(1); break;
        case 'Home': strip.scrollLeft=0; break;
        case 'End': strip.scrollLeft=strip.scrollWidth; break;
        default: return;
      }
      event.preventDefault();
      event.stopPropagation();
    });
    strip.addEventListener('scroll',update,{passive:true});
    const resize = guard(()=>new target.BrowserWindow.ResizeObserver(update));
    const win = target.BrowserWindow;
    if (resize) {
      resize.observe(rail);
      for (const fact of strip.children) resize.observe(fact);
    } else {
      win.addEventListener('resize',update);
    }
    controls.hidden = true;
    strip.addEventListener('load',update,true);
    return {rail,update,dispose:()=>resize ? resize.disconnect() : win.removeEventListener('resize',update)};
  }
  const binarySize = bytes => {
    const b = Number(bytes);
    if (!Number.isFinite(b) || b <= 0) return '';
    const [value, unit] = b >= 1024 ** 4 ? [b / 1024 ** 4, 'terabyte'] : b >= 1024 ** 3 ? [b / 1024 ** 3, 'gigabyte'] : [b / 1024 ** 2, 'megabyte'];
    return new Intl.NumberFormat(locale(), {style:'unit',unit,unitDisplay:'short',maximumFractionDigits:value >= 100 ? 0 : 1}).format(value);
  };
  function diskInfo() {
    return guard(() => {
      const details = window.appDetailsStore?.GetAppData?.(appid)?.details || {};
      for (const folder of window.installFolderStore?.AllInstallFolders || []) {
        const app = (folder.vecApps || []).find(a => Number(a.nAppID) === appid);
        if (!app) continue;
        const drive = /^([a-z]:)/i.exec(folder.strDriveName || folder.strFolderPath || details.strInstallFolder || '')?.[1]?.toUpperCase();
        const bytes = Number(app.nUsedSize);
        if (!drive || !Number.isFinite(bytes) || bytes < 0) continue;
        const size = binarySize(bytes), free = binarySize(folder.nFreeSpace);
        const dir = typeof details.strInstallFolder === 'string' ? details.strInstallFolder : '';
        return {drive, size, free, dir, value: size ? `${drive} · ${size}` : drive};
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
    for (const bar of view.playbars) bar.classList.remove('continue-desktop-playbar');
    view.playbars = all(doc, play.Container);
    for (const bar of view.playbars) bar.classList.add('continue-desktop-playbar');
    const hoursText = v => Number.isFinite(Number(v)) && Number(v)>0 ? t('desktop_hours',number(Number(v))) : '';
    const tooltip = ['main','extra','complete'].map((key,i) => hoursText(hltb?.[key]) ? `${t(['desktop_story','desktop_extra','desktop_complete'][i])}: ${hoursText(hltb[key])}` : '').filter(Boolean).join(' · ');
    const items = [];
    if (card.display?.playtime !== false) {
      if (hoursText(hltb?.main)) items.push({key:'story',label:t('desktop_story'),value:hoursText(hltb.main),tip:tooltip});
      if (hoursText(hltb?.complete)) items.push({key:'complete',label:t('desktop_full'),value:hoursText(hltb.complete),tip:tooltip});
    }
    const disk = diskInfo();
    const openDir = disk?.dir && typeof window.SteamClient?.System?.OpenLocalDirectoryInSystemExplorer === 'function' ? disk.dir : '';
    if (disk) items.push({key:'disk',label:t('desktop_disk'),value:disk.value,
      tip:[disk.free ? t('desktop_disk_free',disk.free,disk.drive) : '', openDir ? t('desktop_disk_open') : ''].filter(Boolean).join(' · '), open:openDir});
    view.statsHosts=all(doc,play.GameStatsSection);
    for (const host of view.statsHosts) {
      if (!items.length) continue;
      const strip = element('div','continue-desktop-stats');
      for (const item of items) {
        const node = element('div','continue-desktop-stat'); node.dataset.desktopStat=item.key;
        node.append(svgIcon('continue-desktop-stat-svg',STAT_ICONS[item.key],'0 0 16 16',true));
        const col = element('div','continue-desktop-stat-col');
        col.append(element('div','continue-desktop-stat-lbl',item.label),element('div','continue-desktop-stat-val',item.value));
        node.append(col);
        if (item.tip) { node.title=item.tip; node.tabIndex=0; }
        if (item.open) {
          // Display only, except Steam's own "browse local files" for this game's install folder.
          node.classList.add('is-clickable');
          node.addEventListener('click',()=>guard(()=>window.SteamClient.System.OpenLocalDirectoryInSystemExplorer(item.open)));
        }
        strip.append(node);
      }
      host.append(strip); view.stats.push(strip);
    }
  }
  // Game-tinted accent sampled from Steam's own hero art (same-origin images only).
  const paletteCache = new Map();
  const rgbToHsl = (r, g, b) => {
    r /= 255; g /= 255; b /= 255;
    const max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2;
    if (max === min) return {h:210, s:0, l};
    const d = max - min, s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
    const h = max === r ? (g - b) / d + (g < b ? 6 : 0) : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return {h:(h * 60 + 360) % 360, s, l};
  };
  const hslToRgb = (h, s, l) => {
    const c = (1 - Math.abs(2 * l - 1)) * s, x = c * (1 - Math.abs(((h / 60) % 2) - 1)), m = l - c / 2;
    const [r, g, b] = h < 60 ? [c, x, 0] : h < 120 ? [x, c, 0] : h < 180 ? [0, c, x] : h < 240 ? [0, x, c] : h < 300 ? [x, 0, c] : [c, 0, x];
    return [r, g, b].map(v => Math.round((v + m) * 255));
  };
  function heroHue() {
    const imgs = [...view.hero.querySelectorAll(`${sel(header.HeaderBackgroundImage)} img`)];
    const loaded = imgs.filter(img => img.complete && img.naturalWidth > 0 && (img.currentSrc || img.src));
    for (const img of imgs) if (!loaded.includes(img) && !img.dataset.continueHueHook) {
      img.dataset.continueHueHook = '1';
      const again = () => { delete img.dataset.continueHueHook; applyPalette(); };
      img.addEventListener('load',again,{once:true});
      view.cleanup.push(()=>{ img.removeEventListener('load',again); delete img.dataset.continueHueHook; });
    }
    const local = u => /^https:\/\/steamloopback\.host\//i.test(u || '') || /^data:/i.test(u || '');
    loaded.sort((a,b) => (local(b.currentSrc || b.src) - local(a.currentSrc || a.src)) || ((b.naturalWidth || 0) - (a.naturalWidth || 0)));
    for (const img of loaded) {
      const src = img.currentSrc || img.src;
      if (paletteCache.has(src)) return paletteCache.get(src);
      const hue = guard(() => {
        const W = 48, H = 16, canvas = doc.createElement('canvas'); canvas.width = W; canvas.height = H;
        const ctx = canvas.getContext('2d',{willReadFrequently:true}); ctx.drawImage(img,0,0,W,H);
        const px = ctx.getImageData(0,0,W,H).data, BINS = 24;
        const weight = new Float64Array(BINS), sin = new Float64Array(BINS), cos = new Float64Array(BINS), sat = new Float64Array(BINS);
        let totalW = 0;
        for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
          const i = (y * W + x) * 4; if (px[i + 3] < 200) continue;
          const {h,s,l} = rgbToHsl(px[i],px[i + 1],px[i + 2]);
          if (l < 0.11 || l > 0.90 || s < 0.14) continue;
          const w = s * s * (1 - Math.min(0.85, Math.abs(l - 0.48) * 1.45)) * (x >= 8 ? 1 : 0.65);
          const bin = Math.floor(h / (360 / BINS)) % BINS, rad = h * Math.PI / 180;
          weight[bin] += w; sin[bin] += Math.sin(rad) * w; cos[bin] += Math.cos(rad) * w; sat[bin] += s * w; totalW += w;
        }
        if (totalW < 2.2) return {h:212, s:0.24, mono:true};
        let best = 0, bestE = -1;
        for (let b = 0; b < BINS; b++) {
          const e = weight[b] + 0.45 * (weight[(b + BINS - 1) % BINS] + weight[(b + 1) % BINS]);
          if (e > bestE) { bestE = e; best = b; }
        }
        let wSum = 0, sSin = 0, sCos = 0, sSat = 0;
        for (const b of [(best + BINS - 1) % BINS, best, (best + 1) % BINS]) {
          const m = b === best ? 1 : 0.45; wSum += weight[b] * m; sSin += sin[b] * m; sCos += cos[b] * m; sSat += sat[b] * m;
        }
        return {h:(Math.atan2(sSin,sCos) * 180 / Math.PI + 360) % 360, s:sSat / wSum, mono:false};
      });
      if (hue) {
        if (paletteCache.size >= 128) paletteCache.delete(paletteCache.keys().next().value);
        paletteCache.set(src, hue);
        return hue;
      } // a tainted (cross-origin) image throws: try the next one
    }
    return null;
  }

  // Only the active game's rules are added to the disposable desktop stylesheet.
  // Keep the same data, native controls and reading order as the default banner.
  function gameTypography(id) {
    const serif = '"Constantia",Georgia,"Times New Roman",serif';
    const sans = '"Bahnschrift","Segoe UI",sans-serif';
    const mono = '"Consolas","Liberation Mono",monospace';
    // The shade is a sibling of the overlay. Keep the dark stops behind the
    // 680px text column and the full-width rail, even over bright artwork.
    function theme(accent, ink, rules, atmosphere = '') {
      const rgb = accent.slice(1).match(/../g).map(pair => parseInt(pair,16)).join(',');
      return `
.continue-desktop-overlay{--cd-accent:${accent};--cd-accent-rgb:${rgb};--cd-bg-rgb:${ink}}
.continue-desktop-shade{background:${atmosphere && atmosphere + ','}linear-gradient(0deg,rgba(${ink},.96),rgba(${ink},.82) 80px,transparent 52%),linear-gradient(90deg,rgba(${ink},.87),rgba(${ink},.78) min(712px,95%),transparent min(1040px,140%))}
.continue-desktop-where{padding-left:21px;gap:3px}
.continue-desktop-where:before{left:6px;width:1px;border-radius:0;background:linear-gradient(transparent,var(--cd-accent) 16% 84%,transparent);box-shadow:none}
.continue-desktop-where:after{content:"";position:absolute;left:6.5px;top:50%;translate:-50% -50%;box-sizing:border-box}
.continue-desktop-kicker,.continue-desktop-fact-label{color:color-mix(in srgb,var(--cd-accent) 40%,white);letter-spacing:.14em}
.continue-desktop-title{font:400 clamp(26px,2.8cqw,39px)/1.12 ${serif}}
.continue-desktop-subtitle{font:400 clamp(15px,1.3cqw,19px)/1.22 ${sans};color:#edf1f4}
.continue-desktop-fact-value,.continue-desktop-ic{font-variant-numeric:lining-nums tabular-nums}
.continue-desktop-paging button:enabled:hover{background:color-mix(in srgb,var(--cd-accent) 55%,white)}
${rules}`;
    }
    switch (id) {
      case 2322010: // Ragnarök — cool silver, an engraved axis and a gilded completed counter.
        return `
.continue-desktop-overlay{--cd-accent:#b6d9ef;--cd-accent-rgb:182,217,239;--cd-bg-rgb:10,22,29}
.continue-desktop-shade{background:linear-gradient(90deg,#060e16e0,#0a15209c max(30%,260px),transparent max(54%,460px)),linear-gradient(0deg,#050b10fa,rgba(6,13,20,.57) 23%,transparent 65%)}
.continue-desktop-where{padding-left:20px;gap:4px}
.continue-desktop-where:before{width:1px;left:4px;top:0;bottom:0;background:linear-gradient(transparent,#91c4e4 16%,#91c4e4 84%,transparent);box-shadow:none}
.continue-desktop-where:after{content:"";position:absolute;left:1px;top:calc(50% - 4px);width:7px;height:7px;transform:rotate(45deg);background:#152937;border:1px solid #aedcf6;box-shadow:0 0 9px #7ab1d37a;box-sizing:border-box}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:Georgia,"Times New Roman",serif;color:#ccdfeb;font-weight:600}
.continue-desktop-kicker{letter-spacing:.21em}
.continue-desktop-title{font:400 clamp(27px,2.85cqw,42px)/1.08 Georgia,"Times New Roman",serif;letter-spacing:.015em}
.continue-desktop-subtitle{font-weight:400;color:#dae5ed}
.continue-desktop-fact-value{font-family:Georgia,serif;font-variant-numeric:lining-nums tabular-nums}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#f4d48b}
.continue-desktop-ic.is-full img{filter:sepia(1) saturate(2) drop-shadow(0 1px 5px #000)}
`;
      case 2651280: // Spider-Man 2 — angular mission marker and compact, high-contrast type.
        return `
.continue-desktop-overlay{--cd-accent:#89e6ff;--cd-accent-rgb:137,230,255;--cd-bg-rgb:9,16,27}
.continue-desktop-shade{background:linear-gradient(100deg,#090811ed 0%,#16091299 27%,transparent 56%),linear-gradient(0deg,#070d18 0%,#070e1bc4 17%,transparent 58%)}
.continue-desktop-where{padding-left:0;gap:3px}
.continue-desktop-where:before{display:none}
.continue-desktop-kicker{align-self:flex-start;background:#c51230;clip-path:polygon(6px 0,100% 0,calc(100% - 7px) 100%,0 100%);color:white;text-shadow:none;font:700 12px/1.15 "Bahnschrift","Segoe UI",sans-serif;letter-spacing:.14em;padding:5px 17px 4px 13px;max-width:100%;box-sizing:border-box}
.continue-desktop-title{font:900 clamp(28px,3.15cqw,46px)/1.04 "Segoe UI Black","Arial Black","Segoe UI",sans-serif;text-transform:uppercase;letter-spacing:-.035em;transform:skewX(-6deg);margin-left:2px;padding-right:5px;color:#fff}
.continue-desktop-subtitle{font:500 clamp(16px,1.4cqw,20px)/1.22 "Bahnschrift","Segoe UI",sans-serif;color:#e8f5ff}
.continue-desktop-fact-label{font-family:"Bahnschrift","Segoe UI",sans-serif;color:#a9e6ff;letter-spacing:.1em}
.continue-desktop-fact-value{font-family:"Bahnschrift","Segoe UI",sans-serif;font-weight:700;letter-spacing:.02em}
.continue-desktop-fact+.continue-desktop-fact:before{background:#7dd1f585;height:27px;transform:translateY(-50%) skewX(-12deg)}
.continue-desktop-rail:before{content:"";position:absolute;top:-4px;height:1px;left:0;right:0;background:linear-gradient(90deg,#ff2e49 0 52px,#7acbe653 52px,transparent min(100%,1120px))}
`;
      case 1874000: // Double Exposure — viewfinder corners, a paper caption and a double exposure.
        return `
.continue-desktop-overlay{--cd-accent:#d6c6fa;--cd-accent-rgb:214,198,250;--cd-bg-rgb:24,20,39}
.continue-desktop-shade{background:linear-gradient(90deg,#130f25c9,#1311257a 30%,transparent 61%),linear-gradient(0deg,#100e21fa,#17152cc9 20%,transparent 72%)}
.continue-desktop-where{padding:6px 19px 7px;gap:4px}
.continue-desktop-where:before,.continue-desktop-where:after{content:"";position:absolute;width:11px;height:11px;top:0;bottom:auto;left:0;border:solid #e6d7f5;border-width:1.5px 0 0 1.5px;background:none;border-radius:0;box-shadow:none}
.continue-desktop-where:after{inset:auto 0 0 auto;transform:rotate(180deg)}
.continue-desktop-kicker{color:#efe7ff;font:600 13px/1.2 "Consolas","Liberation Mono",monospace;letter-spacing:.13em}
.continue-desktop-title{color:#fff9ef;font:400 clamp(26px,2.65cqw,39px)/1.14 "Segoe UI Semilight","Segoe UI",sans-serif;letter-spacing:-.02em;text-shadow:-1.6px 0 #74cbe566,1.6px 0 #fda6cd69,0 1px 10px #090519}
.continue-desktop-subtitle{align-self:flex-start;max-width:100%;box-sizing:border-box;background:#eee7d9;color:#292339;font:italic 600 clamp(15px,1.2cqw,18px)/1.26 Georgia,serif;padding:2px 10px 3px;text-shadow:none;transform:rotate(-1deg);transform-origin:left center}
.continue-desktop-facts .continue-desktop-fact-label{font:600 13px/1.2 "Consolas","Liberation Mono",monospace;color:#e7dcf6;letter-spacing:.08em}
.continue-desktop-fact-value{font-family:"Segoe UI",sans-serif;font-weight:600}
.continue-desktop-fact+.continue-desktop-fact:before{height:28px;width:3px;background:repeating-linear-gradient(#e7d7f3a6 0 3px,transparent 3px 6px)}
`;
      case 1903340: // Expedition 33 — a title spread with a gilded spine on broad banners.
        return `
.continue-desktop-overlay{--cd-accent:#ecd196;--cd-accent-rgb:236,209,150;--cd-bg-rgb:26,21,18}
.continue-desktop-shade{background:linear-gradient(90deg,#0e0d0bed,#16120dc2 26%,#221b114a 53%,transparent 76%),linear-gradient(0deg,#0b0c0ff5,#14131091 29%,transparent 83%)}
.continue-desktop-where{padding-left:18px;gap:4px}
.continue-desktop-where:before{left:3px;width:1px;background:linear-gradient(transparent,#f4d387 16% 84%,transparent);box-shadow:none}
.continue-desktop-where:after{content:"";position:absolute;left:0;top:calc(50% - 10px);width:7px;height:20px;clip-path:polygon(50% 0,100% 50%,50% 100%,0 50%);background:#f9e2ad}
.continue-desktop-title{font:400 clamp(26px,2.85cqw,43px)/1.1 "Constantia",Georgia,serif;color:#fff5df;letter-spacing:.025em}
.continue-desktop-kicker,.continue-desktop-fact-label{color:#ebcf93;font-weight:600;letter-spacing:.17em}
.continue-desktop-subtitle{font:italic 400 clamp(16px,1.35cqw,20px)/1.2 "Constantia",Georgia,serif;color:#f1e6d1}
.continue-desktop-fact-value{font-family:"Constantia",Georgia,serif;font-variant-numeric:lining-nums tabular-nums;color:#fff8e9}
.continue-desktop-fact+.continue-desktop-fact:before{width:5px;height:5px;background:#d5b77b;transform:translate(-2px,-50%) rotate(45deg)}
.continue-desktop-rail:before{content:"";position:absolute;top:-3px;height:1px;left:0;right:0;background:linear-gradient(90deg,#dbb779a8,transparent min(900px,100%))}
@container (min-width:920px){
  .continue-desktop-logo:has(+ .continue-desktop-where:not([data-cb-hidden])){position:absolute;top:0;left:0;width:clamp(150px,14cqw,205px);height:132px;max-height:132px;object-position:center}
  .continue-desktop-logo+.continue-desktop-where{margin-left:clamp(174px,16cqw,234px);max-width:min(53cqw,760px);min-height:132px;justify-content:center}
}
`;
      case 2124490: // SILENT HILL 2 — the save square cuts through the fog.
        return theme('#b0120e','20,22,21',`
.continue-desktop-where:before{background:linear-gradient(transparent,#a48b71 30% 70%,transparent)}
.continue-desktop-where:after{width:13px;height:13px;background:var(--cd-accent);border:1px solid #eb5548;box-shadow:0 0 13px #b0120e,inset 0 0 4px #590700}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:Georgia,serif;color:#ddd4bd;letter-spacing:.18em}
.continue-desktop-title{font-family:Georgia,serif;color:#eee6ce;letter-spacing:.025em;text-shadow:1px 1px #634a37,0 3px 9px #000}
.continue-desktop-subtitle{font-family:Georgia,serif;font-style:italic;color:#d8d5cc}
.continue-desktop-fact+.continue-desktop-fact:before{background:linear-gradient(transparent,#a16b4e 18% 82%,transparent)}
`, 'radial-gradient(ellipse at 56% 22%,#c5c6b91c,transparent 64%)');
      case 2531310: // The Last of Us Part II — stark, narrow white type.
        return theme('#ffffff','11,15,13',`
.continue-desktop-where{padding-left:15px}
.continue-desktop-where:before{left:0;width:2px;background:#fff}
.continue-desktop-title{font:800 clamp(28px,3.2cqw,42px)/1.03 "Bahnschrift Condensed","Arial Narrow",${sans};text-transform:uppercase;letter-spacing:-.025em;color:#fff}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${sans};letter-spacing:.2em;color:#dce4d9}
.continue-desktop-subtitle{font-weight:600;letter-spacing:.015em}
.continue-desktop-fact+.continue-desktop-fact:before{height:26px;background:#fff9}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#cde6bb}
`);
      case 1091500: // Cyberpunk 2077 — clipped warning tab and cyan telemetry.
        return theme('#f3e600','8,12,22',`
.continue-desktop-where{padding-left:0}
.continue-desktop-where:before{display:none}
.continue-desktop-kicker,.continue-desktop-fact-label,.continue-desktop-fact-value,.continue-desktop-ic{font-family:${mono}}
.continue-desktop-kicker{align-self:flex-start;max-width:100%;box-sizing:border-box;padding:4px 22px 4px 10px;color:#0a1018;background:var(--cd-accent);text-shadow:none;clip-path:polygon(0 0,100% 0,calc(100% - 12px) 100%,5px 100%,0 calc(100% - 5px))}
.continue-desktop-title{font:900 clamp(27px,3cqw,40px)/1.06 "Segoe UI Black","Arial Black",sans-serif;letter-spacing:-.03em;color:var(--cd-accent)}
.continue-desktop-fact-label,.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#00f0ff}
.continue-desktop-rail:before{content:"";position:absolute;inset:-3px 0 auto;height:2px;background:linear-gradient(90deg,#00f0ff 44px,transparent 44px 49px,#00f0ff 49px 54px,transparent 54px 59px,#00f0ff70 59px,transparent min(760px,100%))}
.continue-desktop-fact+.continue-desktop-fact:before{height:23px;background:#00f0ff9e;transform:translateY(-50%) skew(-18deg)}
`);
      case 2215430: // Ghost of Tsushima — a vermilion seal on a dry ink stroke.
        return theme('#d93829','12,14,14',`
.continue-desktop-where:before{width:2px;background:#ded7c0;clip-path:polygon(44% 0,100% 16%,61% 100%,0 72%,30% 45%)}
.continue-desktop-where:after{width:14px;height:16px;background:var(--cd-accent);border:1px solid #f27960;box-shadow:inset 0 0 0 2px #981e18;transform:rotate(-5deg)}
.continue-desktop-title{font-family:"Yu Mincho",${serif};letter-spacing:.045em;color:#fffaf0}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${serif};color:#e6dbc9;letter-spacing:.19em}
.continue-desktop-subtitle{font-family:${serif};font-style:italic}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#f1cb79}
.continue-desktop-fact+.continue-desktop-fact:before{background:#ddd5c19c;height:22px;transform:translateY(-50%) rotate(12deg)}
`, 'linear-gradient(115deg,#03040370,transparent 51%)');
      case 1850570: // Death Stranding Director's Cut — BRIDGES locator and distance ticks.
        return theme('#6fd3f5','7,20,30',`
.continue-desktop-where:before{background:repeating-linear-gradient(var(--cd-accent) 0 5px,transparent 5px 8px)}
.continue-desktop-where:after{width:11px;height:11px;border:1px solid var(--cd-accent);border-radius:50%;background:radial-gradient(#f0c05a 2px,#0b1a24 2px)}
.continue-desktop-title{font-family:"Segoe UI Light",${sans};letter-spacing:.045em}
.continue-desktop-kicker,.continue-desktop-fact-label,.continue-desktop-fact-value,.continue-desktop-ic{font-family:${mono};color:var(--cd-accent)}
.continue-desktop-fact-value,.continue-desktop-ic{letter-spacing:.03em;color:#edfaff}
.continue-desktop-fact+.continue-desktop-fact:before{background:#6fd3f584;height:31px}
.continue-desktop-rail:before{content:"";position:absolute;inset:-2px 0 auto;height:1px;background:linear-gradient(90deg,#f0c05a 21px,#6fd3f587 21px,transparent min(100%,940px))}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#f0c05a}
`);
      case 2420110: // Horizon Forbidden West — nested Focus diamonds.
        return theme('#6fe6e0','8,24,29',`
.continue-desktop-where:after{width:11px;height:11px;transform:rotate(45deg);border:1px solid var(--cd-accent);background:#f0a458;box-shadow:inset 0 0 0 2px #123138,0 0 10px #6fe6e077}
.continue-desktop-title{font-family:${sans};font-weight:600;letter-spacing:.025em;color:#f0fffd}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${sans};color:var(--cd-accent);letter-spacing:.18em}
.continue-desktop-fact+.continue-desktop-fact:before{width:5px;height:5px;border:1px solid #6fe6e0;background:none;transform:translate(-3px,-50%) rotate(45deg)}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#f0a458}
`, 'radial-gradient(ellipse at 5% 0,#267a851f,transparent 53%)');
      case 990080: // Hogwarts Legacy — a pinprick of starlight on a gold rule.
        return theme('#dcbc76','20,19,24',`
.continue-desktop-where:after{width:15px;height:25px;background:#ffdf95;clip-path:polygon(50% 0,62% 40%,100% 50%,62% 60%,50% 100%,38% 60%,0 50%,38% 40%)}
.continue-desktop-where:before{box-shadow:0 0 7px #dcbc766b}
.continue-desktop-title{letter-spacing:.035em;color:#fff3d8}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${serif};letter-spacing:.18em;color:var(--cd-accent)}
.continue-desktop-subtitle{font-family:${serif};font-style:italic;color:#f3e8d4}
.continue-desktop-fact-value,.continue-desktop-ic{font-family:${serif}}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#ffda80;text-shadow:0 0 8px #e5af4240}
.continue-desktop-fact+.continue-desktop-fact:before{height:24px;background:#dcbc7699;box-shadow:3px 0 #dcbc7644}
`);
      case 524220: // NieR:Automata — YoRHa terminal cursor and double rule.
        return theme('#dad4bb','31,30,27',`
.continue-desktop-where:before{left:5px;background:var(--cd-accent);box-shadow:3px 0 #dad4bb61}
.continue-desktop-where:after{width:11px;height:11px;background:var(--cd-accent);box-shadow:0 0 0 2px #292821}
.continue-desktop-title{font-family:"Segoe UI",sans-serif;letter-spacing:.07em;color:#f3efdd}
.continue-desktop-kicker,.continue-desktop-fact-label,.continue-desktop-fact-value,.continue-desktop-ic{font-family:${mono};color:var(--cd-accent)}
.continue-desktop-kicker{align-self:flex-start;box-sizing:border-box;max-width:100%;padding:3px 9px;background:var(--cd-accent);color:#272620;text-shadow:none}
.continue-desktop-rail:before{content:"";position:absolute;top:-3px;width:min(630px,100%);height:2px;background:repeating-linear-gradient(90deg,#dad4bb8c 0 2px,transparent 2px 5px)}
.continue-desktop-fact+.continue-desktop-fact:before{width:5px;height:5px;background:var(--cd-accent)}
`);
      case 367520: // Hollow Knight — a silver nail with a pale diamond at the hilt.
        return theme('#d5e4ed','9,15,28',`
.continue-desktop-where:before{left:5px;width:3px;background:linear-gradient(#788da2,#fff 25%,#aecfe5);clip-path:polygon(50% 0,100% 28%,50% 100%,0 28%)}
.continue-desktop-where:after{top:28%;width:8px;height:8px;transform:rotate(45deg);background:#f2fbff;box-shadow:0 0 9px #c1eeff}
.continue-desktop-title{font-family:Georgia,serif;letter-spacing:.04em;color:#f5fbff;text-shadow:0 0 13px #a6dfff55,0 2px 7px #000}
.continue-desktop-kicker,.continue-desktop-fact-label,.continue-desktop-fact-value{font-family:${serif};color:var(--cd-accent)}
.continue-desktop-subtitle{font-family:Georgia,serif;color:#cfdfee}
.continue-desktop-fact+.continue-desktop-fact:before{height:6px;width:6px;border-radius:50%;background:#d5e4edbb;box-shadow:0 -8px 0 -2px #d5e4ed88,0 8px 0 -2px #d5e4ed88}
`, 'radial-gradient(ellipse at 20% 0,#598ac82b,transparent 61%)');
      case 1145360: // Hades — bronze spear, stepped type and Olympian gold.
        return theme('#f06449','25,12,14',`
.continue-desktop-where:before{left:5px;width:3px;background:linear-gradient(#f4c76b,var(--cd-accent) 34%,#7c281e)}
.continue-desktop-where:after{width:15px;height:23px;background:#f4c76b;clip-path:polygon(50% 0,100% 68%,65% 52%,50% 100%,35% 52%,0 68%)}
.continue-desktop-title{font:700 clamp(26px,2.85cqw,40px)/1.1 Georgia,serif;text-transform:uppercase;letter-spacing:.015em;color:#fff1cc;text-shadow:0 2px #973c30,0 4px #39110c}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:Georgia,serif;font-weight:700;color:#ffaf91}
.continue-desktop-fact-value,.continue-desktop-ic{font-family:Georgia,serif}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#f4c76b}
.continue-desktop-fact+.continue-desktop-fact:before{height:15px;width:8px;background:var(--cd-accent);clip-path:polygon(50% 0,100% 50%,50% 100%,0 50%)}
`);
      case 1145350: // Hades II — a silver crescent between two moonlit threads.
        return theme('#58e0b0','13,14,32',`
.continue-desktop-where:before{background:linear-gradient(transparent,#e8faff 15%,#e8faff calc(50% - 12px),transparent calc(50% - 12px) calc(50% + 12px),#b598f5 calc(50% + 12px),transparent)}
.continue-desktop-where:after{width:16px;height:16px;border-radius:50%;box-shadow:inset 5px -2px #e8faff;transform:rotate(-26deg)}
.continue-desktop-title{letter-spacing:.05em;color:#edfff8;text-shadow:0 0 11px #58e0b048,0 2px 7px #000}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${serif};color:var(--cd-accent);letter-spacing:.2em}
.continue-desktop-subtitle{font-family:${serif};color:#e0d3ff;font-style:italic}
.continue-desktop-fact+.continue-desktop-fact:before{width:7px;height:7px;border-radius:50%;background:#b598f5;box-shadow:0 0 8px #b598f57a}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:var(--cd-accent)}
`, 'radial-gradient(ellipse at left top,#6243ae36,transparent 62%)');
      case 2379780: // Balatro — inset poker chip rim and blocky score readouts.
        return theme('#ff4d5a','9,26,30',`
.continue-desktop-where{padding-left:0}
.continue-desktop-where:before{display:none}
.continue-desktop-kicker{align-self:flex-start;max-width:calc(100% - 4px);box-sizing:border-box;background:#921728;border:2px dashed #ffddd8;border-radius:20px;box-shadow:0 0 0 2px var(--cd-accent);padding:2px 13px;margin:2px;color:#fff;letter-spacing:.11em;text-shadow:none}
.continue-desktop-title{font:900 clamp(26px,2.85cqw,39px)/1.1 "Arial Black","Segoe UI",sans-serif;letter-spacing:-.02em;color:#fffaf1;text-shadow:0 2px #a7273c,0 4px #091418}
.continue-desktop-fact-label{color:#5ec8ff;font-weight:800}
.continue-desktop-fact-value,.continue-desktop-ic{font-family:${mono};font-weight:900;letter-spacing:.025em}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#5ec8ff}
.continue-desktop-fact+.continue-desktop-fact:before{width:8px;height:8px;border-radius:50%;background:var(--cd-accent);border:1px dashed #fff;transform:translate(-4px,-50%)}
`);
      case 413150: // Stardew Valley — warm timber, tiny sprout and brass pegs.
        return theme('#f2c56d','40,24,14',`
.continue-desktop-where:before{left:5px;width:3px;border-radius:2px;background:linear-gradient(#855127,#f2c56d 50%,#855127)}
.continue-desktop-where:after{width:10px;height:13px;top:18%;background:#98d88a;border-radius:100% 0;transform:rotate(14deg);box-shadow:0 0 0 2px #433019}
.continue-desktop-title{font:700 clamp(26px,2.8cqw,39px)/1.13 "Trebuchet MS","Segoe UI",sans-serif;color:#ffedc5;text-shadow:0 2px #723d23,0 3px 6px #1d0e07}
.continue-desktop-kicker,.continue-desktop-fact-label,.continue-desktop-fact-value{font-family:"Trebuchet MS",sans-serif;color:var(--cd-accent)}
.continue-desktop-subtitle{font-family:"Trebuchet MS",sans-serif;color:#fff2d9}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#98d88a}
.continue-desktop-fact+.continue-desktop-fact:before{width:6px;height:6px;background:#f2c56d;border-radius:2px;box-shadow:0 2px #98522a}
`, 'linear-gradient(105deg,#6e371c33,transparent 52%)');
      case 1092790: // Inscryption — candle flame and a notched paper edge.
        return theme('#e29538','22,14,8',`
.continue-desktop-where:before{left:4px;width:5px;background:linear-gradient(#e29538,#ffca76 50%,#925024);clip-path:polygon(0 0,100% 0,100% 24%,30% 27%,100% 28%,100% 75%,20% 76%,100% 79%,100% 100%,0 100%)}
.continue-desktop-where:after{width:10px;height:10px;transform:rotate(-45deg);border-radius:100% 0 100% 100%;background:#ffdc91;box-shadow:0 0 12px #e29538}
.continue-desktop-title{font-family:Georgia,serif;color:#ffdda4;letter-spacing:.025em;text-shadow:0 1px #5a3115,0 0 13px #e2953859}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:Georgia,serif;color:#ffc57a;letter-spacing:.18em}
.continue-desktop-subtitle{font-family:Georgia,serif;font-style:italic;color:#ead6b9}
.continue-desktop-fact-value,.continue-desktop-ic{font-family:Georgia,serif;color:#ffe2b0}
.continue-desktop-fact+.continue-desktop-fact:before{height:24px;background:#e29538;transform:translateY(-50%) rotate(8deg);box-shadow:3px 0 #e2953870}
`, 'radial-gradient(ellipse 40% 75% at 7% 54%,#bd5b0e26,transparent)');
      case 2129530: // REANIMAL — a razor cut through cold ash.
        return theme('#d63338','10,14,17',`
.continue-desktop-where{padding-left:16px}
.continue-desktop-where:before{width:4px;left:0;top:0;bottom:0;background:var(--cd-accent);clip-path:polygon(0 0,100% 3%,60% 71%,100% 70%,25% 100%)}
.continue-desktop-title{font:800 clamp(27px,3cqw,41px)/1.06 "Bahnschrift Condensed",${sans};color:#ebe6dc;text-transform:uppercase;letter-spacing:.035em}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${mono};color:#ebe6dc;letter-spacing:.21em}
.continue-desktop-subtitle{color:#cbd2d5}
.continue-desktop-fact+.continue-desktop-fact:before{background:var(--cd-accent);height:30px;transform:translateY(-50%) skew(-5deg)}
.continue-desktop-rail:before{content:"";position:absolute;top:-3px;left:0;height:1px;width:min(100%,590px);background:linear-gradient(90deg,var(--cd-accent),transparent)}
`);
      case 2947440: // Silent Hill f — a scarlet lily between fine ivory strokes.
        return theme('#e03e4d','25,17,21',`
.continue-desktop-where:before{background:linear-gradient(transparent,#f0e8e4a8 24%,#e03e4d 50%,#f0e8e4a8 76%,transparent)}
.continue-desktop-where:after{width:16px;height:20px;background:var(--cd-accent);clip-path:polygon(50% 0,62% 42%,100% 18%,74% 57%,98% 70%,60% 65%,50% 100%,40% 65%,2% 70%,26% 57%,0 18%,38% 42%)}
.continue-desktop-title{font-family:"Yu Mincho","Hiragino Mincho ProN",${serif};letter-spacing:.065em;color:#f0e8e4}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${serif};letter-spacing:.19em;color:#f2cfcd}
.continue-desktop-subtitle,.continue-desktop-fact-value{font-family:${serif};color:#f0e8e4}
.continue-desktop-fact+.continue-desktop-fact:before{width:5px;height:9px;background:var(--cd-accent);border-radius:100% 0;transform:translate(-2px,-50%) rotate(22deg)}
`, 'radial-gradient(ellipse at 42% 10%,#f0e8e41c,transparent 59%)');
      case 108710: // Alan Wake — a flashlight cuts through the pines in Bright Falls.
        return theme('#eee0b9','7,18,17',`
.continue-desktop-logo-text{font:700 clamp(25px,2.6cqw,34px)/1.1 Georgia,serif;letter-spacing:.07em;text-transform:uppercase}
.continue-desktop-where:before{background:linear-gradient(transparent,var(--cd-accent) 35%,white 50%,var(--cd-accent) 65%,transparent);box-shadow:0 0 8px #eee0b98a}
.continue-desktop-where:after{left:6px;translate:0 -50%;width:12px;height:38px;background:linear-gradient(90deg,#fffbe6,transparent);clip-path:polygon(0 45%,100% 0,100% 100%,0 55%)}
.continue-desktop-title{font-family:Georgia,serif;color:#fff9e7;letter-spacing:.015em}
.continue-desktop-subtitle{font-family:Georgia,serif;font-style:italic;color:#e1ebe3}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${sans};color:var(--cd-accent);letter-spacing:.2em}
.continue-desktop-fact+.continue-desktop-fact:before{background:linear-gradient(transparent,var(--cd-accent),transparent)}
`, 'radial-gradient(ellipse 440px 120px at 0 54%,#eee0b912,transparent)');
      case 362680: // Fran Bow — a garnet set in the spine of a violet storybook.
        return theme('#d96c84','25,12,30',`
.continue-desktop-logo-text{font:italic 700 clamp(26px,2.8cqw,34px)/1.12 Georgia,serif;color:#ffd1d8}
.continue-desktop-where:before{background:linear-gradient(transparent,#f0dcd4 28% 72%,transparent)}
.continue-desktop-where:after{width:10px;height:10px;transform:rotate(45deg);border:1px solid var(--cd-accent);background:radial-gradient(#f0dcd4 2px,#32162d 2px);box-shadow:0 0 0 2px #241027}
.continue-desktop-title{font-family:"Palatino Linotype",${serif};letter-spacing:.035em;color:#f0dcd4;text-shadow:1px 2px #693048,0 2px 9px #130920}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:Georgia,serif;color:#ffc1cd;letter-spacing:.18em}
.continue-desktop-subtitle{font-family:${serif};font-style:italic;color:#ebdafa}
.continue-desktop-fact-value{font-family:Georgia,serif}
.continue-desktop-fact+.continue-desktop-fact:before{width:5px;height:5px;border-radius:50%;background:var(--cd-accent);box-shadow:0 -7px 0 -2px #f0dcd4,0 7px 0 -2px #f0dcd4}
`, 'radial-gradient(ellipse at 16% 2%,#69247330,transparent 58%)');
      case 391540: // UNDERTALE — a stepped heart cursor inside the dialogue box.
        return theme('#ffffff','0,0,0',`
.continue-desktop-logo-text{font:900 clamp(25px,2.7cqw,32px)/1 ${mono};letter-spacing:.08em;text-transform:uppercase}
.continue-desktop-where{border:3px solid white;background:#000;padding:5px 12px 5px 34px;gap:2px}
.continue-desktop-where:before{display:none}
.continue-desktop-where:after{left:16px;top:14px;width:16px;height:14px;background:#ff3b3b;clip-path:polygon(0 14%,12.5% 14%,12.5% 0,37.5% 0,37.5% 14%,62.5% 14%,62.5% 0,87.5% 0,87.5% 14%,100% 14%,100% 43%,87.5% 43%,87.5% 57%,75% 57%,75% 71%,62.5% 71%,62.5% 86%,50% 100%,37.5% 86%,37.5% 71%,25% 71%,25% 57%,12.5% 57%,12.5% 43%,0 43%)}
.continue-desktop-where>*,.continue-desktop-fact-label,.continue-desktop-fact-value,.continue-desktop-ic{font-family:${mono};font-weight:700;color:white;letter-spacing:0;text-shadow:none}
.continue-desktop-title{font-size:clamp(25px,2.8cqw,34px);line-height:1.06}
.continue-desktop-kicker,.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#ffe84a}
.continue-desktop-fact+.continue-desktop-fact:before{width:14px;height:16px;transform:translate(-6px,-50%);background:#ffe84a;clip-path:polygon(50% 0,64% 37%,100% 50%,64% 63%,50% 100%,36% 63%,0 50%,36% 37%)}
`);
      case 424840: // Little Nightmares
      case 2149010: // Enhanced Edition — the same narrow shaft of raincoat yellow.
        return theme('#f0c43c','7,14,22',`
.continue-desktop-logo-text{font:700 clamp(24px,2.6cqw,34px)/1.1 "Bahnschrift Condensed",${sans};text-transform:uppercase;letter-spacing:.1em}
.continue-desktop-where{padding-left:18px}
.continue-desktop-where:before{width:2px;left:5px;background:linear-gradient(transparent,var(--cd-accent) 22% 78%,transparent);box-shadow:0 0 10px #f0c43c66}
.continue-desktop-where:after{left:6px;top:76%;width:10px;height:16px;background:var(--cd-accent);clip-path:polygon(50% 0,85% 30%,72% 37%,100% 100%,0 100%,28% 37%,15% 30%)}
.continue-desktop-title{font:600 clamp(28px,3.1cqw,40px)/1.06 "Bahnschrift Condensed","Arial Narrow",${sans};letter-spacing:.055em;text-transform:uppercase;color:#f1f0df}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${sans};letter-spacing:.21em;color:var(--cd-accent)}
.continue-desktop-subtitle{color:#cedbe2;letter-spacing:.025em}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:var(--cd-accent)}
`, 'linear-gradient(104deg,#02070c64,transparent 48%)');
      case 504230: // Celeste — snow on a double summit above the berry trail.
        return theme('#ff6b8b','15,15,40',`
.continue-desktop-logo-text{font:900 clamp(26px,2.8cqw,34px)/1.1 "Segoe UI",sans-serif;letter-spacing:.06em;color:#fff3f7;text-shadow:0 2px #a53366,0 4px #331c57}
.continue-desktop-where:before{left:5px;width:3px;background:linear-gradient(transparent,#7be3ff 22% 38%,var(--cd-accent) 76%,transparent)}
.continue-desktop-where:after{left:8px;top:36%;width:16px;height:13px;background:linear-gradient(white 38%,#7be3ff 38%);clip-path:polygon(0 100%,38% 0,60% 48%,76% 24%,100% 100%)}
.continue-desktop-title{font:800 clamp(26px,2.9cqw,38px)/1.12 "Segoe UI",sans-serif;letter-spacing:-.02em;color:#fff7fc;text-shadow:0 2px #613671,0 3px 8px #090721}
.continue-desktop-kicker,.continue-desktop-fact-label,.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#7be3ff}
.continue-desktop-subtitle{font-family:"Segoe UI",sans-serif;font-weight:600;color:#ffd3e0}
.continue-desktop-fact+.continue-desktop-fact:before{width:6px;height:6px;border-radius:50%;background:var(--cd-accent);box-shadow:0 -9px 0 -1px #7be3ff}
`, 'radial-gradient(ellipse at 32% 0,#584ec130,transparent 62%)');
      case 532210: // Life is Strange 2 — a dashed road and a campfire in the travel journal.
        return theme('#e8a85c','12,23,21',`
.continue-desktop-logo-text{font:700 clamp(24px,2.6cqw,33px)/1.1 "Trebuchet MS",sans-serif;letter-spacing:.035em;color:#fff1d5}
.continue-desktop-where:before{background:repeating-linear-gradient(#8cc4b8 0 6px,transparent 6px 10px)}
.continue-desktop-where:after{width:12px;height:19px;background:linear-gradient(var(--cd-accent) 45%,#ffe3a6);clip-path:polygon(0 72%,20% 35%,32% 54%,57% 0,100% 68%,83% 92%,50% 100%,16% 92%)}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:"Trebuchet MS",sans-serif;color:#8cc4b8;letter-spacing:.16em}
.continue-desktop-title{font-family:Georgia,serif;font-style:italic;color:#fff0d8}
.continue-desktop-subtitle{font-family:"Trebuchet MS",sans-serif;color:#fae0bd}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:var(--cd-accent)}
.continue-desktop-fact+.continue-desktop-fact:before{height:19px;transform:translateY(-50%) rotate(14deg);background:#8cc4b8;box-shadow:3px 0 #8cc4b877}
`, 'linear-gradient(105deg,#27191159 0 700px,transparent 1020px)');
      case 541570: // Sally Face — tracking errors, a record light and offset VHS ink.
        return theme('#79c8f0','10,15,27',`
.continue-desktop-logo-text{font:900 clamp(25px,2.8cqw,34px)/1.08 "Arial Black",sans-serif;color:var(--cd-accent);text-shadow:2px 1px #8b293e}
.continue-desktop-where:before{left:5px;width:3px;background:repeating-linear-gradient(var(--cd-accent) 0 2px,transparent 2px 4px)}
.continue-desktop-where:after{top:8px;width:10px;height:10px;border-radius:50%;background:#d94f5c;box-shadow:0 0 0 3px #111421}
.continue-desktop-kicker,.continue-desktop-fact-label,.continue-desktop-fact-value,.continue-desktop-ic{font-family:${mono};letter-spacing:.06em;color:#ddf1ff}
.continue-desktop-title{font:900 clamp(27px,3cqw,39px)/1.08 "Arial Black",${sans};letter-spacing:-.025em;color:#f1f9ff;text-transform:uppercase;text-shadow:-2px 0 #256a91,2px 1px #95283b,0 2px 7px #000}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:var(--cd-accent)}
.continue-desktop-fact+.continue-desktop-fact:before{height:22px;width:4px;background:repeating-linear-gradient(#d94f5c 0 2px,transparent 2px 5px)}
`, 'repeating-linear-gradient(#0000 0 3px,#03070e12 3px 4px)');
      case 588650: // Dead Cells — a slashed cell counter and the Prisoner's flame.
        return theme('#58f0e8','10,13,29',`
.continue-desktop-logo-text{font:900 clamp(25px,2.6cqw,31px)/1.1 "Arial Black",sans-serif;color:#fff3dd;text-transform:uppercase;text-shadow:0 2px #ba4129}
.continue-desktop-where{padding-left:0}
.continue-desktop-where:before{display:none}
.continue-desktop-kicker{align-self:flex-start;max-width:100%;box-sizing:border-box;padding:4px 19px 4px 12px;clip-path:polygon(8px 0,100% 0,calc(100% - 10px) 100%,0 100%);background:linear-gradient(115deg,#ff7847 0 8px,var(--cd-accent) 8px);color:#101226;text-shadow:none;font:800 12px/1.1 ${sans};letter-spacing:.12em}
.continue-desktop-title{font:900 clamp(27px,3cqw,38px)/1.06 "Segoe UI Black","Arial Black",sans-serif;letter-spacing:-.02em;text-transform:uppercase;color:#fff6e3;text-shadow:0 2px #94301e,0 4px #351225}
.continue-desktop-fact-label{color:var(--cd-accent);font-weight:800}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#ff7847}
.continue-desktop-fact+.continue-desktop-fact:before{width:3px;height:24px;background:#ff7847;transform:translateY(-50%) skew(-16deg);box-shadow:5px 0 #58f0e875}
`);
      case 646570: // Slay the Spire — a relic orb in an etched golden spire.
        return theme('#e8c26b','17,17,27',`
.continue-desktop-logo-text{font:700 clamp(24px,2.6cqw,33px)/1.12 ${serif};color:var(--cd-accent);text-shadow:0 2px #61341a}
.continue-desktop-where:before{left:3px;width:7px;background:linear-gradient(var(--cd-accent),#fff2be 50%,#98612a);clip-path:polygon(50% 0,100% 53%,50% 100%,0 53%)}
.continue-desktop-where:after{width:13px;height:13px;border-radius:50%;border:2px solid var(--cd-accent);background:radial-gradient(circle at 32% 28%,#e6faff,#6bb6f5 30%,#27336c 78%);box-shadow:0 0 0 1px #2c160e}
.continue-desktop-title{font:700 clamp(26px,2.8cqw,37px)/1.14 "Palatino Linotype",${serif};color:#ffebbb;letter-spacing:.02em;text-shadow:0 1px #865029,0 3px #241310}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${serif};letter-spacing:.16em;color:var(--cd-accent)}
.continue-desktop-subtitle,.continue-desktop-fact-value,.continue-desktop-ic{font-family:${serif}}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#6bb6f5}
.continue-desktop-fact+.continue-desktop-fact:before{height:20px;background:#e8c26bad;box-shadow:3px 0 #e8c26b66}
`);
      case 731490: // Crash Bandicoot N. Sane Trilogy — Wumpa fruit and layered arcade lettering.
        return theme('#ff9636','12,23,24',`
.continue-desktop-logo-text{font:900 clamp(24px,2.7cqw,33px)/1.1 "Arial Black",sans-serif;color:var(--cd-accent);letter-spacing:-.035em;text-transform:uppercase;text-shadow:0 2px #933014,0 4px #240f15}
.continue-desktop-where:before{left:6px;width:3px;background:linear-gradient(transparent,#ffe066 20%,var(--cd-accent) 80%,transparent);transform:skew(-3deg)}
.continue-desktop-where:after{left:8px;width:15px;height:17px;border-radius:45% 55% 50% 50% / 36% 36% 64% 64%;background:radial-gradient(circle at 34% 30%,#ffe066 15%,var(--cd-accent) 48%,#d53c18 80%);box-shadow:4px -9px 0 -4px #96d15a,0 2px #5c2311}
.continue-desktop-title{font:900 clamp(26px,2.9cqw,38px)/1.12 "Arial Black","Segoe UI Black",sans-serif;text-transform:uppercase;letter-spacing:-.025em;color:#ffe066;text-shadow:0 2px #a73a13,0 4px #321424,0 5px 8px #000}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:"Trebuchet MS",sans-serif;font-weight:900;color:var(--cd-accent);letter-spacing:.12em}
.continue-desktop-subtitle{font-family:"Trebuchet MS",sans-serif;font-weight:700;color:#fff4d6}
.continue-desktop-fact-value,.continue-desktop-ic{font-family:"Arial Black",sans-serif}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#ffe066}
`, 'linear-gradient(105deg,#04191566 0 700px,transparent 1020px)');
      case 860510: // Little Nightmares II — a flickering signal frozen on a cold CRT.
        return theme('#86b4c8','6,16,26',`
.continue-desktop-logo-text{font:600 clamp(25px,2.8cqw,34px)/1.08 "Bahnschrift Condensed",${sans};letter-spacing:.1em;text-transform:uppercase;color:#d6e5ea}
.continue-desktop-where:before{left:4px;width:5px;background:repeating-linear-gradient(var(--cd-accent) 0 1px,transparent 1px 4px,#86b4c878 4px 6px,transparent 6px 8px)}
.continue-desktop-where:after{left:7px;width:14px;height:11px;border:1px solid #d6c4a0;border-radius:25%;background:linear-gradient(#0b1823 40%,#bfe8ff 48% 52%,#0b1823 60%);box-shadow:0 0 8px #86b4c86b}
.continue-desktop-title{font:500 clamp(28px,3.2cqw,40px)/1.06 "Bahnschrift Condensed","Arial Narrow",${sans};letter-spacing:.08em;text-transform:uppercase;color:#e1f2fa;text-shadow:1px 0 #507d92,-1px 0 #091721,0 0 9px #86b4c848}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${mono};color:#d6c4a0;letter-spacing:.15em}
.continue-desktop-subtitle{color:#ccdae5}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:var(--cd-accent)}
`, 'repeating-linear-gradient(#020b1461 0 1px,transparent 1px 4px)');
      case 1313140: // Cult of the Lamb — the eye of the Red Crown in a ritual diamond.
        return theme('#e63946','23,10,18',`
.continue-desktop-logo-text{font:900 clamp(25px,2.6cqw,33px)/1.1 Georgia,serif;color:#f2e5cf;text-shadow:0 2px #a51d32}
.continue-desktop-where:before{left:6px;width:2px;background:var(--cd-accent);clip-path:polygon(50% 0,100% 22%,100% 78%,50% 100%,0 78%,0 22%)}
.continue-desktop-where:after{left:7px;width:14px;height:14px;background:radial-gradient(ellipse 2px 4px,#200914 85%,transparent),radial-gradient(ellipse 5px 3px,#f2e5cf 90%,var(--cd-accent));box-shadow:0 0 0 2px #190a11;clip-path:polygon(50% 0,100% 50%,50% 100%,0 50%)}
.continue-desktop-title{font:700 clamp(26px,2.75cqw,37px)/1.14 Georgia,${serif};letter-spacing:.025em;color:#f2e5cf;text-transform:uppercase;text-shadow:0 2px #7b162c,0 4px #15080c}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${serif};font-weight:700;color:#ffb8b1;letter-spacing:.19em}
.continue-desktop-subtitle,.continue-desktop-fact-value,.continue-desktop-ic{font-family:Georgia,serif;color:#f2e5cf}
.continue-desktop-fact+.continue-desktop-fact:before{width:7px;height:7px;transform:translate(-3px,-50%) rotate(45deg);background:var(--cd-accent)}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#ffbc8e}
`);
      case 1426210: // It Takes Two — two threads stitched through a storybook page.
        return theme('#edb969','22,18,25',`
.continue-desktop-logo-text{font:700 clamp(25px,2.8cqw,33px)/1.12 "Trebuchet MS",sans-serif;color:#fff2dd;text-shadow:-1px 1px #277498,1px 2px #aa433b}
.continue-desktop-where:before{left:4px;width:2px;border-radius:2px;background:repeating-linear-gradient(#7ac8f5 0 7px,transparent 7px 11px);box-shadow:5px 0 #ff907e}
.continue-desktop-where:after{left:5px;width:10px;height:10px;top:43%;border-radius:50%;background:#7ac8f5;box-shadow:5px 10px #ff907e}
.continue-desktop-title{font:700 clamp(26px,2.8cqw,37px)/1.13 "Trebuchet MS","Segoe UI",sans-serif;color:#fff5dd;letter-spacing:-.015em}
.continue-desktop-subtitle{font-family:Georgia,serif;font-style:italic;color:#ffe0bc}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:"Trebuchet MS",sans-serif;color:var(--cd-accent)}
.continue-desktop-fact+.continue-desktop-fact:before{width:6px;height:6px;background:#7ac8f5;border-radius:50%;box-shadow:0 8px #ff907e;transform:translate(-3px,-7px)}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#7ac8f5}
`, 'linear-gradient(105deg,#24182238 0 700px,transparent 1020px)');
      case 1659420: // UNCHARTED: Legacy of Thieves Collection — a brass compass on a chart line.
        return theme('#e2b96c','10,20,23',`
.continue-desktop-logo-text{font:700 clamp(24px,2.6cqw,33px)/1.12 Georgia,serif;color:#ffedcb;letter-spacing:.035em;text-transform:uppercase}
.continue-desktop-where:before{left:7px;background:repeating-linear-gradient(#e2b96cb3 0 10px,transparent 10px 13px)}
.continue-desktop-where:after{left:8px;width:16px;height:26px;background:linear-gradient(90deg,#fff0bc 50%,var(--cd-accent) 50%);clip-path:polygon(50% 0,65% 40%,100% 50%,65% 60%,50% 100%,35% 60%,0 50%,35% 40%);transform:rotate(18deg)}
.continue-desktop-title{font:400 clamp(26px,2.9cqw,38px)/1.13 Georgia,serif;letter-spacing:.03em;color:#fff1d4;text-shadow:0 1px #725231,0 3px 7px #000}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${serif};color:var(--cd-accent);letter-spacing:.2em}
.continue-desktop-subtitle{font-family:${serif};font-style:italic;color:#cfe7e2}
.continue-desktop-fact-value,.continue-desktop-ic{font-family:${serif};color:#fff2d6}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#7ec4cc}
.continue-desktop-fact+.continue-desktop-fact:before{height:25px;background:repeating-linear-gradient(#7ec4cc 0 4px,transparent 4px 7px)}
`, 'linear-gradient(105deg,#0d191f38 0 700px,transparent 1020px)');
      case 1809540: // Nine Sols — a cinnabar stamp interrupts a jade brushstroke.
        return theme('#5de0b8','8,21,23',`
.continue-desktop-logo-text{font:600 clamp(24px,2.7cqw,34px)/1.1 "Yu Mincho",${serif};color:var(--cd-accent);letter-spacing:.13em}
.continue-desktop-where:before{left:4px;width:5px;background:linear-gradient(#efffeb,var(--cd-accent) 42%,#288c78);clip-path:polygon(75% 0,100% 21%,55% 73%,65% 96%,20% 100%,0 75%,42% 28%)}
.continue-desktop-where:after{left:7px;top:62%;width:14px;height:14px;border:2px solid #e8524a;background:linear-gradient(90deg,#e8524a 30%,#601e20 30% 45%,#e8524a 45%);box-shadow:inset 0 0 0 1px #601e20,0 0 0 2px #0b1c1e}
.continue-desktop-title{font-family:"Yu Mincho","Hiragino Mincho ProN",${serif};letter-spacing:.075em;color:#f3ffeb}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${sans};color:var(--cd-accent);letter-spacing:.2em}
.continue-desktop-subtitle{font-family:${serif};color:#c5e9dd}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:var(--cd-accent)}
.continue-desktop-fact+.continue-desktop-fact:before{width:5px;height:5px;background:#e8524a;box-shadow:0 8px #5de0b897,0 -8px #5de0b897}
`, 'radial-gradient(ellipse at 8% 0,#1c79552b,transparent 54%)');
      case 2172010: // Until Dawn — an hourglass with butterfly wings in glacial light.
        return theme('#9cd8f5','7,13,25',`
.continue-desktop-logo-text{font:400 clamp(24px,2.7cqw,33px)/1.12 "Times New Roman",serif;text-transform:uppercase;color:#edf7ff;letter-spacing:.16em}
.continue-desktop-where:before{left:7px;background:linear-gradient(transparent,var(--cd-accent) 30%,#e8c574 50%,var(--cd-accent) 70%,transparent)}
.continue-desktop-where:after{left:8px;width:16px;height:22px;background:linear-gradient(#e8c574 0 10%,var(--cd-accent) 10% 42%,#e8c574 58%);clip-path:polygon(0 0,100% 0,77% 30%,56% 50%,85% 64%,100% 100%,0 100%,15% 64%,44% 50%,23% 30%)}
.continue-desktop-title{font:400 clamp(27px,3cqw,39px)/1.1 "Times New Roman",${serif};letter-spacing:.08em;text-transform:uppercase;color:#eff9ff;text-shadow:0 0 11px #9cd8f547,0 2px 8px #050912}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${serif};color:var(--cd-accent);letter-spacing:.22em}
.continue-desktop-subtitle{font-family:Georgia,serif;color:#d5e7f7}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#e8c574}
.continue-desktop-fact+.continue-desktop-fact:before{width:12px;height:11px;background:#e8c574;transform:translate(-5px,-50%);clip-path:polygon(0 0,50% 36%,100% 0,85% 56%,96% 100%,50% 73%,4% 100%,15% 56%)}
`, 'radial-gradient(ellipse at 28% 2%,#5086ad22,transparent 56%)');
      case 2592160: // Dispatch — SDN console readout with an amber priority beacon.
        return theme('#6ec6ff','7,17,38',`
.continue-desktop-logo-text{font:italic 900 clamp(25px,2.8cqw,34px)/1.1 "Segoe UI Black",${sans};color:#f2faff;letter-spacing:-.025em;text-transform:uppercase;text-shadow:0 3px #1556a1}
.continue-desktop-where:before{left:5px;width:3px;background:linear-gradient(#ffb84d 16px,transparent 16px 21px,var(--cd-accent) 21px)}
.continue-desktop-where:after{top:8px;width:13px;height:13px;border-radius:50%;background:#ffb84d;border:2px solid #101a35;box-shadow:0 0 0 1px #ffb84d}
.continue-desktop-kicker,.continue-desktop-fact-label,.continue-desktop-fact-value,.continue-desktop-ic{font-family:${mono};letter-spacing:.08em;color:var(--cd-accent)}
.continue-desktop-kicker,.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#ffb84d}
.continue-desktop-title{font:900 clamp(27px,3cqw,39px)/1.08 "Segoe UI Black","Arial Black",sans-serif;text-transform:uppercase;letter-spacing:-.03em;color:#f5faff;text-shadow:0 2px #164e97,0 4px #06122b}
.continue-desktop-fact-value,.continue-desktop-ic{letter-spacing:.015em;color:#f4faff}
.continue-desktop-rail:before{content:"";position:absolute;inset:-3px 0 auto;height:2px;background:linear-gradient(90deg,#ffb84d 24px,transparent 24px 28px,#ffb84d 28px 34px,transparent 34px 38px,#6ec6ff99 38px,transparent min(100%,760px))}
`);
      case 4358690: // Graveyard Keeper 2 — a lantern suspended from a mossy post.
        return theme('#e5cfa0','13,21,21',`
.continue-desktop-logo-text{font:700 clamp(24px,2.7cqw,33px)/1.12 "Palatino Linotype",${serif};color:var(--cd-accent);text-shadow:0 2px #654326}
.continue-desktop-where:before{left:6px;width:2px;background:linear-gradient(#7ec9a8 33%,#e5cfa0 48%,#7ec9a8 62%,transparent)}
.continue-desktop-where:after{left:7px;top:42%;width:14px;height:21px;background:radial-gradient(ellipse,#fff1bd 15%,#f1b35a 39%,#81532e 46%,#e5cfa0 70%);clip-path:polygon(50% 0,100% 26%,85% 32%,76% 83%,93% 94%,93% 100%,7% 100%,7% 94%,24% 83%,15% 32%,0 26%)}
.continue-desktop-title{font:700 clamp(26px,2.8cqw,37px)/1.13 "Palatino Linotype",${serif};color:#f8e8bf;letter-spacing:.02em;text-shadow:0 2px #503019,0 0 12px #efab4838}
.continue-desktop-subtitle{font-family:Georgia,serif;font-style:italic;color:#dedcc3}
.continue-desktop-kicker,.continue-desktop-fact-label{font-family:${serif};letter-spacing:.15em;color:var(--cd-accent)}
.continue-desktop-fact-value,.continue-desktop-ic{font-family:${serif}}
.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#7ec9a8}
.continue-desktop-fact+.continue-desktop-fact:before{height:8px;width:6px;background:#7ec9a8;border-radius:100% 0;box-shadow:3px -6px #7ec9a866}
`, 'radial-gradient(ellipse 380px 160px at 0 48%,#a86a2921,transparent)');
      default: return '';
    }
  }

  function applyPalette() {
    if (!view) return;
    const hue = heroHue();
    let accent = [126,192,255], bg = [15,21,29];
    if (hue) {
      const h = Math.round(hue.h), bgSat = hue.mono ? 0.15 : Math.min(0.30, Math.max(0.18, hue.s * 0.44));
      const accSat = hue.mono ? 0.36 : Math.min(0.78, Math.max(0.48, hue.s * 0.92)), accLit = hue.mono ? 0.66 : (h >= 46 && h <= 155 ? 0.60 : 0.64);
      accent = hslToRgb(h,accSat,accLit); bg = hslToRgb(h,bgSat,0.068);
    }
    const text = `.continue-desktop-hero,.continue-desktop-playbar{--cd-accent:rgb(${accent});--cd-accent-rgb:${accent};--cd-bg-rgb:${bg}}`;
    if (view.palette.textContent !== text) view.palette.textContent = text;
  }
  function rescueLogo(img) {
    // The same rule as on the card of the big screen.
    if (!img?.naturalWidth || view?.ownLogo !== img) return;
    guard(() => {
      const canvas = doc.createElement('canvas'), w = canvas.width = 96, h = canvas.height = Math.max(1, Math.round(w * img.naturalHeight / img.naturalWidth));
      const ctx = canvas.getContext('2d',{willReadFrequently:true}); ctx.imageSmoothingQuality = 'high'; ctx.drawImage(img,0,0,w,h);
      const look = logoLook(ctx.getImageData(0,0,w,h).data,w,h);
      img.classList.toggle('is-dark-invert',look === 'invert');
      img.classList.toggle('is-dark-halo',look === 'halo');
    });
  }
  function trimLogo(img) {
    // Steam logo.png files often carry wide transparent margins (SH2: text in a 640x360 box); crop them with
    // object-view-box so the max-height applies to the visible logo, not to empty space.
    if (!img?.naturalWidth || view?.ownLogo !== img) return;
    guard(() => {
      const nw = img.naturalWidth, nh = img.naturalHeight, scale = Math.min(1, 256 / Math.max(nw, nh));
      const w = Math.max(1, Math.round(nw * scale)), h = Math.max(1, Math.round(nh * scale));
      const canvas = doc.createElement('canvas'); canvas.width = w; canvas.height = h;
      const ctx = canvas.getContext('2d',{willReadFrequently:true}); ctx.drawImage(img,0,0,w,h);
      const px = ctx.getImageData(0,0,w,h).data;
      let top = h, bottom = -1, left = w, right = -1;
      for (let y = 0; y < h; ++y) for (let x = 0; x < w; ++x) {
        if (px[(y * w + x) * 4 + 3] < 24) continue;
        if (y < top) top = y; if (y > bottom) bottom = y; if (x < left) left = x; if (x > right) right = x;
      }
      if (bottom < 0) return;
      const pad = 1, inset = [Math.max(0, top - pad), Math.max(0, w - 1 - right - pad), Math.max(0, h - 1 - bottom - pad), Math.max(0, left - pad)];
      if ((inset[0] + inset[2]) / h < 0.08 && (inset[1] + inset[3]) / w < 0.08) return;
      img.style.objectViewBox = `inset(${inset.map(v => Math.floor(v / scale) + 'px').join(' ')})`;
      img.dataset.trimmed = '1';
    });
  }
  function css() {
    const H = name => sel(header[name]), P = name => sel(play[name]);
    const hero = '.continue-desktop-hero', bar = `.continue-desktop-playbar:not(${P('StickyHeader')})`;
    return `
${hero}{--cd-hero-h:clamp(325px,29vh,405px);height:var(--cd-hero-h)!important;min-height:var(--cd-hero-h)!important;max-height:var(--cd-hero-h)!important;overflow:hidden!important;position:relative!important;isolation:isolate;background:rgb(var(--cd-bg-rgb))!important}
@media(min-width:2850px){${hero}{--cd-hero-h:clamp(355px,31vh,430px)}}
${hero} ${H('HeaderBackgroundImage')}{position:absolute!important;inset:0!important;width:100%!important;height:100%!important;min-width:0!important;max-width:100%!important;min-height:100%!important;max-height:none!important;transform:none!important;mask-image:none!important;-webkit-mask-image:none!important}
${hero} ${H('ImgBlur')},${hero} ${H('ImgBlurBackdrop')}{display:none!important}
${hero} ${H('ImgContainer')},${hero} ${H('HeaderBackgroundImage')} > div{width:100%!important;max-width:100%!important;min-width:0!important;height:100%!important;min-height:100%!important;max-height:none!important;left:0!important;right:0!important;top:0!important;bottom:0!important;transform:none!important;mask-image:none!important;-webkit-mask-image:none!important}
${hero} ${H('HeaderBackgroundImage')} img{width:100%!important;max-width:100%!important;min-width:0!important;height:100%!important;min-height:100%!important;max-height:none!important;left:0!important;right:0!important;top:0!important;transform:none!important;object-fit:cover!important;object-position:center 19%!important;filter:none!important;mask-image:none!important;-webkit-mask-image:none!important}
${hero} ${H('BoxSizerContainer')},${hero} ${H('TitleSection')}{z-index:4!important}
.continue-desktop-own-logo ${H('BoxSizer')},.continue-desktop-own-logo ${H('TitleImageContainer')}{opacity:0!important;pointer-events:none!important}
.continue-desktop-shade{position:absolute;inset:0;z-index:2;pointer-events:none;background:linear-gradient(90deg,rgba(var(--cd-bg-rgb),.88) 0%,rgba(var(--cd-bg-rgb),.60) 29%,rgba(var(--cd-bg-rgb),.10) 54%,rgba(var(--cd-bg-rgb),.18) 100%),linear-gradient(180deg,rgba(var(--cd-bg-rgb),.10) 0%,rgba(var(--cd-bg-rgb),.03) 40%,rgba(var(--cd-bg-rgb),.70) 76%,rgba(var(--cd-bg-rgb),.99) 100%)}
.continue-motion-only{position:relative;isolation:isolate;overflow:hidden}
.continue-motion-only ${H('TitleSection')},.continue-motion-only ${H('BoxSizerContainer')}{z-index:4!important}
.continue-motion-only .continue-desktop-video{filter:brightness(.77)}
.continue-desktop-video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center 19%;z-index:1;opacity:0;transition:opacity .65s;pointer-events:none}
.continue-desktop-video.is-playing{opacity:1}
.continue-desktop-overlay{position:absolute;left:32px;right:32px;bottom:16px;z-index:5;container-type:inline-size;max-height:calc(100% - 30px);display:flex;flex-direction:column;align-items:flex-start;gap:11px;pointer-events:none;user-select:none;color:#eef3f9}
.continue-desktop-logo{display:block;max-height:clamp(64px,8.2vh,102px);width:auto;height:auto;object-fit:contain;object-position:left bottom;filter:drop-shadow(0 5px 20px rgba(0,0,0,.78))}
.continue-desktop-logo.is-dark-invert{filter:invert(1) hue-rotate(180deg) drop-shadow(0 4px 18px rgba(0,0,0,.88))}
.continue-desktop-logo.is-dark-halo{filter:drop-shadow(0 0 .5px rgba(255,255,255,.95)) drop-shadow(0 0 .5px rgba(255,255,255,.95)) drop-shadow(0 0 8px rgba(255,255,255,.4))}
.continue-desktop-logo-text{font-size:clamp(28px,2.8vw,44px);font-weight:800;line-height:1.06;color:#f4f7fb;text-shadow:0 3px 16px rgba(0,0,0,.82)}
.continue-desktop-where{position:relative;padding-left:16px;display:flex;flex-direction:column;gap:2px;flex:none;max-width:min(680px,85%,var(--cd-room,100%));box-sizing:border-box;pointer-events:auto}
.continue-desktop-where::before{content:"";position:absolute;left:0;top:2px;bottom:2px;width:3px;border-radius:2px;background:var(--cd-accent);box-shadow:0 0 12px var(--cd-accent)}
.continue-desktop-kicker{font-size:11.5px;font-weight:700;letter-spacing:.19em;text-transform:uppercase;color:color-mix(in srgb,var(--cd-accent) 63%,white);text-shadow:0 1px 10px rgba(0,0,0,.92)}
.continue-desktop-title{font-family:Georgia,"Times New Roman",serif;font-size:clamp(26px,2.3vw,37px);font-weight:600;line-height:1.1;color:#f7fafe;text-shadow:0 2px 16px rgba(0,0,0,.92);overflow-wrap:anywhere}
.continue-desktop-subtitle{font-family:Georgia,"Times New Roman",serif;font-style:italic;font-size:clamp(15px,1.2vw,19.5px);line-height:1.22;color:rgba(228,236,246,.9);text-shadow:0 1px 10px rgba(0,0,0,.9)}
.continue-desktop-detail,.continue-desktop-empty{font-size:14px;max-width:min(720px,100%);white-space:pre-wrap;text-shadow:0 1px 8px rgba(0,0,0,.9)}
.continue-desktop-logo,.continue-desktop-logo-text{flex-shrink:1;min-height:0;max-width:min(440px,65%,var(--cd-room,100%))}
.continue-desktop-logo-text,.continue-desktop-title,.continue-desktop-subtitle,.continue-desktop-detail,.continue-desktop-empty{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.continue-desktop-logo-text,.continue-desktop-detail{-webkit-line-clamp:1}
/* The clipped box ends at the line, not at the letters: leave room for g, y and p. */
.continue-desktop-logo-text{padding-bottom:.12em}.continue-desktop-title{padding-bottom:.05em}
.continue-desktop-kicker{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.continue-desktop-hint{position:absolute;bottom:calc(100% + 5px);z-index:1;max-width:100%;padding:6px 11px;border:1px solid rgba(var(--cd-accent-rgb),.52);background:rgb(var(--cd-bg-rgb));color:#fff;font-size:14px;font-weight:600;line-height:1.35;border-radius:4px;box-shadow:0 3px 12px #0008;overflow-wrap:anywhere;box-sizing:border-box}
.continue-desktop-ic[aria-label]{cursor:help;border-radius:3px}
.continue-desktop-ic[aria-label]:is(:hover,:focus-visible){background:rgba(var(--cd-accent-rgb),.18);outline:1px solid var(--cd-accent);outline-offset:2px;opacity:1}
.continue-desktop-rail{position:relative;display:flex;align-items:center;width:100%;min-width:0;flex:none;pointer-events:none}
.continue-desktop-facts{display:flex;align-items:center;gap:30px;min-width:0;overflow-x:auto;overscroll-behavior-x:contain;scrollbar-width:none;padding:5px 0;pointer-events:auto;scroll-behavior:smooth}
.continue-desktop-facts::-webkit-scrollbar{display:none}
.continue-desktop-rail[data-right="true"] .continue-desktop-facts{mask-image:linear-gradient(90deg,#000 calc(100% - 22px),transparent)}
.continue-desktop-rail[data-left="true"] .continue-desktop-facts{mask-image:linear-gradient(90deg,transparent,#000 20px)}
.continue-desktop-rail[data-left="true"][data-right="true"] .continue-desktop-facts{mask-image:linear-gradient(90deg,transparent,#000 20px,#000 calc(100% - 22px),transparent)}
.continue-desktop-paging:not([hidden]){display:flex;flex:none;gap:4px;margin-left:10px;pointer-events:auto}
.continue-desktop-paging[hidden]{display:none}
.continue-desktop-paging button{display:grid;place-items:center;width:30px;height:34px;padding:0;border:1px solid rgba(255,255,255,.18);border-radius:5px;color:#f2f7fb;background:rgba(15,22,31,.72);font:24px/1 Arial;cursor:pointer}
.continue-desktop-paging button:disabled{opacity:.36;cursor:default}
.continue-desktop-paging button:enabled:hover{background:var(--cd-accent);color:#10161b}
.continue-desktop-paging button:focus-visible,.continue-desktop-facts:focus-visible{outline:2px solid var(--cd-accent);outline-offset:2px}
.continue-desktop-foot{position:relative;flex:none;width:100%;min-width:0}
.continue-desktop-shot{display:none;position:absolute;right:-12px;bottom:calc(100% + 11px);height:calc(var(--cd-hero-h)*.42);aspect-ratio:16/9;margin:0;border-radius:6px;overflow:hidden;background:rgba(var(--cd-bg-rgb),.6);box-shadow:0 8px 26px rgba(0,0,0,.62),0 0 0 1px rgba(255,255,255,.17)}
.continue-desktop-shot img{display:block;width:100%;height:100%;object-fit:cover}
.continue-desktop-shot figcaption{position:absolute;inset:auto 0 0;display:flex;align-items:center;gap:6px;padding:16px 10px 6px;background:linear-gradient(180deg,transparent,rgba(6,8,12,.86));font-size:10.5px;font-weight:600;letter-spacing:.09em;line-height:1.2;text-transform:uppercase;color:#d5dee9}
.continue-desktop-shot figcaption svg{width:13px;height:13px;flex:none;color:var(--cd-accent)}
@container (min-width:761px){
  .continue-desktop-shot{display:block}
  .continue-desktop-overlay:has(.continue-desktop-shot:not([data-cb-hidden]))>*{--cd-room:calc(100% - var(--cd-hero-h)*.75 - 24px)}
}
.continue-desktop-fact{position:relative;display:inline-flex;flex:none;align-items:center;gap:11px;color:#eef3f9}
.continue-desktop-fact-value,.continue-desktop-fact-label{max-width:min(440px,64cqw);overflow:hidden;text-overflow:ellipsis}
@container (max-width:760px){
  .continue-desktop-logo{max-height:62px}
  .continue-desktop-title{font-size:25px}
  .continue-desktop-subtitle{font-size:16px}
  .continue-desktop-where{max-width:100%}
  .continue-desktop-facts{gap:24px}
  .continue-desktop-facts .continue-desktop-fact{gap:7px}
  .continue-desktop-facts .continue-desktop-fact+.continue-desktop-fact::before{left:-12px}
  .continue-desktop-facts .continue-desktop-fact-value{font-size:16px}
  .continue-desktop-facts .continue-desktop-fact-label{font-size:10.5px;letter-spacing:.08em}
  .continue-desktop-facts .continue-desktop-fact-img{height:38px}
  .continue-desktop-facts .continue-desktop-fact-svg{width:32px;height:32px}
}
@media(prefers-reduced-motion:reduce){.continue-desktop-facts{scroll-behavior:auto}}
.continue-desktop-fact+.continue-desktop-fact::before{content:"";position:absolute;left:-15px;top:50%;width:1px;height:38px;transform:translateY(-50%);background:linear-gradient(to bottom,transparent,rgba(214,224,234,.42),transparent)}
.continue-desktop-fact-svg{width:clamp(32px,2.7cqw,46px);height:clamp(32px,2.7cqw,46px);color:rgba(226,235,246,.92);flex:none;filter:drop-shadow(0 2px 6px rgba(0,0,0,.75))}
.continue-desktop-fact-img{width:auto;height:clamp(40px,3.2cqw,54px);max-width:128px;object-fit:contain;flex:none;filter:drop-shadow(0 2px 8px rgba(0,0,0,.82))}
.continue-desktop-fact-label{font-size:11.5px;font-weight:600;letter-spacing:.13em;text-transform:uppercase;color:rgba(208,220,234,.84);line-height:1.2;white-space:nowrap}
.continue-desktop-fact-value{font-size:19px;font-weight:700;color:#fff;line-height:1.2;font-variant-numeric:tabular-nums;white-space:nowrap;text-shadow:0 1px 10px rgba(0,0,0,.78)}
.continue-desktop-ic-row{display:flex;white-space:nowrap;align-items:center;gap:17px;margin-top:2px}
.continue-desktop-ic{display:inline-flex;align-items:center;gap:7px;font-size:clamp(17px,1.45cqw,21px);font-weight:700;color:#f4f8fd;font-variant-numeric:tabular-nums;text-shadow:0 1px 8px rgba(0,0,0,.82)}
.continue-desktop-ic-img,.continue-desktop-ic-svg{width:clamp(40px,3cqw,52px);height:clamp(40px,3cqw,52px);object-fit:contain;filter:drop-shadow(0 2px 6px rgba(0,0,0,.8))}
.continue-desktop-ic.is-achievement{position:relative}
.continue-desktop-ic.is-achievement .continue-desktop-ic-img{width:clamp(36px,2.7cqw,46px);height:clamp(36px,2.7cqw,46px);border-radius:50%;object-fit:cover;box-shadow:0 0 0 1.5px rgba(201,168,118,.6)}
.continue-desktop-ic.is-locked .continue-desktop-ic-img{filter:grayscale(1) brightness(.75)}
.continue-desktop-ic.is-locked::after{content:"";position:absolute;right:-3px;bottom:-3px;width:16px;height:16px;border-radius:50%;background:#1d1e21 url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='%23e6d6b4'%3E%3Cpath d='M7 10V8a5 5 0 0 1 10 0v2h1a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1zm2 0h6V8a3 3 0 0 0-6 0z'/%3E%3C/svg%3E") center/9px no-repeat;box-shadow:0 0 0 1px rgba(201,168,118,.75)}
.continue-desktop-ic.is-zero{opacity:.5}.continue-desktop-ic.is-full,.continue-desktop-fact-value.is-full{color:#b4f5d6}
.continue-desktop-people{display:flex;white-space:nowrap;align-items:center;gap:8px;margin-top:2px}
.continue-desktop-person{display:inline-flex;align-items:center;gap:4px;font-size:12px;color:#e4ecf5}
.continue-desktop-person .continue-desktop-ic-img,.continue-desktop-person .continue-desktop-ic-svg{width:22px;height:22px;border-radius:50%;object-fit:cover}
.continue-desktop-person.is-dead,.continue-desktop-ic.is-dead{opacity:.44;text-decoration:line-through}
.continue-desktop-playbar{background-image:linear-gradient(90deg,rgba(var(--cd-accent-rgb),.11) 0%,rgba(var(--cd-accent-rgb),.03) 38%,transparent 72%)!important;border-top:1px solid rgba(var(--cd-accent-rgb),.16)!important}
${bar} ${P('GameStatsSection')}{display:flex!important;flex-direction:row!important;flex-wrap:nowrap!important;align-items:center!important;gap:20px!important;height:42px!important;min-height:42px!important;max-height:46px!important;overflow:visible!important}
${bar} ${P('GameStatsSection')} > :not(${P('PlayBarCloudStatusContainer')}){height:auto!important;min-height:0!important;max-height:42px!important;margin-top:0!important;margin-bottom:0!important;padding-top:0!important;padding-bottom:0!important;display:inline-flex!important;align-items:center!important;flex:0 0 auto!important;position:static!important;transform:none!important}
${bar} ${P('PlayBarCloudStatusContainer')}{display:grid!important;align-items:center!important;height:38px!important;max-height:42px!important;width:auto!important;padding:0!important;margin:0!important;flex:0 0 auto!important;overflow:hidden!important}
${bar} ${P('PlayBarCloudStatusContainer')} > *{grid-area:1/1!important;margin:0!important;padding:0!important;height:auto!important;align-self:center!important}
.continue-desktop-playbar${P('StickyHeader')} .continue-desktop-stats{display:none!important}
.continue-desktop-stats{display:inline-flex!important;align-items:center;gap:20px;flex:0 0 auto}
.continue-desktop-stat{display:inline-flex;align-items:center;gap:8px;padding:3px 8px 3px 18px;margin-right:-6px;border-left:1px solid rgba(255,255,255,.11);border-radius:0 6px 6px 0;height:36px;box-sizing:border-box;user-select:none;transition:background .14s ease,color .14s ease}
.continue-desktop-stat.is-clickable{cursor:pointer}
.continue-desktop-stat.is-clickable:hover{background:rgba(var(--cd-accent-rgb),.14)}
.continue-desktop-stat:focus-visible{outline:1px solid var(--cd-accent)}
.continue-desktop-stat-svg{width:18px;height:18px;color:rgba(182,198,218,.8);flex:none}
.continue-desktop-stat.is-clickable:hover .continue-desktop-stat-svg{color:var(--cd-accent)}
.continue-desktop-stat-col{display:flex;flex-direction:column;justify-content:center;line-height:1.18}
.continue-desktop-stat-lbl{font-size:10.5px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:#8b98a8;white-space:nowrap}
.continue-desktop-stat-val{font-size:13.5px;font-weight:600;color:#e6eef7;font-variant-numeric:tabular-nums;white-space:nowrap;margin-top:1px}
@media(max-width:1560px){${bar} ${P('GameStatsSection')}{gap:12px!important}.continue-desktop-stat{padding-left:12px;gap:6px}}
@media(prefers-reduced-motion:reduce){.continue-desktop-video{transition:none}}
`;
  }
  // Desktop-only preferences. Never persist play history, values, paths or save contents.
  // Independent of game artwork. Animate only a translucent highlight, never the Steam image.
  function softLight(doc, hero) {
    let stop = null;
    return {light:true,initial:false,set(on) {
      if (!on) { stop?.(); stop = null; return; }
      if (stop) return;
      const win = doc.defaultView, layer = doc.createElement('div');
      layer.className = 'continue-banner-light';
      layer.setAttribute('aria-hidden','true');
      layer.style.cssText = 'position:absolute;inset:0;pointer-events:none;z-index:1;overflow:hidden;mix-blend-mode:screen';
      const glow = doc.createElement('div');
      glow.style.cssText = 'position:absolute;inset:0;background:radial-gradient(ellipse 44% 85% at 66% 34%,rgba(var(--cd-accent-rgb,174,209,242),.17),transparent 92%)';
      layer.append(glow); hero.prepend(layer);
      const animation = glow.animate([{opacity:.18,transform:'translateX(-19%)'},{opacity:1,transform:'translateX(11%)'}],
        {duration:11000,direction:'alternate',easing:'ease-in-out',iterations:Infinity});
      let visible = false, focused = doc.hasFocus();
      const sync = () => {
        if (!layer.isConnected || !visible || !focused || doc.hidden) animation.pause();
        else animation.play();
      };
      const focus = () => { focused=true; sync(); }, blur = () => { focused=false; sync(); };
      const io = new win.IntersectionObserver(entries => { visible = entries.some(e=>e.isIntersecting); sync(); });
      io.observe(hero);
      win.addEventListener('focus',focus); win.addEventListener('blur',blur);
      doc.addEventListener('visibilitychange',sync);
      sync();
      stop = () => {
        io.disconnect(); win.removeEventListener('focus',focus); win.removeEventListener('blur',blur);
        doc.removeEventListener('visibilitychange',sync); animation.cancel(); layer.remove();
      };
    }};
  }
  function bannerControls(doc, hero, appid, language, fields, bar, refresh, motion) {
    const win = doc.defaultView;
    const [title,live,resetText,allText] = {
      en:['Customize the banner','Live background','Reset','All settings'],
      ru:['Настроить шапку','Живой фон','Сбросить','Все настройки'],
      uk:['Налаштувати шапку','Живе тло','Скинути','Усі налаштування'],
      de:['Banner anpassen','Animierter Hintergrund','Zurücksetzen','Alle Einstellungen'],
      es:['Personalizar la cabecera','Fondo animado','Restablecer','Todos los ajustes'],
      'pt-br':['Personalizar o cabeçalho','Fundo animado','Redefinir','Todas as configurações'],
      'zh-cn':['自定义横幅','动态背景','重置','全部设置']
    }[language] || ['Customize the banner','Live background','Reset','All settings'];
    const key = 'continue.desktop.banner.v1.' + appid;
    let prefs = {};
    try {
      const value = JSON.parse(win.localStorage.getItem(key));
      if (value && typeof value === 'object' && !Array.isArray(value)) prefs = value;
    } catch (_) {}
    const make = (tag, text) => {
      const node = doc.createElement(tag);
      if (text) node.textContent = text;
      return node;
    };
    const host = make('div'), button = make('button'), panel = make('div'), reset = make('button',resetText);
    const LINES = new Set(['place','objective','detail']), failed = make('small',t('card_layout_error'));
    failed.hidden = true; failed.setAttribute('role','alert');
    const foot = make('div'), everything = make('button',allText), pending = make('small',t('quick_saving'));
    pending.setAttribute('role','status'); pending.hidden = true;
    reset.textContent = t('quick_reset_view');
    const appearance = make('div'), savedControls = make('div');
    appearance.append(make('strong',t('quick_view_scope')));
    savedControls.append(make('strong',t('quick_saved_scope')));
    host.className = 'continue-banner-tools';
    const style = make('style',`
/* Keep Steam's collection badges clickable above the tools. The panel opens to the left. */
.continue-banner-tools{position:absolute;top:64px;bottom:14px;right:20px;z-index:12;display:flex;flex-direction:row-reverse;align-items:flex-start;gap:8px;max-width:calc(100% - 40px);color:#e4edf6;font:14px/1.35 "Segoe UI",sans-serif;pointer-events:none}
.continue-banner-tools>button,.continue-banner-tools>div{pointer-events:auto}
.continue-banner-tools button{font:inherit;border:0;color:inherit;cursor:pointer;border-radius:4px;background:#364759}
.continue-banner-tools>button{background:rgba(13,24,34,.76);display:grid;place-items:center;flex:none;width:36px;height:34px;box-shadow:inset 0 0 0 1px #cbe4ff36}
.continue-banner-tools button:hover,.continue-banner-tools button[aria-expanded=true]{background:#466682;color:white}
.continue-banner-tools :focus-visible{outline:2px solid #83caff;outline-offset:1px}
.continue-banner-tools>div{width:280px;min-width:0;max-height:100%;box-sizing:border-box;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:#52677b transparent;padding:9px;background:#18232ff7;border:1px solid #abc8df40;border-radius:6px;box-shadow:0 10px 35px #0007}
.continue-banner-tools strong{display:block;font-size:15px;padding:1px 8px 6px;border-bottom:1px solid #ffffff1c;margin-bottom:3px}
.continue-banner-tools label{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:3px 8px;border-radius:3px;cursor:pointer;overflow-wrap:anywhere}
.continue-banner-tools label:hover{background:#314356}
.continue-banner-tools select{font:inherit;color:inherit;background:#253442;border:1px solid #abc8df40;border-radius:3px;padding:3px;min-width:0;max-width:150px}
.continue-banner-tools small{display:block;padding:4px 8px;color:#b5c3d0}
.continue-banner-tools [role=alert]{color:#ffc9b8}
.continue-banner-tools input{margin:0;flex:none;width:17px;height:17px;accent-color:#75c4fa;cursor:pointer}
.continue-banner-foot{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.continue-banner-foot button{flex:1 1 auto;padding:4px 8px}
.continue-banner-tools [hidden],[data-cb-hidden]{display:none!important}
[data-cb-first]::before{display:none!important}`);
    foot.className = 'continue-banner-foot';
    button.type = reset.type = everything.type = 'button';
    button.title = title;
    button.setAttribute('aria-label',title);
    button.setAttribute('aria-expanded','false');
    const svg = doc.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');
    svg.setAttribute('width','21'); svg.setAttribute('height','21');
    svg.setAttribute('fill','none'); svg.setAttribute('stroke','currentColor');
    svg.setAttribute('stroke-width','1.8'); svg.setAttribute('stroke-linecap','round');
    const path = doc.createElementNS(svg.namespaceURI,'path');
    path.setAttribute('d','M3 7h4m5 0h9M3 17h9m5 0h4M12 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M17 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0');
    svg.append(path); button.append(svg);
    panel.hidden = true;
    panel.setAttribute('role','group');
    panel.setAttribute('aria-label',title);
    panel.append(make('strong',title),appearance,savedControls);
    const rows = [];
    const libKey = 'continue.desktop.libraryMotion.v1';
    const reduced = win.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
    let library = !!motion?.initial;
    try {
      const saved = win.localStorage.getItem(libKey);
      if (saved !== null) library = saved === '1';
    } catch (_) {}
    const [scope,light] = ({
      ru:['По умолчанию для библиотеки','Мягкая подсветка'],
      uk:['Типово для бібліотеки','М’яке підсвічування'],
      de:['Standard für die Bibliothek','Sanftes Licht'],
      es:['Por defecto en la biblioteca','Luz ambiental'],
      'pt-br':['Padrão da biblioteca','Luz ambiente'],
      'zh-cn':['库默认设置','柔和光效']
    })[language] || ['Library default','Soft lighting'];
    function add(id, label, initial, nodes, target = appearance) {
      const row = make('label',label), input = make('input');
      input.type = 'checkbox'; input.dataset.field = id;
      input.onchange = () => { prefs[id] = input.checked; update(true); };
      row.append(input); target.append(row);
      rows.push({id, input, initial, nodes});
    }
    let framing;
    // A scene keeps its own framing: day, sunset and night are different shots.
    const scene = pickScene(card?.media,card?.bg_mode), focusKey = scene ? 'focusY.' + scene.mode : 'focusY';
    const focusY = scene?.focus_y ?? ({2322010:13,2651280:25,1874000:15})[appid] ?? 40;
    const choices = motion ? sceneOptions(card?.media) : [];
    if (choices.length) {
      const row = make('label',live), select = make('select');
      select.setAttribute('aria-label',live); select.dataset.field = 'scene';
      for (const {data, label} of [{data:'auto',label:BG_LABELS.auto.label},...choices]) {
        const option = make('option',label); option.value = data; select.append(option);
      }
      select.value = choices.some(o => o.data === card.bg_mode) ? card.bg_mode : 'auto';
      select.onchange = async () => { if (!await setGameBackground(appid,select.value)) select.value = card?.bg_mode || 'auto'; };
      row.append(select); appearance.append(row,make('small',t('quick_scene_scope')));
    }
    if (motion) {
      add('live',motion.light ? light : live,false,[]);
      if (!motion.light) {
        const name = ({ru:'Кадр по вертикали',uk:'Кадр по вертикалі',de:'Bildausschnitt',es:'Encuadre vertical',
          'pt-br':'Enquadramento','zh-cn':'垂直位置'})[language] || 'Vertical position';
        const row = make('label',name);
        framing = make('input');
        framing.dataset.field = 'framing'; framing.type = 'range'; framing.min = '0'; framing.max = '100'; framing.step = '1';
        framing.setAttribute('aria-label',name);
        framing.style.cssText = 'width:96px;height:16px';
        framing.oninput = () => {
          prefs[focusKey] = Number(framing.value);
          const video = hero.querySelector('video[data-continue-motion]');
          if (video) video.style.objectPosition = 'center ' + framing.value + '%';
        };
        framing.onchange = () => update(true);
        row.append(framing); appearance.append(row);
      }
      add('library',scope,library,[]);
      appearance.append(make('small',t('quick_library_scope')));
      const global = rows[1].input;
      global.onchange = () => {
        library = global.checked;
        try { win.localStorage.setItem(libKey,library ? '1' : '0'); } catch (_) {}
        delete prefs.live;
        update(true);
      };
    }
    const saved = cardFieldRows(card);
    function change(action, id, value) {   // the banner is drawn again with the new card, this menu included
      changeCardFields(appid,action,id,value).catch(() => update(false));
    }
    function addSaved() {
      if (!saved.length) return;
      const row = make('label',t('card_details')), select = make('select');
      select.dataset.field = 'details'; select.setAttribute('aria-label',t('card_details'));
      for (const [level, name] of cardDetailChoices()) {
        const option = make('option',name); option.value = level; select.append(option);
      }
      select.value = card.card_details; select.onchange = () => change('details',null,select.value);
      row.title = t('card_details_desc'); row.append(select); savedControls.append(row,make('small',t('quick_preset_hint')));
      for (const {id, on, label} of saved) {
        add('fact.' + id,label,on,[],savedControls);
        const input = rows[rows.length - 1].input;
        input.onchange = () => change('toggle',id,input.checked);
      }
    }
    let listed = false;
    for (const [id, label, ...nodes] of fields) {
      if (!nodes[0]) continue;
      if (!listed && !LINES.has(id)) { listed = true; addSaved(); }
      add('show.' + id,label || id,!nodes[0].dataset.quiet,nodes.filter(Boolean));
    }
    if (!listed) addSaved();
    function update(save) {
      if (save) {
        try {
          if (Object.keys(prefs).length) win.localStorage.setItem(key,JSON.stringify(prefs));
          else win.localStorage.removeItem(key);
        } catch (_) {}
      }
      for (const {id, input, initial, nodes} of rows) {
        input.checked = id === 'library' ? library : typeof prefs[id] === 'boolean' ? prefs[id]
          : id === 'live' ? library && !reduced : initial;
        if (id === 'live') {
          motion.set(input.checked);
          if (framing) {
            framing.parentNode.hidden = !input.checked;
            framing.value = String(Number.isFinite(prefs[focusKey]) ? prefs[focusKey] : focusY);
            const video = hero.querySelector('video[data-continue-motion]');
            if (video) video.style.objectPosition = 'center ' + framing.value + '%';
          }
        }
        for (const node of nodes) node.toggleAttribute('data-cb-hidden',!input.checked);
      }
      if (bar) {
        const items = [...bar.querySelectorAll('.continue-desktop-fact')];
        const first = items.find(item => !item.hasAttribute('data-cb-hidden'));
        for (const node of items) node.toggleAttribute('data-cb-first',node === first);
        bar.toggleAttribute('data-cb-hidden',!first);
      }
      const where = hero.querySelector('.continue-desktop-where');
      if (where) where.toggleAttribute('data-cb-hidden',[...where.children].every(n => n.hasAttribute('data-cb-hidden')));
      refresh();
    }
    function open(value) {
      panel.hidden = !value;
      button.setAttribute('aria-expanded',String(value));
      if (value) [...panel.querySelectorAll('select:not(:disabled), input:not(:disabled), button:not(:disabled)')].find(n => n.getClientRects().length)?.focus({preventScroll:true});
    }
    const outside = e => { if (!panel.hidden && !host.contains(e.target)) open(false); };
    const escape = e => {
      if (e.key !== 'Escape' || panel.hidden) return;
      e.stopPropagation(); e.preventDefault(); open(false); button.focus({preventScroll:true});
    };
    button.onclick = () => open(panel.hidden);
    reset.dataset.field = 'reset-view';
    reset.onclick = () => { prefs = {}; update(true); };
    if (saved.length) {
      const resetFields = make('button',t('quick_reset_fields')); resetFields.type = 'button'; resetFields.dataset.field = 'reset-fields';
      resetFields.onclick = () => change('details',null,null); savedControls.append(resetFields);
    } else savedControls.hidden = true;
    everything.onclick = () => { open(false); openPcSettings('card',appid,target); };
    host.addEventListener('click',e => e.stopPropagation());
    doc.addEventListener('pointerdown',outside,true);
    doc.addEventListener('keydown',escape,true);
    const feedback = id => {
      if (String(id) !== String(appid)) return;
      const state = cardFieldFeedback.get(String(appid));
      pending.hidden = !state?.pending; failed.hidden = !state?.error;
    };
    cardFieldFeedbackListeners.add(feedback); feedback(appid);
    foot.append(reset,everything); panel.append(pending,failed,foot); host.append(style,button,panel); hero.append(host);
    update(false);
    if (menu) {   // the banner was drawn again under an open menu: the player stays on the same row
      const {scroll, field} = menu;
      open(true); panel.scrollTop = scroll;
      panel.querySelector(`[data-field="${field}"]`)?.focus({preventScroll:true});
    }
    return () => {
      menu = panel.hidden ? null : {scroll:panel.scrollTop,field:win.CSS.escape(doc.activeElement?.dataset?.field || '')};
      cardFieldFeedbackListeners.delete(feedback);
      doc.removeEventListener('pointerdown',outside,true);
      doc.removeEventListener('keydown',escape,true);
      host.remove();
    };
  }
  function render() {
    if (!target?.BrowserWindow) return;
    if (!doc || !settings || settings.desktop_page === false || !appid || !card || card.sfw_pending || card.sfw_suppressed || sfwSuppressed(appid,card,settings)) { clearView(); return; }
    const hero = query(doc,header.TopCapsule), logoHost = query(hero,header.TitleImageContainer);
    if (!hero) { clearView(); warn('anchors-unavailable'); return; }
    const display = card.display || {}, block = card.block || {}, state = emptyState(card);
    const resume = display.story !== false && card.layout_sections?.place !== false && !state && !!String(block.title || '').trim();
    const app = guard(()=>window.appStore?.GetAppOverviewByAppID?.(appid),null), absent = !!app && !isInstalledGame(app);
    // "Open the game and save once" makes sense only for an installed game.
    const facts = factsFor(card), message = display.story !== false && state !== 'unsupported' && !absent ? emptyMessage(card,LANGUAGE) : '';
    // With every field switched off the menu that brings them back stays.
    const plain = !resume && !facts.length && !message && !cardFieldRows(card).length;
    const allowed = settings.desktop_video !== false && settings.live_bg !== 'off' && settings.preset !== 'light'
      && power.ac === true && card.bg_mode !== 'image' && card.bg_mode !== 'steam' && !!target.BrowserWindow.IntersectionObserver;
    if (plain && !allowed) { clearView(); return; }
    const videoRel = allowed ? pickVideo(card.media,card.bg_mode,settings.live_bg,power.ac,true,true) : null;
    const candidate = logoHost?.querySelector('img');
    const nativeLogo = candidate && _pcArtMatches(candidate,doc,appid) ? candidate : null;
    const logoSrc = nativeLogo?.currentSrc || nativeLogo?.src || mediaUrl(card.media?.logo) || '';
    const appName = app?.display_name || '';
    const signature = JSON.stringify([appid,card,hltb,facts,LANGUAGE,settings,videoRel,diskInfo(),logoSrc,appName,absent]);
    if (view?.hero === hero && view.overlay.isConnected && view.style.isConnected && rendered === signature) {
      if (plain) return;
      applyPalette(); // Steam can replace native hero art without changing card data or the hero node.
      addMissingLabels(resume);
      const hosts=all(doc,play.GameStatsSection);
      if (view.stats.some(n=>!n.isConnected) || hosts.length!==view.statsHosts.length || hosts.some(host=>!view.statsHosts.includes(host)))
        addPlaybar(resume);
      return;
    }
    // A field switched on or off changes the row of facts alone: the film plays on and the logo does not blink.
    const base = JSON.stringify([appid,{...card,facts:0,available_facts:0,card_details:0,sh2_dossier:0},hltb,LANGUAGE,settings,videoRel,diskInfo(),logoSrc,appName,absent,plain,!!message]);
    if (view?.fill && view.base === base && view.hero === hero && view.overlay.isConnected && view.style.isConnected) {
      rendered = signature; view.fill(facts);
      return;
    }
    clearView(); rendered = signature;
    const overlay = element('section','continue-desktop-overlay'); overlay.dataset.appid=String(appid);
    overlay.setAttribute('aria-label',t('card_layout_place'));
    const style = element('style','continue-desktop-style'); style.textContent = css() + gameTypography(appid);
    const palette = element('style','continue-desktop-palette');
    view = {hero,overlay,style,palette,stats:[],statsHosts:[],playbars:[],cleanup:[],video:null,ownLogo:null,base};
    view.cleanup.push(()=>view.controls?.());
    view.cleanup.push(()=>view.paging?.dispose());
    if (plain) {
      // No reader: let Steam keep the logo, header dimensions, play label and stats.
      overlay.className = 'continue-desktop-motion-marker';
      overlay.hidden = true;
      hero.append(overlay);
      hero.classList.add('continue-motion-only');
      view.cleanup.push(()=>hero.classList.remove('continue-motion-only'));
      doc.head.append(style);
      const motion = startMotion(hero,videoRel,allowed,true);
      if (motion) view.controls = bannerControls(doc,hero,appid,LANGUAGE,[],null,()=>{},motion);
      return;
    }
    // One stack, bottom-left: logo -> where you left off -> facts.
    if (logoSrc) {
      const logo = element('img','continue-desktop-logo'); logo.alt = appName; view.ownLogo = logo;
      // Native art may still be from the previous route. Preserve its owner;
      // only card media is known to belong to the current view.
      if (!nativeLogo) logo.dataset.appid = String(appid);
      else for (const attr of ['data-appid','data-continue-appid']) {
        const owner = nativeLogo.getAttribute(attr);
        if (owner != null) logo.setAttribute(attr,owner);
      }
      // Preserve crop/dark-logo analysis when CORS is available; retry Steam's
      // ordinary image request if a custom host refuses readable pixels.
      if (!/^https:\/\/steamloopback\.host\//i.test(logoSrc) && !logoSrc.startsWith('data:')) logo.crossOrigin = 'anonymous';
      let plainRetry = false;
      const toText = () => {
        if (view?.ownLogo !== logo) return;
        view.ownLogo = null;
        if (appName) logo.replaceWith(element('div','continue-desktop-logo-text',appName));
        else { logo.remove(); hero.classList.remove('continue-desktop-own-logo'); }
      };
      logo.addEventListener('load',() => { if (logo.naturalHeight > logo.naturalWidth * 0.9) toText(); else { trimLogo(logo); rescueLogo(logo); } });
      logo.addEventListener('error',() => {
        if (view?.ownLogo !== logo) return;
        if (logo.crossOrigin && !plainRetry) { plainRetry = true; logo.removeAttribute('crossorigin'); logo.src = logoSrc; }
        else toText();
      });
      logo.src = logoSrc; overlay.append(logo);
    } else if (appName) overlay.append(element('div','continue-desktop-logo-text',appName));
    if (resume) {
      const where = element('div','continue-desktop-where');
      where.append(element('div','continue-desktop-kicker',block.kicker || t('card_layout_place')),
        element('div','continue-desktop-title',block.title));
      if (block.sub) where.append(element('div','continue-desktop-subtitle',block.sub));
      if (display.description !== false && block.detail && !SAVE_DATE.test(block.detail)) where.append(element('div','continue-desktop-detail',block.detail));
      for (const line of where.children) line.title = line.textContent;
      overlay.append(where);
    }
    if (message) { const empty = element('div','continue-desktop-empty',message); empty.setAttribute('role','status'); empty.dataset.state=state; overlay.append(empty); }
    doc.head.append(style,palette);
    hero.classList.add('continue-desktop-hero');
    if (overlay.querySelector('.continue-desktop-logo,.continue-desktop-logo-text')) hero.classList.add('continue-desktop-own-logo');
    hero.append(overlay);
    const shade = element('div','continue-desktop-shade'); hero.insertBefore(shade,hero.firstChild); view.cleanup.push(()=>shade.remove());
    const motion = startMotion(hero,videoRel,allowed,false);
    view.fill = facts => {
      view.controls?.(); view.paging?.dispose(); view.foot?.remove();
      const find = suffix => overlay.querySelector('.continue-desktop-' + suffix), line = cardLineNames(), fields = [];
      const paging = facts.length ? factsRail(facts) : null, shot = shotNode();
      view.paging = paging;
      view.foot = paging?.rail;
      if (shot) {
        // Above the facts, at the right edge: a hidden facts row lets it slide down, the text column never moves.
        view.foot = element('div','continue-desktop-foot');
        if (paging) view.foot.append(paging.rail);
        view.foot.append(shot);
      }
      if (view.foot) overlay.append(view.foot);
      paging?.update();
      // The ids are older than the names: they hold the player's saved choices.
      if (find('where')) fields.push(['place',line.place,find('title'),find('kicker')],['objective',line.chapter,find('subtitle')],['detail',line.objective,find('detail')]);
      overlay.querySelectorAll('.continue-desktop-fact').forEach((box,i) => { if (!facts[i].saved) fields.push([facts[i].id,facts[i].label,box]); });
      if (shot) fields.push(['shot',line.shot,shot]);
      view.controls = fields.length || motion || cardFieldRows(card).length ? bannerControls(doc,hero,appid,LANGUAGE,fields,paging?.rail,() => {
        if (!paging) return;
        const strip = find('facts');
        if (strip.scrollLeft) strip.scrollLeft = 0;
        paging.update();
      },motion) : null;
    };
    view.fill(facts);
    addPlaybar(resume);
    applyPalette();
  }
  function startMotion(hero,videoRel,allowed,plain) {
    const stopVideo = () => {
      view.intersection?.disconnect();
      if (!view.video) return;
      guard(()=>view.video.pause()); view.video.removeAttribute('src'); guard(()=>view.video.load());
      view.video.remove(); view.video = null;
    };
    view.cleanup.push(stopVideo);
    const setVideo = enabled => {
      if (!enabled) return stopVideo();
      if (view.video) return;
      const video = element('video','continue-desktop-video'); view.video=video; view.videoRel=videoRel;
      video.dataset.appid = String(appid);
      video.dataset.continueMotion = '1';
      video.crossOrigin='anonymous'; video.muted=true; video.defaultMuted=true; video.volume=0; video.loop=true; video.playsInline=true; video.preload='metadata';
      const trim = () => limitVideoWindow(video,card?.media,videoRel,true);
      video.addEventListener('loadedmetadata',trim); video.addEventListener('timeupdate',trim);
      video.addEventListener('playing',()=>video.classList.add('is-playing'));
      video.addEventListener('error',()=>video.classList.remove('is-playing'));
      video.src=mediaUrl(videoRel); hero.insertBefore(video,hero.firstChild);
      intersecting=false;
      const IO = doc.defaultView?.IntersectionObserver;
      view.intersection=guard(()=>new IO(entries=>{if(view?.video !== video) return; intersecting=entries.some(e=>e.isIntersecting);playback();}));
      if (view.intersection) view.intersection.observe(hero);
      // If observation is unavailable keep Steam art instead of playing offscreen.
      playback();
    };
    const motion = !allowed ? null : mediaUrl(videoRel) ? {initial:!plain,set:setVideo} : softLight(doc,hero);
    if (motion?.light) view.cleanup.push(()=>motion.set(false));
    return motion;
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
  function acceptCard(next) {
    card=next;
    // Clear both surfaces before awaiting any follow-up metadata, even if
    // Steam kept the same route and the metadata request never completes.
    if (card?.sfw_pending || card?.sfw_suppressed || sfwSuppressed(appid,card,settings)) {
      _pcReleaseCurtain(appid);
      clearView();
    }
  }
  async function loadCard() {
    if (!appid || loading || !settings || settings.desktop_page === false) return;
    const id=appid, ticket=generation; loading=true; requestedAt=Date.now();
    const name=guard(()=>window.appStore?.GetAppOverviewByAppID?.(id)?.display_name,'');
    try {
      const next=await localizedCall('get_card',id,name);
      if (disposed || ticket!==generation || currentId()!==id) return;
      if (next?.appid != null && Number(next.appid)!==id) return;
      acceptCard(next);
      if (card?.sfw_pending) {
        const about=await localizedCall('get_about',id);
        if (disposed || ticket!==generation || currentId()!==id) return;
        sfwRememberMetadata(id,about);
        if (about?.is_adult === false && !sfwSuppressed(id,about,settings)) {
          const verified=await localizedCall('get_card',id,name);
          if (disposed || ticket!==generation || currentId()!==id) return;
          if (verified?.appid != null && Number(verified.appid)!==id) return;
          acceptCard(verified);
        }
      }
      hltb=card?.hltb || hltb; render(); askAchievements();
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
    target=doc=null; appid=0; card=hltb=null; loading=false; requestedAt=0; forgetAchievements();
    if (typeof __stopLaunchCurtain !== 'undefined') __stopLaunchCurtain.refresh?.();
  }
  function tick() {
    if (disposed) return;
    // A running game adds its overlay to this list, before the library: only the main window is ours.
    const next=guard(()=>[...(window.SteamUIStore?.WindowStore?.SteamUIWindows || [])].find(w=>(w?.IsMainDesktopWindow ? w.IsMainDesktopWindow() : w?.IsDesktopUIWindow?.() && !w?.IsGamepadUIWindow?.()) && w.BrowserWindow?.document));
    if (next!==target || (next && next.BrowserWindow.document!==doc)) {
      detach();
      if (!next) return;
      target=next; doc=next.BrowserWindow.document; focused=guard(()=>doc.hasFocus(),true);
      const schedule=()=>{
        resetRoute(); // Immediate invalidation, heavy DOM work coalesced to one animation frame.
        const w=target?.BrowserWindow;   // gone while the window closes (desktop -> Big Picture); the next tick detaches
        if(frame==null && w) frame=w.requestAnimationFrame(()=>{frame=null;if(!disposed && !idle()){resetRoute();render();loadIfNeeded();}});
      };
      observer=guard(()=>new target.BrowserWindow.MutationObserver(schedule));
      observer?.observe(doc.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:['class','src']});
      routeStop=guard(()=>target.m_history?.listen?.(schedule));
      listen(doc,'visibilitychange',()=>{playback();if(doc.visibilityState!=='hidden')refreshPower();});
      listen(target.BrowserWindow,'blur',()=>{focused=false;playback();});
      listen(target.BrowserWindow,'focus',()=>{focused=true;playback();refreshPower();});
      if (typeof __stopLaunchCurtain !== 'undefined') __stopLaunchCurtain.refresh?.();
    }
    if (idle()) return;
    resetRoute(); refreshPower(); render(); loadIfNeeded();
  }
  // Minimized, or a game runs while Steam sits in the background: no card polling and no DOM passes until it is back.
  function idle() {
    return guard(()=>doc.visibilityState==='hidden',false) || (!focused && guard(()=>!!window.SteamUIStore?.MainRunningApp,false));
  }
  function loadIfNeeded() { if (!card && Date.now()-requestedAt>5000 || card && Date.now()-requestedAt>15000) loadCard(); }
  const onSettings = value => {
    settings=value||{}; ++generation; loading=false; requestedAt=0; clearView();
    // Re-read after policy/layout changes; never briefly show cached adult/hidden fields.
    card=hltb=null; tick();
  };
  const onLanguage = () => { ++generation; card=hltb=null; loading=false; requestedAt=0; clearView(); tick(); };
  const onBackground = (id,mode) => { if (Number(id) === appid && card) { card = {...card,bg_mode:mode}; tick(); } };
  // The banner stays as it is until the new card is here.
  const onSource = id => { if(id==null || Number(id)===appid) { ++generation; loading=false; requestedAt=0; loadCard(); } };
  settingsListeners.add(onSettings); languageListeners.add(onLanguage); sourceListeners.add(onSource); bgListeners.add(onBackground);
  // Suffix already fetches settings. Awaiting its publication prevents a default-on flash.
  if (Object.keys(pluginSettings || {}).length) onSettings(pluginSettings);
  timer=setInterval(tick,750); tick();
  return {launchContext() {
    if (disposed || !doc) return null;
    const id = currentId();
    const hero = query(doc,header.TopCapsule);
    const background = query(hero,header.HeaderBackgroundImage);
    const active = id===appid && card;
    const suppressed = active && (_pcCurtainProtected(active) || sfwSuppressed(id, null, settings));
    const currentView = active && !suppressed && view?.hero===hero ? view : null;
    const resume = active && !suppressed && !emptyState(active) && active.display?.story !== false
      && active.layout_sections?.place !== false;
    return {doc, appid:id, action, hero, suppressed,
      subtitle:resume ? active.place || active.chapter || active.block?.title : null,
      overlay:currentView?.overlay || null,
      video:currentView?.video?.isConnected ? currentView.video : null,
      background:background?.tagName === 'IMG' ? background : background?.querySelector('img'),
      logo:hero?.querySelector('.continue-desktop-logo, .gh-logo') || query(hero,header.TitleImageContainer)?.querySelector('img')};
  }, dispose() {
    if(disposed) return; disposed=true; clearInterval(timer); detach(); paletteCache.clear();
    settingsListeners.delete(onSettings); languageListeners.delete(onLanguage); sourceListeners.delete(onSource); bgListeners.delete(onBackground);
  }};
}
guardDesktopDisposal();
function guardDesktopDisposal() { try { window.__continueDesktopPage?.dispose?.(); } catch (_) {} }
window.__continueDesktopPage=installDesktopPage();
__stopLaunchCurtain.refresh?.();
// Bundle reload invokes the old suffix unload first; chain cleanup without changing BP's implementation.
const __desktopOriginalUnload=window.__ghPC.unload;
window.__ghPC.unload=function(...args) { window.__continueDesktopPage.dispose(); return __desktopOriginalUnload.apply(this,args); };
