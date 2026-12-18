// The statistics page, the site's start page. Reads stats.json, which fetch/build_stats.py writes
// beside this page at deploy (ADR-0007), and draws every figure from it.
// The build has already read each Etikett and narrowed it by the votes; here
// the rows are only counted, for whichever Kommun is chosen (ADR-0013).

"use strict";

const num = (n) => n.toLocaleString("sv-SE");

// Outcome groups, in the order of stats.json's outcome_groups.
const STOPPED = 0, GRANTED = 1, PARTIAL = 2, REJECTED = 3, PENDING = 4;
const UNCLEAR = [5, 6, 7, 8];
let UNREAD_GROUP = -1; // set from stats.json's outcome_groups
// An Etikett we have not read yet: listed where a Kommun's Etiketter are listed,
// left out wherever Etiketter are counted as clear or unclear.
const isUnread = (i) => S.labels[i][1] === UNREAD;
const REACHED = 1, NOT_REACHED = 0;

const TOPIC_COLOURS = Array.from({ length: 10 }, (_, i) => `var(--topic-${i + 1})`);
const FEASIBILITY_COLOURS = ["var(--c-granted)", "var(--c-partial)", "var(--c-other-actor)", "var(--c-rejected)", "var(--grey-4)"];
const FEASIBILITY = {
  names: ["Hög", "Medel", "Kräver annan aktör", "Låg", "Går inte att bedöma"],
  definitions: [
    "under 100 000 kr, inom ett år, kommunens eget beslut",
    "däremellan",
    "billigt och snabbt, men inte kommunens beslut",
    "över 10 Mkr, över tre år eller utanför kommunen",
    "",
  ],
  // cost 0–3 (4 unjudged), time 0–2 (3 unjudged), authority 0–2 (3 unjudged)
  of: (p) => p.c === 4 || p.t === 3 || p.u === 3 ? 4
    : p.c === 3 || p.t === 2 || p.u === 2 ? 3
    : p.c === 0 && p.t === 0 && p.u === 0 ? 0
    : p.c === 0 && p.t === 0 ? 2
    : 1,
};
const isEasy = (p) => p.c === 0 && p.t === 0 && p.u === 0;

const NATIONAL_KEYWORD_MIN = 30; // as the notebook's keyword_pass_rates
const MUNICIPAL_KEYWORD_MIN = 10;
const FEW = 30;

let S; // stats.json
let P; // one object per closed Förslag
const F = { outReached: 1, base: -1, compare: -1, reachedOnly: 0, mapReached: 0, keywordsByCount: 0, topic: -1, topicCompare: -2, dot: -1, withPending: 0 };

const nameOf = (m) => (m < 0 ? "Hela landet" : S.municipalities[m]);
const inMunicipality = (m) => (p) => m < 0 || p.m === m;
const inReached = (p) => !F.reachedOnly || p.r === REACHED;
const graded = (p) => p.a >= 0;
const obs = (n) => (n < FEW ? `<span class="obs">obs: få förslag (${n})</span>` : "");

const whatChart = (text, extra = "") => `<details class="vvd"><summary>Vad visar diagrammet?</summary><p>${text}</p>${extra}</details>`;

// One picker row for every chart: each picker is a labelled <select>, and the info
// button sits inside the last one, so it wraps with the picker it explains. The
// pickers share a wrapper so that they can be equally wide (statistics.css, .pks).
const pickerRow = (pickers, helpId, helpOpen = false) => `<span class="pks">${pickers.map(({ cls, id, label, sel = "", options }, i) =>
  `<span class="pick ${cls}"><label for="${id}">${label}</label><select id="${id}"${sel ? ` class="${sel}"` : ""}>${options}</select>${i === pickers.length - 1 ? `<button type="button" class="ib kib" aria-label="Hur använder jag väljaren?" aria-expanded="${helpOpen}" aria-controls="${helpId}" style="--c:var(--ink)"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/></svg></button>` : ""}</span>`).join("")}</span>`;

function segmented(id, options, key) {
  const el = $(id);
  el.innerHTML = options.map(([v, l]) => `<button type="button" data-v="${v}" class="${F[key] === v ? "on" : ""}">${esc(l)}</button>`).join("");
  el.querySelectorAll("button").forEach((b) => (b.onclick = () => { F[key] = +b.dataset.v; draw(); }));
}

function donutPaths(parts, size, outer, inner) {
  const total = parts.reduce((s, [c]) => s + c, 0);
  let a0 = -Math.PI / 2, o = "";
  const c = size / 2;
  const pt = (a, r) => `${c + r * Math.cos(a)} ${c + r * Math.sin(a)}`;
  parts.forEach(([n, colour, title]) => {
    if (!n) return;
    const a1 = a0 + (n / total) * 2 * Math.PI - 1e-6, large = a1 - a0 > Math.PI ? 1 : 0;
    o += `<path d="M${pt(a0, outer)} A${outer} ${outer} 0 ${large} 1 ${pt(a1, outer)} L${pt(a1, inner)} A${inner} ${inner} 0 ${large} 0 ${pt(a0, inner)}Z" fill="${colour}">${title ? `<title>${esc(title)}</title>` : ""}</path>`;
    a0 = a1 + 1e-6;
  });
  return o;
}

// --- Del 1: Gäller and Nyckelord ------------------------------------------------

function topicDonut(counts) {
  const n = counts.reduce((a, b) => a + b, 0);
  const parts = counts.map((c, i) => [c, TOPIC_COLOURS[i], S.areas[i]]);
  const top = [...counts.keys()].sort((a, b) => counts[b] - counts[a]).slice(0, 3).filter((i) => counts[i]);
  const label = `${num(n)} förslag per ämne. Vanligast: ${top.map((i) => `${S.areas[i]} ${Math.round((counts[i] / (n || 1)) * 100)} %`).join(", ")}`;
  return `<svg viewBox="0 0 200 200" class="dn" role="img" aria-label="${esc(label)}">${donutPaths(parts, 200, 90, 55)}<text x="100" y="98" text-anchor="middle" class="dnc">${num(n)}</text><text x="100" y="120" text-anchor="middle" class="dns">förslag</text></svg>`;
}

function topicList(counts, name) {
  const n = counts.reduce((a, b) => a + b, 0) || 1;
  const order = [...counts.keys()].sort((a, b) => counts[b] - counts[a]);
  return `<table class="tl">${obs(n) ? `<tr><td colspan="2" class="kh">${obs(n)}</td></tr>` : ""}${order.map((i) => `<tr><td><b style="background:${TOPIC_COLOURS[i]}"></b>${esc(S.areas[i])}</td><td class="nm">${Math.round((counts[i] / n) * 100)} %</td></tr>`).join("")}</table>`;
}

function areaCounts(m) {
  const v = new Array(S.areas.length).fill(0);
  P.forEach((p) => { if (graded(p) && (m < 0 || p.m === m)) v[p.a]++; });
  return v;
}

function keywordStats(m) {
  const min = m < 0 ? NATIONAL_KEYWORD_MIN : MUNICIPAL_KEYWORD_MIN;
  return S.keywords.map(([word, ids]) => {
    let n = 0, known = 0, got = 0;
    const areas = {};
    ids.forEach((i) => {
      const p = P[i];
      if (m >= 0 && p.m !== m) return;
      n++;
      areas[p.a] = (areas[p.a] || 0) + 1;
      if (p.r === REACHED || p.r === NOT_REACHED) { known++; got += p.r === REACHED; }
    });
    const area = +Object.keys(areas).sort((x, y) => areas[y] - areas[x])[0];
    return { word, n, known, rate: known ? got / known : 0, area };
  })
    .filter((x) => (F.keywordsByCount ? x.n : x.known) >= min)
    .sort((x, y) => (F.keywordsByCount ? y.n - x.n : y.rate - x.rate))
    .slice(0, 3);
}

function podium(m) {
  const top = keywordStats(m);
  if (top.length < 3) return '<p class="few">För få förslag per nyckelord.</p>';
  const value = (x) => (F.keywordsByCount ? x.n : x.rate), max = value(top[0]) || 1;
  return `<div class="pod">${[1, 0, 2].map((k) => {
    const x = top[k];
    const big = F.keywordsByCount ? num(x.n) : `${Math.round(x.rate * 100)} %`;
    const small = F.keywordsByCount
      ? `${Math.round(x.rate * 100)} % nådde gränsen`
      : `${num(x.known)} förslag${x.known < FEW ? " · obs: få förslag" : ""}`;
    const area = x.area >= 0 ? S.areas[x.area] : "";
    return `<div class="pc pc${k}"><span class="kw">${esc(x.word)}</span><span class="pv">${big}</span><div class="pdb" style="height:${Math.round((value(x) / max) * 110)}px;background:${x.area >= 0 ? TOPIC_COLOURS[x.area] : "var(--c-neutral)"}" title="${esc(area)}"><b>${k + 1}</b></div><span class="ksm"><span class="ptp">${esc(area)}</span><br>${small}</span></div>`;
  }).join("")}</div>`;
}

