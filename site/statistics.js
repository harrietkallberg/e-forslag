// The statistics page, the site's start page. Reads stats.json, which fetch/build_stats.py writes
// beside this page at deploy (ADR-0007), and draws every figure from it.
// The build has already read each Etikett and narrowed it by the votes; here
// the rows are only counted, for whichever Kommun is chosen (ADR-0013).

"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const num = (n) => n.toLocaleString("sv-SE");

// Outcome groups, in the order of stats.json's outcome_groups.
const STOPPED = 0, GRANTED = 1, PARTIAL = 2, REJECTED = 3, PENDING = 4;
const UNCLEAR = [5, 6, 7, 8];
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

// The five colours the label funnel and the Etikett list group readings into.
const BIN_NAMES = ["Beviljat", "Avslag", "Under beredning", "Stoppat", "Okänt utfall"];
const BIN_COLOURS = ["var(--c-granted)", "var(--c-rejected)", "var(--c-pending)", "var(--c-stopped)", "var(--grey-1)"];
const bin = (reading) => /^Beviljat/.test(reading) ? 0 : reading === "Avslag" ? 1 : reading === "Under beredning" ? 2 : /^Stoppat/.test(reading) ? 3 : 4;

const NO_LABEL = "(ingen etikett)";
const NATIONAL_KEYWORD_MIN = 30; // as the notebook's keyword_pass_rates
const MUNICIPAL_KEYWORD_MIN = 10;
const FEW = 30;

let S; // stats.json
let P; // one object per closed Förslag
const F = { base: -1, compare: -1, reachedOnly: 0, keywordsByCount: 0, topic: -1, topicCompare: -2 };

const nameOf = (m) => (m < 0 ? "Hela landet" : S.municipalities[m]);
const current = () => (F.compare >= 0 ? F.compare : F.base);
const inMunicipality = (m) => (p) => m < 0 || p.m === m;
const inReached = (p) => !F.reachedOnly || p.r === REACHED;
const graded = (p) => p.a >= 0;
const obs = (n) => (n < FEW ? `<span class="obs">obs: få förslag (${n})</span>` : "");
const legend = (names, colours) => `<div class="lg">${names.map((l, i) => `<span><b style="background:${colours[i]}"></b>${esc(l)}</span>`).join("")}</div>`;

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
  return `<svg viewBox="0 0 200 200" class="dn" role="img" aria-label="${esc(label)}">${donutPaths(parts, 200, 90, 55)}<text x="100" y="98" text-anchor="middle" class="dnn">${num(n)}</text><text x="100" y="116" text-anchor="middle" class="dns">förslag</text></svg>`;
}

function topicList(counts, name) {
  const n = counts.reduce((a, b) => a + b, 0) || 1;
  const order = [...counts.keys()].sort((a, b) => counts[b] - counts[a]);
  return `<table class="tl"><tr><td colspan="2" class="kh">${esc(name)} ${obs(n)}</td></tr>${order.map((i) => `<tr><td><b style="background:${TOPIC_COLOURS[i]}"></b>${esc(S.areas[i])}</td><td class="nm">${Math.round((counts[i] / n) * 100)} %</td></tr>`).join("")}</table>`;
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
  return `<div class="pod">${[1, 0, 2].map((k) => {
    const x = top[k];
    const big = F.keywordsByCount ? num(x.n) : `${Math.round(x.rate * 100)} %`;
    const small = F.keywordsByCount
      ? `${Math.round(x.rate * 100)} % nådde gränsen`
      : `${num(x.known)} förslag${x.known < FEW ? " · obs: få förslag" : ""}`;
    const area = x.area >= 0 ? S.areas[x.area] : "";
    return `<div class="pc pc${k}"><span class="kw">${esc(x.word)}</span><span class="pv">${big}</span><div class="pdb" style="background:${x.area >= 0 ? TOPIC_COLOURS[x.area] : "var(--c-neutral)"}" title="${esc(area)}"><b>${k + 1}</b></div><span class="ksm"><span class="ptp">${esc(area)}</span><br>${small}</span></div>`;
  }).join("")}</div>`;
}

