// Shared by every page, loaded before the page's own script: the footer, the
// "Saknas din kommun?" dialog, and the states a Förslag can be in.

"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const NO_LABEL = "(ingen etikett)";
// An Etikett we have not read yet (fetch/build_stats.py). Kept apart from the
// unclear ones: it is new, not unclear.
const UNREAD = "Ej tolkad än";

// The states a Förslag can be in, named as in stats.json's readings. The same
// words are used in the vocabulary, both games, every chart and labels.html.
const UNKNOWN = "Går inte att avgöra", STOPPED_NAME = "Stoppat";
const DECIDED = ["Beviljat", "Beviljat delvis", "Avslag"];
const STOPS = ["Stoppat: för få röster", "Stoppat: avvisat", "Stoppat: fel kanal"];
const CLEAR = new Set([...DECIDED, "Under beredning", ...STOPS]);
const STATE_COLOUR = { "Röstning": "var(--c-voting)", "Under beredning": "var(--c-pending)", "Stoppat: för få röster": "var(--c-stopped)", "Stoppat: avvisat": "var(--c-stopped)", "Stoppat: fel kanal": "var(--c-stopped)", "Beviljat": "var(--c-granted)", "Beviljat delvis": "var(--c-partial)", "Avslag": "var(--c-rejected)", [STOPPED_NAME]: "var(--c-stopped)", [UNKNOWN]: "var(--c-neutral)", [UNREAD]: "var(--grey-4)" };
// What each state means, shown under its name in the vocabulary and the games.
const MEANING = { "Röstning": "Ute för omröstning bland invånarna.", "Stoppat: för få röster": "Nådde inte röstgränsen.", "Stoppat: avvisat": "Bröt mot reglerna eller liknande.", "Stoppat: fel kanal": "Frågan hör hemma någon annanstans.", "Under beredning": "Nådde röstgränsen och utreds, inget beslut än.", "Beviljat": "Genomförs.", "Beviljat delvis": "Genomförs delvis.", "Avslag": "Genomförs inte.", [UNKNOWN]: "Etiketten säger inte vilket." };

// The six groups the label funnel and labels.html sort readings into.
const BIN_NAMES = [...DECIDED, "Under beredning", STOPPED_NAME, UNKNOWN];
const BIN_COLOURS = BIN_NAMES.map((n) => STATE_COLOUR[n]);
const bin = (reading) => { const i = BIN_NAMES.indexOf(reading); return i >= 0 ? i : /^Stoppat/.test(reading) ? 4 : 5; };

// A state as a tag: its name beside a thin bar in its colour, as in the vocabulary.
const stag = (name, note = "") => `<span class="ocard otag" style="--c:${STATE_COLOUR[name]}"><b>${name}</b>${note ? `<span>${note}</span>` : ""}</span>`;