function drawTopics() {
  const base = areaCounts(F.base);
  const tw = whatChart("Varje färg i ringen är ett ämne. Listan bredvid visar hur stor andel av förslagen varje ämne har, störst först.", `<p class="fn">Ämnena är satta av Claude Opus 5.5. <a class="lnk" href="metod.html#genomforbarhet">Hur vi gjorde →</a></p>`);
  const pw = whatChart("Pallen visar de tre nyckelord som ligger i topp i de kommuner du valt högre upp. Med knapparna uppe till höger växlar du mellan nyckelord vars förslag oftast nådde röstgränsen, i procent, och nyckelord med flest förslag. Stapelns höjd följer siffran ovanför, och färgen visar vilket ämne nyckelordet oftast hör till, som i ringen ovanför.", `<p class="fn">Nyckelorden är satta av Claude Opus 5.5. <a class="lnk" href="metod.html#nyckelord">Hur vi gjorde →</a></p>`);
  const kt = `<span class="seg pill" id="keyword-toggle"></span>`;
  let h;
  if (F.compare >= 0) {
    const other = areaCounts(F.compare);
    h = `<div class="rg2 dst"><div class="bk"><p class="dhd">${esc(nameOf(F.base))}</p><div class="dd">${topicDonut(base)}</div>${topicList(base, nameOf(F.base))}</div><div class="mk"><p class="dhd">${esc(nameOf(F.compare))}</p><div class="dd">${topicDonut(other)}</div>${topicList(other, nameOf(F.compare))}</div></div>${tw}`;
  } else {
    h = `<div class="kc"><p class="dhd">${esc(nameOf(F.base))}</p><div class="drow"><div class="dd">${topicDonut(base)}</div>${topicList(base, nameOf(F.base))}</div>${tw}</div>`;
  }
  h += `<h3 class="fvh">Folk röstar inte mest på de vanligaste förslagen</h3><p class="intro-p">Inom varje ämne finns många olika förslag. Därför har vi också gett varje förslag ett till tre passande <b>nyckelord</b>, som säger vad förslaget konkret gäller, till exempel ”cykelväg” eller ”hundrastgård”. Här ser du de nyckelord vars förslag oftast når röstgränsen, och de nyckelord som flest förslag har fått.</p>`;
  h += F.compare >= 0
    ? `<div class="kc pd"><div class="tgtop"><span></span>${kt}</div><div class="rg2 rgin"><div class="bk"><p class="dhd">${esc(nameOf(F.base))}</p>${podium(F.base)}</div><div class="mk"><p class="dhd">${esc(nameOf(F.compare))}</p>${podium(F.compare)}</div></div>${pw}</div>`
    : `<div class="kc pd"><div class="tgtop"><p class="dhd">${esc(nameOf(F.base))}</p>${kt}</div>${podium(F.base)}${pw}</div>`;
  $("topics").innerHTML = h;
  segmented("keyword-toggle", [[0, "Oftast över röstgränsen"], [1, "Högst antal förslag"]], "keywordsByCount");
}

// --- Del 2: Genomförbarhet per Gäller, and the scatter ---------------------------

function feasibilityDonut(topic) {
  const rows = P.filter((p) => graded(p) && (topic < 0 || p.a === topic));
  const n = rows.length;
  if (n < 5) return '<p class="few">För få förslag.</p>';
  const v = [0, 0, 0, 0, 0];
  rows.forEach((p) => v[FEASIBILITY.of(p)]++);
  const parts = [0, 1, 3, 2, 4].map((i) => [v[i], FEASIBILITY_COLOURS[i], FEASIBILITY.names[i]]);
  const label = `Genomförbarhet, ${num(n)} förslag: ${[0, 1, 3, 2, 4].map((i) => `${FEASIBILITY.names[i]} ${Math.round((v[i] / n) * 100)} %`).join(", ")}`;
  return `<div class="lkd"><svg viewBox="0 0 200 200" class="dn" role="img" aria-label="${esc(label)}">${donutPaths(parts, 200, 90, 55)}<text x="100" y="98" text-anchor="middle" class="dnc">${Math.round((v[0] / n) * 100)} %</text><text x="100" y="120" text-anchor="middle" class="dns">hög</text></svg>${n < FEW ? `<p class="obs">obs: få förslag (${n})</p>` : ""}</div>`;
}

function drawFeasibility() {
  const definitions = `<dl class="ldf">${[0, 1, 3, 2, 4].map((i) => `<div><dt><b style="background:${FEASIBILITY_COLOURS[i]}"></b>${FEASIBILITY.names[i]}</dt><dd>${FEASIBILITY.definitions[i]}</dd></div>`).join("")}</dl>`;
  const topicName = (x) => (x < 0 ? "Alla ämnen" : esc(S.areas[x]));
  const options = (selected) => S.areas.map((x, i) => `<option value="${i}"${selected === i ? " selected" : ""}>${esc(x)}</option>`).join("");
  const card = (x, extra = "", after = "") => `<div class="tgc${F.topicCompare > -2 ? "" : "1"}"><span class="tgn dhd">${topicName(x)}</span><div class="tgin">${feasibilityDonut(x)}${extra}</div>${after}</div>`;
  const feasWhat = whatChart("Ringen visar hur förslagen inom det valda ämnet fördelar sig efter genomförbarhet. Varje färgat fält är en nivå, och siffran i mitten är andelen förslag med hög genomförbarhet. Väljer du ett ämne under ”jämfört med” visas två ringar sida vid sida.", `<p class="fn">Genomförbarheten är bedömd av Claude Opus 5.5, och ett stickprov är granskat för hand. <a class="lnk" href="metod.html#genomforbarhet">Hur vi gjorde →</a></p>`);
  let h = `<h3 class="fvh">Genomförbarhet varierar mellan ämnen</h3><p class="intro-p">Vissa ämnen är lättare för kommunen att genomföra än andra. Här ser du hur stor del av förslagen inom varje ämne som är enkla, och hur stor del som har lägre genomförbarhet.</p>`;
  h += `<div class="kp">${pickerRow([
    { cls: "pb", id: "topic", label: "Visa", options: `<option value="-1">Alla ämnen</option>${options(F.topic)}` },
    { cls: `pm${F.topicCompare > -2 ? " on" : ""}`, id: "topic-compare", label: "jämfört med", options: `<option value="-2">Inget</option><option value="-1"${F.topicCompare === -1 ? " selected" : ""}>Alla ämnen</option>${options(F.topicCompare)}` },
  ], "kph-t", !!F.topicHelp)}</div><p class="kph" id="kph-t"${F.topicHelp ? "" : " hidden"}>Fyll i ”jämfört med” för att jämföra ett ämne med alla ämnen, eller välj ett ämne i varje fält för att jämföra två ämnen med varandra.</p>`;
  h += F.topicCompare > -2
    ? `<div class="tgbox"><div class="tgs">${card(F.topic)}${card(F.topicCompare)}</div><div class="tgd">${definitions}</div>${feasWhat}</div>`
    : card(F.topic, definitions, feasWhat);
  $("feasibility").innerHTML = h;
  $("topic").onchange = (e) => { F.topic = +e.target.value; draw(); };
  $("topic-compare").onchange = (e) => { F.topicCompare = +e.target.value; draw(); };
}

function scatterPoints() {
  return S.municipalities.map((name, m) => {
    const a = [0, 0], b = [0, 0];
    P.forEach((p) => {
      if (p.m !== m || !graded(p)) return;
      if (p.r === REACHED) { a[0] += isEasy(p); a[1]++; }
      else if (p.r === NOT_REACHED) { b[0] += isEasy(p); b[1]++; }
    });
    return { name, m, x: a[1] ? a[0] / a[1] : 0, y: b[1] ? b[0] / b[1] : 0, ok: a[1] >= FEW && b[1] >= FEW };
  });
}

// The card beside the scatter: the dot that was tapped or searched for.
function dotCard(all) {
  if (F.dot < 0) return "";
  const d = all[F.dot];
  if (!d.ok) return `<div class="dcard"><b>${esc(d.name)}</b><p>Har för få förslag på någon av sidorna för att visas.</p></div>`;
  const pc = (v) => `${Math.round(v * 100)} %`;
  return `<div class="dcard"><b>${esc(d.name)}</b><p>Av förslagen som <strong>nådde röstgränsen</strong> var <strong>${pc(d.x)}</strong> enkla.</p><p>Av förslagen som <strong>stoppades</strong> var <strong>${pc(d.y)}</strong> enkla.</p><p class="dv">${d.y > d.x ? "Här var de enkla förslagen vanligare bland de stoppade." : "Här var de enkla förslagen vanligare bland dem som gick vidare."}</p></div>`;
}

// A dot's name on a box in the page's background colour, so it reads over the other dots.
function dlabel(name, x, y, anchor) {
  const w = name.length * 6.4 + 10, x0 = anchor === "end" ? x - w + 5 : anchor === "start" ? x - 5 : x - w / 2;
  return `<rect x="${x0}" y="${y - 13}" width="${w}" height="18" rx="3" fill="var(--bg)" stroke="var(--border)" stroke-width="1"/><text x="${x}" y="${y}" text-anchor="${anchor}">${esc(name)}</text>`;
}

