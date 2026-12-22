"""Steam UI support for clients built with Vite (stable since 2026-12-16).

Older clients expose every module through `window.webpackChunksteamui`. Vite clients ship ES modules
instead: components are reachable through `import()`, while CSS class maps are tree-shaken into minified
local variables. The class names Continue? needs are therefore read from the installed `steamui` files
with structural anchors (never hard-coded hashes) and cached per Steam build.

Anything that cannot be found stays empty, and the feature that needs it keeps Steam's native look.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SCHEMA = 3
MAX_CHUNK = 64 * 1024 * 1024

# True only on a Vite client whose stores and first window exist and whose modules were not collected yet.
PENDING_JS = ("!!(!window.webpackChunksteamui && !window.__continueVite?.ready"
              " && document.querySelector('script[type=module][src*=\"/library.js\"]')"
              " && window.SteamUIStore?.WindowStore?.SteamUIWindows?.length > 0"
              " && window.appStore && window.appDetailsStore)")


def _build_vmap(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in re.finditer(r"(?:var |,|;|\s)([A-Za-z_$][\w$]{0,5})=`([A-Za-z0-9_-]{8,14}-)`", text):
        out[m.group(1)] = m.group(2)
    return out


def read_clstamp(ui_dir: Path) -> str:
    idx = ui_dir / "index.html"
    if not idx.is_file():
        return ""
    m = re.search(r'CLSTAMP="([^"]+)"', idx.read_text(encoding="utf-8", errors="ignore"))
    return m.group(1) if m else ""


def extract(ui_dir: Path, cache_file: Path | None = None) -> dict:
    ui_dir = Path(ui_dir)
    clstamp = read_clstamp(ui_dir)
    if cache_file and clstamp and cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if cached.get("clstamp") == clstamp and cached.get("ok") and cached.get("schema") == SCHEMA:
                return cached
        except (OSError, ValueError):
            pass

    big_js = None
    if ui_dir.is_dir():
        for f in sorted(ui_dir.glob("chunk~*.js"), key=lambda p: p.stat().st_size, reverse=True):
            if f.stat().st_size > MAX_CHUNK:
                continue
            t = f.read_text(encoding="utf-8", errors="ignore")
            if "TopCapsule:()=>" in t and "#AppDetails_SectionTitle_PlayTime`" in t:
                big_js = t
                break

    if not big_js:
        return {"clstamp": clstamp, "ok": False}

    vmap = _build_vmap(big_js)
    v = lambda name: vmap.get(name, "")

    # 1. appDetailsHeaderClasses — exported verbatim with readable keys
    hdr: dict[str, str] = {}
    m = re.search(r"TopCapsule:\(\)=>([A-Za-z_$][\w$]*)", big_js)
    if m:
        obj_m = re.search(r"\{[^{}]*\bTopCapsule:" + re.escape(m.group(1)) + r"\b[^{}]*\}", big_js)
        if obj_m:
            for item in obj_m.group(0)[1:-1].split(","):
                if ":" not in item:
                    continue
                k, val = item.split(":", 1)
                k = k.strip().strip("\"'")
                val = val.strip()
                hdr[k] = vmap.get(val, val.strip("`\"'"))

    # 2. playSectionClasses
    play: dict[str, str] = {}
    m = re.search(
        r"className:\w+\(([A-Za-z_$][\w$]*),[A-Za-z_$][\w$]*\),children:\[[^\]]{0,220}"
        r"className:\w+\(([A-Za-z_$][\w$]*),void 0\),children:\[\(0,\w+\.jsx\)\(`div`,"
        r"\{className:\w+\(([A-Za-z_$][\w$]*),void 0\),children:this\.props\.bIsApplicationOrTool\?"
        r"\w+\(`#AppDetails_SectionTitle_UsageTime`\):\w+\(`#AppDetails_SectionTitle_PlayTime`\)\}\),"
        r"\(0,\w+\.jsx\)\(`div`,\{className:\w+\(([A-Za-z_$][\w$]*),void 0\)",
        big_js,
    )
    if m:
        play["GameStat"] = v(m.group(1))
        play["GameStatRight"] = v(m.group(2))
        play["PlayBarLabel"] = v(m.group(3))
        play["PlayBarDetailLabel"] = v(m.group(4))

    m = re.search(
        r"return\(0,\w+\.jsxs\)\(`div`,\{className:([A-Za-z_$][\w$]*),children:\[\w+&&\(0,\w+\.jsx\)\(\w+,\{\.\.\.this\.props\}\),"
        r"\w+&&\(0,\w+\.jsx\)\(\w+,\{\.\.\.this\.props\}\),!this\.context\?\.IN_GAMEPADUI&&",
        big_js,
    )
    if m:
        play["GameStatsSection"] = v(m.group(1))

    m = re.search(
        r"className:([A-Za-z_$][\w$]*),children:\(0,\w+\.jsxs\)\(`div`,\{className:([A-Za-z_$][\w$]*),"
        r"children:\[\(0,\w+\.jsx\)\(\w+,\{\.\.\.this\.props\}\),\(0,\w+\.jsx\)\(\w+,\{overview:\w+,details:this\.props\.details\}\),"
        r"!\w+\.BIsModOrShortcut\(\)",
        big_js,
    )
    if m:
        play["AppButtonsContainer"] = v(m.group(2))

    m = re.search(r"className:([A-Za-z_$][\w$]*),onClick:\w+,toolTipContent:\w+\(`#GameAction_Manage`\)", big_js)
    if m:
        play["MenuButton"] = v(m.group(1))

    m = re.search(r"className:\w+\(([A-Za-z_$][\w$]*),[A-Za-z_$][\w$]*\),onMouseUp:void 0,onContextMenu:void 0,children:\(0,\w+\.jsxs\)\(\w+,\{className:([A-Za-z_$][\w$]*)", big_js)
    if m:
        play["PlayBar"] = v(m.group(1))
        play["InnerContainer"] = v(m.group(2))

    m = re.search(r"className:\w+\(\w+,([A-Za-z_$][\w$]*),\w+&&`[A-Za-z0-9_-]+-`,\w+&&`[A-Za-z0-9_-]+-`,\w+\.display_status==13", big_js)
    if m:
        play["Container"] = v(m.group(1))
    m = re.search(r"children:\[\(0,\w+\.jsxs\)\(`div`,\{className:([A-Za-z_$][\w$]*),children:\[\(0,\w+\.jsx\)\(\w+,\{overview:\w+,strGameActionDetailsOverride:", big_js)
    if m:
        play["Row"] = v(m.group(1))
    m = re.search(r"return\(0,\w+\.jsxs\)\(`div`,\{className:\w+\(([A-Za-z_$][\w$]*),this\.BIsPermanentlyUnavailable\(\)", big_js)
    if m:
        play["StatusAndStats"] = v(m.group(1))
    m = re.search(r"children:\[\(0,\w+\.jsx\)\(`div`,\{className:\w+\(([A-Za-z_$][\w$]*),[A-Za-z_$][\w$]*\),children:\(0,\w+\.jsx\)\(\w+,\{\}\)\}\),\(0,\w+\.jsxs\)\(`div`,\{className:\w+\([A-Za-z_$][\w$]*,void 0\),children:\[\(0,\w+\.jsx\)\(`div`,\{className:\w+\([A-Za-z_$][\w$]*,void 0\),children:this\.props\.bIsApplicationOrTool\?", big_js)
    if m:
        play["GameStatIcon"] = v(m.group(1))
    m = re.search(r"className:([A-Za-z_$][\w$]*),children:this\.props\.details\.strDisplayName\}\)\]\}\)\}\}", big_js)
    if m:
        play["PlayBarGameName"] = v(m.group(1))

    # 3. appActionButtonClasses
    ab: dict[str, str] = {}
    m = re.search(r"function \w+\(\{text:\w+,remoteText:\w+,showThrobber:(\w+)=!1\}\)\{[^}]{0,140}className:\w+\(([A-Za-z_$][\w$]*),\1&&", big_js)
    if m:
        ab["ButtonText"] = v(m.group(2))
    m = re.search(r"autoFocus:this\.context\?\.IN_GAMEPADUI,className:\w+\(([A-Za-z_$][\w$]*),([A-Za-z_$][\w$]*),", big_js)
    if m:
        ab["ButtonChild"] = v(m.group(2))
    # 3b. PlayButton class is the first `&&` class after the `Play`/`Launch`/`Stream`/`Connect` boolean
    m = re.search(r"(\w+)=\w+==`Play`\|\|\w+==`Launch`\|\|\w+==`Stream`\|\|\w+==`Connect`[\s\S]{0,260}\b\1&&`([A-Za-z0-9_-]+-)`", big_js)
    if m:
        ab["PlayButton"] = m.group(2)
    m = re.search(r"className:\w+\(\w+,\w+&&`[A-Za-z0-9_-]+-`,([A-Za-z_$][\w$]*),!\w+&&", big_js)
    if m:
        ab["PlayButtonContainer"] = v(m.group(1))

    # 4. appDetailsClasses
    det: dict[str, str] = {}
    m = re.search(r"scrollClassName:\w+\(([A-Za-z_$][\w$]*),[A-Za-z_$][\w$]*,\w+&&void 0,\w+&&`[A-Za-z0-9_-]+-`\),scrollToTopThreshold:386,ref:\w+,innerRef:\w+,scrollToTopButtonWrapper:\w+,children:\(0,\w+\.jsxs\)\(\w+,\{className:([A-Za-z_$][\w$]*),", big_js)
    if m:
        det["ScrollContainer"] = v(m.group(1))
        det["InnerContainer"] = v(m.group(2))

    # 4b. Desktop overview columns (optional)
    ov: dict[str, str] = {}
    m = re.search(r"className:`([A-Za-z0-9_-]+-)`,children:\[\(0,\w+\.jsxs\)\(`div`,\{className:\w+\(`([A-Za-z0-9_-]+-)`,\w+\.rightPanelWidth>=1228", big_js)
    if m:
        ov["ColumnContainer"] = m.group(1)
        ov["Spotlights"] = m.group(2)
    m = re.search(r"n\.has\(`frameratereporting`\).{0,80}className:`([A-Za-z0-9_-]+-)`,children:\[n\.has\(`controller`\)", big_js)
    if m:
        ov["RightColumn"] = m.group(1)

    # 5. basicAppDetailsSectionStylerClasses
    styler: dict[str, str] = {}
    m = re.search(r"className:\w+\(\w+,([A-Za-z_$][\w$]*),\w+&&`[A-Za-z0-9_-]+-`,\w+&&`[A-Za-z0-9_-]+-`,\w+\.display_status==13", big_js)
    if m:
        styler["PlaySection"] = v(m.group(1))
    # Big Picture now renders a separate Focusable row (controller + manage).
    # Keep the desktop div in play.AppButtonsContainer for desktop consumers.
    m = re.search(
        r"onSeek:void 0,statusPanelType:1\}\),\(0,[\w$]+\.jsxs\)\([\w$]+,\{className:([\w$]+),"
        r"children:\[\(0,[\w$]+\.jsx\)\([\w$]+,\{overview:[\w$]+\.overview,details:[\w$]+\.details\}\),"
        r"\(0,[\w$]+\.jsx\)\([\w$]+,\{\.\.\.[\w$]+\}\)\]",
        big_js,
    )
    styler["AppButtons"] = (v(m.group(1)) if m else "") or play.get("AppButtonsContainer", "")

    result = {
        "schema": SCHEMA,
        "clstamp": clstamp,
        "ok": bool(
            hdr.get("TopCapsule")
            and det.get("InnerContainer")
            and play.get("MenuButton")
            and play.get("GameStatsSection")
            and play.get("AppButtonsContainer")
            and ab.get("ButtonChild")
            and ab.get("ButtonText")
            and ab.get("PlayButtonContainer")
        ),
        "appDetailsHeaderClasses": hdr,
        "appDetailsClasses": det,
        "playSectionClasses": play,
        "appActionButtonClasses": ab,
        "basicAppDetailsSectionStylerClasses": styler,
        "desktopOverviewClasses": ov,
        "staticClasses": {"Title": ""},
        "footerClasses": {},
    }
    if cache_file and clstamp and result["ok"]:
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(result, indent=1), encoding="utf-8")
        except OSError:
            pass
    return result


def boot_js(classes: dict) -> str:
    """Async JS executed once per SharedJSContext when webpackChunksteamui is absent."""
    cls_json = json.dumps(classes, ensure_ascii=False)
    return f"""(async () => {{
  if (window.__continueVite && window.__continueVite.ready) {{ window.__continueVite.classes = {cls_json}; return true; }}
  const links = [...new Set([
    ...[...document.querySelectorAll('link[rel=modulepreload]')].map(l => l.href),
    ...[...document.scripts].filter(s => s.type === 'module' && s.src).map(s => s.src),
  ])];
  const mods = [];
  for (const url of links) {{
    try {{ mods.push(await import(url)); }} catch (_) {{}}
  }}
  const src = e => {{ try {{ return e.toString(); }} catch (_) {{ return ''; }} }};
  const findExp = pred => {{
    for (const m of mods) {{
      for (const k of Object.keys(m)) {{
        try {{ const v = m[k]; if (v && pred(v)) return v; }} catch (_) {{}}
      }}
    }}
    return null;
  }};
  const cjsRe = /^\\(\\)=>\\([a-zA-Z_$][\\w$]*\\|\\|\\([a-zA-Z_$][\\w$]*\\(\\([a-zA-Z_$][\\w$]*=\\{{exports:\\{{\\}}\\}}\\)\\.exports,[a-zA-Z_$][\\w$]*,[a-zA-Z_$][\\w$]*\\.exports\\),[a-zA-Z_$][\\w$]*=null\\),[a-zA-Z_$][\\w$]*\\.exports\\)$/;
  const callMatch = pred => {{
    for (const m of mods) {{
      for (const k of Object.keys(m)) {{
        try {{
          const v = m[k];
          if (typeof v === 'function' && v.length === 0 && cjsRe.test(src(v))) {{
            const r = v();
            if (r && pred(r)) return r;
          }}
        }} catch (_) {{}}
      }}
    }}
    return null;
  }};
  const React = findExp(v => typeof v === 'object' && v.Component && v.PureComponent && v.useLayoutEffect)
    || callMatch(r => typeof r === 'object' && r.Component && r.PureComponent && r.useLayoutEffect);
  const ReactDOM = findExp(v => typeof v === 'object' && v.createPortal && v.flushSync)
    || callMatch(r => typeof r === 'object' && r.createPortal && r.flushSync);
  const clientMod = findExp(v => typeof v === 'object' && typeof v.createRoot === 'function')
    || callMatch(r => typeof r === 'object' && typeof r.createRoot === 'function');
  const JSX = findExp(v => typeof v === 'object' && typeof v.jsx === 'function' && typeof v.jsxs === 'function')
    || callMatch(r => typeof r === 'object' && typeof r.jsx === 'function' && typeof r.jsxs === 'function');
  const Focusable = findExp(v =>
    (typeof v === 'function' && /focusWithinClassName/.test(src(v)) && /flow-children/.test(src(v))) ||
    (v?.render?.toString && /focusWithinClassName/.test(src(v.render)) && /flow-children/.test(src(v.render))));
  const showModalRaw = findExp(v => typeof v === 'function' && !v.prototype?.setState && /bHideMainWindowForPopouts/.test(src(v)) && /fnOnClose/.test(src(v)));
  const ModalRoot = findExp(v => typeof v === 'function' && /Either closeModal or onCancel/.test(src(v)));
  const glyphFind = findExp(v => typeof v === 'function' && v.length === 5 && /bKnockout/.test(src(v)) && /eControllerStyle/.test(src(v)));
  const ready = !!(React && ReactDOM && JSX && Focusable);
  window.__continueVite = {{
    ready,
    React, ReactDOM,
    createRoot: clientMod?.createRoot || ReactDOM?.createRoot || null,
    JSX, Focusable, showModalRaw, ModalRoot, glyphFind,
    classes: {cls_json},
    loaded: mods.length,
  }};
  return ready;
}})()"""
