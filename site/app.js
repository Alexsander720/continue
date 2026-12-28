"use strict";
const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const make = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
};
const remembered = key => { try { return localStorage.getItem(key); } catch { return null; } };
const remember = (key, value) => { try { localStorage.setItem(key, value); } catch { /* private window */ } };

/* ── language ── */
const query = new URLSearchParams(location.search);
const LOCALE = { en: "en-GB", uk: "uk-UA", ru: "ru-RU" };
const guess = () => { const own = navigator.language.toLowerCase(); return own.startsWith("uk") ? "uk" : /^(ru|be)/.test(own) ? "ru" : "en"; };
let lang = [query.get("lang"), remembered("lang"), guess()].find(name => LANGS.includes(name));
const L = value => value && typeof value === "object" ? value[lang] : value || "";
const number = (value, digits = 0) => new Intl.NumberFormat(LOCALE[lang], { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
const T = (key, values = {}) => (STR[lang][key] || STR.en[key]).replace(/\{(\w+)\}/g, (_, name) => values[name]);
const COUNTS = { version: RELEASE.version, games: CATALOG.length, demo: DEMO.length };

function showTexts() {
  document.documentElement.lang = lang;
  document.title = T("page.title");
  for (const node of $$("[data-i18n]")) node.innerHTML = T(node.dataset.i18n, COUNTS);
  for (const node of $$("[data-i18n-aria]")) node.setAttribute("aria-label", T(node.dataset.i18nAria));
  for (const node of $$("[data-i18n-alt]")) node.alt = T(node.dataset.i18nAlt);
  for (const node of $$("[data-i18n-placeholder]")) node.placeholder = T(node.dataset.i18nPlaceholder);
  for (const button of $$("[data-lang]")) button.setAttribute("aria-pressed", button.dataset.lang === lang);
  for (const link of $$("[data-doc]")) link.href = `${REPO}/blob/main/docs/${link.dataset.doc}${lang === "en" ? "" : "." + lang}.md`;
  $("#points").innerHTML = POINTS[lang].map(([title, text]) => `<div><dt>${title}</dt><dd>${text}</dd></div>`).join("");
  $("#newsList").innerHTML = NEWS[lang].map(text => `<li>${text}</li>`).join("");
  $("#questions").innerHTML = FAQ[lang].map(([question, answer]) => `<details><summary>${question}</summary><p>${answer}</p></details>`).join("");
  $("#gamePicker").replaceChildren(...DEMO.map(id => { const option = make("option", "", nameOf(id)); option.value = id; return option; }));
  resetCopyFeedback();
  showPower(); showCatalog(); showPause(); showClipsPause(); showGame(); tick();
}

function showPower() {
  const most = Math.max(...POWER.map(row => row[1]));
  $("#power").innerHTML = POWER.map(([key, watts], i) => `<tr class="${i % 2 ? "video" : ""}"><td>${T(key)}</td>`
    + `<td>${T("pw.unit", { w: number(watts, 1), h: number(BATTERY / watts, 1) })}</td><td><i style="width:${Math.round(watts / most * 100)}%"></i></td></tr>`).join("");
}

/* ── the card, drawn as the plugin draws it ── */
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
const screen = $("#screen"), device = $("#device"), wrap = $("#screenWrap");
const names = Object.fromEntries(CATALOG.map(game => [game.id, game.name]));
const nameOf = id => L(names[id]).replace(/ \([^)]*\)$/, "");
let game = DEMO.includes(query.get("game")) ? query.get("game") : DEMO[0];
let big = [query.get("device"), remembered("device"), "deck"].find(value => ["deck", "pc"].includes(value)) === "pc";
let paused = reduced;
const SPOILER_GAMES = new Set(['2322010', '532210']);
const revealed = new Set();
const spoilerLocked = () => SPOILER_GAMES.has(game) && !revealed.has(game);

function syncDemoURL() {
  const url = new URL(location.href);
  for (const [key, value] of Object.entries({game, device: big ? "pc" : "deck", lang})) url.searchParams.set(key, value);
  if (screen.classList.contains("stock")) url.searchParams.set("view", "stock");
  else url.searchParams.delete("view");
  history.replaceState(history.state, "", url);
  return url.href;
}

function picture(icon, className) {
  if (GLYPHS[icon]) {
    const holder = make("div");
    holder.innerHTML = GLYPHS[icon];
    holder.firstChild.setAttribute("class", "gh-glyph");
    return holder.firstChild;
  }
  const image = make("img", className);
  image.src = `media/${icon}`; image.alt = "";
  return image;
}

function people(fact) {
  const node = make("div", "gh-fact gh-people"), head = make("div", "gh-hd"), row = make("div", "gh-pp-row");
  head.append(make("div", "gh-fl", L(fact.label)), make("div", "gh-fv", L(fact.value)));
  for (const person of fact.people) {
    const cell = make("div", "gh-pp" + (person.dead ? " dead" : ""));
    cell.append(person.icon ? picture(person.icon) : make("div", "gh-pp-ph"), make("span", "", L(person.name)));
    row.append(cell);
  }
  node.append(head, row);
  return node;
}

function counters(fact) {
  const node = make("div", `gh-fact gh-icons gh-ic-${fact.kind || "fav"}${fact.wide ? " gh-ic-span" : ""}`), box = make("div"), row = make("div", "gh-ic-row");
  for (const { icon, name, value, done, total, got } of fact.cells) {
    const cell = make("div", "gh-ic" + (got ? " gh-ic-got" : !value && !total ? "" : !done ? " gh-ic-zero" : value && total && done >= total ? " gh-ic-full" : ""));
    const label = [L(name), L(value) || (total ? `${done || 0}/${total}` : '')].filter(Boolean).join(' ');
    cell.setAttribute('role', 'button');
    cell.tabIndex = 0;
    cell.setAttribute('aria-label', label);
    cell.setAttribute('aria-expanded', 'false');
    const tooltip = make('span', 'counter-tip', label);
    tooltip.setAttribute('aria-hidden', 'true'); // The cell name already announces the complete counter.
    const disclose = open => {
      cell.classList.toggle('tip-open', open);
      if (open) cell.classList.remove('tip-dismissed');
      cell.setAttribute('aria-expanded', open);
    };
    cell.onfocus = () => disclose(true);
    cell.onblur = () => disclose(false);
    cell.onpointerenter = event => { if (event.pointerType !== 'touch' && !cell.classList.contains('tip-dismissed')) disclose(true); };
    cell.onpointerleave = event => {
      if (event.pointerType === 'touch') return;
      disclose(false); cell.classList.remove('tip-dismissed');
    };
    let pointerWasOpen = false;
    cell.onpointerdown = event => {
      // Scrolling under a mouse cursor can show the tip before the first tap.
      pointerWasOpen = cell.classList.contains('tip-open') && (event.pointerType !== 'touch' || document.activeElement === cell);
    };
    cell.onclick = event => disclose(event.detail ? !pointerWasOpen : !cell.classList.contains('tip-open'));
    cell.onkeydown = event => {
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); cell.click(); }
    };
    cell.append(tooltip);
    cell.append(icon ? picture(icon, fact.kind === "ach" && !got ? "gh-ic-steam-gray" : "") : make("div", "gh-ic-ph"));
    if (value) cell.append(make("span", "gh-ic-v", L(value)));
    for (const child of cell.children) child.setAttribute('aria-hidden', 'true');
    row.append(cell);
  }
  box.append(make("div", "gh-fl", L(fact.label)), row);
  node.append(box);
  return node;
}