function drawScatter() {
  const all = scatterPoints();
  const pts = all.filter((d) => d.ok);
  if (!pts.length) { $("scatter").innerHTML = '<p class="few">För få kommuner med tillräckligt många förslag.</p>'; return; }
  const S0 = 340, pad = 54;
  const MX = Math.min(1, Math.ceil((Math.max(...pts.map((d) => Math.max(d.x, d.y))) + 0.04) * 10) / 10);
  const sc = (v) => pad + (v / MX) * (S0 - 2 * pad);
  let o = `<path d="M${pad} ${S0 - pad} L${pad} ${pad} L${S0 - pad} ${pad}Z" fill="var(--c-pending)" opacity=".16"/><path d="M${pad} ${S0 - pad} L${S0 - pad} ${pad}" stroke="var(--muted)" stroke-dasharray="4 4"/>`;
  const ticks = [0, MX / 4, MX / 2, (MX * 3) / 4, MX];
  o += `<line x1="${pad}" y1="${S0 - pad}" x2="${S0 - pad}" y2="${S0 - pad}" stroke="var(--ink)"/><line x1="${pad}" y1="${pad}" x2="${pad}" y2="${S0 - pad}" stroke="var(--ink)"/>`;
  o += ticks.map((v) => `<line x1="${sc(v)}" y1="${S0 - pad}" x2="${sc(v)}" y2="${S0 - pad + 5}" stroke="var(--ink)"/><line x1="${pad - 5}" y1="${S0 - sc(v)}" x2="${pad}" y2="${S0 - sc(v)}" stroke="var(--ink)"/>`).join("");
  o += [0, MX / 2, MX].map((v) => `<text x="${sc(v)}" y="${S0 - pad + 19}" text-anchor="middle" class="fl2">${Math.round(v * 100)} %</text><text x="${pad - 9}" y="${S0 - sc(v) + 4}" text-anchor="end" class="fl2">${Math.round(v * 100)} %</text>`).join("");
  o += `<text x="${S0 / 2}" y="${S0 - 4}" text-anchor="middle" class="fl2">Enkla bland dem som nådde röstgränsen</text><text transform="translate(12 ${S0 / 2}) rotate(-90)" text-anchor="middle" class="fl2">Enkla bland de stoppade</text>`;
  // The picked dot is drawn last, so it sits on top.
  [...pts.filter((d) => d.m !== F.dot), ...pts.filter((d) => d.m === F.dot)].forEach((d) => {
    const on = d.m === F.dot, cx = sc(d.x), cy = S0 - sc(d.y);
    o += `<g class="dot${on ? " on" : ""}" data-dot="${d.m}" tabindex="0" role="button" aria-pressed="${on}" aria-label="${esc(d.name)}"><circle cx="${cx}" cy="${cy}" r="10" fill="transparent"/><circle cx="${cx}" cy="${cy}" r="${on ? 5 : 3}" fill="${on ? "var(--c-pending-strong)" : d.y > d.x ? "var(--ink)" : "var(--grey-2)"}" stroke="${on ? "var(--ink)" : "none"}" stroke-width="1.5"/><g class="dlab">${dlabel(d.name, cx, cy - 10, cx > S0 - 90 ? "end" : cx < 90 ? "start" : "middle")}</g></g>`;
  });
  const above = pts.filter((d) => d.y > d.x).length;
  const scWhat = whatChart(`Varje prick är en kommun. Vågrätt: andelen enkla förslag bland dem som nådde röstgränsen. Lodrätt: samma andel bland dem som stoppades. Prickar i det gula fältet har fler enkla förslag bland dem som stoppades. Klicka på en prick för att se kommunens siffror.`, `<p class="fn">Genomförbarheten är bedömd av Claude Opus 5.5 och granskad för hand i ett stickprov. <a class="lnk" href="metod.html#genomforbarhet">Hur vi gjorde →</a></p>`);
  $("scatter").innerHTML = `<div><p class="dhd">Andel enkla förslag: vidare mot stoppade</p><svg viewBox="0 0 ${S0} ${S0}" class="sc" role="img" aria-label="Andel enkla förslag bland dem som nådde röstgränsen och bland dem som stoppades, per kommun. ${above} av ${pts.length} kommuner har fler enkla förslag bland dem som stoppades än bland dem som gick vidare.">${o}</svg></div><div class="sct"><p class="big"><strong>${above} av ${pts.length}</strong> kommuner har fler enkla förslag bland dem som stoppades än bland dem som nådde röstgränsen.</p><div class="rgl"><span><b style="background:var(--c-pending);opacity:.35"></b>Enkla förslag vanligare bland dem som stoppades</span><span><b style="background:transparent;border:1px solid var(--border)"></b>Enkla förslag vanligare bland dem som gick vidare</span></div><div id="dot-card" aria-live="polite">${dotCard(all)}</div></div>${scWhat}`;
}

function pickDot(el) {
  const m = +el.dataset.dot;
  F.dot = F.dot === m ? -1 : m;
  drawScatter();
  const again = document.querySelector(`#scatter [data-dot="${m}"]`);
  if (again) again.focus();
}
document.addEventListener("click", (e) => { const g = e.target.closest && e.target.closest("#scatter [data-dot]"); if (g) pickDot(g); });
document.addEventListener("keydown", (e) => { const g = e.target.closest && e.target.closest("#scatter [data-dot]"); if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); pickDot(g); } });

// --- Del 3: what the Etiketter say ------------------------------------------------

function outcomeDonut(m) {
  // Under beredning is not an outcome: those proposals are left out.
  const rows = P.filter((p) => p.o !== UNREAD_GROUP && inMunicipality(m)(p) && inReached(p) && (F.withPending || p.o !== PENDING));
  const n = rows.length;
  const c = (groups) => rows.filter((p) => groups.includes(p.o)).length;
  const a = c([GRANTED]), d = c([PARTIAL]), r = c([REJECTED]), u = c(UNCLEAR);
  const parts = [[a, "var(--c-granted)"], [d, "var(--c-partial)"], [r, "var(--c-rejected)"], [c([PENDING]), "var(--c-pending)"], [u, "var(--grey-4)"], [c([STOPPED]), "var(--c-stopped)"]];
  // The centre shows what we don't know: the share whose label doesn't say how it went.
  const q = n ? Math.round((u / n) * 100) : 0;
  const text = `För ${q} % av förslagen går det inte att avgöra hur det gick.`, centre = `${q} %`;
  const svg = `<div class="lkd"><svg viewBox="0 0 200 200" class="dn" role="img" aria-label="${esc(`Utfall, ${nameOf(m)}: ${text}`)}">${n ? donutPaths(parts, 200, 90, 55) : ""}<text x="100" y="92" text-anchor="middle" class="dnc">${centre}</text><text x="100" y="114" text-anchor="middle" class="dns">går inte att</text><text x="100" y="131" text-anchor="middle" class="dns">avgöra</text></svg></div>`;
  return { svg, text };
}
function outcomeLegend() {
  const rows = [["var(--c-granted)", "Beviljat", "kommunen sa ja"], ["var(--c-partial)", "Beviljat delvis", "kommunen sa ja till en del"], ["var(--c-rejected)", "Avslag", "kommunen sa nej"], ...(F.withPending ? [["var(--c-pending)", "Under beredning", "kommunen utreder fortfarande"]] : []), ["var(--grey-4)", UNKNOWN, `etiketten säger inte hur det gick ${infoButton(1, "var(--c-neutral)")}`], ["var(--c-stopped)", STOPPED_NAME, `förslaget kom aldrig fram till ett beslut ${infoButton(0, "var(--c-stopped)")}`]];
  return `<dl class="ldf">${rows.map(([col, name, def]) => `<div><dt><b style="background:${col}"></b>${name}</dt><dd>${def}</dd></div>`).join("")}</dl>`;
}

const infoButton = (k, colour) => `<button type="button" class="ib" aria-label="Vad betyder det?" aria-expanded="false" aria-controls="xp${k}" data-xp="${k}" style="--c:${colour}"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/></svg></button>`;

function labelCounts(m) {
  const table = F.reachedOnly ? S.label_counts.reached : S.label_counts.all;
  const counts = {};
  (m < 0 ? Object.values(table).flat() : table[m] || []).forEach(([i, n]) => (counts[i] = (counts[i] || 0) + n));
  return counts;
}

// The funnel's two layouts. Its labels are SVG text and shrink with the drawing, so a
// phone gets a narrower drawing (scaled down less), without the big count on the left,
// and each percentage goes under its name.
const FUNNEL_WIDE = { W: 720, x0: 84, x1: 400, fs: 22, fss: 19, count: true, pctBelow: false };
const FUNNEL_NARROW = { W: 440, x0: 2, x1: 140, fs: 26, fss: 22, count: false, pctBelow: true };
const narrowFunnel = matchMedia("(max-width:560px)");