function drawTopics() {
  const base = areaCounts(F.base);
  let h;
  if (F.compare >= 0) {
    const other = areaCounts(F.compare);
    h = `<div class="rg2 dst"><div class="bk"><div class="dd">${topicDonut(base)}</div>${topicList(base, nameOf(F.base))}</div><div class="mk"><div class="dd">${topicDonut(other)}</div>${topicList(other, nameOf(F.compare))}</div></div>`;
  } else {
    h = `<div class="drow"><div class="dd">${topicDonut(base)}</div>${topicList(base, nameOf(F.base))}</div>`;
  }
  h += `<h3 class="fvh">Folkets favoriter</h3><p class="note">Vanligt är inte samma sak som framgångsrikt. Andelen som nådde röstgränsen räknas på alla förslag med nyckelordet i kommuner med känd röstgräns.</p><div class="pillw"><span class="seg pill" id="keyword-toggle"></span></div>`;
  h += F.compare >= 0
    ? `<div class="rg2"><div class="bk"><div class="kh">${esc(nameOf(F.base))}</div>${podium(F.base)}</div><div class="mk"><div class="kh">${esc(nameOf(F.compare))}</div>${podium(F.compare)}</div></div>`
    : `<div class="kc pd">${podium(F.base)}</div>`;
  h += `<p class="fn">Nyckelorden är satta av Claude Opus 5.5. Nyckelord som betyder samma sak slås ihop efter granskning, så listan kan ändras. Ett nyckelord räknas när det finns på minst ${NATIONAL_KEYWORD_MIN} förslag i hela landet eller ${MUNICIPAL_KEYWORD_MIN} i en kommun.</p>`;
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
  const topicColour = (x) => (x < 0 ? "var(--c-neutral)" : TOPIC_COLOURS[x]);
  const options = (selected) => S.areas.map((x, i) => `<option value="${i}"${selected === i ? " selected" : ""}>${esc(x)}</option>`).join("");
  const card = (x) => `<div class="tgc${F.topicCompare > -2 ? "" : "1"}"><span class="tgn"><b class="${x < 0 ? "none" : ""}" style="background:${topicColour(x)}"></b>${topicName(x)}</span>${feasibilityDonut(x)}</div>`;
  let h = `<h3 class="fvh">Genomförbarhet varierar mellan ämnen</h3><p class="note">Hela landet. Kommunerna jämförs i diagrammet nedanför.</p>`;
  h += `<div class="lkc"><span class="pick pb"${F.topic >= 0 ? ` style="border:2px solid ${TOPIC_COLOURS[F.topic]}"` : ""}><label for="topic">Visa</label><select id="topic"><option value="-1">Alla ämnen</option>${options(F.topic)}</select></span>`;
  h += `<span class="pick pm${F.topicCompare > -2 ? " on" : ""}"${F.topicCompare >= 0 ? ` style="border:2px solid ${TOPIC_COLOURS[F.topicCompare]}"` : ""}><label for="topic-compare">jämfört med</label><select id="topic-compare"><option value="-2">Inget</option><option value="-1"${F.topicCompare === -1 ? " selected" : ""}>Alla ämnen</option>${options(F.topicCompare)}</select></span></div>`;
  h += F.topicCompare > -2
    ? `<div class="tgs">${card(F.topic)}${card(F.topicCompare)}</div><div class="tgd">${definitions}</div>`
    : `<div class="lks">${card(F.topic)}${definitions}</div>`;
  $("feasibility").innerHTML = h;
  $("topic").onchange = (e) => { F.topic = +e.target.value; draw(); };
  $("topic-compare").onchange = (e) => { F.topicCompare = +e.target.value; draw(); };
}

