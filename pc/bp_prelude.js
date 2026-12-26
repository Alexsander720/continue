// Continue? for Big Picture on the PC: the layer that stands in for Decky. gamehub_bp.py joins it with the frontend of the Deck plugin and puts both
// into Steam's SharedJSContext through its debugging port. There is no Decky on Windows, so what it gives to a plugin is made here:
//   SP_REACT / SP_JSX: the React modules out of Steam's own bundle, as Decky's loader does it;
//   DFL: only what the plugin uses, that is Steam's classes, Focusable, Navigation;
//   call(): the bridge to Python through Runtime.addBinding (Steam's CSP lets no fetch out to servers of our own).

const __ghBoot = (() => {
  const win = () => { try { return window.SteamUIStore.GetFocusedWindowInstance() || window.SteamUIStore.WindowStore.GamepadUIMainWindowInstance; } catch (e) { return null; } };
  const Navigation = {
    Navigate: p => win()?.Navigate(p),
    NavigateBack: () => win()?.NavigateBack(),
    NavigateToExternalWeb: url => {
      if (typeof url !== "string" || !/^https:\/\//i.test(url)) return;
      if (window.SteamClient?.URL?.ExecuteSteamURL) {
        window.SteamClient.URL.ExecuteSteamURL("steam://openurl/" + url);
      } else if (typeof window.open === "function") {
        window.open(url, "_blank", "noopener,noreferrer");
      }
    },
  };
  // Vite clients have no webpack registry: steam_vite.py imports Steam's modules beforehand and hands over what it found.
  if (!window.webpackChunksteamui) {
    const v = window.__continueVite;
    if (!v?.ready) throw new Error('Steam UI modules are not ready');
    const maps = v.classes || {}, groups = Object.values(maps).filter(m => m && typeof m === "object");
    if (!window.SP_REACT) window.SP_REACT = v.React;
    if (!window.SP_JSX) window.SP_JSX = v.JSX;
    const take = name => maps[name] || {};
    return {
      cls: f => groups.find(m => { try { return f(m); } catch (e) { return false; } }) || {},
      glyphFind: v.glyphFind || null,
      DFL: {
        playSectionClasses: take("playSectionClasses"),
        appDetailsHeaderClasses: take("appDetailsHeaderClasses"),
        appDetailsClasses: take("appDetailsClasses"),
        basicAppDetailsSectionStylerClasses: take("basicAppDetailsSectionStylerClasses"),
        staticClasses: take("staticClasses"),
        appActionButtonClasses: take("appActionButtonClasses"),
        footerClasses: take("footerClasses"),
        Focusable: v.Focusable, showModalRaw: v.showModalRaw, ModalRoot: v.ModalRoot,
        Navigation,
      },
    };
  }
  let req;
  window.webpackChunksteamui.push([[Symbol("gamehub-pc")], {}, r => { req = r; }]);
  const mods = [];
  for (const id of Object.keys(req.m)) { try { const m = req(id); if (m) mods.push(m); } catch (e) {} }
  const findModule = f => { for (const m of mods) { if (m.default && f(m.default)) return m.default; if (f(m)) return m; } };
  const findExport = f => {
    for (const m of mods) for (const mod of [m.default, m]) {
      if (!mod || typeof mod !== "object" || mod === window) continue;
      for (const k in mod) { try { if (mod[k] && f(mod[k])) return mod[k]; } catch (e) {} }
    }
  };
  if (!window.SP_REACT) window.SP_REACT = findModule(m => m.Component && m.PureComponent && m.useLayoutEffect);
  if (!window.SP_JSX) window.SP_JSX = findModule(m => m.jsx && m.jsxs);
  const classMods = mods.filter(m => typeof m == "object" && !m.__esModule && Object.keys(m).length > 0 &&
    !(Object.keys(m).length == 1 && m.version) &&
    Object.keys(m).every(k => !Object.getOwnPropertyDescriptor(m, k)?.get && typeof m[k] == "string"));
  const cls = f => classMods.find(f) || {};
  const propList = props => new RegExp("const\\{" + props.map(p => `"?${p}"?:[a-zA-Z_$]{1,2}`).join(","));
  const focusableRe = propList(["flow-children", "onActivate", "onCancel", "focusClassName", "focusWithinClassName"]);
  const Focusable = findExport(e => (typeof e == "function" && focusableRe.test(e.toString())) || (e?.render?.toString && focusableRe.test(e.render.toString())));
  if (!window.SP_REACT || !window.SP_JSX || !Focusable) throw new Error('Steam UI components are not ready');
  // Finds the picture of a button in Steam's table (type of controller → picture). Only pictures that exist for the chosen controller are replaced;
  // the trackpads of a Steam Controller and the like stay.
  const glyphFind = findExport(e => typeof e == "function" && e.length === 5 && /bKnockout/.test(e.toString()) && /eControllerStyle/.test(e.toString()));
  // Steam's modal windows (as showModal/ModalRoot of Decky): the picker of SteamGridDB pictures on the PC.
  const src = e => { try { return e.toString(); } catch (x) { return ""; } };
  const showModalRaw = findExport(e => typeof e == "function" && !e.prototype?.setState && /bHideMainWindowForPopouts/.test(src(e)) && /fnOnClose/.test(src(e)));
  const ModalRoot = findExport(e => typeof e == "function" && /Either closeModal or onCancel/.test(src(e)));
  return {
    cls, // Desktop adapter uses the same discovered CSS modules, never hashed selectors.
    glyphFind,
    DFL: {
      playSectionClasses: cls(m => m.PlayBarDetailLabel),
      appDetailsHeaderClasses: cls(m => m.TopCapsule),
      appDetailsClasses: cls(m => m.HeaderLoaded),
      basicAppDetailsSectionStylerClasses: cls(m => m.AppDetailsRoot),
      staticClasses: cls(m => m.Title && m.QuickAccessMenu && m.BatteryDetailsLabels),
      appActionButtonClasses: cls(m => m.PlayButton && m.PlayButtonContainer && m.ButtonText),
      footerClasses: cls(m => m.BasicFooter && m.FooterLegend),
      Focusable, showModalRaw, ModalRoot,
      Navigation,
    },
  };
})();
window.DFL = __ghBoot.DFL;

// the bridge to the service: window.__ghBridge is a CDP binding, the answer comes into __ghPC.reply(id, ok, value)
const __ghPending = new Map();
const __ghGeneration = window.crypto?.randomUUID?.() || (Date.now().toString(36) + '-' + Math.random().toString(36).slice(2));
let __ghSeq = 0;
const call = (method, ...args) => new Promise((resolve, reject) => {
  if (typeof window.__ghBridge !== "function") return reject(new Error("the service of Continue? is not connected"));
  const id = ++__ghSeq;
  __ghPending.set(id, { resolve, reject });
  setTimeout(() => { if (__ghPending.delete(id)) reject(new Error("no answer in time: " + method)); }, 60000);
  window.__ghBridge(JSON.stringify({ id, generation: __ghGeneration, method, args }));
});
const routerHook = null;  // on the PC the page of a game is replaced through SP_JSX (bp_suffix.js), not through Decky's router