function funnel(counts, L) {
  const ids = Object.keys(counts).map(Number).filter((i) => !isUnread(i));
  const groups = BIN_NAMES.map((_, b) => ({ b, ids: ids.filter((i) => bin(S.labels[i][1]) === b), n: 0 }));
  groups.forEach((g) => g.ids.forEach((i) => (g.n += counts[i])));
  const H = 380, nl = ids.length || 1, np = groups.reduce((s, g) => s + g.n, 0) || 1, gap = 6, ah = H - gap * (BIN_NAMES.length - 1);
  const { W, x0, x1, fs, fss } = L, xb = x0 + 26, cx = xb + (x1 - xb) * 0.62, lx = x1 + 14 + 14;
  let yl = 0, yr = 0, o = "";
  const tags = [];
  groups.forEach((g) => {
    if (!g.ids.length && !g.n) return;
    const hl = (g.ids.length / nl) * ah, hr = (g.n / np) * ah, col = BIN_COLOURS[g.b];
    o += `<path d="M${xb} ${yl} C ${cx} ${yl}, ${cx} ${yr}, ${x1} ${yr} L${x1} ${yr + hr} C ${cx} ${yr + hr}, ${cx} ${yl + hl}, ${xb} ${yl + hl}Z" fill="${col}" opacity=".35"/>`;
    g.ids.forEach((i, k) => (o += `<rect x="${x0}" y="${yl + (k * hl) / g.ids.length}" width="26" height="${Math.max(hl / g.ids.length - 1, 0.6)}" fill="${col}"><title>${esc(S.labels[i][0])}</title></rect>`));
    o += `<rect x="${x1}" y="${yr}" width="14" height="${Math.max(hr, 1)}" fill="${col}"/>`;
    const pct = Math.round((g.n / np) * 100);
    const sub = [...(L.pctBelow ? [[`${pct} %`, "flp"]] : []), ...(g.b === 4 ? ["för få röster", "avvisat", "fel kanal"].map((x) => [x, "fls"]) : [])];
    tags.push({ g, mid: yr + Math.max(hr, 1) / 2, h: fs * 1.2 + sub.length * fss * 1.25, sub, pct });
    yl += hl + gap; yr += hr + gap;
  });
  // Labels sit beside their bar, nudged down so that thin bars never make them overlap;
  // if they then reach past the bars, the drawing grows to hold them.
  const space = 10;
  let floor = 0;
  tags.forEach((t) => { t.top = Math.max(t.mid - t.h / 2, floor); floor = t.top + t.h + space; });
  const VH = Math.ceil(Math.max(H, floor - space));
  tags.forEach((t) => {
    const y = t.top + fs * 0.95;
    o += `<text x="${lx}" y="${y}" class="fl" style="font-size:${fs}px"><tspan class="flb">${BIN_NAMES[t.g.b]}</tspan>${L.pctBelow ? "" : `<tspan class="flp" dx="8">${t.pct} %</tspan>`}</text>`;
    t.sub.forEach(([x, cls], j) => (o += `<text x="${lx}" y="${y + (j + 1) * fss * 1.25}" class="${cls}" style="font-size:${fss}px">${x}</text>`));
  });
  const named = ids.filter((i) => S.labels[i][0] !== NO_LABEL).length;
  const count = L.count ? `<text x="${x0 - 10}" y="${H / 2 - 6}" text-anchor="end" class="fb2">${named}</text><text x="${x0 - 10}" y="${H / 2 + 16}" text-anchor="end" class="fl2">etiketter</text>` : "";
  return `<svg viewBox="0 0 ${W} ${VH}" class="fu" role="img" aria-label="${esc(`${named} etiketter och vad de säger: ${groups.filter((g) => g.n).map((g) => `${BIN_NAMES[g.b]} ${Math.round((g.n / np) * 100)} % av förslagen`).join(", ")}`)}">${count}${o}</svg>`;
}

function drawOutcomes() {
  const unclear = [["Skickat vidare, okänt om det avgjorts", "under beredning eller beslut"], ["Beslutat, okänt utfall", "beviljat, beviljat delvis eller avslag"], ["Ingen etikett alls", "inget tillstånd"], ["Etikett som inte går att tolka", "vilket som helst"]];
  const donut = (m) => { const keep = F.reachedOnly; F.reachedOnly = F.outReached; try { return outcomeDonut(m); } finally { F.reachedOnly = keep; } };
  const card = (m, extra = "") => { const o = donut(m); return `<div class="tgc"><span class="tgn dhd">${esc(nameOf(m))}</span><div class="tgin">${o.svg}${extra}</div></div>`; };
  const outWhat = whatChart("Ringen visar hur förslagen fördelar sig efter vad etiketten säger om utfallet. Varje färg är ett utfall. Den grå delen är förslag där etiketten inte säger hur det gick, och siffran i mitten visar hur stor andel de är. Förslag som fortfarande är ute för röstning är inte med. Från början visas bara förslag som nådde röstgränsen, eftersom nästan alla andra stoppades innan något beslut. Bocka i ”Även under röstgränsen” för att ta med dem. Förslag under beredning är inte heller med, eftersom de ännu inte har något utfall. Bocka i ”Även under beredning” för att ta med dem.");
  const kp1 = document.querySelector('[data-kp="1"]');
  if (kp1 && !$("with-pending")) kp1.insertAdjacentHTML("beforeend", `<span class="kpchks"><label class="chk kpchk"><input type="checkbox" id="out-reached"${F.outReached ? "" : " checked"}> Även under röstgränsen</label><label class="chk kpchk"><input type="checkbox" id="with-pending"${F.withPending ? " checked" : ""}> Även under beredning</label></span>`);
  let h = "";
  h += F.compare >= 0
    ? `<div class="tgbox"><div class="tgs">${card(F.base)}${card(F.compare)}</div><div class="tgd">${outcomeLegend()}</div>${outWhat}</div>`
    : `<div class="tgbox one">${card(F.base, outcomeLegend())}${outWhat}</div>`;
  h += `<div class="xpl"><div id="xp0" hidden style="border-left:4px solid var(--c-stopped)"><h4><b style="background:var(--c-stopped)"></b>Stoppat</h4><p>Förslaget kom aldrig fram till ett beslut. Det betyder inte att någon sagt nej.</p><ul><li>För få röster</li><li>Avvisat, till exempel för att det bröt mot reglerna</li><li>Fel kanal, frågan hör hemma någon annanstans</li><li>Stoppat, okänt varför</li></ul></div><div id="xp1" hidden style="border-left:4px solid var(--c-neutral)"><h4><b style="background:var(--grey-4)"></b>${UNKNOWN}</h4><p>Etiketten säger inte hur det slutade, eller saknas helt.</p><ul>${unclear.map(([l, st]) => `<li>${l}: ${st}</li>`).join("")}</ul></div></div>`;
  $("outcomes").innerHTML = h;
  $("out-reached").onchange = (e) => { F.outReached = e.target.checked ? 0 : 1; scoped(1, drawOutcomes); $("out-reached").focus(); };
  $("with-pending").onchange = (e) => { F.withPending = e.target.checked ? 1 : 0; scoped(1, drawOutcomes); $("with-pending").focus(); };
}

// What a label can mean: one state when it is clear, several when it is not.
const openWords = (reading) => OPEN_BY_READING[reading] || [];