// The footer and the "Saknas din kommun?" dialog, the same on every page.
const MAIL = "mittmedborgarforslag@gmail.com";
{
  const foot = $("foot");
  if (foot) foot.innerHTML = `<nav class="fown" aria-label="Våra sidor"><a href="metod.html">Så gjorde vi</a><a href="labels.html">Alla etiketter och hur vi tolkat dem</a><a href="https://huggingface.co/datasets/harrietkallberg/e-forslag">Hugging Face</a><a href="mailto:${MAIL}">Kontakt</a><button type="button" class="flink" data-miss aria-haspopup="dialog">Saknas din kommun?</button></nav><nav class="fmore" aria-label="Läs mer"><a href="https://www.vinnova.se/e/impact-innovation-sustaingov-utlysningar/impact-innovation-sustaingov-2026-04229/">Vinnovas utlysning SustainGov</a><a href="https://www.mucf.se/sites/default/files/2016/03/medborgarforslag-fran-unga.pdf">MUCF: Medborgarförslag från unga (pdf)</a><a href="https://www.xn--e-frslag-p4a.se/">e-förslag.se</a></nav>`;
  // The form: in the dialog on every page, and also inline under the first
  // Kommun picker on the start page (statistics.js puts the panel there).
  const formHtml = (p) => `<div class="pmp"><p>Då har den ingen e-förslagstjänst, eller en vars data vi inte kunde hämta. Skriv din kommun så öppnas ett färdigt mejl till kommunen, med en kopia till oss.</p><label for="${p}-k">Din kommun</label><span class="pmr"><span class="pmi"><input id="${p}-k" type="text" autocomplete="off" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="${p}-sug" placeholder="Till exempel Ystad"><ul id="${p}-sug" class="pmsug" role="listbox" hidden></ul></span><a id="${p}-send" class="btn" href="mailto:${MAIL}">Skicka mejl</a></span><p id="${p}-on" class="pmon" hidden></p><small id="${p}-public" hidden>Mejlet blir en allmän handling hos kommunen, så ditt namn och din adress kan lämnas ut till den som frågar.</small><small>Eller mejla oss själv: <span class="addr2">${MAIL}</span></small></div>`;
  document.body.insertAdjacentHTML("beforeend", `<dialog id="miss-dialog" class="pmd" aria-labelledby="miss-title"><form method="dialog" class="pmx"><button type="submit" aria-label="Stäng">×</button></form><h3 id="miss-title">Saknas din kommun?</h3>${formHtml("miss")}</dialog>`);
  // Every Kommun's contact address, which fetch/build_stats.py writes beside the
  // page from data/kommun-kontakt.json: [name, email, on the page]. Read when
  // a form is first opened.
  let contacts = [];
  const forms = [];
  const mailto = (to, subject, body, cc) => `mailto:${to}?${cc ? `cc=${cc}&` : ""}subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  const update = (p) => {
    const input = $(p + "-k"), send = $(p + "-send"), on = $(p + "-on"), note = $(p + "-public");
    if (!input) return;
    const typed = input.value.trim(), key = typed.toLowerCase().replace(/ (kommun|stad)$/, "");
    // Without the contact list, the Kommuner already on the page still count as "finns redan med".
    const shown = typeof S !== "undefined" && S && S.municipalities ? S.municipalities.find((name) => name.toLowerCase() === key) : null;
    const hit = contacts.find(([name]) => name.toLowerCase() === key) || (shown ? [shown, "", true] : null);
    const k = hit ? hit[0] : typed;
    on.hidden = !(hit && hit[2]);
    send.hidden = !on.hidden;
    if (hit && hit[2]) on.innerHTML = `${esc(k)} finns redan med. <a class="lnk" href="./?kommun=${encodeURIComponent(k)}">Visa ${esc(k)} →</a>`;
    note.hidden = !(hit && hit[1] && !hit[2]);
    if (hit && hit[1]) {
      // To the Kommun, with a copy to us.
      const page = new URL("./", location.href).href;
      send.textContent = `Mejla ${k}`;
      send.href = mailto(hit[1], `${k} saknas i en undersökning om e-förslag`, `Hej!\n\nJag hittade en undersökning om e-förslag i svenska kommuner, och ${k} finns inte med: ${page}\n\nUndersökningen föreslår ett gemensamt sätt att beskriva vad som händer med e-förslagen. Kan ni skicka det här vidare till den som ansvarar för e-förslag?\n\nVänliga hälsningar\n`, MAIL);
    } else {
      // No address known: to us.
      send.textContent = "Skicka mejl";
      send.href = mailto(MAIL, k ? `Saknas: ${k}` : "Saknas min kommun", `Hej!\n\n${k || "Min kommun"} saknas på sidan om e-förslag. Kan ni ta med den?\n\n`);
    }
  };
  let loaded = false;
  const loadContacts = () => {
    if (loaded) return;
    loaded = true;
    fetch("kontakt.json").then((r) => (r.ok ? r.json() : [])).catch(() => []).then((list) => {
      contacts = list;
      forms.forEach(update);
    });
  };
  // Suggestions come from kontakt.json; this list of all 290 Kommuner (SCB's names) is only a fallback for when that file is missing.
  const KOMMUNER = "Botkyrka,Danderyd,Ekerö,Haninge,Huddinge,Järfälla,Lidingö,Nacka,Norrtälje,Nykvarn,Nynäshamn,Salem,Sigtuna,Sollentuna,Solna,Stockholm,Sundbyberg,Södertälje,Tyresö,Täby,Upplands Väsby,Upplands-Bro,Vallentuna,Vaxholm,Värmdö,Österåker,Enköping,Heby,Håbo,Knivsta,Tierp,Uppsala,Älvkarleby,Östhammar,Eskilstuna,Flen,Gnesta,Katrineholm,Nyköping,Oxelösund,Strängnäs,Trosa,Vingåker,Boxholm,Finspång,Kinda,Linköping,Mjölby,Motala,Norrköping,Söderköping,Vadstena,Valdemarsvik,Ydre,Åtvidaberg,Ödeshög,Aneby,Eksjö,Gislaved,Gnosjö,Habo,Jönköping,Mullsjö,Nässjö,Sävsjö,Tranås,Vaggeryd,Vetlanda,Värnamo,Alvesta,Lessebo,Ljungby,Markaryd,Tingsryd,Uppvidinge,Växjö,Älmhult,Borgholm,Emmaboda,Hultsfred,Högsby,Kalmar,Mönsterås,Mörbylånga,Nybro,Oskarshamn,Torsås,Vimmerby,Västervik,Gotland,Karlshamn,Karlskrona,Olofström,Ronneby,Sölvesborg,Bjuv,Bromölla,Burlöv,Båstad,Eslöv,Helsingborg,Hässleholm,Höganäs,Hörby,Höör,Klippan,Kristianstad,Kävlinge,Landskrona,Lomma,Lund,Malmö,Osby,Perstorp,Simrishamn,Sjöbo,Skurup,Staffanstorp,Svalöv,Svedala,Tomelilla,Trelleborg,Vellinge,Ystad,Åstorp,Ängelholm,Örkelljunga,Östra Göinge,Falkenberg,Halmstad,Hylte,Kungsbacka,Laholm,Varberg,Ale,Alingsås,Bengtsfors,Bollebygd,Borås,Dals-Ed,Essunga,Falköping,Färgelanda,Grästorp,Gullspång,Göteborg,Götene,Herrljunga,Hjo,Härryda,Karlsborg,Kungälv,Lerum,Lidköping,Lilla Edet,Lysekil,Mariestad,Mark,Mellerud,Munkedal,Mölndal,Orust,Partille,Skara,Skövde,Sotenäs,Stenungsund,Strömstad,Svenljunga,Tanum,Tibro,Tidaholm,Tjörn,Tranemo,Trollhättan,Töreboda,Uddevalla,Ulricehamn,Vara,Vårgårda,Vänersborg,Åmål,Öckerö,Arvika,Eda,Filipstad,Forshaga,Grums,Hagfors,Hammarö,Karlstad,Kil,Kristinehamn,Munkfors,Storfors,Sunne,Säffle,Torsby,Årjäng,Askersund,Degerfors,Hallsberg,Hällefors,Karlskoga,Kumla,Laxå,Lekeberg,Lindesberg,Ljusnarsberg,Nora,Örebro,Arboga,Fagersta,Hallstahammar,Kungsör,Köping,Norberg,Sala,Skinnskatteberg,Surahammar,Västerås,Avesta,Borlänge,Falun,Gagnef,Hedemora,Leksand,Ludvika,Malung-Sälen,Mora,Orsa,Rättvik,Smedjebacken,Säter,Vansbro,Älvdalen,Bollnäs,Gävle,Hofors,Hudiksvall,Ljusdal,Nordanstig,Ockelbo,Ovanåker,Sandviken,Söderhamn,Härnösand,Kramfors,Sollefteå,Sundsvall,Timrå,Ånge,Örnsköldsvik,Berg,Bräcke,Härjedalen,Krokom,Ragunda,Strömsund,Åre,Östersund,Bjurholm,Dorotea,Lycksele,Malå,Nordmaling,Norsjö,Robertsfors,Skellefteå,Sorsele,Storuman,Umeå,Vilhelmina,Vindeln,Vännäs,Åsele,Arjeplog,Arvidsjaur,Boden,Gällivare,Haparanda,Jokkmokk,Kalix,Kiruna,Luleå,Pajala,Piteå,Älvsbyn,Överkalix,Övertorneå".split(",");
  const norm = (x) => x.toLowerCase().replace(/ (kommun|stad)$/, "");
  const suggest = (p) => {
    const input = $(p + "-k"), ul = $(p + "-sug"), q = norm(input.value.trim());
    const all = [...new Set(contacts.length ? contacts.map(([name]) => name) : KOMMUNER)].sort((a, b) => a.localeCompare(b, "sv"));
    const hits = !q || all.some((k) => norm(k) === q) ? [] : [...all.filter((k) => norm(k).startsWith(q)), ...all.filter((k) => !norm(k).startsWith(q) && norm(k).includes(q))].slice(0, 6);
    ul.innerHTML = hits.map((k, i) => `<li role="option" id="${p}-o${i}" data-k="${esc(k)}">${esc(k)}</li>`).join("");
    ul.hidden = !hits.length;
    input.setAttribute("aria-expanded", String(!!hits.length));
    input.removeAttribute("aria-activedescendant");
  };
  const choose = (p, k) => { const input = $(p + "-k"); input.value = k; $(p + "-sug").hidden = true; input.setAttribute("aria-expanded", "false"); update(p); input.focus(); };
  const wire = (p) => {
    forms.push(p);
    const input = $(p + "-k"), ul = $(p + "-sug");
    input.addEventListener("input", () => { update(p); suggest(p); });
    input.addEventListener("keydown", (e) => {
      const opts = [...ul.children];
      if (ul.hidden || !opts.length) return;
      let i = opts.findIndex((o) => o.classList.contains("on"));
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        i = e.key === "ArrowDown" ? (i + 1) % opts.length : (i <= 0 ? opts.length : i) - 1;
        opts.forEach((o, j) => o.classList.toggle("on", j === i));
        input.setAttribute("aria-activedescendant", opts[i].id);
      } else if (e.key === "Enter" && i >= 0) { e.preventDefault(); choose(p, opts[i].dataset.k); }
      else if (e.key === "Escape") { e.preventDefault(); ul.hidden = true; input.setAttribute("aria-expanded", "false"); }
    });
    ul.addEventListener("mousedown", (e) => { const li = e.target.closest("li"); if (li) { e.preventDefault(); choose(p, li.dataset.k); } });
    input.addEventListener("blur", () => { ul.hidden = true; input.setAttribute("aria-expanded", "false"); });
    update(p);
  };
  wire("miss");
  // An inline copy of the form, for the start page: missInline(p) gives its HTML,
  // and missWire(p) makes it work once it is on the page.
  window.missInline = formHtml;
  window.missWire = (p) => { wire(p); loadContacts(); };
  const dialog = $("miss-dialog");
  dialog.addEventListener("toggle", () => { if (dialog.open) loadContacts(); });
  document.addEventListener("click", (e) => { if (e.target.closest && e.target.closest("[data-miss]")) { dialog.showModal(); $("miss-k").focus(); loadContacts(); } });
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
}

// "← Tillbaka" on the subpages returns to where the reader was on the start page, when they came
// straight from it. The entry they landed on is marked; a link within the page, or arriving from
// the other subpage, leaves no mark, and then the link opens the start page instead.
{
  const back = $("back");
  try {
    const from = document.referrer ? new URL(document.referrer) : null, home = new URL(back ? back.href : "./", location.href);
    const fromStart = from && from.origin === location.origin && (from.pathname === home.pathname || from.pathname === home.pathname + "index.html");
    if (back && fromStart && !(history.state && history.state.fromStart)) history.replaceState({ ...history.state, fromStart: true }, "");
  } catch (_) { /* no mark: the link opens the start page */ }
  if (back) back.addEventListener("click", (e) => {
    if (history.state && history.state.fromStart) { e.preventDefault(); history.back(); }
  });
}