// Capture before the dialog's native Escape action, including tips opened by hover alone.
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return;
  const tips = $$('.gh-ic.tip-open');
  if (!tips.length) return;
  event.preventDefault();
  event.stopPropagation();
  for (const cell of tips) {
    cell.classList.remove('tip-open');
    cell.classList.add('tip-dismissed');
    cell.setAttribute('aria-expanded', 'false');
  }
}, true);

function plain(fact) {
  const node = make("div", "gh-fact"), box = make("div");
  if (fact.icon) node.append(picture(fact.icon, "gh-icon-img gh-icon-own"));
  box.append(make("div", "gh-fl", L(fact.label)), make("div", "gh-fv" + (fact.full ? " gh-full" : ""), L(fact.value)));
  node.append(box);
  return node;
}

/* ── what the card shows: how much, and a switch for every field ── */
const FEW = 3;             // as in plugin/py_modules/card_layout.py
const byHand = new Map();  // game: {field: on or off}, until the page is closed
let level = "main";        // for all games
function fields(card) {
  const names = new Map(), mine = byHand.get(game) || {};
  for (const { id, label } of card.facts) names.set(id, [...names.get(id) || [], L(label).replace(/\s*[·:]\s*\d+(\s*\/\s*\d+)?\s*$/, "")]);
  const saved = [...names.keys()].filter(id => id !== "achievements"), off = new Set(card.facts.filter(fact => fact.off).map(fact => fact.id));
  const usual = level === "all" ? saved : saved.filter(id => !off.has(id)).slice(0, level === "few" ? FEW : undefined);
  const lines = [["place", T("set.place"), card.title], ["objective", T("set.goal"), card.detail]].filter(([, , text]) => text);
  return [...lines, ...[...names].map(([id, all]) => [id, [...new Set(all)].join(", ")])]
    .map(([id, name]) => ({ id, name, on: mine[id] ?? (!saved.includes(id) || usual.includes(id)) }));
}
function showSwitches(list) {
  for (const button of $$("[data-level]")) button.setAttribute("aria-pressed", button.dataset.level === level && !byHand.has(game));
  const row = $("#switches"), held = row.contains(document.activeElement) && document.activeElement.dataset.field;
  row.replaceChildren(...list.map(({ id, name, on }) => {
    const button = make("button", "", name);
    button.dataset.field = id;
    button.setAttribute("aria-pressed", on);
    button.onclick = () => { byHand.set(game, { ...byHand.get(game), [id]: !on }); showView(false); showGame(); };
    return button;
  }));
  if (held) row.querySelector(`[data-field="${held}"]`)?.focus({ preventScroll: true });
}
for (const button of $$("[data-level]")) button.onclick = () => { level = button.dataset.level; byHand.clear(); showView(false); showGame(); };