// The deck: one card per kind of problem, each with a few real labels and what the data says.
function drawUnclear() {
  const named = S.labels.filter(([label, reading]) => label !== NO_LABEL && reading !== UNREAD);
    const use = (label) => { const u = S.quiz[label] || []; return { k: u.length, n: u.reduce((t, x) => t + x[0], 0), u }; };
  const kommuner = (k) => (k === 1 ? "1 kommun" : k + " kommuner");
  const of = (reading) => named.filter(([, r]) => r === reading).map(([l]) => ({ label: l, ...use(l) })).filter((x) => x.n).sort((a, b) => b.n - a.n);
  const total = (xs) => xs.reduce((t, x) => t + x.n, 0);
  const rows = (xs, meta) => `<ul class="uqx">${xs.map((x) => `<li><q>${esc(x.label)}</q><span>${meta(x)}</span></li>`).join("")}</ul>`;
  const plain = (x) => `${kommuner(x.k)} · ${num(x.n)} förslag`;
  const card = (title, sub, list, text, ask) => `<li><details name="uq"><summary><span class="uqt">${ask}</span><span class="uqchev" aria-hidden="true"></span></summary><div class="uqbody"><small class="uqs">${sub}</small>${list}<p class="uqw">${text}</p></div></details></li>`;

  // 1. Many words for one thing.
  const few = of("Stoppat: för få röster");
  // Each Kommun's labels, for comparing Kommuner and looking inside one.
  const byK = S.municipalities.map((name, m) => ({ name, labs: ((S.label_counts.all[m] || []).map(([i, n]) => ({ label: S.labels[i][0], reading: S.labels[i][1], n }))).filter((x) => x.label !== NO_LABEL && x.reading !== UNREAD) }));
  const after = (k, not) => k.labs.filter((x) => x.label !== not && !x.reading.startsWith("Stoppat")).map((x) => "”" + esc(x.label) + "”");
  const andList = (xs) => xs.length > 1 ? xs.slice(0, -1).join(", ") + " och " + xs[xs.length - 1] : xs[0];
  // 2. One word, different things: unclear labels that sit beside very different sets of other labels.
  const across = named.filter(([, r]) => !CLEAR.has(r)).map(([l]) => {
    const ks = byK.filter((k) => k.labs.some((x) => x.label === l)).map((k) => ({ k, o: after(k, l) })).sort((a, b) => b.o.length - a.o.length);
    return { label: l, ks };
  }).filter((x) => x.ks.length >= 3 && x.ks[0].o.length > x.ks[x.ks.length - 1].o.length).sort((a, b) => b.ks.length - a.ks.length).slice(0, 2);
  const acrossRow = (x) => { const hi = x.ks[0], lo = x.ks[x.ks.length - 1]; return `<li class="stk"><q>${esc(x.label)}</q><span>${esc(hi.k.name)}: bredvid ${andList(hi.o.slice(0, 2))}. ${esc(lo.k.name)}: ${lo.o.length ? "bara bredvid " + andList(lo.o) : "ensam efter röstningen"}.</span></li>`; };
  // 3. Unclear inside one Kommun: an unclear label beside clear labels it could mean the same as.
  const inside = byK.map((k) => {
    const vague = k.labs.filter((x) => (OPEN_BY_READING[x.reading] || []).length > 1).sort((a, b) => b.n - a.n)[0];
    if (!vague) return null;
    const could = OPEN_BY_READING[vague.reading];
    const near = k.labs.filter((x) => DECIDED.includes(x.reading) && could.includes(x.reading));
    return near.length ? { k, vague, near } : null;
  }).filter(Boolean).sort((a, b) => b.near.length - a.near.length || b.vague.n - a.vague.n).slice(0, 2);
  const insideRow = (x) => `<li class="stk"><b>${esc(x.k.name)}</b><span>”${esc(x.vague.label)}” (${num(x.vague.n)} förslag) bredvid ${andList(x.near.slice(0, 2).map((y) => "”" + esc(y.label) + "”"))}</span></li>`;
  // 4. Missing coverage: Kommuner whose labels can only say a few things.
  const thin = byK.filter((k) => k.labs.length && k.labs.reduce((t, x) => t + x.n, 0) >= 50).sort((a, b) => a.labs.length - b.labs.length || b.labs.reduce((t, x) => t + x.n, 0) - a.labs.reduce((t, x) => t + x.n, 0)).slice(0, 2);
  const thinRow = (k) => `<li class="stk"><b>${esc(k.name)}</b><span>Bara ${andList(k.labs.map((x) => "”" + esc(x.label) + "”"))}</span></li>`;
  // 5. Decided, or still being looked into? 6. Decided, but what?
  const open = of("Vidare, okänt om avgjort"), what = of("Beslutat, okänt utfall");
  // 7. What it does to the numbers: the best and worst case for the whole country.
  const done = P.filter((x) => x.o !== PENDING && x.o !== UNREAD_GROUP), g = done.filter((x) => x.o === GRANTED || x.o === PARTIAL).length, u = done.filter((x) => UNCLEAR.includes(x.o)).length;
  const pct = (k) => Math.round((k / done.length) * 100);
  // The same Förslag as the ring above at its start, for the whole country: those
  // that reached the röstgräns, leaving out the ones still under beredning.
  const reached = done.filter((x) => x.r === REACHED), ru = reached.filter((x) => UNCLEAR.includes(x.o)).length;
  const share = (k) => (reached.length ? Math.round((k / reached.length) * 100) : 0);
  const all = labelCounts(-1), none = Object.keys(all).filter((i) => S.labels[i][0] === NO_LABEL).reduce((t, i) => t + all[i], 0);

  const why = of("Stoppat, okänt varför"), rule = of("Stoppat: avvisat");
  const cnt = (xs) => xs.length === 1 ? "1 etikett" : `${xs.length} olika etiketter`;
  uqCards = [
    card("", "Förslag som nådde röstgränsen, i hela landet", `<ul class="uqx"><li><b>Etiketten säger hur det gick</b><span>${share(reached.length - ru)} %</span></li><li><b>Etiketten säger inte hur det gick</b><span>${share(ru)} %</span></li></ul>`,
      "För de flesta förslag som klarade röstningen och kom fram till kommunen går det inte att se om de blev beviljade, delvis beviljade eller fick avslag.", "Hur gick det egentligen för invånarnas förslag?"),
    card("", "Andelen beviljade förslag i hela landet", `<ul class="uqx"><li><b>Som etiketterna säger</b><span>${pct(g)} %</span></li><li><b>Om alla otydliga etiketter betyder beviljat</b><span>${pct(g + u)} %</span></li></ul>`,
      `Det beror på hur man läser etiketter som ”Avslutad” och de ${num(none)} förslagen utan etikett. <a class="lnk" href="metod.html#basta-varsta">Hur vi räknade →</a>`, "Vilka typer av förslag genomförs, och hur många är de?"),
    card("", `${cnt(why)} säger att förslaget stoppades, men inte varför`, rows(why.slice(0, 2), plain),
      "Fick förslaget för få röster, bröt det mot reglerna eller hörde det hemma någon annanstans? Etiketten säger inget om det.", "Vilka typer av förslag stoppas, och av vilka anledningar?"),
    card("", `${cnt(few)} betyder ”för få röster”`, rows(few.slice(0, 2), plain),
      "Alla betyder samma sak, men det syns bara om man läser varje etikett för sig. Då går det inte heller att se vilka idéer som kommer tillbaka år efter år.", "Vilka typer av förslag återkommer ofta men får för få röster?"),
    card("", `${num(total(open))} förslag`, rows(open.slice(0, 2), plain),
      "Förslaget har gått vidare, men utreds det fortfarande eller är det redan beslutat? Etiketten visar bara läget nu, inte när förslaget gick vidare eller beslutades, så det går inte heller att se hur lång tid handläggningen tog.", "Hur många förslag är egentligen färdigbehandlade, och vilka typer tar längst tid?"),
    card("", "Samma etikett i olika kommuner", `<ul class="uqx">${across.map(acrossRow).join("")}</ul>`,
      "Etiketten står bredvid helt olika etiketter i olika kommuner, så samma förslag kan inte jämföras mellan kommunerna.", "Hur gick det för samma typ av förslag i olika kommuner?"),
    card("", "En otydlig etikett bredvid tydliga", `<ul class="uqx">${inside.map(insideRow).join("")}</ul>`,
      "Kommunen har tydliga etiketter för beviljat och avslag, men också en otydlig som kan betyda båda. Då vet man inte vilken kommun som redan har genomfört ett förslag.", "Vilka kommuner kan ni få hjälp av för att genomföra ett förslag de redan gjort?"),
    card("", `${num(total(what))} förslag`, rows(what.slice(0, 2), plain),
      "Ett beslut är fattat, men det står inte om det blev beviljat, beviljat delvis eller avslag, och inte heller varför.", "Vilka delar av genomförbarheten väger tyngst i kommunens bedömning?"),
    card("", `${cnt(rule)} för förslag som inte följer reglerna`, rows(rule.slice(0, 2), plain),
      "Kommunerna skriver det på många olika sätt, så det går inte att räkna avvisade förslag eller se om de blir färre när kommunen pratar mer med invånarna.", "Hur arbetar kommunerna med dialog med invånarna, och syns skillnaderna i hur många förslag som avvisas före röstningen?"),
    card("", "Kommuner med bara en eller två etiketter", `<ul class="uqx">${thin.map(thinRow).join("")}</ul>`,
      "Det finns ingen etikett för beviljat, avslag eller under beredning, så det går inte att se hur det gick.", "Hur många förslag säger min kommun ja till?"),
  ];
  document.querySelectorAll("#uq-nq, .uq-n").forEach((el) => (el.textContent = uqCards.length));
  drawDeck();
}