function drawScatter() {
  const pts = S.municipalities.map((name, m) => {
    const a = [0, 0], b = [0, 0];
    P.forEach((p) => {
      if (p.m !== m || !graded(p)) return;
      if (p.r === REACHED) { a[0] += isEasy(p); a[1]++; }
      else if (p.r === NOT_REACHED) { b[0] += isEasy(p); b[1]++; }
    });
    return { name, m, x: a[1] ? a[0] / a[1] : 0, y: b[1] ? b[0] / b[1] : 0, ok: a[1] >= FEW && b[1] >= FEW };
  }).filter((d) => d.ok);
  if (!pts.length) { $("scatter").innerHTML = '<p class="few">För få kommuner med tillräckligt många förslag.</p>'; return; }
  const S0 = 340, pad = 54;
  const MX = Math.min(1, Math.ceil((Math.max(...pts.map((d) => Math.max(d.x, d.y))) + 0.04) * 10) / 10);
  const sc = (v) => pad + (v / MX) * (S0 - 2 * pad);
  let o = `<path d="M${pad} ${S0 - pad} L${pad} ${pad} L${S0 - pad} ${pad}Z" fill="var(--c-pending)" opacity=".16"/><path d="M${pad} ${S0 - pad} L${S0 - pad} ${pad}" stroke="var(--muted)" stroke-dasharray="4 4"/>`;
  pts.forEach((d) => {
    const me = d.m === F.compare, base = d.m === F.base;
    if (base) o += `<circle cx="${sc(d.x)}" cy="${S0 - sc(d.y)}" r="6.5" fill="none" stroke="var(--ink)" stroke-width="1.5"><title>${esc(d.name)}</title></circle>`;
    o += `<circle cx="${sc(d.x)}" cy="${S0 - sc(d.y)}" r="${me ? 6 : 3.5}" fill="${me ? "var(--c-pending-strong)" : d.y > d.x ? "var(--ink)" : "var(--grey-3)"}" stroke="${me ? "var(--ink)" : "none"}"><title>${esc(d.name)}</title></circle>`;
  });
  const ticks = [0, MX / 4, MX / 2, (MX * 3) / 4, MX];
  o += `<line x1="${pad}" y1="${S0 - pad}" x2="${S0 - pad}" y2="${S0 - pad}" stroke="var(--ink)"/><line x1="${pad}" y1="${pad}" x2="${pad}" y2="${S0 - pad}" stroke="var(--ink)"/>`;
  o += ticks.map((v) => `<line x1="${sc(v)}" y1="${S0 - pad}" x2="${sc(v)}" y2="${S0 - pad + 5}" stroke="var(--ink)"/><line x1="${pad - 5}" y1="${S0 - sc(v)}" x2="${pad}" y2="${S0 - sc(v)}" stroke="var(--ink)"/>`).join("");
  o += [0, MX / 2, MX].map((v) => `<text x="${sc(v)}" y="${S0 - pad + 19}" text-anchor="middle" class="fl2">${Math.round(v * 100)} %</text><text x="${pad - 9}" y="${S0 - sc(v) + 4}" text-anchor="end" class="fl2">${Math.round(v * 100)} %</text>`).join("");
  o += `<text x="${S0 / 2}" y="${S0 - 4}" text-anchor="middle" class="fl2">Nådde röstgränsen</text><text transform="translate(12 ${S0 / 2}) rotate(-90)" text-anchor="middle" class="fl2">Nådde inte röstgränsen</text>`;
  const me = pts.find((d) => d.m === F.compare);
  const above = pts.filter((d) => d.y > d.x).length;
  let side = "";
  if (F.compare >= 0) {
    side = me
      ? `<p class="mk">${esc(me.name)} är den gula pricken: ${me.y > me.x ? "här var de stoppade förslagen oftare lätta." : "här var de som gick vidare oftare lätta."}</p>`
      : `<p class="mk">${esc(nameOf(F.compare))} har för få förslag för att visas.</p>`;
  }
  $("scatter").innerHTML = `<div><p class="sch">Andel enkla förslag</p><svg viewBox="0 0 ${S0} ${S0}" class="sc" role="img" aria-label="Andel enkla förslag per kommun. ${above} av ${pts.length} kommuner har fler enkla förslag bland de stoppade än bland de som gick vidare.">${o}</svg></div><div class="sct"><div class="rgl"><span><b style="background:var(--c-pending);opacity:.35"></b>Enkla förslag vanligare bland de stoppade</span><span><b style="background:transparent;border:1px solid var(--border)"></b>Enkla förslag vanligare bland de som gick vidare</span></div><p>Varje prick är en kommun med minst ${FEW} förslag på varje sida. ”Enkla” betyder förslag med genomförbarhet <b class="hogl"><i></i>Hög</b> i diagrammet ovan: under 100 000 kr, inom ett år och kommunens eget beslut. Om röstgränsen skilde ut det som är lätt att genomföra skulle prickarna ligga under linjen. ${above} av ${pts.length} kommuner ligger i det gula fältet: där är enkla förslag vanligare bland de stoppade än bland de som gick vidare.</p>${side}</div>`;
}

// --- Del 3: what the Etiketter say ------------------------------------------------

function fraction(k, n) {
  const one = Math.round(n / k);
  if (one >= 3) return ["1", String(one)];
  // Never "10 av 10" unless every one does.
  const tenths = Math.round((k / n) * 10);
  return [String(k < n ? Math.min(9, tenths) : 10), "10"];
}

function outcomeDonut(m) {
  const rows = P.filter((p) => inMunicipality(m)(p) && inReached(p));
  const n = rows.length;
  const c = (groups) => rows.filter((p) => groups.includes(p.o)).length;
  const a = c([GRANTED]), d = c([PARTIAL]), r = c([REJECTED]);
  const parts = [[a, "var(--c-granted)"], [d, "var(--c-partial)"], [r, "var(--c-rejected)"], [c([PENDING]), "var(--c-pending)"], [c(UNCLEAR), "var(--grey-4)"], [c([STOPPED]), "var(--c-stopped)"]];
  const known = a + d + r;
  const q = known ? fraction(known, n) : null;
  const text = known
    ? `${q[0]} av ${q[1]} förslag har en etikett som visar om det blev ja, delvis eller nej.`
    : "Inget förslag har en etikett som visar om det blev ja, delvis eller nej.";
  return `<div class="kd"><svg viewBox="0 0 140 140" role="img" aria-label="${esc(`Utfall, ${nameOf(m)}: ${text}`)}">${n ? donutPaths(parts, 140, 64, 40) : ""}<text x="70" y="78" text-anchor="middle" class="dnn">${q ? q[0] + "/" + q[1] : "0"}</text></svg><div><b>${esc(nameOf(m))}</b><p>${text}</p></div></div>`;
}

