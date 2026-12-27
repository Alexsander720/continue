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

SCHEMA = 6
MAX_CHUNK = 64 * 1024 * 1024

# True only on a Vite client whose stores and first window exist and whose modules were not collected yet.
PENDING_JS = ("!!(!window.webpackChunksteamui && !window.__continueVite?.ready"
              " && document.querySelector('script[type=module][src*=\"/library.js\"]')"
              " && window.SteamUIStore?.WindowStore?.SteamUIWindows?.length > 0"
              " && window.appStore && window.appDetailsStore)")


_CSS_LITERAL = r"(?:`[A-Za-z0-9_-]{8,64}-`|'[A-Za-z0-9_-]{8,64}-'|\"[A-Za-z0-9_-]{8,64}-\")"


def _css_literal(value: str) -> str:
    return value[1:-1] if re.fullmatch(_CSS_LITERAL, value) else ""


def _build_vmap(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in re.finditer(r"(?:var |,|;|\s)([A-Za-z_$][\w$]{0,127})\s*=\s*(" + _CSS_LITERAL + r")(?=\s*(?:[,;]|$))", text):
        out[m.group(1)] = _css_literal(m.group(2))
    return out


# Class names of the desktop library: the Home shelf and the sections of a game page.
# A rule starts at a localization token or prop that Steam keeps readable and reads the class written next
# to it: (group, token, characters before, characters after, pattern, keys). In a pattern `<` stands for the
# JSX call, `@` captures a class (literal or variable) and `~` is any identifier.
_DESKTOP = (
    ("home", "`#LibraryHome_NewUpdates`", 260, 0, r"<`div`,\{className:~\(~,@\),\.\.\.~,children:", "UpdatesContainer"),

    ("ov", ".rightPanelWidth>=1228", 200, 0, r"className:@,children:\[<`div`,\{className:~\(@,", "ColumnContainer Spotlights"),
    ("ov", ".has(`controller`)&&", 60, 0, r"className:@,children:\[~$", "RightColumn"),
    ("ov", ".has(`nonsteam`)&&", 60, 0, r"className:@,children:\[~$", "LeftColumn"),
    ("ov", ".RegisterSection(this.props.name,", 120, 0, r"<`div`,\{className:@,ref:", "SeekTarget"),
    ("ov", "onEnter:this.OnHeaderWaypointEnter", 420, 0, r"return<`div`,\{className:~\(@,@\),children:", "Container Fullscreen"),

    ("play", ".SeekToSection,bShowInfoExpanded:", 200, 0, r"className:~&&@,bInPage:!0", "StickyHeader"),
    ("play", ".strTooltip,children:", 0, 420, r"className:~\(~\.force_icon\?@:@,", "GameStatIconForced GameStatIcon"),
    ("play", ".bHasAnyLocalContent?null:", 0, 90, r"<`div`,\{className:@,children:\[", "PlayBarCloudStatusContainer"),
    ("play", "`#AppDetails_SectionTitle_CloudStatus`", 0, 90, r"\),children:<~,\{className:@,children:", "CloudStatusLabel"),

    ("sec", "scrollIntoViewWhenChildFocused:", 700, 420, r'"aria-labelledby":~,className:~\(@,~\),scrollInto', "AppDetailsSection"),
    ("sec", "scrollIntoViewWhenChildFocused:", 0, 420, r"className:~\(@,~&&@,~&&@\),onOKButton:",
     "AppDetailsSectionContainer SectionWithLabel RightColumnSection"),
    ("sec", "scrollIntoViewWhenChildFocused:", 1900, 0,
     r"\{spacing:\{horizontal:[^{}]{1,40}\},children:<`div`,\{className:~\(@,~\),children:\[~,<~,\{\}\)\]", "Body"),
    ("sec", "scrollIntoViewWhenChildFocused:", 1900, 0,
     r"<`div`,\{className:@,children:\[~&&<~,\{onClick:~\.action,children:~\.label\}\),~&&", "ButtonContainer"),
    ("head", "scrollIntoViewWhenChildFocused:", 2300, 0,
     r"<`div`,\{className:@,onClick:~,ref:~,children:\[typeof ~==`string`\?<`div`,\{className:@,", "SectionHeader LabelText"),

    ("links", ",ref:this.BindInnerLinks", 330, 0, r"className:@,rightColumnSection:!0,[^{}]{0,60}children:<~,\{className:@,",
     "LinksSection LinksSectionBody"),

    ("ach", "`#AppDetails_PlayerUnlockedPercentAll`", 260, 0, r"<~,\{className:@,children:\[<`div`,\{className:@,",
     "UnlockedSection UnlockedText"),
    ("ach", "`#AppDetails_Achievements_Locked`", 160, 0, r"className:~\(@,~\.length>0&&@\),children:\[<`div`,\{className:@,",
     "UnachievedSection UnachievedDivider UnachievedHeader"),

    ("cards", "`#AppDetails_SectionTitle_TradingCards`", 90, 0, r"className:~\(@,~\),label:", "TradingCardsSection"),
    ("cards", "`#AppDetails_SectionTitle_TradingCards`", 0, 420, r"rightColumnSection:!0,children:<~,\{children:\[<~,\{[^{}]*\}\),<`div`,\{className:@,",
     "CardsSection"),
    ("cards", "`#AppDetails_UnearnedBadgeXP`", 330, 0,
     r"className:~\(@,@\)\}\),<`div`,\{className:@,children:\[<`div`,\{className:@,children:~\}\),<`div`,\{className:@,",
     "Badge EmptyCircle BadgeInfo BadgeName BadgeLevel"),
    ("cards", "`#AppDetails_UnearnedBadgeXP`", 0, 700, r"return<~,\{className:@,onContextMenu:", "BadgeSection"),
    ("cards", "`#AppDetails_TradingCardsLeft`", 80, 0, r"className:@,children:", "CardsLeft"),
    ("cards", "`#AppDetails_SearchCard`", 0, 900,
     r"role:`listitem`,className:~\(@,.{0,240}?className:~\(~,~,@,.{0,260}?children:<`div`,\{\.\.\.~,className:@,",
     "CardWrapper Card CardContainer"),

    ("dlc", "`#AppDetails_SectionTitle_DLC`", 60, 0, r"className:@,label:", "DLCSection"),
    ("dlc", "`#AppDetails_SectionTitle_DLC`", 0, 480, r"children:~&&<`div`,\{id:~,className:@,", "DLC"),
    ("dlc", "`#AppDetails_SectionTitle_DLC`", 380, 0, r"<`div`,\{className:@,children:~\(`#PlusNMore`", "More"),
    ("dlc", "this.BIsDLCInstalled(this.props.item)", 60, 0, r"className:~\(@,\($", "Item"),
    ("dlc", ".BuildCachedStoreAssetURL(", 0, 620, r"return<`div`,\{className:~\(~,@,~==`Large`", "DLCArt"),

    ("media", "`#AppDetails_NoScreenshots`", 90, 0, r"<`div`,\{className:@,children:\[~\($", "NoneTaken"),
    ("media", "`#AppDetails_HowToScreenshot`", 90, 0, r"<`div`,\{className:@,children:\[~\($", "InstructionText"),
    ("media", "`#AppDetails_NoScreenshots`", 620, 0, r"feature:\d+,className:@,label:", "ScreenshotsSection"),
    ("media", "`#AppDetails_ManageMyScreenshots`", 0, 1100, r"<~,\{className:@,sizeAxis:`width`,screenshot:", "Thumbnail"),
    ("media", "`#AppDetails_ManageMyScreenshots`", 0, 1300, r'<~,\{"flow-children":`grid`,className:@,', "Screenshots"),
    ("media", ".m_Event.timeline_offset_ms)", 0, 700, r"style:~,className:~\(@,~&&@\),appear:", "RecordingContainer NonFixedSize"),

    ("act", "`#AppDetails_SectionTitle_Activity`", 60, 200, r"className:@,label:.{0,90}?children:<~,\{className:@,",
     "ActivityFeedContainer ActivityFeedBody"),
    ("act", "`#AppActivity_NoActivity`", 130, 0, r"className:@,focusable:", "NoActivity"),
    ("act", "`#AppActivity_ViewLatestNews`", 130, 0, r"className:@,onClick:", "ViewLastNews"),

    ("ev", ".GetLatestEventTime(),!0)", 0, 260,
     r"className:@,role:`region`,\"aria-labelledby\":~,children:\[<~,\{level:`4`,className:@,", "AppActivityDay AppActivityDate"),
    ("ev", ".BSupportsCommentThreads();return", 0, 160, r"onOKButton:~,className:~\(@,", "Event"),
    ("ev", ".communityPreferences.bParenthesizeNicknames,onContextMenu:", 420, 0,
     r"focusable:~,className:@,.{0,60}?children:\[<~,\{role:`presentation`,className:@,.{0,110}?<`span`,\{id:~,className:@,children:\[<~,\{className:@,",
     "EventHeadline EventActorAvatar EventHeadlineText ActorName"),
    ("ev", '{"flow-children":`grid`,className:', 0, 110, r"className:~\(@,void 0\),style:\{gridTemplateColumns:", "ActivityAchievementUnlocked"),
    ("ev", ".BSupportsCommentThreads();return", 0, 460, r"~&&<`div`,\{className:~\(@,~\),children:<", "EventBody"),
    ("ev", "`#AppActivity_FeaturedEvent`", 800, 0,
     r"children:\[<`div`,\{className:@,children:~\}\),<`div`,\{className:@,children:~\}\),~&&<`div`", "PartnerEventType PartnerEventTitle"),

    ("spot", "this.OnVoteDown,this.OnClose)", 0, 170, r"<`div`,\{className:@,children:<`div`,\{className:@,children:~\}", "ReviewContainer Inner"),
    ("spot", "`#AppDetails_Review_YourReview`", 50, 0, r"className:@,label:", "ReviewSection"),

    ("comm", "`#AppDetails_SectionTitle_Community`", 50, 0, r"className:@,label:", "CommunityContentContainer"),
    ("comm", "`#AppDetails_CommunityFeed_OutOfContent`", 60, 0, r"className:@,children:~\($", "NoContent"),
    ("comm", "`#AppDetails_CommunityFeed_LoadCommunity`", 100, 0, r"className:@,onClick:", "LoadCommunity"),

    ("ctrl", "`#AppDetails_SectionTitle_Controller`", 0, 260, r"<`div`,\{className:@,children:\[<`div`,\{className:@,",
     "ControllerSectionBody ControllerSupportRow"),

    ("sum", "`#AppSpotlight_PostGameSummary`", 60, 0, r"className:@,children:~\($", "GamePlaySummaryHeader"),
    ("sum", ".StopShowingGamePlaySpotlight(", 0, 160, r"=~\(@,~\.bShort&&@\)", "GamePlaySummaryContainer Short"),
    ("sum", ".StopShowingGamePlaySpotlight(", 0, 230, r"className:~\(~,@\),\.\.\.~,ref:", "SummaryCarouselScrollingContainer"),
    ("sum", ".StopShowingGamePlaySpotlight(", 0, 700, r"\),className:@,leftMargin:", "SummaryCarouselContainer"),
)


def _desktop(js: str, vmap: dict[str, str]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for group, token, before, after, pattern, keys in _DESKTOP:
        for old, new in (("<", r"\(0,[\w$]+\.jsxs?\)\("), ("@", "(" + _CSS_LITERAL + r"|[A-Za-z_$][\w$]*)"), ("~", r"[A-Za-z_$][\w$]*")):
            pattern = pattern.replace(old, new)
        rule, at = re.compile(pattern), js.find(token)
        while at >= 0:
            # The class sits right before or right after the anchor, so the closest match wins.
            found = list(rule.finditer(js[max(0, at - before):at + (len(token) + after if after else 0)]))
            if found:
                for key, value in zip(keys.split(), found[0 if after else -1].groups()):
                    value = _css_literal(value) or vmap.get(value, "")
                    if value:
                        out.setdefault(group, {}).setdefault(key, value)
                break
            at = js.find(token, at + 1)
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
                hdr[k] = vmap.get(val, "") or _css_literal(val)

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

    desktop = _desktop(big_js, vmap)
    for key, value in desktop.pop("play", {}).items():
        play.setdefault(key, value)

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

    # 5. basicAppDetailsSectionStylerClasses: the page below the hero in Big Picture and its first row, the one with Play.
    # Both components pass on the readable prop `onNav`. The desktop page has a row of its own, play.Container.
    styler: dict[str, str] = {}
    for key, pattern in (
        ("AppDetailsRoot", r"\{className:([\w$]+),children:\[\(0,[\w$]+\.jsx\)\([\w$]+,\{\.\.\.[\w$]+,onNav:[\w$]+,ref:[\w$]+\}\)"),
        ("PlaySection", r"\{onNav:[\w$]+,\.\.\.[\w$]+\}=[\w$]+;return\(0,[\w$]+\.jsxs\)\([\w$]+,\{className:([\w$]+),onFocusWithin:"),
    ):
        m = re.search(pattern, big_js)
        if m:
            styler[key] = v(m.group(1))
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
        "desktop": desktop,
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


_EXPECTED = {
    "appDetailsHeaderClasses": "TopCapsule",
    "appDetailsClasses": "ScrollContainer InnerContainer",
    "playSectionClasses": "GameStat GameStatRight PlayBarLabel PlayBarDetailLabel MenuButton GameStatsSection AppButtonsContainer",
    "appActionButtonClasses": "ButtonText ButtonChild PlayButton PlayButtonContainer",
    "basicAppDetailsSectionStylerClasses": "AppDetailsRoot PlaySection AppButtons",
}


def missing(classes: dict) -> list[str]:
    """Names this Steam build did not give. They go to the log, so a player's report says what an update moved."""
    lost = [key for group, keys in _EXPECTED.items() for key in keys.split() if not (classes.get(group) or {}).get(key)]
    found = {**(classes.get("desktop") or {}), "play": classes.get("playSectionClasses") or {}}   # extract() moves "play"
    return lost + [f"{group}.{key}" for group, *_, keys in _DESKTOP for key in keys.split()
                   if not (found.get(group) or {}).get(key)]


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