let uqCards = [], uqAll = false;
const UQ_FIRST = 3;
function drawDeck() {
  const shown = uqAll ? uqCards : uqCards.slice(0, UQ_FIRST);
  const more = uqCards.length > UQ_FIRST ? `<button type="button" class="btn sec uqmore" data-uqall aria-expanded="${uqAll}">${uqAll ? "Visa färre frågor" : `Visa alla ${uqCards.length} frågor`}</button>` : "";
  $("unclear").innerHTML = `<div class="uqlist"><ul class="uql qa">${shown.join("")}</ul>${more}</div>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest && e.target.closest("#unclear [data-uqall]");
  if (!b) return;
  uqAll = !uqAll;
  drawDeck();
  document.querySelector("#unclear [data-uqall]")?.focus();
});

// The states after the vote that none of a Kommun's clear Etiketter name, read from all
// its Etiketter, whichever Förslag the chart counts. Röstning is left out: it needs no Etikett.
function missingStates(m) {
  const named = new Set((S.label_counts.all[m] || []).map(([i]) => S.labels[i][1]).filter((r) => CLEAR.has(r)));
  return AFTER_VOTE.filter((st) => !named.has(st));
}

function drawLabelMap() {
  const m = F.base, counts = labelCounts(m);
  const ids = Object.keys(counts).map(Number).filter((i) => S.labels[i][0] !== NO_LABEL);
  sortRows = ids.map((i) => ({ label: S.labels[i][0], reading: S.labels[i][1], n: counts[i], word: CLEAR.has(S.labels[i][1]) ? S.labels[i][1] : null, unread: isUnread(i) }))
    .sort((a, b) => !a.word - !b.word || a.unread - b.unread || b.n - a.n);
  const clear = sortRows.filter((r) => r.word).length, unreadN = sortRows.filter((r) => r.unread).length;
  const kp = document.querySelector('[data-kp="2"]');
  if (kp && !$("map-reached")) kp.insertAdjacentHTML("beforeend", `<span class="kpchks"><label class="chk kpchk"><input type="checkbox" id="map-reached"${F.mapReached ? "" : " checked"}> Även under röstgränsen</label></span>`);
  const unread = unreadN ? `<p class="fn">${unreadN === 1 ? "En ny etikett har" : unreadN + " nya etiketter har"} vi inte hunnit tolka än.</p>` : "";
  const what = whatChart("Till vänster är etiketterna, en rand per etikett. Banden visar vad varje etikett säger, och staplarna till höger visar hur stor andel av förslagen som hamnar i varje utfall. Det grå fältet är förslag där etiketten inte säger hur det gick.", `<p class="fn"><a class="lnk" href="labels.html${m >= 0 ? "#k" + m : ""}">Alla etiketter och hur vi tolkat dem →</a></p>`);
  const list = (xs) => xs.length > 1 ? xs.slice(0, -1).join(", ") + " eller " + xs[xs.length - 1] : xs[0];
  const row = (r) => {
    const open = openWords(r.reading);
    const to = r.word ? stag(r.word) : r.unread ? stag(UNREAD, "Ny etikett som vi inte hunnit tolka.") : stag(UNKNOWN, open.length > 5 ? "Kan betyda vad som helst." : open.length ? "Kan vara " + list(open) + "." : "");
    return `<li class="${r.word ? "ok" : "no"}"><span class="vlab">”${esc(r.label)}”<i>${num(r.n)} förslag</i></span>${to}</li>`;
  };
  const missing = m < 0 ? [] : missingStates(m);
  const side = m < 0
    ? `<p class="lmpick">Välj en kommun ovan för att se vilka etiketter den använder och vad de betyder.</p>${unread}`
    : `<p class="dhd">Etiketterna i ${esc(nameOf(m))}, tydliga först</p><ul class="vck">${sortRows.map(row).join("")}</ul>${unread}${missing.length ? `<div class="vmiss"><p>Vi saknar en tydlig etikett för:</p><div class="vmtags">${missing.map((st) => stag(st)).join("")}</div></div>` : ""}`;
  $("label-map").innerHTML = `<div class="fcd"><p class="dhd">${esc(nameOf(m))}: ${clear} av ${ids.length - unreadN} etiketter är tydliga</p><div class="lmx"><div class="lmd">${funnel(counts, narrowFunnel.matches ? FUNNEL_NARROW : FUNNEL_WIDE)}</div><div id="vcheck" class="lmt">${side}</div></div>${what}</div>`;
  $("map-reached").onchange = (e) => { F.mapReached = e.target.checked ? 0 : 1; drawLabelCheck(); $("map-reached").focus(); };
}
const drawLabelCheck = () => scoped(2, F.mapReached ? reachedOnly(drawLabelMap) : drawLabelMap);
narrowFunnel.addEventListener("change", () => S && drawLabelCheck());

document.addEventListener("click", (e) => {
  const h = e.target.closest && e.target.closest(".kib");
  if (h) {
    const p = $(h.getAttribute("aria-controls"));
    p.hidden = !p.hidden;
    h.setAttribute("aria-expanded", String(!p.hidden));
    if (p.id === "kph-t") F.topicHelp = !p.hidden;
    if (p.id === "vdi-sr") drawVocabLinks();
    return;
  }
  const b = e.target.closest && e.target.closest(".ib[data-xp]");
  if (!b) return;
  const k = +b.dataset.xp, panel = $("xp" + k), open = panel.hidden;
  document.querySelectorAll(".xpl>div").forEach((d) => (d.hidden = true));
  document.querySelectorAll(".ib[data-xp]").forEach((x) => x.setAttribute("aria-expanded", "false"));
  panel.hidden = !open;
  b.setAttribute("aria-expanded", String(open));
});

// --- Vad hände med förslaget? ----------------------------------------------------------
// The reader picks one of the seven states after the vote. Our reading of the label says
// which it leaves open: one (it can be right or wrong) or several (nobody can know).

const AFTER_VOTE = [...STOPS, "Under beredning", ...DECIDED];
const OPEN_BY_READING = {
  ...Object.fromEntries(AFTER_VOTE.map((r) => [r, [r]])),
  "Stoppat, okänt varför": STOPS, "Beslutat, okänt utfall": DECIDED, "Vidare, okänt om avgjort": ["Under beredning", ...DECIDED],
  "Okänt": AFTER_VOTE,
};
const quiz = { order: [], k: 0, right: 0, wrong: 0, unknown: 0, answered: false };

function shuffleQuiz() {
  quiz.order = S.labels.filter(([label, reading]) => S.quiz[label] && OPEN_BY_READING[reading]);
  for (let i = quiz.order.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [quiz.order[i], quiz.order[j]] = [quiz.order[j], quiz.order[i]];
  }
  quiz.k = 0;
}

function drawQuiz() {
  if (!quiz.order.length) { $("qgb").innerHTML = ""; return; }
  if (quiz.k >= quiz.order.length) shuffleQuiz();
  const [label] = quiz.order[quiz.k];
  const tally = quiz.right + quiz.wrong + quiz.unknown ? `<small class="qk">Rätt ${quiz.right} · Fel ${quiz.wrong} · Gick inte att avgöra ${quiz.unknown}</small>` : "";
  $("qgb").innerHTML = `<div class="qgc"><div class="pcard"><span>Etikett ${quiz.k + 1} av ${quiz.order.length}</span><p class="pcard-t">”${esc(label)}”</p></div><div class="qgbt ocards">${[...AFTER_VOTE, UNKNOWN].map((o) => `<button type="button" class="ocard" data-answer="${o}" style="--c:${STATE_COLOUR[o]}"><b>${o}</b><span>${MEANING[o]}</span></button>`).join("")}</div><div id="qga" aria-live="polite"></div>${tally}</div>`;
  quiz.answered = false;
}

function answerQuiz(choice) {
  if (quiz.answered) return;
  quiz.answered = true;
  const [, reading, note] = quiz.order[quiz.k];
  const open = openWords(reading);
  document.querySelectorAll("#qgb .qgbt button").forEach((x) => {
    x.disabled = true;
    if (open.includes(x.dataset.answer)) x.classList.add(open.length > 1 ? "maybe" : "ok");
    if (x.dataset.answer === UNKNOWN && open.length > 1) x.classList.add("ok");
    if (x.dataset.answer === choice) x.classList.add("mine");
  });
  const why = note ? " " + esc(note) + "." : "";
  const list = (xs) => xs.length > 1 ? xs.slice(0, -1).join(", ") + " eller " + xs[xs.length - 1] : xs[0];
  let msg;
  if (open.length > 1) {
    quiz.unknown++;
    msg = `<b>${choice === UNKNOWN ? "Rätt, det" : "Det"} går inte att avgöra.</b> Etiketten kan betyda ${list(open)}. Den säger inte vilket.${why}`;
  } else if (open[0] === choice) {
    quiz.right++;
    msg = `<b>Rätt!</b> Etiketten betyder ${open[0]}.${why}`;
  } else {
    quiz.wrong++;
    msg = `<b>${choice === UNKNOWN ? "Den här går faktiskt att avgöra." : "Inte riktigt."}</b> Vi läser etiketten som ${open[0]}.${why}`;
  }
  $("qga").innerHTML = `<div class="ores"><p class="qb">${msg}</p><button type="button" class="btn" data-quiz="next">Nästa etikett →</button></div>`;
}

document.addEventListener("click", (e) => {
  const a = e.target.closest && e.target.closest("#qgb [data-answer]");
  if (a) return answerQuiz(a.dataset.answer);
  const q = e.target.closest && e.target.closest("#qgb [data-quiz]");
  if (!q) return;
  quiz.k++;
  drawQuiz();
  document.querySelector("#qgb .pcard-t")?.scrollIntoView({ block: "nearest" });
});

// --- The vocabulary and the sorting activity ----------------------------------------

let sortRows = [];