function fit() {
  if (screen.classList.contains("stock")) return;
  useHubLook(big);
  FIT.barRight = big ? 921 : 826;
  const bar = $("#facts");
  fitPanel($("#panel"), bar, $("#logo"), FIT.barRight - 36, null, game in VIDEO);
  const first = lineStarts(bar);
  for (const fact of bar.children) fact.classList.toggle("gh-rowstart", first.has(fact));
}

function showGame() {
  const locked = spoilerLocked(), original = CARDS[game];
  const card = locked ? { ...original, title: '', sub: '', detail: '', facts: [], hours: [0,0], played: '' } : original;
  const logo = $("#logo"), address = `media/${game}/logo.png`;
  $('#spoilerCover').hidden = !locked;
  $('#spoilerHide').hidden = locked || !SPOILER_GAMES.has(game);
  $('#spoilerReveal').setAttribute('aria-expanded', !locked);
  screen.classList.toggle('spoiler-locked', locked);
  screen.style.setProperty("--accent", card.accent);
  if (!locked && !logo.src.endsWith(address)) {
    logo.src = address;
    logoIsDark(logo.src).then(look => { if (logo.src.endsWith(address)) logo.className = `gh-logo${look ? ` gh-logo-${look === "invert" ? "dark" : look}` : ""}`; });
  }
  showBackground();
  logo.alt = $("#stockLogo").alt = nameOf(game);
  if (!locked) $("#stockLogo").src = address;
  if (!locked) $("#rail").src = `media/${game}/${card.rail}`;
  else for (const image of [logo,$('#stockLogo'),$('#rail')]) image.removeAttribute('src');
  $("#rule").classList.add("gh-has-rail");
  const list = fields(card), on = new Set(list.filter(field => field.on).map(field => field.id));
  for (const [line, field] of [["title", "place"], ["sub", "place"], ["detail", "objective"]]) {
    const node = $(`#${line}`);
    node.textContent = L(card[line]);
    node.hidden = !node.textContent || !on.has(field);
  }
  $("#kicker").hidden = !on.has("place");
  showSwitches(list);
  $("#facts").replaceChildren(...card.facts.filter(fact => on.has(fact.id)).map(fact => fact.people ? people(fact) : fact.cells ? counters(fact) : plain(fact)));
  const [story, full] = card.hours, hours = n => T("card.hours", { n: number(n) });
  $("#stats").replaceChildren(...[["card.played", L(card.played)], ["card.story", story && hours(story)], ["card.full", full && hours(full)]]
    .filter(([, value]) => value).map(([key, value]) => {
      const cell = make("div", key === "card.played" ? "" : "added");
      cell.append(make("dt", "", T(key)), make("dd", "", value));
      return cell;
    }));
  $("#playLabel").textContent = T(big && !screen.classList.contains("stock") ? "card.continue" : "card.play");
  $("#gameName").textContent = $("#bigName").textContent = $("#currentGame").textContent = nameOf(game);
  $("#gamePicker").value = game;
  $("#mediaBadge").textContent = T(({recording: "demo.recording", trailer: "demo.trailer"})[VIDEO[game]] || "demo.art");
  showSource(card.source);
  for (const cover of $$(".cover")) { cover.setAttribute("aria-pressed", cover.dataset.game === game); cover.setAttribute("aria-label", nameOf(cover.dataset.game)); }
  fit();
  syncDemoURL();
  requestAnimationFrame(showSwipeHint);
}

