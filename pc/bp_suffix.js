// Public PC adapter: the shared production panel and Home; native controller glyphs.
const PC = { deckH: 534, footer: 0, playBar: 80, barGap: 12 };
Object.assign(I18N.en, { pc_continue: 'Continue' });
Object.assign(I18N.ru, { pc_continue: 'Продолжить' });
Object.assign(I18N.uk, { pc_continue: 'Продовжити' });
for (const _l of ['de', 'es', 'pt-br', 'zh-cn']) I18N[_l] = I18N[_l] || {};
Object.assign(I18N.de, { pc_continue: 'Fortsetzen' });
Object.assign(I18N.es, { pc_continue: 'Continuar' });
Object.assign(I18N['pt-br'], { pc_continue: 'Continuar' });
Object.assign(I18N['zh-cn'], { pc_continue: '继续' });
Object.assign(I18N["en"], {"update_result_updated": "Updated to {0}.", "update_result_rolled_back": "The update did not work, version {0} is back.", "update_result_failed": "Update failed. Running version: {0}.", "update_result_hint": "Press Install update again. If that does not help, run pc/diagnose.ps1 from the downloaded ZIP."});
Object.assign(I18N["ru"], {"update_result_updated": "Установлена версия {0}.", "update_result_rolled_back": "Обновление не удалось, вернулась версия {0}.", "update_result_failed": "Ошибка обновления. Текущая версия: {0}.", "update_result_hint": "Нажми «Установить обновление» ещё раз. Если не поможет, запусти pc/diagnose.ps1 из скачанного ZIP."});
Object.assign(I18N["uk"], {"update_result_updated": "Встановлено версію {0}.", "update_result_rolled_back": "Оновлення не вдалося, повернулася версія {0}.", "update_result_failed": "Помилка оновлення. Поточна версія: {0}.", "update_result_hint": "Натисни «Встановити оновлення» ще раз. Якщо не допоможе, запусти pc/diagnose.ps1 із завантаженого ZIP."});
Object.assign(I18N["de"], {"update_result_updated": "Auf {0} aktualisiert.", "update_result_rolled_back": "Das Update hat nicht geklappt, Version {0} ist wieder da.", "update_result_failed": "Update fehlgeschlagen. Aktuelle Version: {0}.", "update_result_hint": "Wähle noch einmal „Update installieren“. Wenn das nicht hilft, starte pc/diagnose.ps1 aus der heruntergeladenen ZIP-Datei."});
Object.assign(I18N["es"], {"update_result_updated": "Actualizado a {0}.", "update_result_rolled_back": "La actualización no funcionó; ha vuelto la versión {0}.", "update_result_failed": "Error de actualización. Versión actual: {0}.", "update_result_hint": "Pulsa otra vez «Instalar actualización». Si no ayuda, ejecuta pc/diagnose.ps1 del ZIP descargado."});
Object.assign(I18N["pt-br"], {"update_result_updated": "Atualizado para {0}.", "update_result_rolled_back": "A atualização não funcionou; a versão {0} voltou.", "update_result_failed": "Falha na atualização. Versão atual: {0}.", "update_result_hint": "Escolha de novo “Instalar atualização”. Se não resolver, execute pc/diagnose.ps1 do ZIP baixado."});
Object.assign(I18N["zh-cn"], {"update_result_updated": "已更新至 {0}。", "update_result_rolled_back": "更新未成功，已恢复到版本 {0}。", "update_result_failed": "更新失败。当前版本：{0}。", "update_result_hint": "请再次选择“安装更新”。如果仍不行，请运行已下载 ZIP 中的 pc/diagnose.ps1。"});
function pcGeometry(win) {
  const s = win.innerHeight / PC.deckH;
  return { s, rootH: win.innerHeight / s, barBottom: (PC.playBar + PC.barGap) / s, barRight: win.innerWidth / s - 28 };
}
function pcCss(g) {
  const hd = DFL.appDetailsHeaderClasses || {};
  const c = k => "." + (hd[k] || "gh-none");
  const play = `${PC.playBar}px`, foot = `${PC.footer}px`;
  // Clean Gameview (SuchMeme, as on the Deck: a transparent row, the logo stays in place): the header of the game fills the screen
  let css = `
.BasicUI ${c("TopCapsule")}{height:calc(100vh - ${play} - ${foot})}
${c("HeaderBackgroundImage")}{height:calc(100vh - ${foot})}
.BasicUI ${c("TopCapsule")}${c("FullscreenEnterStart")}{animation-name:gh-godown;animation-duration:1s}
.BasicUI ${c("TopCapsule")}${c("FullscreenEnterDone")}{height:58vw}
${c("TitleSection")}{padding:0}
${c("SVGTitle")}{background:rgba(14,20,27,.5);padding:10px 0 16px 24px;margin-bottom:-6px;width:100%}
@keyframes gh-godown{from{height:calc(100vh - ${play} - ${foot})}to{height:58vw}}
${c("TitleSection")}{background:rgba(14,20,27,.33)}
/* the row with Play is transparent: playBarCss() in index.js, shared with the Deck */
${c("BoxSizer")}{--logo-max-height:120px;top:calc(100vh - var(--logo-max-height) * 1.3 - ${play} - ${foot})!important;max-height:var(--logo-max-height)}
.${DFL.playSectionClasses?.MenuButton || "gh-none"}{border-radius:10px}
${HUB_LOOK_CSS}
/* the row of facts on the big screen: filled icons, lighter captions, thin lines between the cells */
.gh-fact{position:relative}
.gh-fact svg.gh-glyph{color:rgba(215,224,234,.72)}
.gh-fact .gh-icon-img{flex:none;object-fit:cover;border-radius:4px;filter:drop-shadow(0 2px 8px rgba(0,0,0,.6))}
.gh-fact .gh-icon-own{object-fit:contain;border-radius:0;filter:drop-shadow(0 2px 8px rgba(0,0,0,.75))}
.gh-fl{color:rgb(214,224,234)!important}
.gh-fact:not(.gh-rowstart)::before{content:"";position:absolute;left:-15px;top:50%;width:1px;height:38px;transform:translateY(-50%);
 background:linear-gradient(to bottom,transparent,rgba(214,224,234,.38),transparent)}
`;
  if (g) css += `
.gh-root{zoom:${g.s};height:${g.rootH}px!important;--gh-rail-limit:${48 / g.s}px}
.gh-factbar,.gh-shot{bottom:${g.barBottom}px!important}
`;
  return css;
}


// Vite clients draw the footer over the last 42px of the play row.
function PC_HOME_CSS() {
  return window.__continueVite?.ready ? "\n.BasicUI:has(.gh-root) #Footer{display:none!important}\n" : "";
}
// The home carousel no longer has a named CSS module, so the "Switch Like Home" theme is completed structurally:
// the panel that holds both the full-screen hero and the virtualised cover row.
function viteHomeCss(d) {
  if (!window.__continueVite?.ready || pluginSettings.pc_home === "native") return "";
  const themes = d.getElementById("continue-pc-themes")?.textContent || "";
  if (!themes.includes("/* Switch Like Home */")) return "";
  const friends = themes.includes("100vh - 40px - 14px)") ? 0 : 58;
  const row = ".BasicUI .Panel:has(> div img:is([src*='library_hero'],[src*='/hero4k/'],[data-continue-hero-original])) > div:has(> h2 + div > .Panel > .ReactVirtualized__Grid)";
  return `
.BasicUI:has(.Panel > div > h2 + div > .Panel > .ReactVirtualized__Grid) #Footer{display:none!important}
${row}{height:calc(100vh - ${54 + friends}px)!important;position:relative}
${row}>h2{display:none!important}
${row}>div>.Panel>.ReactVirtualized__Grid{position:absolute!important;left:0;bottom:0}
${row} .ReactVirtualized__Grid img{border-radius:9px}
#gh-homelive-text>div:nth-child(2){zoom:1.2!important;top:8vh!important}
#gh-homelive-text .gh-hl-logo{max-height:21vh!important;max-width:36vw!important}
`;
}
function pcGlobalCss() {
  const ab = DFL.appActionButtonClasses || {}, ft = DFL.footerClasses || {};
  const c = k => "." + (ab[k] || "gh-none");
  return `
${ft.BasicFooter ? `.${ft.BasicFooter}{display:none!important}` : ""}
${c("PlayButtonContainer")} ${c("ButtonChild")}{background:#fff!important;
 color:#0b1016!important;border-radius:3px!important;box-shadow:0 4px 16px rgba(0,0,0,.55),0 0 14px rgba(142,180,227,.25)!important;
 transition:background .18s,box-shadow .18s,transform .18s}
${c("PlayButtonContainer")} ${c("ButtonChild")} svg{color:#0b1016!important;fill:currentColor}
${c("PlayButtonContainer")} ${c("ButtonText")}{font-family:Georgia,"Noto Serif",serif!important;font-weight:700!important;
 letter-spacing:.22em!important;text-transform:uppercase!important;color:#0b1016!important}
${c("PlayButtonContainer")} ${c("ButtonChild")}.gpfocus,${c("PlayButtonContainer")} ${c("ButtonChild")}:hover{background:#fff!important;
 transform:translateY(-1px);box-shadow:0 6px 22px rgba(0,0,0,.6),0 0 24px rgba(142,180,227,.5)!important}
${c("PlayButtonContainer")}${c("Disabled")} ${c("ButtonChild")}{opacity:.55}
${PC_HOME_CSS()}
`;
}
let __ghGlobalStyle = null;
function ensureGlobalStyle() {
  try {
    const d = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow?.document;
    if (!d || !d.head) return;
    let st = d.getElementById("gh-pc-global");
    if (!st) { st = d.createElement("style"); st.id = "gh-pc-global"; d.head.appendChild(st); }
    const css = pcGlobalCss() + viteHomeCss(d);
    if (st.textContent !== css) st.textContent = css;
    __ghGlobalStyle = st;
  } catch (e) { log("page style", e); }
}


