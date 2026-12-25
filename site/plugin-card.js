// Made by tools/build_site_cards.py out of the plugin itself. Do not edit by hand.
const FIT = { width: 560, barRight: 826, top: 40, gap: 16, rootH: 534, barBottom: 92, barTop: 442, lines: 3,
  scales: [1.45, 1.35, 1.25, 1.15, 1.07, 1.0], tight: [0.94, 0.88], oneRow: [1.45, 1.35, 1.25, 1.15, 1.07, 1.0], twoRows: [1.25, 1.15, 1.07, 1.0],
  flow: [1.25, 1.15, 1.07, 1.0], logoH: [130, 112, 96, 84], logoMin: 66, logoW: 480 };

// The look for a big screen (PC, TV, a monitor at the Deck), in the units of the panel (x534/720 of the screen). There is
// room enough on it, so the type is never enlarged, only made smaller when something does not fit.
const FIT_DECK = { scales: FIT.scales, tight: FIT.tight, oneRow: FIT.oneRow, twoRows: FIT.twoRows, flow: FIT.flow, logoH: FIT.logoH, logoMin: FIT.logoMin, logoW: FIT.logoW };
const FIT_HUB = { scales: [1.0, 0.94, 0.88, 0.82], tight: [], oneRow: [1.0, 0.94, 0.88], twoRows: [1.0, 0.94], flow: [1.0, 0.94, 0.88], logoH: [85, 76, 68], logoMin: 52, logoW: 342 };
function useHubLook(on) { Object.assign(FIT, on ? FIT_HUB : FIT_DECK); }

// The visible facts that open a line: the one before them stands further to the right.
function lineStarts(bar) {
  const shown = [...bar.querySelectorAll(".gh-fact")].filter(f => f.style.display !== "none");
  return new Set(shown.filter((f, i) => !i || f.offsetLeft <= shown[i - 1].offsetLeft));
}

function fitBar(bar, width, lines = FIT.lines, largest = Infinity) {
  const bottom = FIT.rootH - FIT.barBottom;
  if (!bar) return FIT.barTop = bottom;
  const facts = [...bar.querySelectorAll(".gh-fact")];
  const groups = bar.querySelector(".gh-icons");
  let count = facts.length;
  const tooWide = scale => bar.scrollWidth * scale > width + 1;
  const grid = (columns, scale) => {
    bar.classList.remove("gh-flow", "gh-wrap"); bar.style.width = "";
    bar.style.gridTemplateColumns = `repeat(${columns}, max-content)`;
    bar.style.transform = `scale(${scale})`;
    return !tooWide(scale);
  };
  const flow = (most, scale, wrap = false) => {
    bar.classList.add("gh-flow"); bar.classList.toggle("gh-wrap", wrap); bar.style.width = `${width / scale}px`;
    bar.style.gridTemplateColumns = "";
    bar.style.transform = `scale(${scale})`;
    return !tooWide(scale) && lineStarts(bar).size <= most;
  };
  const done = (scale, most) => {   // a narrow fact may still find room where the wide one before it did not
    for (const fact of facts.slice(count)) {
      fact.style.display = "";
      if (tooWide(scale) || lineStarts(bar).size > most) fact.style.display = "none";
    }
    return FIT.barTop = bottom - bar.offsetHeight * scale;
  };
  const show = () => facts.forEach((f, i) => { f.style.display = i < count ? "" : "none"; });
  for (; count > 1; count--) {
    show();
    for (const scale of FIT.oneRow) if (scale <= largest && grid(count, scale)) return done(scale, 1);
    if (count < 3 && !groups) continue;
    if (!groups) for (const scale of FIT.twoRows) if (scale <= largest && grid(Math.ceil(count / 2), scale)) return done(scale, 2);
    for (let line = 2; line <= lines; line++)
      for (const scale of FIT.flow) if (scale <= largest && flow(line, scale)) return done(scale, line);
    if (groups && flow(lines, FIT.flow.at(-1), true)) return done(FIT.flow.at(-1), lines);   // a group wider than the screen
  }
  show();
  return done(FIT.oneRow.find(scale => grid(1, scale)) || FIT.oneRow.at(-1), 1);
}

function fitPanel(el, bar, logo, barWidth, shot, video) {
  if (!el) return;
  fitText(el, bar, logo, barWidth, shot, video);
  const facts = FIT.rootH - FIT.barTop;   // from the edge of the window, 92 of it is the row with Play
  el.parentElement?.style.setProperty("--gh-tall-facts", bar && facts > 240 ? facts + 40 + "px" : "0px");
}

