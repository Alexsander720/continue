// Desktop Steam library drive filter: "All / C: / E:" pills in the first shelf header and under the sidebar search.
// Works at the AppFilter level (Steam's own MobX filter), never edits game tiles or Steam Cloud collections.
// Desktop window only; Big Picture filters (gamepad/VR collections) are never touched. Fully undone by dispose().

if (typeof I18N !== "undefined") {
  Object.assign(I18N["en"] ||= {}, {"drive_not_saved": "Not saved", "drive_retry": "Retry"});
  Object.assign(I18N["ru"] ||= {}, {"drive_not_saved": "Не сохранено", "drive_retry": "Повторить"});
  Object.assign(I18N["uk"] ||= {}, {"drive_not_saved": "Не збережено", "drive_retry": "Повторити"});
  Object.assign(I18N["de"] ||= {}, {"drive_not_saved": "Nicht gespeichert", "drive_retry": "Erneut versuchen"});
  Object.assign(I18N["es"] ||= {}, {"drive_not_saved": "No guardado", "drive_retry": "Reintentar"});
  Object.assign(I18N["pt-br"] ||= {}, {"drive_not_saved": "Não salvo", "drive_retry": "Tentar de novo"});
  Object.assign(I18N["zh-cn"] ||= {}, {"drive_not_saved": "未保存", "drive_retry": "重试"});

  Object.assign(I18N["en"] ||= {}, {"drive_all": "All", "drive_tip_all": "Show games from every drive", "drive_tip": "Drive {0}", "drive_free": "{0} free of {1}", "drive_item": "{0} game", "drive_items": "{0} games"});
  Object.assign(I18N["ru"] ||= {}, {"drive_all": "Все", "drive_tip_all": "Показать игры со всех дисков", "drive_tip": "Диск {0}", "drive_free": "свободно {0} из {1}", "drive_item": "игр: {0}", "drive_items": "игр: {0}"});
  Object.assign(I18N["uk"] ||= {}, {"drive_all": "Усі", "drive_tip_all": "Показати ігри з усіх дисків", "drive_tip": "Диск {0}", "drive_free": "вільно {0} з {1}", "drive_item": "ігор: {0}", "drive_items": "ігор: {0}"});
  Object.assign(I18N["de"] ||= {}, {"drive_all": "Alle", "drive_tip_all": "Spiele von allen Laufwerken anzeigen", "drive_tip": "Laufwerk {0}", "drive_free": "{0} von {1} frei", "drive_item": "{0} Spiel", "drive_items": "{0} Spiele"});
  Object.assign(I18N["es"] ||= {}, {"drive_all": "Todos", "drive_tip_all": "Mostrar juegos de todos los discos", "drive_tip": "Disco {0}", "drive_free": "{0} libres de {1}", "drive_item": "{0} juego", "drive_items": "{0} juegos"});
  Object.assign(I18N["pt-br"] ||= {}, {"drive_all": "Todos", "drive_tip_all": "Mostrar jogos de todos os discos", "drive_tip": "Disco {0}", "drive_free": "{0} livres de {1}", "drive_item": "{0} jogo", "drive_items": "{0} jogos"});
  Object.assign(I18N["zh-cn"] ||= {}, {"drive_all": "全部", "drive_tip_all": "显示所有磁盘上的游戏", "drive_tip": "磁盘 {0}", "drive_free": "可用 {0}，共 {1}", "drive_item": "{0} 个游戏", "drive_items": "{0} 个游戏"});
}