function showSource({ author, url, date, made }) {
  const day = date ? `, ${new Date(`${date}T12:00`).toLocaleDateString(LOCALE[lang], { dateStyle: "long" }).replace(/ [гр]\.$/, "")}` : "";
  const save = author ? T("src.by", { author: `<a href="${url}">${author}</a>` }) : T(made ? "src.made" : "src.own", { date: day });
  $("#source").innerHTML = `${save} ${T(`bg.${VIDEO[game] || "art"}`)}`;
}

/* ── background: the picture at once, the video over it when it can play ── */
const videos = $$("#background video");
let seen = false, nearDemo = false, bgKey = "";
function showBackground() {
  const locked = spoilerLocked(), key = `${game}|${locked ? 1 : 0}|${paused ? 1 : 0}|${nearDemo ? 1 : 0}`;
  if (key === bgKey) return;
  bgKey = key;
  $("#background").style.backgroundImage = locked ? "none" : `url("media/${game}/poster.jpg")`;
  const [old, next] = videos[0].classList.contains("on") ? videos : [...videos].reverse();
  for (const video of videos) { video.oncanplay = null; video.classList.remove("on"); video.pause(); }
  for (const video of videos) { video.removeAttribute("src"); video.load(); }
  $("#pause").hidden = locked || !(game in VIDEO);
  if (locked || !(game in VIDEO) || paused || !nearDemo) return;
  next.oncanplay = () => { next.oncanplay = null; next.classList.add("on"); if (seen) next.play().catch(() => {}); };
  next.src = `media/${game}/loop.mp4#t=.8`;   // every clip fades in from black
}
function showPause() {
  $("#pause").textContent = T(paused ? "demo.play" : "demo.pause");
  $("#pause").setAttribute("aria-pressed", paused);
}
$("#pause").onclick = () => { paused = !paused; showPause(); showBackground(); };
const mediaApproach = new IntersectionObserver(([entry]) => {
  if (!entry.isIntersecting) return;
  nearDemo = true; showBackground(); mediaApproach.disconnect();
}, { rootMargin: "250px" });
mediaApproach.observe(device);
new IntersectionObserver(([entry]) => {
  seen = entry.isIntersecting;
  const video = $("#background video.on");
  if (video) seen ? video.play().catch(() => {}) : video.pause();
}).observe(device);
let clipsPaused = reduced;
const visibleClips = new Set();
function showClipsPause() {
  const button = $("#clipsPause");
  button.hidden = false;
  button.textContent = T(clipsPaused ? "clips.play" : "clips.pause");
  button.setAttribute("aria-pressed", clipsPaused);
}
function playClips() {
  for (const clip of $$(".clips video")) {
    if (visibleClips.has(clip) && !clipsPaused) clip.play().catch(() => {});
    else clip.pause();
  }
}
$("#clipsPause").onclick = () => { clipsPaused = !clipsPaused; showClipsPause(); playClips(); };
const clips = new IntersectionObserver(entries => {
  for (const { target, isIntersecting } of entries) {
    if (isIntersecting) visibleClips.add(target);
    else visibleClips.delete(target);
  }
  playClips();
}, { threshold: .3 });
for (const clip of $$(".clips video")) clips.observe(clip);