function howMuch(m) {
  const rows = P.filter((p) => inMunicipality(m)(p) && inReached(p));
  const n = rows.length;
  if (n < 5) return `<div class="rgw"><h4>Hur mycket spelar det roll?</h4><p><b>${esc(nameOf(m))}:</b> för få förslag.</p></div>`;
  const c = (groups) => rows.filter((p) => groups.includes(p.o)).length;
  const pc = (x) => `${Math.round((x / n) * 100)} %`;
  const open = UNCLEAR; // every unclear group, Ingen etikett included, may hide a ja or a nej
  return `<div class="rgw"><h4>Hur mycket spelar det roll?</h4><p>Andelen beviljade (helt eller delvis) kan vara allt från <strong>${pc(c([GRANTED, PARTIAL]))} till ${pc(c([GRANTED, PARTIAL, ...open]))}</strong>, och andelen avslag från <strong>${pc(c([REJECTED]))} till ${pc(c([REJECTED, ...open]))}</strong>. Det beror på vad etiketterna egentligen betyder.${n < FEW ? " " + obs(n) : ""}</p><p>Totalt har <strong>${pc(c(UNCLEAR))}</strong> av förslagen en etikett som är så otydlig, eller saknas helt, att det inte går att veta vad som hände.${m < 0 ? " Flera kommuner använder dessutom samma eller liknande ord för olika saker, och olika ord för samma sak." : ""} Varför ser det ut så här?</p></div>`;
}

const infoButton = (k, colour) => `<button type="button" class="ib" aria-label="Vad betyder det?" aria-expanded="false" aria-controls="xp${k}" data-xp="${k}" style="--c:${colour}"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/></svg></button>`;

function labelCounts(m) {
  const table = F.reachedOnly ? S.label_counts.reached : S.label_counts.all;
  const counts = {};
  (m < 0 ? Object.values(table).flat() : table[m] || []).forEach(([i, n]) => (counts[i] = (counts[i] || 0) + n));
  return counts;
}

function funnel(counts) {
  const ids = Object.keys(counts).map(Number);
  const groups = [0, 1, 2, 3, 4].map((b) => ({ b, ids: ids.filter((i) => bin(S.labels[i][1]) === b), n: 0 }));
  groups.forEach((g) => g.ids.forEach((i) => (g.n += counts[i])));
  const H = 380, W = 680, nl = ids.length || 1, np = groups.reduce((s, g) => s + g.n, 0) || 1, gap = 6, ah = H - gap * 4;
  let yl = 0, yr = 0, o = "";
  groups.forEach((g) => {
    if (!g.ids.length && !g.n) return;
    const hl = (g.ids.length / nl) * ah, hr = (g.n / np) * ah, col = BIN_COLOURS[g.b];
    o += `<path d="M150 ${yl} C 380 ${yl}, 380 ${yr}, 520 ${yr} L520 ${yr + hr} C 380 ${yr + hr}, 380 ${yl + hl}, 150 ${yl + hl}Z" fill="${col}" opacity=".35"/>`;
    g.ids.forEach((i, k) => (o += `<rect x="120" y="${yl + (k * hl) / g.ids.length}" width="30" height="${Math.max(hl / g.ids.length - 1, 0.6)}" fill="${col}"><title>${esc(S.labels[i][0])}</title></rect>`));
    o += `<rect x="520" y="${yr}" width="14" height="${Math.max(hr, 1)}" fill="${col}"/><text x="542" y="${yr + Math.max(hr, 12) / 2 + 5}" class="fl">${BIN_NAMES[g.b]}</text>`;
    yl += hl + gap; yr += hr + gap;
  });
  const named = ids.filter((i) => S.labels[i][0] !== NO_LABEL).length;
  return `<svg viewBox="0 0 ${W} ${H}" class="fu" role="img" aria-label="${esc(`${named} etiketter och vad de säger: ${groups.filter((g) => g.n).map((g) => `${BIN_NAMES[g.b]} ${Math.round((g.n / np) * 100)} % av förslagen`).join(", ")}`)}"><text x="110" y="${H / 2 - 6}" text-anchor="end" class="fb2">${named}</text><text x="110" y="${H / 2 + 14}" text-anchor="end" class="fl2">etiketter</text>${o}</svg><div class="fcap"><span>Etiketterna, en rand per etikett</span><span>Förslagen, efter vad etiketten säger</span></div>`;
}

function labelBlock(m) {
  return (F.compare >= 0 ? `<h3 class="h3s">${esc(nameOf(m))}</h3>` : "") + funnel(labelCounts(m)) + `<p class="fn"><a class="lnk" href="labels.html${m >= 0 ? "#k" + m : ""}">Alla etiketter och hur vi tolkat dem →</a></p>`;
}