const __deckFitPanel = fitPanel;
fitPanel = function (el, bar, logo, width, shot, video) {
  __deckFitPanel(el, bar, logo, width, shot, video);
  const detail = el && video ? el.querySelector('.gh-detail') : null;
  if (!detail || detail.scrollHeight <= detail.clientHeight + 1) return;
  const available = FIT.barTop - FIT.top - FIT.gap;
  const scale = Number((el.style.transform.match(/scale\(([\d.]+)\)/) || [])[1]) || 1;
  const fits = () => el.offsetHeight * scale <= available;
  const setLogo = height => { if (logo) { logo.style.maxHeight = height / scale + 'px'; logo.style.maxWidth = FIT.logoW / scale + 'px'; } };
  setLogo(FIT.logoMin);
  let lines = Number(detail.style.webkitLineClamp) || 4;
  while (detail.scrollHeight > detail.clientHeight + 1 && lines < 20) {
    detail.style.webkitLineClamp = String(lines + 1);
    if (!fits()) { detail.style.webkitLineClamp = String(lines); break; }
    lines++;
  }
  for (const height of FIT.logoH) { setLogo(height); if (fits()) return; }
  setLogo(FIT.logoMin);
};

const __ghBlur = new WeakMap();
function pcBusy(doc) {
  if (gameRunning() || doc.visibilityState === 'hidden') return true;
  if (doc.hasFocus()) { __ghBlur.delete(doc); return false; }
  if (!__ghBlur.has(doc)) __ghBlur.set(doc, Date.now());
  return Date.now() - __ghBlur.get(doc) > 3000;
}
usePlaybackGate = function (videoRef, enabled) {
  useEffect(() => {
    if (!enabled) return;
    const motion = videoRef.current?.ownerDocument?.defaultView?.matchMedia?.("(prefers-reduced-motion: reduce)");
    const tick = () => {
      const video = videoRef.current;
      if (!video) return;
      if (motion?.matches || pcBusy(video.ownerDocument)) { if (!video.paused) video.pause(); }
      else if (video.paused) video.play().catch(() => {});
    };
    // React can swap the keyed <video>, and autoplay does not wait for the timer: gate every start at once.
    const video = videoRef.current, events = ['play', 'loadeddata'];
    events.forEach(name => video?.addEventListener(name, tick));
    motion?.addEventListener("change", tick);
    const timer = setInterval(tick, 1000); tick();
    return () => { clearInterval(timer); motion?.removeEventListener("change", tick); events.forEach(name => video?.removeEventListener(name, tick)); };
  });
};

// Reuse the production settings component through Steam's controller focusables.
// Startup-movie control lives in the Themes window on PC.
// UpdateRow from plugin/dist/index.js handles PC 1-click self-update (apply_pc_update + pc_update_status).
StartupMovieToggle = () => null;

const F = DFL.Focusable;
// The controls the Deck panel is made of, drawn like the rest of the PC settings: one toggle, one button, one row of choices.
const pcNote = p => p.description ? h('small', null, p.description) : null;
DFL.PanelSection = p => h('section', null, p.title ? h('h3', null, p.title) : null, p.children);
DFL.PanelSectionRow = p => h('div', { className: 'cps-part' }, p.children);
DFL.ButtonItem = p => {
  const button = h(PcSettingsButton, { onClick: p.onClick, disabled: !!p.disabled, label: p['aria-label'] || p.label }, p.children);
  return p.description ? h('div', { className: 'cps-row' }, h('div', { className: 'cps-label' }, pcNote(p)), button) : h('div', { className: 'cps-item' }, button);
};
DFL.ToggleField = p => {
  const state = psText(p.checked ? 'on' : 'off');
  return h('div', { className: 'cps-row' }, h('div', { className: 'cps-label' }, p.label, pcNote(p)),
    h(PcSettingsButton, { onClick: () => p.onChange?.(!p.checked), selected: !!p.checked, disabled: !!p.disabled, label: p.label + ': ' + state }, state));
};
DFL.TextField = function PcTextField(p) {
  const ref = useRef(null);
  const focus = () => { if (!p.disabled && ref.current) ref.current.focus(); };
  return h('div', { className: 'cps-field' },
    p.label ? h('div', { className: 'cps-field-label' }, p.label) : null,
    h(F, { className: 'cps-input-wrap', tabIndex: p.disabled ? -1 : 0, onActivate: focus, onClick: focus },
      h('input', {
        ref,
        type: p.bIsPassword ? 'password' : (p.type || 'text'),
        value: p.value ?? '',
        placeholder: p.placeholder,
        'aria-label': p['aria-label'] || p.label,
        maxLength: p.maxLength,
        disabled: !!p.disabled,
        autoComplete: p.autoComplete,
        spellCheck: p.spellCheck,
        style: p.style,
        onChange: p.onChange,
      })),
    pcNote(p));
};
DFL.DropdownItem = p => h('div', { className: 'cps-row choices' }, h('div', { className: 'cps-label' }, p.label, pcNote(p)),
  h(F, { className: 'cps-choices', 'flow-children': 'row' }, ...p.rgOptions.map(o =>
    h(PcSettingsButton, { key: String(o.data), selected: o.data === p.selectedOption, disabled: !!p.disabled, onClick: () => p.onChange?.(o) }, o.label))));
