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
  if (foot) foot.innerHTML = `<a href="metod.html">Så gjorde vi</a><a href="labels.html">Alla etiketter och hur vi tolkat dem</a><a href="mailto:${MAIL}">Kontakt</a><button type="button" class="flink" data-miss aria-haspopup="dialog">Saknas din kommun?</button>`;
  document.body.insertAdjacentHTML("beforeend", `<dialog id="miss-dialog" class="pmd" aria-labelledby="miss-title"><form method="dialog" class="pmx"><button type="submit" aria-label="Stäng">×</button></form><h3 id="miss-title">Saknas din kommun?</h3><div class="pmp"><p>Då har den ingen e-förslagstjänst, eller en vars data vi inte kunde hämta. Välj din kommun så öppnas ett färdigt mejl till kommunen, med en kopia till oss.</p><label for="miss-k">Din kommun</label><input id="miss-k" type="text" list="miss-list" autocomplete="off" placeholder="Till exempel Ystad"><datalist id="miss-list"></datalist><p id="miss-on" class="pmon" hidden></p><a id="miss-send" class="btn" href="mailto:${MAIL}">Skicka mejl</a><small id="miss-public" hidden>Mejlet blir en allmän handling hos kommunen, så ditt namn och din adress kan lämnas ut till den som frågar.</small><small>Eller mejla oss själv: <span class="addr2">${MAIL}</span></small></div></dialog>`);
  // Every Kommun's contact address, which fetch/build_stats.py writes beside the
  // page from data/kommun-kontakt.json: [name, email, on the page]. Read when
  // the dialog first opens.
  const input = $("miss-k"), send = $("miss-send"), on = $("miss-on"), note = $("miss-public"), dialog = $("miss-dialog");
  let contacts = [];
  const loadContacts = () => fetch("kontakt.json").then((r) => (r.ok ? r.json() : [])).catch(() => []).then((list) => {
    contacts = list;
    $("miss-list").innerHTML = list.map(([name]) => `<option value="${esc(name)}">`).join("");
    update();
  });
  const mailto = (to, subject, body, cc) => `mailto:${to}?${cc ? `cc=${cc}&` : ""}subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  const update = () => {
    const typed = input.value.trim(), key = typed.toLowerCase().replace(/ (kommun|stad)$/, "");
    const hit = contacts.find(([name]) => name.toLowerCase() === key);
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
      // No address known: to us, as before.
      send.textContent = "Skicka mejl";
      send.href = mailto(MAIL, k ? `Saknas: ${k}` : "Saknas min kommun", `Hej!\n\n${k || "Min kommun"} saknas på sidan om e-förslag. Kan ni ta med den?\n\n`);
    }
  };
  input.addEventListener("input", update);
  update();
  let loaded = false;
  dialog.addEventListener("toggle", () => { if (dialog.open && !loaded) { loaded = true; loadContacts(); } });
  document.addEventListener("click", (e) => { if (e.target.closest && e.target.closest("#miss-open, [data-miss]")) { dialog.showModal(); input.focus(); if (!loaded) { loaded = true; loadContacts(); } } });
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
}