function drawOutcomes() {
  segmented("reached-toggle", [[0, "Alla med avslutad omröstning"], [1, "Nådde röstgränsen"]], "reachedOnly");
  let h;
  if (F.compare >= 0) {
    h = `<div class="rg2 utc"><div class="bk">${outcomeDonut(F.base)}${howMuch(F.base)}</div><div class="mk">${outcomeDonut(F.compare)}${howMuch(F.compare)}</div></div>`;
  } else {
    const unclear = [["Skickat vidare, okänt om det avgjorts", "beredning eller beslut"], ["Beslutat, okänt utfall", "ja, delvis eller nej"], ["Ingen etikett alls", "inget tillstånd"], ["Etikett som inte går att tolka", "vilket som helst"]];
    h = `<div class="kds">${outcomeDonut(F.base)}</div><div class="lg"><span><b style="background:var(--c-granted)"></b>Beviljat</span><span><b style="background:var(--c-partial)"></b>Delvis beviljat</span><span><b style="background:var(--c-rejected)"></b>Avslag</span><span><b style="background:var(--c-pending)"></b>Under beredning</span><span><b style="background:var(--grey-4)"></b>Går inte att avgöra${infoButton(1, "var(--c-neutral)")}</span><span><b style="background:var(--c-stopped)"></b>Stoppat före beslut${infoButton(0, "var(--c-stopped)")}</span></div>`;
    h += `<div class="xpl"><div id="xp0" hidden style="border-left:4px solid var(--c-stopped)"><h4><b style="background:var(--c-stopped)"></b>Stoppat före beslut</h4><p>Förslaget kom aldrig fram till ett beslut. Det betyder inte att någon sagt nej.</p><ul><li>För få röster</li><li>Avvisat, till exempel för att det bröt mot reglerna</li><li>Fel kanal, frågan hör hemma någon annanstans</li><li>Stoppat, okänt varför</li></ul></div><div id="xp1" hidden style="border-left:4px solid var(--c-neutral)"><h4><b style="background:var(--grey-4)"></b>Går inte att avgöra</h4><p>Etiketten säger inte hur det slutade, eller saknas helt.</p><ul>${unclear.map(([l, st]) => `<li>${l}: ${st}</li>`).join("")}</ul></div></div>`;
    h += howMuch(F.base);
  }
  $("outcomes").innerHTML = h;

  const distinct = (m) => Object.keys(labelCounts(m)).filter((i) => S.labels[i][0] !== NO_LABEL).length;
  $("label-map-heading").textContent = [F.base].concat(F.compare >= 0 ? [F.compare] : []).map((m) => `${nameOf(m)} använder ${distinct(m)} etiketter`).join(", ");
  $("label-map").innerHTML = F.compare >= 0
    ? `<div class="lsx"><div class="bk">${labelBlock(F.base)}</div><div class="mk">${labelBlock(F.compare)}</div></div>`
    : `<div class="fcd">${labelBlock(F.base)}</div>`;
}

document.addEventListener("click", (e) => {
  const b = e.target.closest && e.target.closest(".ib[data-xp]");
  if (!b) return;
  const k = +b.dataset.xp, panel = $("xp" + k), open = panel.hidden;
  document.querySelectorAll(".xpl>div").forEach((d) => (d.hidden = true));
  document.querySelectorAll(".ib[data-xp]").forEach((x) => x.setAttribute("aria-expanded", "false"));
  panel.hidden = !open;
  b.setAttribute("aria-expanded", String(open));
});

// --- Gissa vad som hände -----------------------------------------------------------

const QUIZ_ANSWERS = ["Beviljat", "Beviljat delvis", "Avslag", "Under beredning", "Stoppat: för få röster", "Stoppat: avvisat", "Stoppat: fel kanal", "Stoppat, okänt varför", "Beslutat, okänt utfall", "Vidare, okänt om avgjort", "Okänt"];
const QUIZ_GROUPS = [["Beslut", [0, 1, 2]], ["Pågår", [3]], ["Stoppat", [4, 5, 6, 7]], ["Oklart", [8, 9, 10]]];
const quiz = { order: [], k: 0, score: 0, best: 0 };

function shuffleQuiz() {
  quiz.order = S.labels.filter(([label]) => S.quiz[label]);
  for (let i = quiz.order.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [quiz.order[i], quiz.order[j]] = [quiz.order[j], quiz.order[i]];
  }
  quiz.k = 0;
}

function clues(label) {
  const all = S.quiz[label];
  if (!all || !all.length) return "";
  const ratio = (x) => x[1] / x[0];
  const shown = all.length < 2 ? all : [all[0], all.slice(1).reduce((a, b) => (Math.abs(ratio(b) - ratio(all[0])) > Math.abs(ratio(a) - ratio(all[0])) ? b : a))];
  const short = (z) => "”" + esc(z.length > 40 ? z.slice(0, 38) + "…" : z) + "”";
  return `<div class="qcx"><b>Ledtrådar ${all.length > 1 ? "från " + all.length + " kommuner" : "från kommunen"}</b>${shown.map(([n, r, others, nOthers], i) => `<span>${all.length > 1 ? "<i>Kommun " + "AB"[i] + ":</i> " : ""}${n} förslag har etiketten, ${r === n ? "alla" : r === 0 ? "inga" : r + " av " + n} nådde röstgränsen. Andra etiketter: ${others.length ? others.map(short).join(", ") + (nOthers > 4 ? " och " + (nOthers - 4) + " till" : "") : "inga"}.</span>`).join("")}${all.length > 2 ? `<span>…och ${all.length - 2} ${all.length === 3 ? "kommun" : "kommuner"} till.</span>` : ""}</div>`;
}