/* ── demo: device, comparison, choice of the game ── */
let screenFitFrame = null;
function fitScreen() {
  const width = big ? 1280 : 854, smallest = $("#big").open || innerWidth > 820 ? 0 : big ? .46 : .62;
  device.style.setProperty("--s", Math.max(wrap.clientWidth / width, smallest));
  // Touch-target minimums depend on --s. Refit after the new layout applies,
  // coalescing resize/device/dialog changes without resizing the observed wrap.
  if (screenFitFrame !== null) return;
  screenFitFrame = requestAnimationFrame(() => {
    screenFitFrame = null;
    fit();
    showSwipeHint();
  });
}
function showSwipeHint() {
  const overflow = innerWidth <= 820 && !$("#big").open && wrap.scrollWidth > wrap.clientWidth + 1;
  $("#swipeHint").hidden = !overflow;
  device.classList.toggle("has-overflow", overflow);
}
new ResizeObserver(fitScreen).observe(wrap);
function showDevice() {
  device.classList.toggle("is-pc", big); device.classList.toggle("is-deck", !big); screen.classList.toggle("pc", big);
  for (const button of $$("[data-device]")) button.setAttribute("aria-pressed", (button.dataset.device === "pc") === big);
  fitScreen();
}
for (const button of $$("[data-device]")) button.onclick = () => { big = button.dataset.device === "pc"; remember("device", button.dataset.device); showDevice(); showGame(); };
function showView(stock) {
  screen.classList.toggle("stock", stock);
  for (const button of $$("[data-view]")) button.setAttribute("aria-pressed", (button.dataset.view === "stock") === stock);
  syncDemoURL();
}
for (const button of $$("[data-view]")) button.onclick = () => { showView(button.dataset.view === "stock"); showGame(); };

$("#covers").append(...DEMO.map(id => {
  const cover = make("button", "cover"), image = make("img");
  image.src = `media/${id}/cover.jpg`; image.alt = ""; image.loading = "lazy";
  cover.dataset.game = id;
  cover.onclick = () => choose(id);
  cover.append(image);
  return cover;
}));
function choose(id) {
  game = id;
  showGame();
  const row = $("#covers"), cover = $(`.cover[data-game="${id}"]`);
  row.scrollTo({ left: cover.offsetLeft - row.offsetLeft - (row.clientWidth - cover.offsetWidth) / 2, behavior: reduced ? "auto" : "smooth" });
  wrap.scrollLeft = 0;
}
const step = by => choose(DEMO[(DEMO.indexOf(game) + by + DEMO.length) % DEMO.length]);
$("#gamePicker").onchange = event => choose(event.target.value);
for (const button of $$("[data-step]")) button.onclick = () => step(+button.dataset.step);
$("#big").addEventListener("keydown", event => {
  if (event.key !== "Tab" || event.altKey || event.ctrlKey || event.metaKey || !$("#big").open) return;
  const controls = [...$("#big").querySelectorAll('a[href],button,input,select,textarea,[tabindex]')].filter(node =>
    node.tabIndex >= 0 && !node.matches(":disabled") && !node.closest("[inert]") &&
    node.getClientRects().length && getComputedStyle(node).visibility === "visible");
  const first = controls[0], last = controls[controls.length - 1];
  if (!first) { event.preventDefault(); $("#big").focus(); return; }
  if (!controls.includes(document.activeElement) || document.activeElement === (event.shiftKey ? first : last)) {
    event.preventDefault();
    (event.shiftKey ? last : first).focus({ preventScroll: true });
  }
});
addEventListener("keydown", event => {
  const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
  if (!by || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.target.closest("input,select,textarea,pre,[contenteditable]:not([contenteditable=false])") || !(event.target.closest("#demo") || $("#big").open)) return;
  event.preventDefault();
  step(by);
});
let held = false, gamepadFrame = null;
function gamepad() {   // the site opened on a Deck: the cross and the shoulder buttons turn the games
  gamepadFrame = null;
  if (document.hidden) { held = false; return; }
  const pads = [...navigator.getGamepads()].filter(Boolean);
  const by = pads.some(pad => pad.buttons[15]?.pressed || pad.buttons[5]?.pressed) - pads.some(pad => pad.buttons[14]?.pressed || pad.buttons[4]?.pressed);
  if (by && !held && (seen || $("#big").open)) step(by);
  held = !!by;
  if (pads.length) gamepadFrame = requestAnimationFrame(gamepad);
  else held = false;
}
const startGamepad = () => { if (!document.hidden && gamepadFrame === null) gamepadFrame = requestAnimationFrame(gamepad); };
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { if (gamepadFrame !== null) cancelAnimationFrame(gamepadFrame); gamepadFrame = null; held = false; }
  else startGamepad();
});
addEventListener("gamepadconnected", startGamepad);
if (navigator.getGamepads) startGamepad();