function openPcSettings(section='start', page=0, origin) {
  const initialSection=['start','library','card','backgrounds','music','appearance','connections'].includes(section)?section:'start';
  showPcDialog(h(PcSettings,{initialSection,page}), 'Continue?', origin);
}
// Quick menu of one game's page. The fields of the save are switched in the game's card layout, the same as in the settings;
// the other lines of the panel are a choice of Big Picture alone and are filtered here, before fitBar measures the row.
const bpFieldCatalog = new Map(), bpFieldListeners = new Set();
function bpBroadcast(id) {
  for (const fn of bpFieldListeners) fn(String(id));
}
function bpFieldText() {
  const own = {
    en:['Reset','What happened last time','Controls','Trophies','Could not save'],
    ru:['Сбросить','Что было в прошлый раз','Управление','Трофеи','Не удалось сохранить'],
    uk:['Скинути','Що було минулого разу','Керування','Трофеї','Не вдалося зберегти'],
    de:['Zurücksetzen','Was letztes Mal passiert ist','Steuerung','Trophäen','Speichern fehlgeschlagen'],
    es:['Restablecer','Qué pasó la última vez','Controles','Trofeos','No se pudo guardar'],
    'pt-br':['Redefinir','O que aconteceu da última vez','Controles','Troféus','Não foi possível salvar'],
    'zh-cn':['重置','上次的变化','操作','奖杯','保存失败']
  };
  const [reset,session,controls,trophies,failed] = own[LANGUAGE] || own.en;
  return {title:t('card_layout_title'),...cardLineNames(),reset,session,controls,trophies,failed};
}
const bpStorageKey = id => 'continue.bigpicture.fields.v1.' + id;
const bpGamepadWindow = () => window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance;
function bpPreferences(id) {
  try {
    const value = JSON.parse(bpGamepadWindow().BrowserWindow.localStorage.getItem(bpStorageKey(id)));
    if (value && typeof value === 'object' && !Array.isArray(value)) return value;
  } catch (_) {}
  return {};
}
function useBpChanges(id) {
  const [, redraw] = useState(0);
  useEffect(() => {
    const update = changed => { if (changed === String(id)) redraw(v => v + 1); };
    bpFieldListeners.add(update);
    return () => bpFieldListeners.delete(update);
  },[id]);
}
function bpChooseFields(tree, prefs, fields, text) {
  const kids = node => [node?.props?.children].flat(Infinity).filter(Boolean);
  const has = (node, cls) => String(node?.props?.className || '').split(/\s+/).includes(cls);
  const labelOf = node => {
    if (!node?.props) return '';
    if (has(node,'gh-fl')) return kids(node).filter(x => typeof x === 'string').join('').trim();
    for (const child of kids(node)) {
      const label = labelOf(child);
      if (label) return label;
    }
    return '';
  };
  const enabled = (key,label) => {
    if (!fields.some(item => item.key === key)) fields.push({key,label});
    return prefs[key] !== false;
  };
  const section = { 'gh-kicker':[1,'place'],'gh-title':[1,'place'],'gh-sub':[2,'chapter'],'gh-detail':[3,'objective'],'gh-shot':[4,'shot'],
    'gh-session-recap':[9,'session'],'gh-resume-controls':[10,'controls'] };
  function keep(child) {
    for (const [cls,[n,line]] of Object.entries(section)) {
      if (has(child,cls)) return enabled('part.'+n,text[line]);
    }
    return true;
  }
  if (!has(tree,'gh-root') || !React.cloneElement) return tree;
  // Empty slots stay in place: without them a background appearing or leaving shifts its siblings, and React
  // hands the shade the text column's element together with its fitted inline width.
  const slots = node => [node.props.children].flat(Infinity).map(child => child && keep(child) ? child : null);
  const contents = slots(tree).map(node => {
    if (has(node,'gh-panel')) return React.cloneElement(node,null,...slots(node));
    if (!has(node,'gh-factbar')) return node;
    const visible = kids(node).filter(cell => {
      if (cell.props['data-fact']) return true;   // a field of the save: the card already comes without what is off
      const label = typeof TrophyPill === 'function' && cell.type === TrophyPill ? text.trophies : labelOf(cell);
      const semantic = cell.props['data-bp-field'] || (typeof TrophyPill === 'function' && cell.type === TrophyPill ? 'trophies_label' : null);
      if (!semantic) return true; // Unknown content has no proven identity: leave it visible.
      const key = 'field.' + semantic;
      if (!(key in prefs)) {
        const labels = [label, ...Object.values(I18N).map(words => words[semantic]).filter(v => typeof v === 'string')];
        for (const oldLabel of labels) {
          let hash = 5381;
          for (const ch of oldLabel.replace(/\d+/g,'#')) hash = (hash * 33 ^ ch.charCodeAt(0)) >>> 0;
          const legacy = 'field.' + hash + '.0';
          if (legacy in prefs) { prefs[key] = prefs[legacy]; break; }
        }
      }
      return enabled(key,label);
    });
    return visible.length ? React.cloneElement(node,null,...visible) : null;
  });
  return React.cloneElement(tree,null,...contents);
}
function PcFieldPanel(props) {
  const id = String(props.appid);
  useBpChanges(id);
  // Run the existing panel hooks in this component, even during loading.
  const tree = GameHubPanel(props);
  const fields = [];
  const prefs = bpPreferences(id), before = JSON.stringify(prefs);
  const filtered = bpChooseFields(tree,prefs,fields,bpFieldText());
  const migrated = JSON.stringify(prefs);
  useEffect(() => {
    if (before !== migrated) {
      try { bpGamepadWindow().BrowserWindow.localStorage.setItem(bpStorageKey(id),migrated); } catch (_) {}
    }
  },[id,migrated]);
  const signature = JSON.stringify(fields);
  useEffect(() => {
    if (!fields.length) return;
    bpFieldCatalog.set(id,fields);
    bpBroadcast(id);
    return () => {
      if (bpFieldCatalog.get(id) === fields) { bpFieldCatalog.delete(id); bpBroadcast(id); }
    };
  },[id,signature]);
  return filtered;
}
const BP_DIALOG_CSS = `.cb-options{width:min(445px,74vw);color:#f4f8ff;padding:12px 18px}
.cb-options h2{font-size:22px;font-weight:500;margin:0 0 14px}.cb-list{max-height:54vh;overflow:auto;scrollbar-width:thin}
.cb-field{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:11px 14px;margin-bottom:4px;background:#ffffff10;border-radius:4px;font-size:17px;cursor:pointer}
.cb-field.gpfocus,.cb-field:hover,.cb-field:focus{color:#102233;background:#dae9f6}
.cb-field span{display:grid;place-items:center;width:18px;height:18px;border:1px solid currentColor;border-radius:3px;line-height:1;flex:none}
.cb-field[aria-checked=true] span{background:#80c7f6;color:#102233;border-color:transparent}
.cb-details{margin:0 0 12px}.cb-details small{display:block;margin:0 0 6px;color:#b5c3d0;font-size:14px}.cb-details>div{display:flex;gap:4px}
.cb-details .cb-field{flex:1;justify-content:center;margin:0;padding:9px 8px;text-align:center}
.cb-details .cb-field[aria-checked=true]:not(.gpfocus,:hover,:focus){background:#80c7f633;box-shadow:inset 0 0 0 1px #80c7f6}`;
function BpFieldDialog({appid,closeModal}) {
  const id = String(appid), text = bpFieldText();
  useBpChanges(id);
  const prefs = bpPreferences(id), fields = bpFieldCatalog.get(id) || [];
  const [card,setCard] = useState(null), [failed,setFailed] = useState(false), [feedback,setFeedback] = useState({});
  const last = useRef({});
  useEffect(()=>{const sync=changed=>{if(String(changed)===id)setFeedback(cardFieldFeedback.get(id)||{});};
    sync(id);cardFieldFeedbackListeners.add(sync);return()=>cardFieldFeedbackListeners.delete(sync);},[id]);
  useEffect(() => {
    let alive = true;
    const name = window.appStore?.GetAppOverviewByAppID?.(Number(id))?.display_name || '';
    const load = changed => {
      if (changed != null && String(changed) !== id) return;
      localizedCall('get_card',Number(id),name).then(next => { if (alive) setCard(next); }).catch(() => {});
    };
    load(); sourceListeners.add(load);
    return () => { alive = false; sourceListeners.delete(load); };
  },[id]);
  const once = (key,work) => () => {   // one pad press can arrive as both click and activate
    if (last.current.key === key && Date.now()-last.current.at < 160) return;
    last.current = {key,at:Date.now()};
    work();
  };
  const save = (key,value) => {
    try {
      const store = bpGamepadWindow().BrowserWindow.localStorage;
      if (key) store.setItem(bpStorageKey(id),JSON.stringify({...bpPreferences(id),[key]:value}));
      else store.removeItem(bpStorageKey(id));
      setFailed(false); bpBroadcast(id);
    } catch (_) { setFailed(true); }
  };
  const change = (action,key,value) => changeCardFields(Number(id),action,key,value).then(() => setFailed(false),() => setFailed(true));
  const row = (key,label,work,checked,role = 'checkbox') => h(DFL.Focusable,{
    key,'data-field':key,className:'cb-field',role:checked == null ? 'button' : role,'aria-checked':checked,
    onClick:once(key,work),onActivate:once(key,work),onGamepadFocus:e => e?.currentTarget?.scrollIntoView?.({block:'nearest'})
  },label,checked == null || role === 'radio' ? null : h('span',{'aria-hidden':true},checked ? '✓' : ''));
  const lines = own => fields.filter(({key}) => own === /^part\.[1-4]$/.test(key)).map(({key,label}) => {
    const on = prefs[key] !== false;
    return row(key,label,() => save(key,!on),on);
  });
  const facts = cardFieldRows(card);
  return h(DFL.ModalRoot,{closeModal,onCancel:closeModal,bAllowFullSize:true},
    h(DFL.Focusable,{className:'cb-options','flow-children':'column'},
      h('style',null,BP_DIALOG_CSS),
      h('h2',null,text.title),h('h3',null,t('quick_saved_scope')),
      facts.length ? h('div',{className:'cb-details'},h('small',null,t('card_details')),h('small',null,t('quick_preset_hint')),
        h(DFL.Focusable,{'flow-children':'row',role:'radiogroup','aria-label':t('card_details')},...cardDetailChoices().map(([level,label]) =>
          row('details.' + level,label,() => change('details',null,level),card.card_details === level,'radio')))) : null,
      h(DFL.Focusable,{className:'cb-list','flow-children':'column'},
        ...facts.map(f => row('fact.' + f.id,f.label,() => change('toggle',f.id,!f.on),f.on)),
        facts.length?row('reset-fields',t('quick_reset_fields'),() => change('details',null,null)):null,
        h('h3',null,t('quick_view_scope')),...lines(true),...lines(false),
        row('reset-view',t('quick_reset_view'),() => save(null))),
      feedback.pending?h('small',{role:'status'},t('quick_saving')):null,
      failed || feedback.error ? h('small',{role:'alert'},text.failed) : null));
}
let bpFieldOpenAt = 0;
function BpFieldButton({appid}) {
  useBpChanges(appid);
  if (!bpFieldCatalog.get(String(appid))?.length || !DFL.showModalRaw || !DFL.ModalRoot) return null;
  const title = bpFieldText().title;
  const open = () => {
    const win = bpGamepadWindow();
    if (!win || Date.now()-bpFieldOpenAt < 400) return;
    bpFieldOpenAt = Date.now();
    showPcDialog(h(BpFieldDialog,{appid}),title,win,{strTitle:title});
  };
  return h(DFL.Focusable,{className:DFL.playSectionClasses?.MenuButton || '',role:'button',title,'aria-label':title,
      onClick:open,onActivate:open,style:{marginRight:'10px',display:'flex',alignItems:'center',justifyContent:'center'}},
    h('svg',{viewBox:'0 0 24 24','aria-hidden':true,stroke:'currentColor',strokeWidth:1.8,strokeLinecap:'round',style:{width:'25px',height:'25px',fill:'none'}},
      h('path',{d:'M3 7h4m5 0h9M3 17h9m5 0h4M12 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M17 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',style:{fill:'none'}})));
}