function vocabularyDiagram() {
  // One box per stage. A box with one word shows its meaning; a box with several lists them.
  const words = (ws, extra = "") => `<ul class="vl">${ws.map((n) => `<li style="border-left-color:${STATE_COLOUR[n]}"><b>${n}${extra}</b><span>${MEANING[n]}</span></li>`).join("")}</ul>`;
  const box = (id, kick, title, colour, body, cls = "") => `<div class="vb ${cls}" data-v="${id}">${kick || title ? `<div class="vbh${colour ? "" : " vbn"}"${colour ? ` style="background:${colour}"` : ""}>${kick ? `<small>${kick}</small>` : ""}${title}</div>` : ""}${body}</div>`;
  const col = (n, t) => `<p class="vcol vc${n}">${t}</p>`;
  return `<div class="fcd vcard"><p class="dhd">En bra start för tydligare data</p>
<div class="vflow" id="vflow"><svg class="vlinks" aria-hidden="true"><g></g></svg>
${box("in", "", "", "", `<p class="vin">Inkommet förslag</p>`, "g-in")}
${col(2, "Granskning")}${box("sg", "", "", "", words(["Stoppat: avvisat", "Stoppat: fel kanal"]), "g-sg")}
${box("ro", "", "", "", words(["Röstning"]), "g-ro")}
${col(3, "Rösträkning")}${box("sr", "", "", "", words(["Stoppat: för få röster"], ` <button type="button" class="ib kib" aria-label="Vad stoppade förslag kan visa" aria-expanded="false" aria-controls="vdi-sr" style="--c:var(--ink)"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/></svg></button>`) + `<p class="vdi" id="vdi-sr" hidden>Tillsammans kan stoppade förslag ge <b>datadrivna insikter</b> som senare leder till beslut.</p>`, "g-sr")}
${box("be", "", "", "", words(["Under beredning"]), "g-be")}
${col(4, "Beslut")}${box("de", "", "", "", words(DECIDED), "g-de")}
</div>`
    + whatChart("Varje ruta är ett läge som ett förslag kan vara i, och pilarna visar vägarna mellan dem: från granskning till stoppat eller röstning, från röstning till stoppat eller beredning, och från beredning till beslut. Varje förslag är i exakt ett läge, oavsett vad etiketten säger.") + `</div>`;
}

// Candidate states for the discussion, each with a real label from the data that hints at it.
const VOCAB_MORE = [
  ["Genomfört", "Beslutet är verkställt, inte bara fattat.", "Direkt verkställt"],
  ["Redan på gång", "Kommunen gör redan det förslaget vill.", "Redan omhändertaget"],
  ["Underlag", "Inget ja nu, men med i kommande planering.", "Tas med i framtida planering"],
  ["Dubblett", "Ett liknande förslag finns redan.", "Uppfyller ej kraven för Nybroförslag.Någon har lämnat ett snarlikt förslag"],
];

// The arrows between the boxes: right-angled, like a tree, drawn at the diagram's real size.
const VLINKS = [["in", ["sg", "ro"]], ["ro", ["sr", "be"]], ["be", ["de"]]];
function drawVocabLinks() {
  const wrap = $("vflow");
  if (!wrap) return;
  const svg = wrap.querySelector(".vlinks");
  if (getComputedStyle(svg).display === "none") return;
  const r0 = wrap.getBoundingClientRect();
  svg.setAttribute("viewBox", `0 0 ${r0.width} ${r0.height}`);
  const at = (id) => wrap.querySelector(`[data-v="${id}"]`).getBoundingClientRect();
  const r = (v) => Math.round(v) + 0.5;
  let lines = "", heads = "";
  VLINKS.forEach(([f, ts]) => {
    const a = at(f), x1 = r(a.right - r0.left), y1 = r(a.top + a.height / 2 - r0.top);
    const tg = ts.map((t) => { const b = at(t); return { x: Math.round(b.left - r0.left), y: r(b.top + b.height / 2 - r0.top) }; });
    const tx = r((x1 + Math.min(...tg.map((t) => t.x))) / 2), ys = [y1, ...tg.map((t) => t.y)];
    lines += `M${x1} ${y1}H${tx}M${tx} ${Math.min(...ys)}V${Math.max(...ys)}`;
    tg.forEach((t) => {
      lines += `M${tx} ${t.y}H${t.x - 7}`;
      heads += `M${t.x - 8} ${t.y - 5}L${t.x} ${t.y}L${t.x - 8} ${t.y + 5}Z`;
    });
  });
  // When the note under För få röster is open, a dashed arrow shows that insights can lead to a decision.
  let dash = "";
  const info = wrap.querySelector("#vdi-sr");
  if (info && !info.hidden) {
    const a = at("sr"), b = at("de"), p = info.getBoundingClientRect();
    const y = r(Math.min(Math.max(p.top + p.height / 2, b.top + 16), b.bottom - 16) - r0.top);
    const x1 = r(a.right - r0.left), x2 = Math.round(b.left - r0.left);
    dash = `<path d="M${x1} ${y}H${x2 - 7}" fill="none" stroke="var(--ink-soft)" stroke-width="1.5" stroke-dasharray="5 4"/><path d="M${x2 - 8} ${y - 5}L${x2} ${y}L${x2 - 8} ${y + 5}Z" fill="var(--ink-soft)"/>`;
  }
  svg.querySelector("g").innerHTML = `<path d="${lines}" fill="none" stroke="var(--ink-soft)" stroke-width="1.5"/><path d="${heads}" fill="var(--ink-soft)"/>${dash}`;
}


// Följ ett förslag: three decisions in a row. Each step shows all its choices at
// once; one choice goes on to the next step, the others end the proposal there.
// A step has no heading of its own: its eyebrow names it and its text says what to do.
const RULES = `<ul class="trules"><li>Det måste handla om något som kommunen själv bestämmer över. Kollektivtrafik och vård sköts till exempel av regionen, och polisen av staten.</li><li>Det får inte peka ut eller handla om enskilda personer.</li><li>Det får inte strida mot lagen eller vara kränkande.</li></ul>`;
const STEPS = [
  { name: "Granska", d: () => `Läs förslaget ovan. Följer det reglerna?<details class="vvd"><summary>Se reglerna</summary>${RULES}</details>`, o: [["Lägg ut för röstning", "Röstning", 1], ["Avvisa, det bryter mot reglerna", "Stoppat: avvisat"], ["Avvisa, det hör hemma någon annanstans", "Stoppat: fel kanal"]] },
  { name: "Räkna röster", d: (c) => `Förslaget fick <b>${c.v} röster</b>. Kommunens röstgräns är 100.`, o: [["Skicka det till beredning", "Under beredning", 1], ["Stoppa det, för få röster", "Stoppat: för få röster"]] },
  { name: "Besluta", d: (c) => `${c.p} Nu beslutar nämnden. Vad blir det?`, o: [["Bevilja", "Beviljat"], ["Bevilja delvis", "Beviljat delvis"], ["Avslå", "Avslag"]] },
];
// Invented proposals, one that leads naturally to each of the six ends. The
// reader still chooses freely; the facts only make one choice the obvious one.
const CASES = [
  { t: "Fler papperskorgar längs strandpromenaden", d: "Det blir skräpigt på sommaren. Sätt upp fler papperskorgar och töm dem oftare.", v: 214, p: "Det kostar lite och parkförvaltningen kan göra det redan i vår." },
  { t: "Gratis kaffe på biblioteket", d: "Biblioteket borde bjuda alla besökare på kaffe.", v: 12, p: "Det skulle kosta runt en halv miljon kronor om året." },
  { t: "Sätt upp en skylt om min granne", d: "Min granne klipper aldrig gräset. Sätt upp en skylt med hans namn så alla vet.", v: 3, p: "Förslaget pekar ut en enskild person." },
  { t: "30 km/h på hela Storgatan", d: "Bilarna kör för fort. Sänk hastigheten på hela gatan.", v: 156, p: "Det går att sänka hastigheten vid skolan, men inte på hela gatan, som är en genomfartsled." },
  { t: "Fler tåg till Stockholm", d: "Pendeltågen går för sällan. Kör fler avgångar på morgonen.", v: 402, p: "Tågtrafiken beslutas av regionen, inte kommunen." },
  { t: "Nytt badhus i Norrby", d: "Det gamla badhuset är för litet. Bygg ett nytt med äventyrsbad.", v: 340, p: "Ett nytt badhus skulle kosta över 200 miljoner kronor och ingår inte i budgeten." },
];
let caseNo = 0;
const END_TEXT = { "Stoppat: avvisat": "Bröt mot reglerna", "Stoppat: fel kanal": "Någon annans fråga", "Stoppat: för få röster": "Nådde inte röstgränsen", "Beviljat": "Genomförs", "Beviljat delvis": "Genomförs delvis", "Avslag": "Genomförs inte" };
const picks = [];
const seenEnds = new Set();