$("#expand").onclick = () => {
  $("#deviceMount").style.minHeight = `${device.offsetHeight}px`;
  $("#bigMount").append(device);
  $("#big").showModal(); $("#bigClose").focus({ preventScroll: true }); document.body.classList.add("has-dialog");
  fitScreen();
};
$("#bigClose").onclick = () => $("#big").close();
$("#big").onclick = event => { if (event.target === $("#big")) $("#big").close(); };
$("#big").onclose = () => {
  $("#deviceMount").append(device); $("#deviceMount").style.minHeight = "";
  document.body.classList.remove("has-dialog");
  fitScreen(); $("#expand").focus({ preventScroll: true });
};
const tick = () => { $("#clock").textContent = new Date().toLocaleTimeString(LOCALE[lang], { hour: "2-digit", minute: "2-digit" }); };
setInterval(tick, 10000);

/* ── the table of games ── */
const FIRST = innerWidth > 820 ? 12 : 6;
let whole = false, catalogFilter = "all";
function showCatalog() {
  const wanted = $("#search").value.trim().toLocaleLowerCase();
  const found = CATALOG.filter(({ id, name, shows }) => (catalogFilter === "all" || (catalogFilter === "demo" ? DEMO.includes(id) : id in VIDEO))
    && (!wanted || [L(name), L(shows), id].some(text => text.toLocaleLowerCase().includes(wanted))));
  const shown = whole ? found : found.slice(0, FIRST);
  $("#catalog").replaceChildren(...shown.map(({ id, name, shows, saves, by }) => {
    const row = make("li"), body = make("div"), text = make("p"), foot = make("p", "foot");
    let cover = make("div", "blank", L(name)[0]);
    if (!NO_COVER.includes(id)) { cover = make("img"); cover.src = `media/${id}/cover.jpg`; cover.alt = ""; cover.loading = "lazy"; }
    const [head, ...rest] = L(shows).split("; ");
    text.append(head); if (rest.length) text.append(". ", make("span", "", rest.join("; ").replace(/^./, letter => letter.toLocaleUpperCase()) + "."));
    foot.append(make("span", "", saves === 1 ? T("games.save") : T("games.saves", { n: saves })));
    if (by) { const link = make("a", "", by[0]); link.href = by[1]; const credit = make("span"); credit.innerHTML = T("games.by", { author: link.outerHTML }); foot.append(credit); }
    if (DEMO.includes(id)) {
      const button = make("button", "", T("games.show"));
      button.setAttribute("aria-label", `${button.textContent}: ${nameOf(id)}`);
      button.onclick = () => {
        showView(false); choose(id);
        const url = new URL(location.href); url.hash = "demo"; history.replaceState(history.state, "", url);
        $("#demo").scrollIntoView({ behavior: reduced ? "auto" : "smooth" });
        $("#demoHeading").focus({ preventScroll: true });
      };
      foot.append(button);
    }
    body.append(make("h3", "", L(name)), text, foot);
    row.append(cover, body);
    return row;
  }));
  $("#catalogEmpty").hidden = found.length > 0;
  $("#catalogMore").hidden = shown.length >= found.length;
  $("#catalogMore").textContent = T("games.more", { n: found.length - shown.length });
  $("#catalogStatus").textContent = T("games.status", { n: found.length, shown: shown.length });
  $("#catalogClear").hidden = !wanted && catalogFilter === "all";
  for (const button of $$("[data-filter]")) button.setAttribute("aria-pressed", button.dataset.filter === catalogFilter);
}
$("#search").oninput = () => { whole = false; showCatalog(); };
for (const button of $$("[data-filter]")) button.onclick = () => { catalogFilter = button.dataset.filter; whole = false; showCatalog(); };
$("#catalogClear").onclick = () => { catalogFilter = "all"; whole = false; $("#search").value = ""; showCatalog(); $("#search").focus({preventScroll:true}); };
$("#catalogMore").onclick = () => { whole = true; showCatalog(); };