function fitText(el, bar, logo, barWidth, shot, video) {
  const det = el.querySelector(".gh-detail");
  const optional = [...el.querySelectorAll(".gh-optional")];
  // With a live background the text stays narrower, smaller and up to four lines, so that the video is seen.
  // Without one (a picture, a game that is not installed) the description is large and whole.
  const narrow = video ? 470 : FIT.width;
  const scales = video ? FIT.scales.filter(x => x <= 1.15) : FIT.scales;
  let avail = 0, scale = 1;
  // Under CSS zoom getBoundingClientRect() counts in the units of the panel up to Chrome 127 and in those of the screen
  // later; offsetHeight is the same in both.
  const fits = () => el.offsetHeight * scale <= avail;
  const setLogo = (hv, sc) => { if (logo) { logo.style.maxHeight = (hv / sc) + "px"; logo.style.maxWidth = (FIT.logoW / sc) + "px"; } };
  const grow = sc => {   // everything fits: the logo gets the rest of the room
    for (const hv of FIT.logoH) { setLogo(hv, sc); if (fits()) return; }
    setLogo(FIT.logoMin, sc);
  };
  // Smaller facts first, then the text over a video takes its full width, then smaller type, then one line less.
  const least = FIT.flow.at(-1);
  const steps = [...FIT.flow.map((size, i) => [FIT.lines, i ? size : Infinity, scales, narrow]), [FIT.lines, least, video ? scales : [], FIT.width],
    [FIT.lines, least, FIT.tight, FIT.width], [FIT.lines - 1, Infinity, scales, narrow]];
  for (const [lines, largest, sizes, width] of steps) {
    if (!sizes.length) continue;
    if (lines < FIT.lines && !bar.classList.contains("gh-flow")) break;   // no line to give back
    const barTop = fitBar(bar, barWidth, lines, largest);
    if (shot) {   // the picture of the save stands in line with the facts; below 100 a place can't be recognised on a Deck
      const hgt = bar ? Math.max(100, Math.min(130, FIT.rootH - FIT.barBottom - barTop)) : 118;
      shot.style.height = hgt + "px"; shot.style.width = Math.round(hgt * 16 / 9) + "px";
    }
    avail = barTop - FIT.top - FIT.gap;
    if (det) det.style.webkitLineClamp = video ? "4" : "20";
    for (const dropOptional of [false, true]) {
      optional.forEach(o => { o.style.display = dropOptional ? "none" : ""; });
      for (const sc of sizes) {
        scale = sc;
        el.style.width = (width / sc) + "px";
        el.style.transform = `scale(${sc})`;
        // Bound the PNG by available space, independently of the text height.
        // Both image dimensions stay auto so either limit scales it uniformly.
        el.style.setProperty("--gh-rail-height", Math.max(0, avail / sc - 2) + "px");
        el.style.setProperty("--gh-rail-room", Math.max(8, el.offsetLeft / sc - 8) + "px");   // a larger text must not push it off the screen
        setLogo(FIT.logoMin, sc);
        if (fits()) { grow(sc); return; }
      }
    }
    if (!bar) break;
  }
  el.style.width = FIT.width / scale + "px";
  for (const clamp of [6, 5, 4, 3, 2]) {   // the last resort: the description doesn't fit even in the smallest type
    if (det) det.style.webkitLineClamp = String(clamp);
    if (fits()) return;
  }
}

// ───────────── строка Steam внизу: время прохождения рядом с «Запуск» / «Наиграно» ─────────────
// Строку рисует Steam; добавляем к ней пункты-клоны её же пунктов (тот же вид). Длинные подписи Steam
// укорачиваем («Последний запуск» → «Запуск», «Вы играли» → «Наиграно»), чтобы всё влезло до кнопок справа.

// A dark logo is lost on the dark shade. Black ones are shown in light colours (the hue stays); a logo of which only
// some parts are black (Ghost of Tsushima, Forza Horizon) too, unless its light parts would be lost then: it gets a light edge.
function logoLook(d, w, hgt) {
  const turned = (r, g, b) => {   // what invert(1) hue-rotate(180deg) makes of it, the brightest channel
    r = 255 - r; g = 255 - g; b = 255 - b;
    return Math.min(255, Math.max(-.574 * r + 1.43 * g + .144 * b, .426 * r + .43 * g + .144 * b, .426 * r + 1.43 * g - .856 * b));
  };
  let sum = 0, n = 0;
  for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 60) { sum += 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]; n++; }
  if (n <= 30) return "";
  if (sum / n < 70) return "invert";
  let parts = 0, lost = 0, lostTurned = 0;   // squares of 8 x 8 with something of the logo in them
  for (let y = 0; y < hgt; y += 8) for (let x = 0; x < w; x += 8) {
    let all = 0, ink = 0, seen = 0, seenTurned = 0;
    for (let v = y; v < Math.min(hgt, y + 8); v++) for (let u = x; u < Math.min(w, x + 8); u++) {
      const i = (v * w + u) * 4, r = d[i], g = d[i + 1], b = d[i + 2];
      all++;
      if (d[i + 3] < 204) continue;
      ink++;
      if (Math.max(r, g, b) > 80) seen++;
      if (turned(r, g, b) > 80) seenTurned++;
    }
    if (ink < all * .12) continue;
    parts++;
    if (seen < ink * .12 && ink < all * .9) lost++;   // a full square is a plate under the words, not a letter
    if (seenTurned < ink * .12) lostTurned++;
  }
  return lost <= parts * .39 ? "" : lostTurned <= parts * .05 ? "invert" : "halo";
}
// Measured on a copy of the picture: one from another address (Decky :1337, the PC service) without CORS would taint the
// canvas, and crossOrigin on the picture itself would keep it from loading when the header is missing.
const __ghLogoDark = new Map();
function logoIsDark(src) {   // "invert", "halo" or ""
  if (__ghLogoDark.has(src)) return Promise.resolve(__ghLogoDark.get(src));
  const measure = img => {
    const w = 96, hgt = Math.max(1, Math.round(w * img.naturalHeight / img.naturalWidth));
    const c = document.createElement("canvas"); c.width = w; c.height = hgt;
    const g = c.getContext("2d"); g.imageSmoothingQuality = "high"; g.drawImage(img, 0, 0, w, hgt);
    return logoLook(g.getImageData(0, 0, w, hgt).data, w, hgt);
  };
  return new Promise(res => {
    const img = new Image();
    if (!src.startsWith(location.origin)) img.crossOrigin = "anonymous";
    img.onload = () => { let v = ""; try { v = measure(img); } catch (e) {} __ghLogoDark.set(src, v); res(v); };
    img.onerror = () => { __ghLogoDark.set(src, ""); res(""); };
    img.src = src;
  });
}