function drawStates() {
  const ended = picks.length && !STEPS[picks.length - 1].o[picks[picks.length - 1]][2];
  const cols = STEPS.map((step, i) => {
    const active = i === picks.length && !ended, past = i < picks.length;
    const eyebrow = `<span class="tnum">Steg ${i + 1} · ${step.name}</span>`;
    const opts = `<div class="tsel"><select data-step="${i}" aria-label="Steg ${i + 1}, ${step.name.toLowerCase()}: välj beslut"${active ? "" : " disabled"}>${past ? "" : '<option value="" selected disabled>Välj ett beslut…</option>'}${step.o.map(([label], j) => `<option value="${j}"${past && picks[i] === j ? " selected" : ""}>${label}</option>`).join("")}</select></div>`;
    if (!active && !past) return ended ? `<li class="tcol gone" aria-hidden="true"></li>` : `<li class="tcol future">${eyebrow}<p class="tlock">Öppnas kanske efter steg ${i}.</p></li>`;
    return `<li class="tcol${active ? " active" : " past"}">${eyebrow}<div class="tdesc">${step.d(CASES[caseNo])}</div>${opts}</li>`;
  }).join("");
  const n = seenEnds.size;
  const last = ended ? STEPS[picks.length - 1].o[picks[picks.length - 1]][1] : null;
  const ENDS = [...STOPS, ...DECIDED];
  const cards = ENDS.map((st) => seenEnds.has(st)
    ? `<li class="ocard" style="--c:${STATE_COLOUR[st]}"><b>${st}</b><span>${END_TEXT[st]}</span></li>`
    : `<li class="tcard"><span aria-hidden="true">?</span><span class="vh">Inte hittad än</span></li>`).join("");
  const done = last ? `<div class="ores tdone" style="--c:${STATE_COLOUR[last]}"><div><span>Ärendet är avslutat:</span> <strong>${last}</strong><p>${n < 6 ? `Det finns ${6 - n === 1 ? "ett slutläge" : `${6 - n} slutlägen`} kvar att hitta. Handlägg nästa förslag och besluta annorlunda.` : "Du har hittat alla sex!"}</p></div><button type="button" class="btn" data-pick="restart">Handlägg nästa förslag →</button></div>` : "";
  const c = CASES[caseNo];
  $("states").innerHTML = `<div class="flow"><div class="pcard"><span>Förslag ${caseNo + 1} av ${CASES.length}</span><h4 class="pcard-t">”${c.t}”</h4><p class="pcard-d">${c.d}</p></div><ol class="tree${last ? " ended" : ""}">${cols}</ol>${done}<p class="tchead">Slutlägen du hittat: <b>${n} av 6</b></p><ul class="tcards ocards" aria-live="polite">${cards}</ul></div>`;
}

function pickStep(i, j) {
  if (i < 0) { picks.length = 0; caseNo = (caseNo + 1) % CASES.length; }
  else {
    picks[i] = j;
    const [, st, goes] = STEPS[i].o[j];
    if (!goes) seenEnds.add(st);
  }
  drawStates();
  const next = document.querySelector("#states .tcol.active select") || document.querySelector('#states [data-pick="restart"]');
  if (next) next.focus();
}
document.addEventListener("click", (e) => {
  const b = e.target.closest && e.target.closest('#states [data-pick="restart"]');
  if (b) pickStep(-1);
});
document.addEventListener("change", (e) => {
  const sel = e.target.closest && e.target.closest("#states select[data-step]");
  if (sel && sel.value !== "") pickStep(+sel.dataset.step, +sel.value);
});

let vocabRO;
function drawVocabulary() {
  if ($("vocabulary").innerHTML) return;
  $("vocabulary").innerHTML = vocabularyDiagram();
  const more = $("vmore");
  if (more) more.innerHTML = `<ul>${VOCAB_MORE.map(([w, d, l]) => `<li><b>${w}</b><span>${d} Jämför ”${esc(l)}”.</span></li>`).join("")}</ul>`;
  vocabRO = new ResizeObserver(drawVocabLinks);
  vocabRO.observe($("vflow"));
}

// --- Drawing it all -------------------------------------------------------------------

// Senast hämtad: the latest fetch of any Kommun.
function drawFetched() {
  const dates = (S.last_fetched || []).filter(Boolean);
  $("last-fetched").textContent = dates.length ? `Senast hämtad ${dates.sort().pop()}` : "";
}

// ?kommun=<name>&jamfor=<name>: names, not indices, so old links survive new Kommuner.
// It holds the picker the reader changed last, since that is the choice a shared
// link most likely means; every picker starts on it when the link is opened.
let lastPicker = 0;
function writeAddress() {
  const q = new URLSearchParams(location.search);
  [["kommun", PK[lastPicker][0]], ["jamfor", PK[lastPicker][1]]].forEach(([key, m]) => (m >= 0 ? q.set(key, S.municipalities[m]) : q.delete(key)));
  const search = q.toString();
  try { history.replaceState(null, "", location.pathname + (search ? "?" + search : "") + location.hash); } catch (e) {}
}

// Each picker drives only the chart below it: [Visa, jämfört med] per picker.
const PK = { 0: [-1, -1], 1: [-1, -1], 2: [-1, -1] };
// Del 3 counts only proposals that reached the vote threshold.
const reachedOnly = (fn) => () => { const keep = F.reachedOnly; F.reachedOnly = 1; try { fn(); } finally { F.reachedOnly = keep; } };
function scoped(k, fn) {
  const keep = [F.base, F.compare];
  [F.base, F.compare] = PK[k];
  try { fn(); } finally { [F.base, F.compare] = keep; }
}

function syncPickers() {
  Object.keys(PK).forEach((k) => {
    const b = $("base-" + k), c = $("compare-" + k);
    if (b) b.value = PK[k][0];
    if (c) { c.value = PK[k][1]; c.parentElement.classList.toggle("on", PK[k][1] >= 0); }
  });
}

function draw() {
  writeAddress();
  drawFetched();
  scoped(0, drawTopics);
  drawFeasibility();
  drawScatter();
  scoped(1, drawOutcomes);
  drawLabelCheck();
  drawVocabulary();
}

function start(stats) {
  S = stats;
  // Förslag with an Etikett we have not read yet are left out of the outcome
  // figures, so that a new Etikett is not counted as unclear (shared.js, UNREAD).
  // They stay in the figures about Ämne and Genomförbarhet, which don't use the Etikett.
  UNREAD_GROUP = S.outcome_groups.indexOf(UNREAD);
  P = S.proposals.map(([m, a, c, t, u, r, o]) => ({ m, a, c, t, u, r, o }));
  const options = S.municipalities.map((name, i) => `<option value="${i}">${esc(name)}</option>`).join("");
  // The same Kommun picker sits above each chart that follows it; they stay in step.
  document.querySelectorAll("[data-kp]").forEach((el) => {
    const k = el.dataset.kp;
    const nocmp = "nocmp" in el.dataset;
    el.innerHTML = pickerRow([
      { cls: "pb", id: `base-${k}`, label: "Visa", sel: "sel-base", options: `<option value="-1">Hela landet</option>${options}` },
      ...(nocmp ? [] : [{ cls: "pm", id: `compare-${k}`, label: "jämfört med", sel: "sel-compare", options: `<option value="-1">Ingen</option>${options}` }]),
    ], `kph${k}`) + `${k === "0" ? `<button type="button" class="pmiss" id="miss-open" aria-haspopup="dialog">Saknas din kommun? →</button>` : ""}`;
    el.insertAdjacentHTML("afterend", "nocmp" in el.dataset ? `<p class="kph" id="kph${k}" hidden>Välj din kommun för att se om varje etikett ni använder är tydlig eller otydlig.</p>` : `<p class="kph" id="kph${k}" hidden>Fyll i ”jämfört med” för att jämföra din kommun med hela landet, eller välj en kommun i varje fält för att jämföra enskilda kommuner.</p>`);
  });
  const q = new URLSearchParams(location.search);
  const kb = S.municipalities.indexOf(q.get("kommun")), kc = S.municipalities.indexOf(q.get("jamfor"));
  PK[0] = [kb, kc]; PK[1] = [kb, kc]; PK[2] = [kb, -1];
  syncPickers();
  const redraw = { 0: () => scoped(0, drawTopics), 1: () => scoped(1, drawOutcomes), 2: drawLabelCheck };
  document.querySelectorAll(".sel-base, .sel-compare").forEach((el) => (el.onchange = (e) => {
    const k = el.id.split("-")[1];
    PK[k][el.classList.contains("sel-base") ? 0 : 1] = +e.target.value;
    lastPicker = k;
    syncPickers();
    writeAddress();
    redraw[k]();
  }));
  $("n-proposals").textContent = P.length >= 1000 ? `drygt ${num(Math.floor(P.length / 100) * 100)}` : num(P.length);
  $("n-municipalities").textContent = `${S.municipalities.length} kommuner`;
  const named = S.labels.filter(([label, reading]) => label !== NO_LABEL && reading !== UNREAD), nClear = named.filter(([, r]) => CLEAR.has(r)).length;
  const fill = (cls, v) => document.querySelectorAll(cls).forEach((el) => (el.textContent = v));
  fill(".n-labels", named.length); fill(".n-clear", nClear); fill(".n-unclear", named.length - nClear);
  drawUnclear();
  shuffleQuiz();
  drawQuiz();
  drawStates();
  draw();
}

fetch("stats.json")
  .then((response) => {
    if (!response.ok) throw new Error(`stats.json: ${response.status}`);
    return response.json();
  })
  .then(start)
  .catch((error) => {
    console.error(error);
    document.querySelectorAll(".loading").forEach((el) => el.remove());
    $("load-error").hidden = false;
  });

// The reading-progress bar along the top of the window.
{
  const bar = $("rp");
  const update = () => {
    const d = document.documentElement, max = d.scrollHeight - innerHeight;
    bar.style.width = (max > 0 ? Math.min(100, (scrollY / max) * 100) : 100) + "vw";
  };
  addEventListener("scroll", update, { passive: true });
  addEventListener("resize", update);
  update();
}