// Scene button: only for a game whose installed pack offers a real choice.
function BpSceneDialog({appid,closeModal}) {
  const v = useViewing(), options = v?.appid === appid ? bpSceneChoices(v.media) : [];
  return h(DFL.ModalRoot,{closeModal,onCancel:closeModal,bAllowFullSize:true},
    h(DFL.Focusable,{className:'cb-options','flow-children':'column'},
      h('style',null,BP_DIALOG_CSS),h('h2',null,t('scene_change')),h('small',null,t('quick_scene_scope')),
      h(DFL.Focusable,{className:'cb-list','flow-children':'column'},options.map(({data,label}) => {
        const pick = () => bpPickScene(appid,data);
        return h(DFL.Focusable,{key:data,'data-field':'scene.'+data,className:'cb-field',role:'radio','aria-checked':v.mode === data,onClick:pick,onActivate:pick,
          onGamepadFocus:e => e?.currentTarget?.scrollIntoView?.({block:'nearest'})},label,h('span',{'aria-hidden':true},v.mode === data ? '✓' : ''));
      }))));
}
const bpSceneChoices = media => {
  const scenes = sceneOptions(media);
  return scenes.length ? [{data:'auto',label:BG_LABELS.auto.label},...scenes] : [];
};
let bpScenePickAt = 0;
function bpPickScene(appid,mode) {   // one pad press can arrive as both click and activate
  if (Date.now()-bpScenePickAt < 250) return;
  bpScenePickAt = Date.now();
  setGameBackground(appid,mode);
}
function BpSceneButton({appid}) {
  useLanguage();
  const v = useViewing(), id = Number(appid);
  const scenes = v?.appid === id ? sceneOptions(v.media) : [];
  const ready = scenes.length > 1;
  useEffect(() => {
    const win = bpGamepadWindow()?.BrowserWindow;
    if (!ready || !win) return;
    const key = e => {   // Vite-based Steam swallows keydown in gamepad mode, so listen for the release
      if (e.key !== 'F8' || e.altKey || e.ctrlKey || e.shiftKey || e.metaKey || uiBusy(win.document) || viewing?.appid !== id) return;
      if (/^(input|textarea|select)$/i.test(e.target?.tagName || '')) return;
      const list = sceneOptions(viewing.media);
      if (!list.length) return;
      e.preventDefault();
      bpPickScene(id,list[(list.findIndex(o => o.data === viewing.mode)+1) % list.length].data);
    };
    win.addEventListener('keyup',key,true);
    return () => win.removeEventListener('keyup',key,true);
  },[id,ready]);
  if (!ready || !DFL.showModalRaw || !DFL.ModalRoot) return null;
  const title = t('scene_change') + ' (F8)';
  const open = () => {
    const win = bpGamepadWindow();
    if (!win || Date.now()-bpFieldOpenAt < 400) return;
    bpFieldOpenAt = Date.now();
    showPcDialog(h(BpSceneDialog,{appid:id}),title,win,{strTitle:title});
  };
  return h(DFL.Focusable,{className:DFL.playSectionClasses?.MenuButton || '',role:'button',title,'aria-label':title,
      onClick:open,onActivate:open,style:{marginRight:'10px',display:'flex',alignItems:'center',justifyContent:'center'}},
    h('svg',{viewBox:'0 0 24 24','aria-hidden':true,stroke:'currentColor',strokeWidth:1.8,strokeLinecap:'round',strokeLinejoin:'round',style:{width:'25px',height:'25px',fill:'none'}},
      h('path',{d:'M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 5M17.5 9a1.3 1.3 0 1 1-2.6 0 1.3 1.3 0 1 1 2.6 0',style:{fill:'none'}})));
}

const __sharedButtons = HubAppButtons;
HubAppButtons = function () {
  const cls = DFL.playSectionClasses?.MenuButton || '';
  return h(React.Fragment, null, h(__sharedButtons), h(BpSceneButton,{appid:currentAppId()}), h(BpFieldButton,{appid:currentAppId()}), h(F, { className: cls, role: 'button', 'aria-label': 'Continue?',
    onActivate: openPcSettings, onClick: openPcSettings }, h('span', { style: { fontSize: 23 } }, '…')));
};

const PAD_PS = new Set([16, 18]), PAD_FULL = 1;
const pcVisualSubscribers=new Set();
function pcSubscribeVisualSettings(listener) {
  pcVisualSubscribers.add(listener);settingsListeners.add(listener);
  return()=>{pcVisualSubscribers.delete(listener);settingsListeners.delete(listener);};
}
function pcRestoreVisualSettings() {
  for(const listener of pcVisualSubscribers){
    settingsListeners.delete(listener);
    try{listener({...pluginSettings,pc_glyphs:'native',pc_pads:'native'});}catch{}
  }
  pcVisualSubscribers.clear();
}
function isPadFeature(c) { return c && c.props && typeof c.props.feature === "number" && "minimode" in c.props && "overview" in c.props; }
function padShown(c) {  // Steam's component decides by itself whether the game supports a feature: render() → null when it does not
  try { return c.type?.prototype?.render ? c.type.prototype.render.call({ props: c.props }) != null : true; } catch (e) { return true; }
}
function pcPadIcons(kids,family=pluginSettings.pc_pads) {
  if(family==='native')return kids;
  if(PC_CONTROLLER_FAMILIES.includes(family))return kids.filter(padShown).map((c,i)=>h('span',{key:'continue-support-'+i,style:{position:'relative',display:'inline-flex'}},h('span',{style:{opacity:0}},c),h('img',{src:pcSupportGlyph(family),alt:'',style:{position:'absolute',inset:0,width:'100%',height:'100%',pointerEvents:'none'}})));
  const ps = kids.filter(c => PAD_PS.has(c.props.feature) && padShown(c));
  return ps.length ? ps : kids.filter(c => c.props.feature === PAD_FULL && padShown(c)).slice(0, 1);
}
function PcSupportFeatures({kids}) {
  const [settings,setSettings]=useState(pluginSettings);
  useEffect(()=>pcSubscribeVisualSettings(setSettings),[]);
  return h(React.Fragment,null,...pcPadIcons(kids,settings.pc_pads));
}

// The page of a game opens at its top. Steam remembers how far every page was scrolled: once somebody went down, the game always opened in an empty
// place. For the first 1.5 s the page goes back up while the focus is on the buttons of the header, that is, while the player has not gone anywhere.
function useScrollTop(appid, anchorRef) {
  useEffect(() => {
    const el = anchorRef.current;
    const w = el?.ownerDocument?.defaultView;
    if (!w) return;
    const doc = el.ownerDocument;
    const cls = DFL.appDetailsClasses?.ScrollContainer;
    let sc = cls && el.closest("." + cls);
    if (!sc) {
      sc = el.parentElement;
      while (sc && !/auto|scroll/.test(w.getComputedStyle(sc).overflowY)) sc = sc.parentElement;
    }
    if (!sc) return;
    const head = [DFL.basicAppDetailsSectionStylerClasses?.PlaySection,
      DFL.basicAppDetailsSectionStylerClasses?.AppButtons,
      DFL.appActionButtonClasses?.PlayButtonContainer, DFL.playSectionClasses?.StatusAndStats]
      .filter(Boolean).map(c => "." + c).concat(".gh-root").join(",");
    let moved = false;
    const stop = () => { moved = true; };
    const top = () => {
      if (moved || !el.isConnected || !sc.scrollTop) return;
      const a = doc.activeElement;
      if (!a || a === doc.body || a.closest?.(head))
        sc.scrollTo({top:0,behavior:"instant"});
    };
    const events = ["wheel","touchstart","pointerdown","keydown"];
    events.forEach(k => doc.addEventListener(k, stop, true));
    const detach = () => events.forEach(k => doc.removeEventListener(k, stop, true));
    const ts = [0, 80, 250, 600, 1000, 1500].map(ms => setTimeout(top, ms));
    ts.push(setTimeout(detach, 1550));
    return () => { detach(); ts.forEach(clearTimeout); };
  }, [appid]);
}