const CONTINUE_DRIVE_CSS = `
.continue-drv-shelf{display:inline-flex;align-items:center;gap:7px;margin-left:16px;margin-right:12px;flex:0 0 auto;height:22px;user-select:none}
.continue-drv-lbl{display:inline-flex;align-items:center;gap:4px;font-size:11px;font-weight:500;letter-spacing:.06em;text-transform:uppercase;color:#8b929a;white-space:nowrap}
.continue-drv-lbl svg{width:12px;height:12px;opacity:.78;flex:none}
.continue-drv-pills{display:inline-flex;align-items:center;gap:2px;padding:2px;border-radius:3px;background:rgba(14,20,27,.62);border:1px solid rgba(255,255,255,.08);box-sizing:border-box}
.continue-drv-btn{appearance:none;border:none;outline:none;margin:0;padding:0 8px;height:18px;border-radius:2px;display:inline-flex;align-items:center;justify-content:center;gap:4px;font-family:inherit;font-size:11.5px;font-weight:500;line-height:1;color:#aeb5bc;background:transparent;cursor:pointer;white-space:nowrap;transition:background .12s ease,color .12s ease,box-shadow .12s ease}
.continue-drv-btn:hover,.continue-drv-btn:focus-visible{background:rgba(255,255,255,.10);color:#fff}
.continue-drv-btn.is-all.is-active{background:rgba(103,193,245,.18);color:#e2f3ff;box-shadow:inset 0 0 0 1px rgba(103,193,245,.32)}
.continue-drv-btn.is-drive.is-active{background:linear-gradient(90deg,#0070bc 0%,#005fa4 100%);color:#fff;font-weight:600;box-shadow:0 1px 6px rgba(26,159,255,.38)}
.continue-drv-btn:focus-visible{outline:2px solid #fff;outline-offset:2px}
.continue-drv-cnt{font-size:10.5px;font-weight:500;opacity:.68;font-variant-numeric:tabular-nums}
.continue-drv-btn.is-active .continue-drv-cnt{opacity:.92}
.continue-drv-status{display:inline-flex;align-items:center;gap:4px;font-size:11px;white-space:nowrap;color:#ffc9b8}
.continue-drv-sidebar{display:flex;flex-wrap:wrap;align-items:center;gap:2px;margin:0 6px 6px 6px;padding:2px;border-radius:3px;background:rgba(14,20,27,.58);border:1px solid rgba(255,255,255,.07);box-sizing:border-box;user-select:none;flex:0 0 auto}
.continue-drv-sidebar .continue-drv-btn{flex:1 1 0;min-width:0;height:21px;padding:0 5px}
.continue-drv-sidebar .continue-drv-status{flex:1 1 100%;justify-content:center}
.continue-drv-sidebar .continue-drv-status .continue-drv-btn{flex:0 1 auto}
`;