function drawQuiz() {
  if (!quiz.order.length) { $("qgb").innerHTML = ""; return; }
  if (quiz.k >= quiz.order.length) shuffleQuiz();
  const [label] = quiz.order[quiz.k];
  $("qgb").innerHTML = `<div class="qgc"><small class="qk">Poäng: ${quiz.score}${quiz.best ? ` · Rekord: ${quiz.best}` : ""}</small><div class="qcard"><p class="qq">”${esc(label)}”</p>${clues(label)}</div>${QUIZ_GROUPS.map(([g, ix]) => `<div class="qgg"><span>${g}</span><div class="qgbt">${ix.map((i) => `<button type="button" class="act-btn" data-answer="${i}">${QUIZ_ANSWERS[i]}</button>`).join("")}</div></div>`).join("")}<div id="qga" aria-live="polite"></div></div>`;
}

function answerQuiz(i) {
  const [, correct, note] = quiz.order[quiz.k];
  const ok = QUIZ_ANSWERS[i] === correct;
  document.querySelectorAll("#qgb .qgbt button").forEach((x) => {
    x.disabled = true;
    if (x.textContent === correct) x.classList.add("ok");
  });
  if (ok) { quiz.score++; quiz.best = Math.max(quiz.best, quiz.score); }
  const why = note ? " " + esc(note) + "." : "";
  $("qga").innerHTML = ok
    ? `<p class="qb"><b>Rätt! Samma tolkning som vår.</b>${why}</p><button type="button" class="act-btn prim" data-quiz="next">Nästa etikett</button>`
    : `<p class="qb"><b>Fel. Vi har tolkat den som ”${esc(correct)}”.</b>${why} Du fick <b>${quiz.score}</b> poäng. Var din tolkning lika rimlig? Det är just det som är problemet.</p><button type="button" class="act-btn prim" data-quiz="again">Spela igen</button>`;
}

document.addEventListener("click", (e) => {
  const a = e.target.closest && e.target.closest("#qgb [data-answer]");
  if (a) return answerQuiz(+a.dataset.answer);
  const q = e.target.closest && e.target.closest("#qgb [data-quiz]");
  if (!q) return;
  if (q.dataset.quiz === "again") quiz.score = 0;
  quiz.k++;
  drawQuiz();
});

// --- The vocabulary and the sorting activity ----------------------------------------

const BINS = [["För få röster", "var(--c-stopped)"], ["Avvisat", "var(--c-stopped)"], ["Fel kanal", "var(--c-stopped)"], ["Beredning", "var(--c-pending)"], ["Ja", "var(--c-granted)"], ["Delvis", "var(--c-partial)"], ["Nej", "var(--c-rejected)"], ["Behöver delas upp", "var(--c-neutral)"]];
const BIN_OF_READING = { "Beviljat": "Ja", "Beviljat delvis": "Delvis", "Avslag": "Nej", "Under beredning": "Beredning", "Stoppat: för få röster": "För få röster", "Stoppat: avvisat": "Avvisat", "Stoppat: fel kanal": "Fel kanal" };
const BIN_MEANING = { "För få röster": "Stoppad: nådde inte röstgränsen", "Avvisat": "Stoppad: bröt mot reglerna eller liknande", "Fel kanal": "Stoppad: frågan hör hemma någon annanstans", "Beredning": "Gått vidare och utreds, inget beslut än", "Ja": "Beslut: genomförs", "Delvis": "Beslut: genomförs delvis", "Nej": "Beslut: genomförs inte" };
const sorted = {}; // "<m><a|r>" -> { label: bin }
let sortRows = [];
let selectedChip = null;

// The count sits beside the label, never under it, however the label wraps.
const chip = (label, n) => `<span class="dch" draggable="true" tabindex="0" role="button" data-l="${esc(label)}" title="${esc(label)}: ${num(n)} förslag"><span>${esc(label.length > 60 ? label.slice(0, 58) + "…" : label)}</span><i>${num(n)}</i></span>`;