function PcPageInner({ appid }) {
  const ref = useRef(null), [geometry, setGeometry] = useState(null);
  useScrollTop(appid, ref);
  useContinueLabel(appid, ref);
  const themeCss = useHubThemeCss(appid, ref, geometry ? geometry.s * PC.deckH : 0);
  useLayoutEffect(() => {
    const win = ref.current?.ownerDocument?.defaultView;
    if (!win) return;
    const update = () => setGeometry(pcGeometry(win)); update();
    win.addEventListener('resize', update);
    return () => win.removeEventListener('resize', update);
  }, []);
  if (geometry) { FIT.rootH = geometry.rootH; FIT.barBottom = geometry.barBottom; FIT.barRight = geometry.barRight; useHubLook(true); }
  return h(React.Fragment, null, h('style', { ref }, pcCss(geometry)), geometry ? h(PcFieldPanel, { appid }) : null, themeCss ? h('style', null, themeCss) : null);
}
const __ghSwap = new Set();
function PcPage({ appid }) {
  const [next, setNext] = useState(null);
  useEffect(() => { const update = page => setNext(() => page); __ghSwap.add(update); return () => __ghSwap.delete(update); }, []);
  return h(ContinueBoundary, { appid }, next ? h(next, { appid }) : h(PcPageInner, { appid }));
}
const PC_PLAY_LABELS = new Set(['Play', 'Играть', 'Грати', 'Spielen', 'Jugar', 'Jogar', '开始游戏']);
const __ghContinue = new Set(), __pcOriginalLabels = new Map();
function playLabelFix(doc, appid) {
  const cls = DFL.appActionButtonClasses?.ButtonText;
  if (!cls || !__ghContinue.has(appid)) return;
  doc.querySelectorAll('.' + cls).forEach(node => {
    if (!PC_PLAY_LABELS.has(node.textContent.trim())) return;
    if (!__pcOriginalLabels.has(node)) __pcOriginalLabels.set(node, node.textContent);
    node.textContent = t('pc_continue');
  });
}
function useContinueLabel(appid, anchorRef) {
  useEffect(() => {
    let alive = true;
    __ghContinue.delete(appid);
    call('get_card', appid).then(card => {
      if (!alive || !(card?.continue_available ?? !!card?.block?.title)) return;
      __ghContinue.add(appid);
      const doc = anchorRef.current?.ownerDocument;
      if (doc) playLabelFix(doc, appid);
    }).catch(() => {});
    return () => { alive = false; };
  }, [appid]);
}
function patchAppPagePC() {
  return keepJsxLayer('pc-page', (fn, type, props, key) => {
    const inner = DFL.appDetailsClasses?.InnerContainer, text = DFL.appActionButtonClasses?.ButtonText;
    if (props && Array.isArray(props.children) && props.children.length > 1 && props.children.every(isPadFeature)) {
      props = { ...props, children: [h(PcSupportFeatures,{kids:props.children})] };
    } else if (props && PC_PLAY_LABELS.has(props.children) && text && typeof props.className === 'string'
        && props.className.split(' ').includes(text) && __ghContinue.has(currentAppId())) {
      props = { ...props, children: t('pc_continue') };
    } else if (inner && props && Array.isArray(props.children) && typeof props.className === 'string'
        && props.className.split(' ').includes(inner)) {
      const appid = currentAppId();
      if (appid && !props.children.some(child => child?.key === 'continue-panel')) {
        const children = props.children.slice(); children.splice(1, 0, h(PcPage, { key: 'continue-panel', appid }));
        props = { ...props, children };
      }
    }
    return fn.call(this, type, props, key);
  });
}
const PS_TYPES = new Set([33, 34, 45, 48]), PS5 = 45;
function PcControllerSymbols({component,original}) {
  const [settings,setSettings]=useState(pluginSettings);
  useEffect(()=>pcSubscribeVisualSettings(setSettings),[]);
  let props=original;
  if(settings.pc_glyphs==='owner')try{
    const find=typeof __ghBoot!=='undefined'&&__ghBoot.glyphFind;
    if(!PS_TYPES.has(original.controllerType)&&(!find||find(original.controllerSource,original.controllerModeInput,PS5,original.controllerStyle,original.knockout)))props={...original,controllerType:PS5};
  }catch(error){log('glyph',error);}
  return h(component,props);
}
const HOME_TABS = new Set(['WhatsNew', 'Friends', 'Recommended']);
function patchPcVisuals() {
  return keepJsxLayer('pc-visuals', (fn, type, props, key) => {
    if(props&&typeof props.controllerType==='number'&&props.controllerSource!==undefined&&props.controllerModeInput!==undefined)
      return fn.call(this,PcControllerSymbols,{component:type,original:props},key);
    if(type==='img'&&typeof props?.src==='string'){
      const src=pcControllerGlyph(props.src,pluginSettings.pc_glyphs);
      if(src)props={...props,src,'data-continue-glyph-source':props.src};
    }
    if (props && pluginSettings.pc_glyphs === 'owner') {
      try {
        if (type === 'img' && typeof props.src === 'string' && props.src.includes('/steaminputglyphs/xbox_button_logo.svg'))
          props = { ...props, src: props.src.replace('xbox_button_logo.svg', 'ps4_button_logo.svg') };
      } catch (error) { log('glyph', error); }
    }
    if (Array.isArray(props?.children)) { const menu = withThemesItem(props.children); if (menu) props = { ...props, children: menu }; }
    if (Array.isArray(props?.children) && !props.children.some(child => child?.key === 'continue-themes')) {
      const nested = props.children.findIndex(Array.isArray);
      const menu = nested >= 0 ? withThemesItem(props.children[nested]) : null;
      if (menu) props = { ...props, children: props.children.map((child, i) => i === nested ? menu : child) };
    }
    if (pluginSettings.pc_home !== 'native' && type === 'img' && typeof props?.src === 'string') {
      const large = hero4k(props.src); if (large) props = { ...props, 'data-continue-hero-original': props.src, src: large };
    }
    if (pluginSettings.pc_home !== 'native' && Array.isArray(props?.tabs) && props.tabs.some(tab => HOME_TABS.has(tab.id))) return null;
    return fn.call(this, type, props, key);
  });
}
function _pcEncodeCanvasBmp24(cv) {
  const w = cv.width, h = cv.height;
  const ctx = cv.getContext('2d');
  if (!ctx || !Number.isInteger(w) || !Number.isInteger(h) || w < 16 || h < 16 || w > 1920 || h > 1920) return null;
  const rgba = ctx.getImageData(0, 0, w, h).data;
  const stride = ((w * 3 + 3) & ~3);
  const imgSize = stride * h;
  if (54 + imgSize > 8 * 1024 * 1024) return null;
  const buf = new ArrayBuffer(54 + imgSize);
  const dv = new DataView(buf);
  const u8 = new Uint8Array(buf);
  dv.setUint8(0, 0x42); dv.setUint8(1, 0x4D);
  dv.setUint32(2, 54 + imgSize, true);
  dv.setUint32(10, 54, true);
  dv.setUint32(14, 40, true);
  dv.setInt32(18, w, true);
  dv.setInt32(22, h, true);
  dv.setUint16(26, 1, true);
  dv.setUint16(28, 24, true);
  dv.setUint32(34, imgSize, true);
  for (let y = 0; y < h; y++) {
    const srcRow = (h - 1 - y) * w * 4;
    let dst = 54 + y * stride;
    for (let x = 0; x < w; x++) {
      const s = srcRow + x * 4;
      u8[dst++] = rgba[s + 2];
      u8[dst++] = rgba[s + 1];
      u8[dst++] = rgba[s];
    }
  }
  let bin = '';
  for (let i = 0; i < u8.length; i += 8192) bin += String.fromCharCode(...u8.subarray(i, i + 8192));
  return btoa(bin);
}
function _pcArtMatches(src, doc, aid) {
  try {
    const owner = src?.closest?.('.gh-root');
    let explicitOwner = false, identified = false;
    const matches = id => /^\d+$/.test(id) && Number(id) === Number(aid);
    // Route/context alone cannot prove which pixels a cached node contains.
    for (const node of new Set([src, owner])) {
      for (const attr of ['data-appid', 'data-continue-appid']) {
        const id = node?.getAttribute?.(attr);
        if (id == null) continue;
        if (!matches(id)) return false;
        explicitOwner = true;
      }
    }
    // Check both the loaded and requested URL: Steam may update src before
    // currentSrc, or replace a hero while keeping its original source marker.
    if (src?.currentSrc && src.src && src.currentSrc !== src.src) return false;
    const loaded = src?.currentSrc || src?.src;
    for (const raw of new Set([loaded, src?.getAttribute?.('data-continue-hero-original')])) {
      if (!raw) continue;
      const url = new URL(raw, doc.baseURI || 'https://steamloopback.host/');
      if (url.protocol === 'data:' || url.protocol === 'blob:') continue;
      const path = decodeURIComponent(url.pathname);
      for (const id of path.matchAll(/\/(?:apps|assets|hero4k|media)\/(\d+)(?=[/_.-]|$)/gi)) {
        if (!matches(id[1])) return false;
        if (raw === loaded) identified = true;
      }
      for (const [key, id] of url.searchParams) {
        if (key.toLowerCase() !== 'appid') continue;
        if (!matches(id)) return false;
        if (raw === loaded) identified = true;
      }
    }
    const continued = owner || src?.matches?.('video.continue-desktop-video, .gh-bg, .gh-logo, .gh-root');
    return explicitOwner || (identified && !continued);
  } catch { return false; }
}
function _pcCurtainProtected(card) {
  const ids = card?.content_descriptors?.ids;
  return !!(card?.sfw_pending || card?.sfw_hidden || card?.sfw_suppressed || card?.adult_game
    || card?.is_adult || (Array.isArray(ids) && ids.some(id => String(id) === '3' || String(id) === '4')));
}
// A BP root can disappear on suppression while Steam's native art stays mounted.
// Keep only IDs and request numbers, never the card or its save text.
const _pcCurtainBlocked = new Map();
const _pcCurtainConfirmed = new Set();
let _pcCurtainSfwStart = null;
function _pcCurtainReply(value, pending, sequence) {
  const requestedAppid = pending.curtainAppid;
  const aid = Number(value?.appid ?? requestedAppid);
  if (!Number.isInteger(aid) || aid <= 0) return;
  // An older card may arrive after a newer suppression on the other surface.
  if (sequence < _pcCurtainBlocked.get(aid)) return;
  if (_pcCurtainProtected(value)) {
    _pcCurtainConfirmed.delete(aid);
    _pcCurtainBlocked.set(aid, sequence);
    _pcReleaseCurtain(aid);
  } else if (pending.curtainCard && requestedAppid === aid && value?.progress_state) {
    if (pluginSettings?.sfw_mode === true) {
      if (_pcCurtainSfwStart === null || sequence <= _pcCurtainSfwStart ||
          sfwSuppressed(aid, value, pluginSettings)) return;
      _pcCurtainConfirmed.add(aid);
    }
    _pcCurtainBlocked.delete(aid);
  }
}
function _pcCurtainStyle(doc, aid) {
  if (typeof pluginSettings !== 'undefined' && pluginSettings?.sfw_mode === true &&
      !_pcCurtainConfirmed.has(aid)) return null;
  const desktop = typeof window === 'undefined' ? null : window.__continueDesktopPage?.launchContext?.();
  if ((desktop?.appid === aid && desktop.suppressed) || _pcCurtainBlocked.has(aid)
      || (typeof sfwKnownAdult !== 'undefined' && sfwKnownAdult.has(String(aid)))
      || (typeof sfwSuppressed === 'function' && sfwSuppressed(aid, null, pluginSettings))) return null;
  const ownDesktop = desktop?.doc === doc && desktop.appid === aid ? desktop : null;
  const root = doc?.querySelector?.('.gh-root[data-appid="' + aid + '"]');
  const node = ownDesktop ? ownDesktop.overlay || ownDesktop.hero : root;
  const css = node && doc.defaultView?.getComputedStyle?.(node)?.getPropertyValue?.('--cd-accent')?.trim();
  const theme = typeof PC_GAME_STYLES !== 'undefined' && PC_GAME_STYLES[aid]?.accent;
  const accent = [css, theme].find(c => typeof c === 'string' && /^#[a-f0-9]{6}$/i.test(c)) || '#7ec0ff';
  const text = ownDesktop ? ownDesktop.subtitle : root?.dataset?.progressState === 'ready'
    ? root.querySelector('.gh-panel .gh-title')?.textContent : null;
  const line = typeof text === 'string' ? text.replace(/[\s\x00-\x1f\x7f]+/g, ' ').trim() : '';
  const chars = Array.from(line);
  const subtitle = chars.length > 72 ? chars.slice(0, 71).join('').trimEnd() + '…' : line;
  return {ownDesktop, root, accent, subtitle, clean_scene:false};
}
function _pcDrawCurtainSubtitle(ctx, w, h, subtitle, accent) {
  const size = Math.max(13, Math.round(Math.min(h * .034, w * .044)));
  ctx.font = '500 ' + size + 'px "Segoe UI", sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  const chars = Array.from(subtitle);
  while (chars.length && ctx.measureText(subtitle).width > w * .84) {
    chars.pop();
    subtitle = chars.join('').trimEnd() + '…';
  }
  const half = Math.round(Math.min(w, h) * .065);
  ctx.fillStyle = accent;
  ctx.fillRect(Math.round(w/2) - half, Math.round(h*.76), half*2, 1);
  ctx.fillStyle = '#f5f8ff';
  ctx.shadowColor = 'rgba(0,0,0,.9)';
  ctx.shadowBlur = 5;
  ctx.shadowOffsetY = 1;
  ctx.fillText(subtitle, Math.round(w/2), Math.round(h*.82));
}
function _pcCaptureStageBmpB64(doc, aid, style) {
  try {
    if (!Number.isInteger(Number(aid)) || Number(aid) <= 0) return null;
    // Never borrow a cached root/logo from a different app (including SFW-hidden art).
    if (style === undefined) style = _pcCurtainStyle(doc, Number(aid));
    if (!style) return null;
    const {ownDesktop, root, accent, subtitle} = style;
    const videos = [ownDesktop?.video, root?.querySelector('video.gh-bg')].filter(video =>
      video?.tagName === 'VIDEO' && video.readyState >= 2 && !video.error && !video.ended
      && video.videoWidth > 0 && video.videoHeight > 0);
    const img = root?.querySelector('img.gh-bg');
    const hero = ownDesktop?.background || ownDesktop?.hero?.querySelector('img.gh-bg, .gh-d-hero img, img[src*="library_hero"]')
      || doc?.querySelector?.(`img[src*="/${Number(aid)}/"][src*="library_hero"]`);
    const nativeLogo = doc?.querySelector?.(`img[src*="/${Number(aid)}/"][src*="logo"]`);
    const belongsToApp = src => _pcArtMatches(src, doc, aid);
    const visibleLogo = (logo) => {
      if (!logo?.complete || !logo.naturalWidth || !logo.naturalHeight || !belongsToApp(logo)) return false;
      const rect = logo.getBoundingClientRect?.();
      const style = doc.defaultView?.getComputedStyle?.(logo);
      return rect?.width > 0 && rect?.height > 0 && style?.display !== 'none'
        && style?.visibility !== 'hidden' && Number(style?.opacity ?? 1) > 0;
    };
    for (const src of [...videos, img, hero]) {
      if (!src || src.complete === false || !belongsToApp(src)) continue;
      const scene = videos.includes(src);
      const sw = scene ? src.videoWidth : src.naturalWidth, sh = scene ? src.videoHeight : src.naturalHeight;
      if (!scene && !(sw >= 32 && sh >= 32)) continue;
      try {
        const cv = doc.createElement('canvas');
        // Compose for the display, not the Steam window. CSS pixels preserve
        // aspect across DPI scales. Bound the encoded frame below the POST cap.
        const screen = doc.defaultView?.screen;
        const ratio = screen?.width / screen?.height;
        const aspect = ratio >= .2 && ratio <= 6 ? ratio : 16 / 9;
        // Avoid a second resize for live scenes whenever the physical display
        // fits the existing BMP dimension and 6 MiB JSON request limits.
        const dpi = doc.defaultView?.devicePixelRatio || 1;
        const dw = Math.round(screen?.width * dpi), dh = Math.round(screen?.height * dpi);
        const native = scene && dw >= 16 && dh >= 16 && dw <= 1920 && dh <= 1920 && dw * dh <= 1440000;
        const w = cv.width = native ? dw : Math.round(Math.min(1280, 1280 * aspect, Math.sqrt(1440000 * aspect)));
        const h = cv.height = native ? dh : Math.round(w / aspect);
        const ctx = cv.getContext('2d');
        if (!ctx) continue;
        ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
        const tr = cv.width / cv.height;
        let sx = 0, sy = 0, cw = sw, ch = sh;
        if (sw / sh > tr) { cw = sh * tr; sx = (sw - cw) * 0.5; }
        else { ch = sw / tr; sy = (sh - ch) * 0.5; }
        ctx.drawImage(src, sx, sy, cw, ch, 0, 0, cv.width, cv.height);
        if (scene) {
          // Only a successfully encoded video owns the clean handoff. A tainted
          // video must leave the still-image fallback fully composed.
          const bmp = _pcEncodeCanvasBmp24(cv);
          if (!bmp) continue;
          style.clean_scene = true;
          return bmp;
        }
        // Check origin cleanliness before doing any more work on this background.
        ctx.getImageData(0, 0, 1, 1);
        const edge = ctx.createRadialGradient(w/2, h*.4, Math.min(w,h)/4, w/2, h/2, Math.hypot(w,h)*.52);
        edge.addColorStop(0, 'rgba(0,0,0,0)'); edge.addColorStop(1, 'rgba(0,0,0,0.38)');
        ctx.fillStyle = edge; ctx.fillRect(0, 0, w, h);
        const bottom = ctx.createLinearGradient(0, h/3, 0, h);
        bottom.addColorStop(0, 'rgba(0,0,0,0)');
        bottom.addColorStop(.72, 'rgba(0,0,0,0.44)');
        bottom.addColorStop(1, 'rgba(0,0,0,0.65)');
        ctx.fillStyle = bottom; ctx.fillRect(0, 0, w, h);
        for (const logo of [root?.querySelector('img.gh-logo'), ownDesktop?.logo, nativeLogo]) {
          if (!visibleLogo(logo)) continue;
          try {
            // A foreign logo may taint its own scratch canvas, never the hero frame.
            const layer = doc.createElement('canvas');
            const scale = Math.min(w * (w < h ? .7 : .35) / logo.naturalWidth, h / 4 / logo.naturalHeight);
            layer.width = Math.max(1, Math.round(logo.naturalWidth * scale));
            layer.height = Math.max(1, Math.round(logo.naturalHeight * scale));
            const lc = layer.getContext('2d');
            if (!lc) continue;
            const filter = doc.defaultView?.getComputedStyle?.(logo)?.filter;
            if (filter && filter !== 'none') lc.filter = filter;
            lc.drawImage(logo, 0, 0, layer.width, layer.height);
            lc.getImageData(0, 0, 1, 1);
            const top = subtitle ? Math.round(h*.71) - layer.height : Math.round((h-layer.height)/2);
            ctx.drawImage(layer, Math.round((w-layer.width)/2), top);
            break;
          } catch { /* Skip unavailable/CORS-tainted logo while retaining clean art. */ }
        }
        if (subtitle) _pcDrawCurtainSubtitle(ctx, w, h, subtitle, accent);
        return _pcEncodeCanvasBmp24(cv);
      } catch { /* A tainted video can still fall back to clean hero art. */ }
    }
    return null;
  } catch { return null; }
}
let _pcCurtainOrder = 0, _pcCurtainOwner = null;
function _pcNextCurtainOrder() {
  return _pcCurtainOrder = Math.max(_pcCurtainOrder + 1, Math.floor((performance.timeOrigin + performance.now()) * 1000));
}
function _pcReleaseCurtain(aid) {
  if (!_pcCurtainOwner || (aid != null && _pcCurtainOwner.aid !== aid)) return;
  _pcCurtainOwner = null;
  try {
    window.fetch(DATA + 'api/launch_curtain/dismiss', {
      method:'POST', keepalive:true, body:JSON.stringify({order:_pcNextCurtainOrder()}),
    }).catch(()=>{});
  } catch {}
}
function _pcCurtainPayload(doc, aid, preview_only = false) {
  const win = doc?.defaultView;
  const candidate = { x: win?.screenX, y: win?.screenY, w: win?.outerWidth, h: win?.outerHeight };
  if (win?.devicePixelRatio > 0 && win.devicePixelRatio !== 1) candidate.devicePixelRatio = win.devicePixelRatio;
  const monitor_rect = Object.values(candidate).every(Number.isFinite) && candidate.w > 0 && candidate.h > 0 ? candidate : null;
  const reduced_motion = !!win?.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
  const style = Number.isInteger(aid) && aid > 0 && aid <= 0xffffffff &&
    typeof sfwSuppressed === 'function' && _pcCurtainStyle(doc, aid);
  const safe = !!style;
  if (!safe || (_pcCurtainOwner && _pcCurtainOwner.aid !== aid)) _pcReleaseCurtain();
  if (safe) _pcCurtainOwner = {doc, aid};
  const bmp_b64 = safe ? _pcCaptureStageBmpB64(doc, aid, style) : null;
  return { appid: safe ? aid : null, order:_pcNextCurtainOrder(), preview_only, monitor_rect,
    title: safe ? window.appStore?.GetAppOverviewByAppID?.(aid)?.display_name || '' : 'Continue?',
    bmp_b64, clean_scene: safe && style.clean_scene,
    accent_hex: safe ? style.accent : null, reduced_motion, fade_s: reduced_motion ? 0.2 : 0.55 };
}
function _pcTestLaunchCurtain(desktop = false) {
  if (pluginSettings?.launch_curtain !== true) return Promise.resolve({ok:true, started:false, disabled:true});
  const context = desktop ? window.__continueDesktopPage?.launchContext?.() : null;
  const doc = desktop ? context?.doc : uiDocument();
  const aid = desktop ? context?.appid || 0 : currentAppId();
  const payload = _pcCurtainPayload(doc, aid, true);
  // The RPC bridge deliberately caps messages at 64 KB. A live BMP belongs on
  // the existing bounded media route, which repeats the opt-in and SFW checks.
  if (payload.appid) return fetch(DATA + 'api/launch_curtain', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
  }).then(response => { if (!response.ok) throw new Error('Preview unavailable'); return response.json(); });
  return call('test_launch_curtain', payload.title, payload);
}
function patchLaunchCurtain() {
  let lastTrigger = -Infinity, lastApp = 0, disposed = false, lifetimeReg = null, lifetimeRegistered = false;
  // Lifetime notifications can arrive long after the input debounce expired.
  // A stop or a fresh Play action starts a new launch for this AppID.
  const dismissed = new Set();
  const dismissByInput = () => {
    if (!_pcCurtainOwner) return;
    dismissed.add(_pcCurtainOwner.aid);
    _pcReleaseCurtain();
  };
  const checkPolicy = () => {
    // Invalidate every surface before the refresh. In-flight pre-toggle cards
    // cannot authorize the old video, native art or save line.
    const sfw = pluginSettings?.sfw_mode === true;
    if (sfw !== (_pcCurtainSfwStart !== null)) {
      _pcCurtainSfwStart = sfw ? __ghSeq : null;
      _pcCurtainConfirmed.clear();
    }
    if (_pcCurtainOwner && ((sfw && !_pcCurtainConfirmed.has(_pcCurtainOwner.aid))
        || pluginSettings?.launch_curtain !== true || typeof sfwSuppressed !== 'function'
        || sfwSuppressed(_pcCurtainOwner.aid, null, pluginSettings))) _pcReleaseCurtain();
  };
  const route = (doc, aid) => {
    if (_pcCurtainOwner && _pcCurtainOwner.doc === doc && _pcCurtainOwner.aid !== aid) {
      lastApp = 0;
      _pcReleaseCurtain();
    }
  };
  if (typeof settingsListeners !== 'undefined') settingsListeners.add(checkPolicy);
  const contextFor = doc => {
    const desktop = window.__continueDesktopPage?.launchContext?.();
    return desktop?.doc === doc ? desktop : {doc, appid: currentAppId(), action: DFL?.appActionButtonClasses};
  };
  const trigger = (doc) => {
    try {
      if (disposed || pluginSettings?.launch_curtain !== true) return;
      const now = Date.now();
      doc = doc || uiDocument();
      const {appid:aid, suppressed} = contextFor(doc);
      if (suppressed || !Number.isInteger(aid) || aid <= 0 || aid > 0xffffffff ||
          typeof sfwSuppressed !== 'function' || sfwSuppressed(aid, null, pluginSettings)) {
        _pcReleaseCurtain();
        return;
      }
      if (lastApp === aid && now - lastTrigger < 3500) return;
      const payload = _pcCurtainPayload(doc, aid);
      if (!payload.appid) return;
      dismissed.delete(aid);
      lastTrigger = now; lastApp = aid;
      fetch(DATA + 'api/launch_curtain', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }).catch(() => {});
    } catch {}
  };
  const isPlayButton = (btn) => {
    if (!btn || btn.disabled || btn.getAttribute?.('aria-disabled') === 'true') return false;
    const action = contextFor(btn.ownerDocument).action;
    if (!action?.PlayButtonContainer || !btn.closest?.('.' + action.PlayButtonContainer)) return false;
    if (action.Disabled && btn.closest?.('.' + action.Disabled)) return false;
    const txt = String(btn.textContent || '').trim().toLowerCase();
    if (!txt || txt.length > 40) return false;
    return txt === String(t('pc_continue') || '').toLowerCase()
      || /^(play|играть|грати|spielen|jugar|jogar|开始游戏|continue|продолжить|продовжити)$/i.test(txt);
  };
  const onClick = (ev) => {
    try {
      const btn = ev.target?.closest?.('button, [role="button"], .Focusable');
      if (isPlayButton(btn)) trigger(btn.ownerDocument);
      else dismissByInput();
    } catch {}
  };
  const onKeyDown = (ev) => {
    if (ev.key === 'Escape' || (ev.altKey && ev.key === 'Tab')) { dismissByInput(); return; }
    if (ev.repeat || ev.altKey || ev.ctrlKey || ev.metaKey || ev.shiftKey
      || (!['Enter', ' ', 'Space', 'Spacebar'].includes(ev.key) && ev.code !== 'Space')) return;
    const doc = ev.target?.ownerDocument || uiDocument();
    const focused = doc?.activeElement;
    const playCls = contextFor(doc).action?.PlayButtonContainer;
    if (!playCls || !focused?.closest?.('.' + playCls)) return;
    onClick({ target: focused });
  };
  const onLifetime = (e) => {
    if (disposed) return;
    const aid = Number(e?.unAppID);
    if (e?.bRunning === false) dismissed.delete(aid);
    if (e?.bRunning !== true || dismissed.has(aid)) return;
    if (_pcCurtainOwner && aid !== _pcCurtainOwner.aid &&
        typeof sfwSuppressed === 'function' && sfwSuppressed(aid, null, pluginSettings)) _pcReleaseCurtain();
    // Desktop selection can differ from Big Picture. Only the focused owning window wins.
    for (const doc of docs) {
      if (doc.hidden || doc.defaultView?.closed || doc.hasFocus?.() === false) continue;
      if (aid === contextFor(doc).appid) { trigger(doc); break; }
    }
  };
  const docs = new Set();
  let bpHistory = null, stopRoute = null;
  const detach = (d) => {
    if (_pcCurtainOwner?.doc === d) _pcReleaseCurtain();
    try {
      d.removeEventListener?.('click', onClick, true);
      d.removeEventListener?.('auxclick', dismissByInput, true);
      d.removeEventListener?.('keydown', onKeyDown, true);
    } catch {}
    docs.delete(d);
  };
  const attach = () => {
    if (disposed) return;
    const history = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.m_history;
    if (bpHistory !== history) {
      try { stopRoute?.(); } catch {}
      bpHistory = history; stopRoute = null;
      try { stopRoute = history?.listen?.(()=>route(uiDocument(), currentAppId())); } catch {}
    }
    const current = new Set();
    for (const d of [uiDocument(), window.__continueDesktopPage?.launchContext?.()?.doc]) {
      try { if (d?.defaultView && !d.defaultView.closed) current.add(d); } catch {}
    }
    for (const old of Array.from(docs)) if (!current.has(old)) detach(old);
    for (const d of current) if (d && typeof d.addEventListener === 'function' && !docs.has(d)) {
      d.addEventListener('click', onClick, true);
      d.addEventListener('auxclick', dismissByInput, true);
      d.addEventListener('keydown', onKeyDown, true);
      docs.add(d);
    }
    try {
      const sessions = window.SteamClient?.GameSessions;
      if (!lifetimeRegistered && typeof sessions?.RegisterForAppLifetimeNotifications === 'function') {
        lifetimeReg = sessions.RegisterForAppLifetimeNotifications(onLifetime);
        lifetimeRegistered = true;
      }
    } catch {}
  };
  attach();
  const timer = setInterval(attach, 2500);
  const dispose = () => {
    disposed = true;
    if (typeof settingsListeners !== 'undefined') settingsListeners.delete(checkPolicy);
    try { stopRoute?.(); } catch {}
    stopRoute = bpHistory = null;
    _pcReleaseCurtain();
    clearInterval(timer);
    for (const d of Array.from(docs)) detach(d);
    docs.clear();
    try { if (typeof lifetimeReg === 'function') lifetimeReg(); else lifetimeReg?.unregister?.(); } catch {}
    lifetimeReg = null;
  };
  dispose.refresh = attach;
  dispose.route = route;
  return dispose;
}
try { window.__ghPC?.unload?.(PcPage); } catch (error) { log('unload', error); }
const __stopTab = patchLibraryDefaultTab(), __stopPage = patchAppPagePC(), __stopButtons = patchAppButtons(), __stopVisuals = patchPcVisuals(), __stopBattery = patchPadBattery(), __stopLaunchNotice = ensureLaunchNoticeHidden(), __stopTrophyPoller = startTrophyToastPoller(), __stopLaunchCurtain = patchLaunchCurtain();
ensureGlobalStyle();
const __pcGlyphSettingsChanged=(s)=>{
  pcRefreshControllerGlyphs();
  const nextSig=_pcCurrentSfwSig(s||pluginSettings);
  if(nextSig!==_pcHeroSfwSig){_pcHeroSfwSig=nextSig;pcResetHeroCacheForSfw();}
  if(typeof _pdbSyncSfwCache==='function')_pdbSyncSfwCache(s||pluginSettings);
};
settingsListeners.add(__pcGlyphSettingsChanged);
function pcTargetWindowVisible() {
  const bpDoc = window.SteamUIStore?.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow?.document;
  const uiDoc = typeof uiDocument === 'function' ? uiDocument() : null;
  if (bpDoc || uiDoc) return Boolean((bpDoc && !bpDoc.hidden) || (uiDoc && !uiDoc.hidden));
  return typeof document === 'undefined' ? true : !document.hidden;
}
const __globalStyleTimer = setInterval(()=>{if (!pcTargetWindowVisible()) return; ensureGlobalStyle();pcRefreshControllerGlyphs();}, 2000);
let __pcMounted = true;
try { steamSettingsApi(); } catch (e) { log('steam settings', e); }   // the first message arrives a moment later
call('get_settings').then(settings => {
  if (!__pcMounted) return;
  pluginSettings = settings || {};
  pcMoviePrevious = settings?.startup_movie_prev || null;
  settingsListeners.forEach(listener => listener(pluginSettings));
}).catch(error => log('settings', error));
applyHomeLiveSetting(true);
window.__ghPC = {
  ver: null, // The bundle builder publishes the version after all desktop modules.
  reply(id, ok, value, generation) {
    if (generation !== __ghGeneration) return;
    const pending = __ghPending.get(id);
    if (!pending) return;
    clearTimeout(pending.timer); __ghPending.delete(id);
    // Big Picture also refreshes cards outside the desktop page adapter.
    if (ok && (pending.curtainAppid || value?.appid)) _pcCurtainReply(value, pending, id);
    ok ? pending.resolve(value) : pending.reject(pcBridgeError('failed', value));
  },
  debug: { FIT, settings: openPcSettings, art: openArtPicker, music: openMusicPicker, themes: openThemes,
    movie: setStartupMovie, movieState: () => { const s = steamSettingsApi()?.store.m_ClientSettings || {}; return {id:String(s.startup_movie_id ?? '0'),path:s.startup_movie_local_path || '',shuffle:!!s.startup_movie_shuffle}; } },
  unload(next) {
    __pcDialogsDisposed = true;
    for (const timer of __pcDialogTimers) clearTimeout(timer);
    __pcDialogTimers.clear();
    __stopVisuals();
    settingsListeners.delete(__pcGlyphSettingsChanged);
    pcRestoreVisualSettings();
    pcRefreshControllerGlyphs(true);
    __pcMounted = false;
    if (unpatchHomeLive) { unpatchHomeLive(); unpatchHomeLive = null; }
    clearInterval(__globalStyleTimer);
    pcResetHeroCacheForSfw();
    __ghGlobalStyle?.remove();
    for (const [node, original] of __pcOriginalLabels) { if (node.textContent === t('pc_continue')) node.textContent = original; }
    __pcOriginalLabels.clear();
    __stopLaunchCurtain(); __stopTrophyPoller(); __stopLaunchNotice(); __stopBattery(); __stopButtons(); __stopPage(); __stopTab();
    __ghSwap.forEach(update => update(next || (() => null)));
    for (const close of [...__pcDialogs]) { try { close(); } catch (error) { log('dialog close', error); } }
    __ghPending.forEach(p => { clearTimeout(p.timer); p.reject(new Error('Continue? unloaded')); }); __ghPending.clear();
    // Service stop: drop the version marker so a service restarted with the same build injects again.
    if (!next && this) this.ver = null;
    const release = () => { __ghSettingsApi?.stop?.(); __ghSettingsApi = null; };
    if (!next) return restorePcStartupMovie().finally(release);
    release();
    return Promise.resolve(true);
  }
};