function installDesktopDriveFilter() {
  const UI = 'data-continue-drive-ui';
  let disposed = false, active = null, saved = '', patch = null, timer = null, renderTimer = 0;
  let observedDoc = null, observer = null, folderReg = null, revision = 0, refreshedAt = 0;
  let steamAppDrive = new Map(), steamDrives = new Set(), folderMeta = new Map();
  let shortcutDrives = new Map(), backendMeta = new Map();
  let cachedDrives = null, cachedDriveSet = new Set();
  const guard = (fn, fallback = null) => { try { return fn() ?? fallback; } catch (_) { return fallback; } };
  const normDrive = raw => { const m = /^\s*"?([A-Za-z]):/.exec(String(raw || '')); return m ? m[1].toUpperCase() + ':' : null; };
  const locale = () => ({'pt-br':'pt-BR','zh-cn':'zh-CN'})[LANGUAGE] || LANGUAGE;
  // Same units Windows Explorer shows (binary GB/TB), formatted for the active language.
  const fmtBytes = bytes => {
    const b = Number(bytes || 0);
    if (!Number.isFinite(b) || b <= 0) return '';
    const [value, unit] = b >= 1024 ** 4 ? [b / 1024 ** 4, 'terabyte'] : b >= 1024 ** 3 ? [b / 1024 ** 3, 'gigabyte'] : [b / 1024 ** 2, 'megabyte'];
    return guard(() => new Intl.NumberFormat(locale(), {style:'unit', unit, unitDisplay:'short', maximumFractionDigits:1}).format(value), '');
  };
  const enabled = () => {
    const s = pluginSettings || {};
    return Object.keys(s).length > 0 && s.desktop_page !== false && s.desktop_drive_filter !== false;
  };
  // A running game adds its overlay to this list, before the library: only the main window is ours.
  const desktopWindow = () => guard(() => [...(window.SteamUIStore?.WindowStore?.SteamUIWindows || [])]
    .find(w => (w?.IsMainDesktopWindow ? w.IsMainDesktopWindow() : w?.IsDesktopUIWindow?.() && !w?.IsGamepadUIWindow?.()) && w.BrowserWindow?.document));
  const desktopDoc = () => desktopWindow()?.BrowserWindow?.document || null;
  const driveList = () => {
    if (!cachedDrives) {
      const all = new Set(steamDrives);
      // A shortcut path can survive a USB unplug; usage metadata confirms the
      // letter is currently available. Unavailable shortcuts remain under All.
      for (const d of shortcutDrives.values()) if (backendMeta.has(d)) all.add(d);
      cachedDrives = [...all].sort(); cachedDriveSet = all;
    }
    return cachedDrives;
  };
  // The persisted choice only filters while that drive exists and there is more than one drive to choose from;
  // it is never silently erased (shortcut drives arrive a moment after Steam's own folders).
  const effective = () => { const drives = driveList(); return active && drives.length > 1 && cachedDriveSet.has(active) ? active : null; };
  const getAppDrive = app => {
    if (!app) return null;
    const aid = Number(app.appid);
    const steamDrive = steamAppDrive.get(aid);
    if (steamDrive) return steamDrive;
    // Local non-Steam shortcuts only (Remote Play duplicates of another PC's shortcuts are not installed here).
    if (app.app_type === 1073741824 && app.local_per_client_data?.installed) return shortcutDrives.get(aid) || null;
    return null;
  };
  const rebuildSteamFolders = folders => {
    const apps = new Map(), drives = new Set(), meta = new Map();
    let changed = false;
    for (const folder of folders || []) {
      const drive = normDrive(folder?.strDriveName) || normDrive(folder?.strFolderPath);
      if (!drive) continue;
      if (!meta.has(drive)) meta.set(drive, {path:String(folder.strFolderPath || ''), label:String(folder.strUserLabel || ''),
        free:Number(folder.nFreeSpace || 0), total:Number(folder.nCapacity || 0)});
      for (const app of folder.vecApps || []) {
        const aid = Number(app?.nAppID);
        if (Number.isInteger(aid) && aid > 0) {
          if (steamAppDrive.get(aid) !== drive) changed = true;
          apps.set(aid, drive); drives.add(drive);
        }
      }
    }
    changed ||= apps.size !== steamAppDrive.size;
    steamAppDrive = apps; steamDrives = drives; folderMeta = meta; cachedDrives = null;
    return changed;
  };
  const applyBackend = data => {
    const shortcuts = new Map(), meta = new Map();
    for (const [key, value] of Object.entries(data?.shortcuts || {})) {
      const drive = normDrive(value), aid = Number(key);
      if (drive && Number.isFinite(aid)) shortcuts.set(aid, drive);
    }
    for (const [key, value] of Object.entries(data?.drives || {})) {
      const drive = normDrive(key);
      if (drive && value && typeof value === 'object') meta.set(drive, value);
    }
    shortcutDrives = shortcuts; backendMeta = meta; cachedDrives = null;
  };
  const syncFromStore = () => guard(() => {
    const list = window.installFolderStore?.AllInstallFolders;
    return Array.isArray(list) && rebuildSteamFolders(list);
  });

  function patchFilters() {
    const store = window.uiStore, current = store?.m_currentAppFilter;
    const base = current && Object.getPrototypeOf(Object.getPrototypeOf(current));
    if (!base || typeof base.MatchesImpl !== 'function') return null;
    let bypass = false, atom = null;
    const isDesktopFilter = f => { const u = window.uiStore; return !!u && (f === u.m_currentAppFilter || f === u.m_collectionsAppFilter); };
    // Live scan, deliberately uncached and without touching Steam's objects. In desktop Steam (Dec 2026)
    // every collection's m_filter is a non-configurable MobX accessor, so it cannot be watched and an index
    // would have to be rebuilt on every call anyway. Measured live: 7 collections, 5000 scans = 1.3 ms.
    const isOtherFilter = f => {
      if (!f) return true;
      const u = window.uiStore;
      if (u && (f === u.m_collectionsAppFilterGamepad || f === u.m_collectionsAppFilterVR)) return true;
      const cs = window.collectionStore;
      for (const c of cs?.userCollections || []) if (c?.m_filter === f) return true;
      const map = cs?.m_mapCollectionsFromStorage;
      if (map && typeof map.values === 'function') for (const c of map.values()) if (c?.m_filter === f) return true;
      return false;
    };
    // Shelf clones and the sidebar subclass share the base prototype; dynamic collections keep their own filters.
    const applies = f => !bypass && !!f && (isDesktopFilter(f) || !isOtherFilter(f));
    guard(() => {
      const spec = current.m_filterSpec, sym = spec && Object.getOwnPropertySymbols(spec).find(s => String(s).includes('mobx'));
      const Atom = sym && spec[sym]?.keysAtom_?.constructor;
      if (typeof Atom === 'function') atom = new Atom('continueDriveFilter');
    });
    const observed = () => guard(() => atom?.reportObserved?.());
    const notifyFilter = f => guard(() => {
      const fs = Object.getOwnPropertySymbols(f).find(s => String(s).includes('mobx'));
      f[fs]?.values_?.get?.('m_filterSpec')?.reportChanged?.();
      const spec = f.m_filterSpec, ss = spec && Object.getOwnPropertySymbols(spec).find(s => String(s).includes('mobx'));
      spec?.[ss]?.keysAtom_?.reportChanged?.();
      spec?.[ss]?.values_?.get?.('filterGroups')?.reportChanged?.();
    });
    const notify = () => {
      // Patched getters/matchers observe our atom. Notifying native atoms as well
      // runs the same synchronous MobX reaction multiple times for one choice.
      if (atom) { guard(() => atom.reportChanged()); return; }
      const u = window.uiStore;
      if (u?.m_currentAppFilter) notifyFilter(u.m_currentAppFilter);
      if (u?.m_collectionsAppFilter && u.m_collectionsAppFilter !== u.m_currentAppFilter) notifyFilter(u.m_collectionsAppFilter);
    };
    const names = ['MatchesImpl', 'MatchesScoredImpl', 'hash', 'bIsEmpty', 'Reset', 'ClearFilter'];
    const originals = Object.fromEntries(names.map(name => [name, Object.getOwnPropertyDescriptor(base, name)]));
    // Plan every replacement before touching Steam: a later descriptor can be locked.
    const replacements = new Map();
    const define = (name, descriptor) => { if (originals[name]) replacements.set(name, {...originals[name], ...descriptor}); };
    const matches = originals.MatchesImpl?.value, scored = originals.MatchesScoredImpl?.value;
    const hash = originals.hash?.get, empty = originals.bIsEmpty?.get;
    if (typeof matches === 'function') define('MatchesImpl', {writable:true, value(app) {
      if (applies(this)) { observed(); const drive = effective(); if (drive && getAppDrive(app) !== drive) return false; }
      return matches.apply(this, arguments);
    }});
    if (typeof scored === 'function') define('MatchesScoredImpl', {writable:true, value(app) {
      if (applies(this)) { observed(); const drive = effective(); if (drive && getAppDrive(app) !== drive) return 0; }
      return scored.apply(this, arguments);
    }});
    if (typeof hash === 'function') define('hash', {get() {
      const value = hash.call(this);
      if (!applies(this)) return value;
      observed(); const drive = effective();
      if (!drive) return value;
      return typeof value === 'number' ? ((value ^ ((drive.charCodeAt(0) * 2654435761) >>> 0)) >>> 0) : `${value}|${drive}`;
    }});
    if (typeof empty === 'function') define('bIsEmpty', {get() {
      if (applies(this)) { observed(); if (effective()) return false; }
      return empty.call(this);
    }});
    // Steam's own "clear filters" also clears the drive choice.
    for (const name of ['Reset', 'ClearFilter']) {
      const original = originals[name]?.value;
      if (typeof original === 'function') define(name, {writable:true, value(...args) {
        if (isDesktopFilter(this) && active) { choose(null, true); }
        return original.apply(this, args);
      }});
    }
    if ([...replacements.keys()].some(name => !originals[name].configurable)) return null;
    const changed = [];
    try {
      for (const [name, descriptor] of replacements) {
        changed.push(name);
        Object.defineProperty(base, name, descriptor);
      }
    } catch (_) {
      for (const name of changed.reverse()) guard(() => Object.defineProperty(base, name, originals[name]));
      return null;
    }
    const counts = apps => {
      const result = Object.create(null), f = window.uiStore?.m_currentAppFilter;
      if (!Array.isArray(apps) || !f) return result;
      bypass = true;
      try {
        for (const app of apps) {
          const drive = getAppDrive(app);
          if (drive && guard(() => matches.call(f, app), false)) result[drive] = (result[drive] || 0) + 1;
        }
      } finally { bypass = false; }
      return result;
    };
    return {notify, counts, restore() {
      for (const name of names) if (originals[name]) Object.defineProperty(base, name, originals[name]);
      notify();
    }};
  }

  let pendingSave, saving = false, saveFailed = false, choiceSequence = 0;
  async function persistChoice(value) {
    pendingSave = {value, ticket:++choiceSequence};
    scheduleRender();
    if (saving) return;
    saving = true;
    try {
      while (!disposed && pendingSave !== undefined) {
        const next = pendingSave; pendingSave = undefined;
        let failed = false;
        try {
          const response = await call('set_setting', 'desktop_drive', next.value);
          // Older bridges acknowledge success without echoing the saved value.
          failed = !!response?.write_error || (response && Object.hasOwn(response,'desktop_drive') && response.desktop_drive !== next.value);
        } catch (_) { failed = true; }
        if (!disposed && next.ticket === choiceSequence) { saveFailed = failed; scheduleRender(); }
      }
    } finally { saving = false; if (!disposed) scheduleRender(); }
  }

  function choose(drive, quiet) {
    if (disposed || !patch) return;
    const next = drive ? normDrive(drive) : null;
    if (next === active) return;
    active = next; saved = next || '';
    if (pluginSettings) pluginSettings.desktop_drive = saved;
    // Persist without publishing settings: a drive click must not re-render the rest of Continue?.
    persistChoice(saved);
    patch?.notify();
    if (!quiet) renderUI(); else scheduleRender();
  }

  const shelfApps = () => guard(() => {
    const id = window.showcaseStore?.showcases?.[0]?.strCollectionId;
    const col = (id && window.collectionStore?.GetCollection?.(id)) || window.collectionStore?.allGamesCollection;
    return col?.visibleApps;
  }, []) || [];
  const sidebarApps = () => guard(() => window.collectionStore?.allAppsCollection?.visibleApps || window.appStore?.allApps, []) || [];

  const tooltip = (drive, count) => {
    if (!drive) return t('drive_tip_all');
    const fm = folderMeta.get(drive), bm = backendMeta.get(drive);
    const label = String(bm?.label || fm?.label || '').trim().slice(0,160);
    const free = fmtBytes(bm?.free || fm?.free), total = fmtBytes(bm?.total || fm?.total);
    const parts = [t('drive_tip', drive) + (label ? ` (${label})` : '')];
    if (fm?.path) parts.push(fm.path);
    if (free && total) parts.push(t('drive_free', free, total));
    parts.push(t(count === 1 ? 'drive_item' : 'drive_items', count));
    return parts.join(' · ');
  };
  const icon = doc => {
    const svg = doc.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 16 16'); svg.setAttribute('fill', 'none'); svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '1.35'); svg.setAttribute('stroke-linecap', 'round'); svg.setAttribute('aria-hidden', 'true');
    for (const [tag, attrs] of [['rect', {x:'1.75', y:'3', width:'12.5', height:'10', rx:'1.8'}], ['line', {x1:'1.75', y1:'9.25', x2:'14.25', y2:'9.25'}],
      ['circle', {cx:'11.2', cy:'11.2', r:'0.85', fill:'currentColor', stroke:'none'}], ['line', {x1:'4.2', y1:'11.2', x2:'7.2', y2:'11.2'}]]) {
      const node = doc.createElementNS(svg.namespaceURI, tag);
      for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
      svg.append(node);
    }
    return svg;
  };
  // First library-home shelf header: the flex row that holds Steam's two shelf drop-downs (collection + sort).
  const findShelfSlot = doc => {
    const win = doc.defaultView; if (!win) return null;
    const groups = new Map();
    for (const dd of doc.querySelectorAll('.DialogDropDown')) {
      if (dd.closest(`[${UI}]`)) continue;
      const r = dd.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0 || r.x < 220) continue;
      let p = dd.parentElement;
      for (let i = 0; i < 6 && p; i++, p = p.parentElement) {
        const pr = p.getBoundingClientRect();
        if (pr.height > 16 && pr.height <= 46 && pr.width >= 400 && /flex/.test(win.getComputedStyle(p).display)) {
          groups.set(p, [...(groups.get(p) || []), dd]); break;
        }
      }
    }
    let best = null;
    for (const [row, dds] of groups) {
      if (dds.length < 2) continue;
      const top = row.getBoundingClientRect().top;
      if (!best || top < best.top) best = {row, dds, top};
    }
    if (!best) return null;
    let slot = best.dds.reduce((a, b) => a.getBoundingClientRect().left >= b.getBoundingClientRect().left ? a : b);
    while (slot && slot.parentElement !== best.row) slot = slot.parentElement;
    return slot ? {row:best.row, after:slot} : null;
  };
  // Left sidebar: the row that holds the library search input.
  const findSidebarSlot = doc => {
    for (const input of doc.querySelectorAll('input.DialogTextInputBase, input.DialogInput')) {
      const r = input.getBoundingClientRect();
      if (!(r.width > 80 && r.x < 260 && r.y > 90 && r.y < 280)) continue;
      let row = input.parentElement;
      while (row?.parentElement) {
        const pr = row.parentElement.getBoundingClientRect();
        if (pr.height > 300 && pr.width > 160 && pr.width <= 460 && row.parentElement.children.length >= 3) return {col:row.parentElement, after:row};
        row = row.parentElement;
      }
    }
    return null;
  };
  const fill = (container, drives, counts) => {
    const current = effective();
    const sig = JSON.stringify([LANGUAGE, current, saveFailed, saveFailed && saving,
      ...drives.map(d => [d, counts[d] || 0, folderMeta.get(d), backendMeta.get(d)])]);
    if (container.dataset.sig === sig) return;
    const doc = container.ownerDocument;
    const focused = container.contains(doc.activeElement) ? (doc.activeElement?.dataset.retry ? 'retry' : doc.activeElement?.dataset.drive) : undefined;
    container.dataset.sig = sig; container.textContent = '';
    for (const drive of [null, ...drives]) {
      const btn = doc.createElement('button');
      btn.type = 'button'; btn.dataset.drive = drive || '';
      btn.className = 'continue-drv-btn ' + (drive ? 'is-drive' : 'is-all') + (current === drive ? ' is-active' : '');
      btn.title = tooltip(drive, counts[drive] || 0);
      btn.setAttribute('aria-pressed', current === drive ? 'true' : 'false');
      const label = doc.createElement('span'); label.textContent = drive || t('drive_all'); btn.append(label);
      if (drive) { const cnt = doc.createElement('span'); cnt.className = 'continue-drv-cnt'; cnt.textContent = String(counts[drive] || 0); btn.append(cnt); }
      btn.addEventListener('mousedown', e => e.stopPropagation());
      btn.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); choose(drive); });
      container.append(btn);
      if ((focused !== undefined && btn.dataset.drive === focused) || (focused === 'retry' && !saveFailed && current === drive)) btn.focus({preventScroll:true});
    }
    if (saveFailed) {
      const status = doc.createElement('span'); status.className = 'continue-drv-status';
      status.setAttribute('role','status'); status.setAttribute('aria-live','polite');
      const label = doc.createElement('span'); label.textContent = t('drive_not_saved');
      const retry = doc.createElement('button'); retry.type = 'button'; retry.className = 'continue-drv-btn'; retry.dataset.retry = '1';
      retry.textContent = t('drive_retry'); retry.setAttribute('aria-label',t('drive_not_saved') + ' — ' + t('drive_retry'));
      retry.disabled = saving;
      retry.onclick = e => { e.preventDefault(); e.stopPropagation(); persistChoice(saved); };
      status.append(label,retry); container.append(status);
      if (focused === 'retry') retry.focus({preventScroll:true});
    }
  };
  const removeUI = doc => guard(() => doc?.querySelectorAll(`[${UI}]`).forEach(n => n.remove()));
  // Hidden, or behind a running game: nobody can see the pills, so do not walk the library.
  const idle = doc => !!doc && (doc.visibilityState === 'hidden' || (!!window.SteamUIStore?.MainRunningApp && !guard(() => doc.hasFocus(), true)));
  function renderUI() {
    if (renderTimer) { clearTimeout(renderTimer); renderTimer = 0; }
    if (disposed || !patch) return;
    const doc = desktopDoc();
    if (idle(doc)) return; // The next tick after Steam is back redraws current counts.
    if (doc !== observedDoc) { removeUI(observedDoc); attachObserver(doc); }
    if (!doc) return;
    const drives = driveList();
    if (drives.length < 2) { removeUI(doc); return; }
    if (!doc.getElementById('continue-drive-css') && doc.head) {
      const style = doc.createElement('style'); style.id = 'continue-drive-css'; style.setAttribute(UI, '1'); style.textContent = CONTINUE_DRIVE_CSS;
      doc.head.append(style);
    }
    const shelf = findShelfSlot(doc);
    if (shelf) {
      let wrap = shelf.row.querySelector(':scope > .continue-drv-shelf');
      if (!wrap) {
        wrap = doc.createElement('div'); wrap.className = 'continue-drv-shelf'; wrap.setAttribute(UI, '1');
        const lbl = doc.createElement('span'); lbl.className = 'continue-drv-lbl'; lbl.append(icon(doc));
        const text = doc.createElement('span'); text.className = 'continue-drv-lbl-text'; lbl.append(text);
        const pills = doc.createElement('div'); pills.className = 'continue-drv-pills';
        wrap.append(lbl, pills); shelf.after.insertAdjacentElement('afterend', wrap);
      }
      wrap.querySelector('.continue-drv-lbl-text').textContent = t('desktop_disk');
      fill(wrap.querySelector('.continue-drv-pills'), drives, patch.counts(shelfApps()));
    }
    const side = findSidebarSlot(doc);
    if (side) {
      let bar = side.col.querySelector(':scope > .continue-drv-sidebar');
      if (!bar) { bar = doc.createElement('div'); bar.className = 'continue-drv-sidebar'; bar.setAttribute(UI, '1'); side.after.insertAdjacentElement('afterend', bar); }
      fill(bar, drives, patch.counts(sidebarApps()));
    }
  }
  function scheduleRender() { if (!disposed && patch && !renderTimer) renderTimer = setTimeout(renderUI, 24); }
  function attachObserver(doc) {
    guard(() => observer?.disconnect()); observer = null; observedDoc = doc;
    if (!doc?.body) return;
    observer = guard(() => new (doc.defaultView?.MutationObserver || MutationObserver)(muts => {
      for (const m of muts) {
        if (m.target?.closest?.(`[${UI}]`)) continue;
        if (m.addedNodes?.length && [...m.addedNodes].every(n => n.nodeType === 1 && n.hasAttribute?.(UI))) continue;
        scheduleRender(); return;
      }
    }));
    observer?.observe(doc.body, {childList:true, subtree:true});
  }
  async function refresh(fromStore = false) {
    if (disposed || !patch) return;
    const ticket = ++revision;
    refreshedAt = Date.now();
    if (!fromStore) {
      try {
        const folders = await window.SteamClient?.InstallFolder?.GetInstallFolders?.();
        if (ticket !== revision) return;
        if (Array.isArray(folders)) rebuildSteamFolders(folders);
      } catch (_) {}
      if (ticket !== revision) return;
    }
    let data;
    try { data = await call('get_drive_filter'); } catch (_) {}
    if (ticket !== revision || !patch) return;
    // A failed request cannot confirm that any shortcut drive is still present.
    applyBackend(data);
    patch.notify(); scheduleRender();
  }
  function enable() {
    if (patch || disposed) return;
    patch = guard(patchFilters);
    if (!patch) return; // Steam changed its filter internals: stay native.
    syncFromStore();
    const installed = patch;
    folderReg = guard(() => window.SteamClient?.InstallFolder?.RegisterForInstallFolderChanges?.(() => {
      if (patch !== installed) return;
      syncFromStore(); patch.notify(); scheduleRender(); refresh();
    }));
    if (effective()) patch.notify();
    refresh(); renderUI();
  }
  function disable() {
    ++revision;
    clearInterval(timer); timer = null;
    if (renderTimer) { clearTimeout(renderTimer); renderTimer = 0; }
    guard(() => observer?.disconnect()); observer = null;
    removeUI(observedDoc); removeUI(desktopDoc()); observedDoc = null;
    const p = patch; patch = null;
    guard(() => typeof folderReg === 'function' ? folderReg() : folderReg?.unregister?.()); folderReg = null;
    rebuildSteamFolders([]); applyBackend({});
    p?.restore();
  }
  const onSettings = value => {
    const s = value || {};
    const next = normDrive(s.desktop_drive) || null;
    if (next !== active) { active = next; saved = next || ''; patch?.notify(); }
    if (!enabled()) { disable(); return; }
    if (!timer) timer = setInterval(tick, 1500);
    enable(); renderUI();
  };
  const onLanguage = () => { if (patch) renderUI(); };
  settingsListeners.add(onSettings); languageListeners.add(onLanguage);
  if (Object.keys(pluginSettings || {}).length) onSettings(pluginSettings);
  function tick() {
    if (disposed) return;
    if (!patch) { if (enabled()) enable(); if (!patch) return; }   // Steam's filter store can appear after our settings (cheap probe)
    if (idle(desktopDoc())) return;
    if (syncFromStore()) {
      // Some Steam builds silently update the store without a folder callback.
      patch.notify();
      refresh(true); // Invalidate older requests without re-reading a stale folder snapshot.
    } else if (Date.now() - refreshedAt > 120000) refresh();
    renderUI();
  }
  return {
    get active() { return effective(); },
    set: drive => choose(drive),
    drives: () => [...driveList()],
    counts: () => patch ? {shelf: patch.counts(shelfApps()), sidebar: patch.counts(sidebarApps())} : null,
    dispose() {
      if (disposed) return;
      disposed = true; disable();
      settingsListeners.delete(onSettings); languageListeners.delete(onLanguage);
    },
  };
}
try { window.__continueDriveFilter?.dispose?.(); } catch (_) {}
window.__continueDriveFilter = installDesktopDriveFilter();
// Bundle reload calls the previous unload first; chain cleanup so prototypes are always restored.
const __driveOriginalUnload = window.__ghPC.unload;
window.__ghPC.unload = function(...args) { try { window.__continueDriveFilter.dispose(); } catch (_) {} return __driveOriginalUnload.apply(this, args); };