function vocabularyDiagram() {
  const box = (title, colour, items, cls) => `<div class="vb ${cls}"><div class="vbh${colour === "n" ? " vbn" : ""}" style="${colour === "n" ? "" : "background:" + colour}">${title}</div><ul class="vl">${items.map(([n, c]) => `<li style="border-left-color:${c || (colour === "n" ? "var(--c-neutral)" : colour)}"><b>${n}</b></li>`).join("")}</ul></div>`;
  return `<p class="note">Varje förslag befinner sig i exakt ett tillstånd, oavsett vad etiketten säger.</p><div class="vrow2">${box("Röstning", "n", [["Röstning", "var(--c-voting)"]], "g-r")}<svg class="g-f" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d="M0 50C55 50 45 25 100 25M0 50C55 50 45 75 100 75" fill="none" stroke="var(--border)" stroke-width="1.5" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>${box("Stoppad", "var(--c-stopped)", [["För få röster"], ["Avvisat"], ["Fel kanal"]], "g-s")}${box("Beredning", "var(--c-pending)", [["Beredning"]], "g-b")}<svg class="g-l" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d="M0 75C55 75 45 50 100 50" fill="none" stroke="var(--border)" stroke-width="1.5" stroke-linecap="round" vector-effect="non-scaling-stroke"/><path d="M0 25C55 25 45 50 100 50" fill="none" stroke="var(--c-neutral)" stroke-width="1.5" stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/></svg><span class="g-di">Datadrivna insikter</span>${box("Beslut", "n", [["Ja", "var(--c-granted)"], ["Delvis", "var(--c-partial)"], ["Nej", "var(--c-rejected)"]], "g-d")}</div><p class="vlg"><svg width="28" height="8" aria-hidden="true"><path d="M0 4H28" stroke="var(--c-neutral)" stroke-width="1.5" stroke-dasharray="4 4"/></svg><span><b>Datadrivna insikter</b>: ett senare steg. Stoppade förslag kan tillsammans visa vad många efterfrågar, och kan då ligga till grund för beslut även om inget enskilt förslag nådde röstgränsen.</span></p>`;
}

function drawVocabulary() {
  selectedChip = null; // the chips are redrawn, so no chip is picked any more
  let h = vocabularyDiagram();
  const m = current();
  if (m < 0) {
    h += `<div class="act"><span class="act-ey">Testa själv</span><h3 class="act-title">Sortera kommunens etiketter</h3><p class="act-lead">Välj en kommun överst för att få förslag på hur dess etiketter kan anpassas till vokabulären.</p></div>`;
    sortRows = [];
  } else {
    const counts = labelCounts(m);
    sortRows = Object.keys(counts).map(Number).filter((i) => S.labels[i][0] !== NO_LABEL)
      .map((i) => ({ label: S.labels[i][0], reading: S.labels[i][1], n: counts[i] }))
      .sort((a, b) => b.n - a.n);
    const key = m + (F.reachedOnly ? "r" : "a");
    const state = sorted[key] || (sorted[key] = {});
    const binBox = ([name, colour]) => {
      const inside = sortRows.filter((r) => state[r.label] === name);
      return `<div class="dbin${inside.length ? "" : " demp"}" data-b="${name}" style="--bc:${colour}"><b>${name === "Behöver delas upp" ? "Jag vet inte" : name}</b><div class="dbx">${inside.map((r) => chip(r.label, r.n)).join("")}</div></div>`;
    };
    const group = (title, ix) => `<div class="dgrp"><span>${title}</span><div class="dgb">${ix.map((i) => binBox(BINS[i])).join("")}</div></div>`;
    const pool = sortRows.filter((r) => state[r.label] == null).map((r) => chip(r.label, r.n)).join("") || '<span class="dmt">Alla etiketter är sorterade.</span>';
    h += `<div class="act" id="dnd" data-k="${key}"><span class="act-ey">Testa själv</span><h3 class="act-title">Sortera ${esc(nameOf(m))}s etiketter</h3><p class="act-lead">Dra etiketterna till rätt tillstånd. Siffran är hur många förslag som har etiketten. <small>På mobil: tryck på en etikett, sen på en ruta, eller tillbaka i högen.</small></p><div class="dpool" data-b="pool">${pool}</div><div class="dgrid">${group("Stoppad", [0, 1, 2])}${group("Beredning", [3])}${group("Beslut", [4, 5, 6])}${group("", [7])}</div><div class="dact"><button type="button" class="act-btn prim" data-sort="suggest">Visa vårt förslag</button><button type="button" class="lk" data-sort="clear">Börja om</button><button type="button" class="lk" data-sort="download">Ladda ner vokabulären (CSV)</button></div><div class="act-end"><p>Handlägger du e-förslag? Ha tillstånden i åtanke när du beskriver status och utfall, och undvik otydliga etiketter som ”Avslutad” eller ”Beslutat”. Då blir datan om din kommuns förslag tydligare med tiden. Tack!</p></div></div>`;
  }
  $("vocabulary").innerHTML = h;
}

function sortState() {
  const el = $("dnd");
  return el ? sorted[el.dataset.k] : null;
}

function place(label, binName) {
  const state = sortState();
  if (!state) return;
  if (binName === "pool") delete state[label];
  else state[label] = binName;
  drawVocabulary();
}