/* ── addresses ── */
const verification = $("#verifyDownload");
if (location.hash === "#verifyDownload") verification.open = true;
for (const link of $$('a[href="#verifyDownload"]')) link.addEventListener("click", event => {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  verification.open = true;
  // The browser moves focus to the fragment first.
  requestAnimationFrame(() => verification.querySelector("summary").focus({ preventScroll: true }));
});
$("#deckCommand").textContent = `curl -fL https://raw.githubusercontent.com/Alexsander720/continue/main/deck/install_deck.sh -o install_deck.sh && bash install_deck.sh --version ${RELEASE.version}`;
$("#checksumCommand").textContent = `sha256sum -c continue-deck-${RELEASE.version}.zip.sha256`;
$("#windowsChecksumCommand").textContent = `Get-FileHash .\\continue-pc-${RELEASE.version}.zip -Algorithm SHA256\nGet-Content .\\continue-pc-${RELEASE.version}.zip.sha256`;
$("#softwareMetadata").textContent = JSON.stringify({...JSON.parse($("#softwareMetadata").textContent), softwareVersion: RELEASE.version});
let copyTimer = null, copyButton = null, copyRequest = 0;
function resetCopyFeedback() {
  clearTimeout(copyTimer); copyTimer = null; copyRequest++;
  if (copyButton) { copyButton.textContent = T(copyButton.dataset.i18n); copyButton.style.width = ""; }
  copyButton = null;
  $("#copyStatus").textContent = ""; $("#copyFallback").hidden = true;
}
async function copyPlainText(button, value, target) {
  resetCopyFeedback();
  const request = copyRequest;
  try {
    await navigator.clipboard.writeText(value);
    if (request !== copyRequest) return;
    copyButton = button; button.style.width = `${button.getBoundingClientRect().width}px`;
    button.textContent = T("copy.done"); $("#copyStatus").textContent = T("copy.done");
    copyTimer = setTimeout(resetCopyFeedback, 2000);
  } catch {
    if (request !== copyRequest) return;
    $("#copyStatus").textContent = T("copy.fallback");
    if (target) {
      target.focus({preventScroll:true}); const range = document.createRange(); range.selectNodeContents(target);
      const selection = getSelection(); selection.removeAllRanges(); selection.addRange(range);
    } else {
      const field = $("#copyFallback"); field.value = value; field.hidden = false; field.focus({preventScroll:true}); field.select();
    }
  }
}
for (const button of $$("[data-copy-text]")) button.onclick = () => {
  const target = document.getElementById(button.dataset.copyText); copyPlainText(button, target.textContent, target);
};
$("#demoLink").onclick = () => {
  const url = new URL(syncDemoURL()); url.hash = "demo";
  copyPlainText($("#demoLink"), url.href);
};
for (const link of $$("[data-release]")) link.href = RELEASE[link.dataset.release];
for (const link of $$("[data-donate]")) link.href = DONATE[link.dataset.donate];
for (const button of $$("[data-copy]")) {
  const value = DONATE[button.dataset.copy], text = button.querySelector("span");
  text.textContent = value;
  button.onclick = async () => {
    if (button.dataset.qr) $("#cryptoQr").src = button.dataset.qr;
    try { await navigator.clipboard.writeText(value.replaceAll(" ", "")); } catch { return; }
    text.textContent = T("sup.copied"); button.classList.add("copied");
    setTimeout(() => { text.textContent = value; button.classList.remove("copied"); }, 1500);
  };
}
$("#author").textContent = AUTHOR.name; $("#author").href = AUTHOR.steam;
$("#example").textContent = EXAMPLE;

/* ── top of the page ── */
const top_ = $("header.top"), toggle = $("#navToggle");
const menu = open => { top_.classList.toggle("open", open); toggle.setAttribute("aria-expanded", open); };
toggle.onclick = () => {
  const open = !top_.classList.contains("open");
  menu(open);
  if (open) $("#nav a").focus({ preventScroll: true });
};
for (const link of $$("#nav a")) link.addEventListener("click", () => menu(false));
document.addEventListener("focusin", event => {
  if (top_.classList.contains("open") && !top_.contains(event.target)) menu(false);
});
addEventListener("keydown", event => { if (event.key === "Escape" && top_.classList.contains("open")) { menu(false); toggle.focus(); } });
addEventListener("scroll", () => top_.classList.toggle("scrolled", scrollY > 8), { passive: true });
for (const button of $$("[data-lang]")) button.onclick = () => { lang = button.dataset.lang; remember("lang", lang); showTexts(); };

$('#spoilerReveal').onclick = () => { revealed.add(game); showGame(); $('#spoilerHide').focus({preventScroll:true}); };
$('#spoilerHide').onclick = () => { revealed.delete(game); showGame(); $('#spoilerReveal').focus({preventScroll:true}); };
showDevice(); showView(query.get("view") === "stock");
showTexts();
$("#logo").addEventListener("load", fit);
document.fonts?.ready.then(fit);