function downloadVocabulary() {
  const state = sortState();
  const q = (s) => '"' + String(s).replace(/"/g, '""') + '"';
  const rows = [["Tillstånd", "Vad det betyder", "Era etiketter i dag"], ["Röstning", "Förslaget är ute för omröstning", ""]];
  BINS.slice(0, 7).forEach(([name]) => rows.push([name, BIN_MEANING[name], sortRows.filter((r) => state[r.label] === name).map((r) => r.label).join(" | ")]));
  const unclear = sortRows.filter((r) => state[r.label] === "Behöver delas upp").map((r) => r.label);
  if (unclear.length) rows.push(["Otydliga i dag", "Säger inte vilket tillstånd förslaget är i", unclear.join(" | ")]);
  const csv = "﻿" + rows.map((r) => r.map(q).join(";")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "e-forslag-vokabular.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

document.addEventListener("click", (e) => {
  const action = e.target.closest && e.target.closest("#dnd [data-sort]");
  if (action) {
    const state = sortState();
    if (action.dataset.sort === "suggest") sortRows.forEach((r) => (state[r.label] = BIN_OF_READING[r.reading] || "Behöver delas upp"));
    if (action.dataset.sort === "clear") Object.keys(state).forEach((l) => delete state[l]);
    if (action.dataset.sort === "download") return downloadVocabulary();
    return drawVocabulary();
  }
  const c = e.target.closest && e.target.closest("#dnd .dch");
  if (c) {
    document.querySelectorAll("#dnd .dch.dsel").forEach((x) => x.classList.remove("dsel"));
    selectedChip = selectedChip === c.dataset.l ? null : c.dataset.l;
    if (selectedChip) c.classList.add("dsel");
    $("dnd").classList.toggle("dpick", !!selectedChip);
    e.stopPropagation();
    return;
  }
  const b = e.target.closest && e.target.closest("#dnd [data-b]");
  if (b && selectedChip) { const l = selectedChip; selectedChip = null; place(l, b.dataset.b); }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && selectedChip) {
    selectedChip = null;
    document.querySelectorAll("#dnd .dch.dsel").forEach((x) => x.classList.remove("dsel"));
    $("dnd")?.classList.remove("dpick");
    return;
  }
  const c = e.target.closest && e.target.closest("#dnd .dch");
  if (c && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); c.click(); }
});
document.addEventListener("dragstart", (e) => {
  const c = e.target.closest && e.target.closest("#dnd .dch");
  if (c) { e.dataTransfer.setData("text/plain", c.dataset.l); e.dataTransfer.effectAllowed = "move"; }
});
document.addEventListener("dragover", (e) => {
  const b = e.target.closest && e.target.closest("#dnd [data-b]");
  if (b) { e.preventDefault(); b.classList.add("dov"); }
});
document.addEventListener("dragleave", (e) => {
  const b = e.target.closest && e.target.closest("#dnd [data-b]");
  if (b) b.classList.remove("dov");
});
document.addEventListener("drop", (e) => {
  const b = e.target.closest && e.target.closest("#dnd [data-b]");
  if (b) { e.preventDefault(); place(e.dataTransfer.getData("text/plain"), b.dataset.b); }
});

// --- Drawing it all -------------------------------------------------------------------

// Senast hämtad for the chosen Kommuner, or the latest for the whole country.
function drawFetched() {
  const chosen = [F.base, F.compare].filter((m) => m >= 0);
  const dates = S.last_fetched || [];
  $("last-fetched").textContent = chosen.length
    ? chosen.map((m) => `${S.municipalities[m]}: ${dates[m] ? "hämtad " + dates[m] : "aldrig hämtad"}`).join(" · ")
    : dates.some(Boolean) ? `Senast hämtad ${dates.filter(Boolean).sort().pop()}` : "";
}

// ?kommun=<name>&jamfor=<name>: names, not indices, so old links survive new Kommuner.
function writeAddress() {
  const q = new URLSearchParams(location.search);
  [["kommun", F.base], ["jamfor", F.compare]].forEach(([key, m]) => (m >= 0 ? q.set(key, S.municipalities[m]) : q.delete(key)));
  const search = q.toString();
  history.replaceState(null, "", location.pathname + (search ? "?" + search : "") + location.hash);
}

function draw() {
  writeAddress();
  document.querySelector(".fb .pm").classList.toggle("on", F.compare >= 0);
  drawFetched();
  drawTopics();
  drawFeasibility();
  drawScatter();
  drawOutcomes();
  drawVocabulary();
}

function start(stats) {
  S = stats;
  P = S.proposals.map(([m, a, c, t, u, r, o]) => ({ m, a, c, t, u, r, o }));
  const options = S.municipalities.map((name, i) => `<option value="${i}">${esc(name)}</option>`).join("");
  $("base").innerHTML = `<option value="-1">Hela landet</option>${options}`;
  $("compare").innerHTML = `<option value="-1">Ingen</option>${options}`;
  const q = new URLSearchParams(location.search);
  F.base = S.municipalities.indexOf(q.get("kommun"));
  F.compare = S.municipalities.indexOf(q.get("jamfor"));
  $("base").value = F.base;
  $("compare").value = F.compare;
  $("base").onchange = (e) => { F.base = +e.target.value; draw(); };
  $("compare").onchange = (e) => { F.compare = +e.target.value; draw(); };
  $("n-proposals").textContent = P.length >= 1000 ? `drygt ${num(Math.floor(P.length / 100) * 100)}` : num(P.length);
  $("n-municipalities").textContent = `${S.municipalities.length} kommuner`;
  shuffleQuiz();
  drawQuiz();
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

// The reading-progress bar along the filter bar.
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
