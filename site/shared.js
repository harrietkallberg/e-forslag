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
  document.body.insertAdjacentHTML("beforeend", `<dialog id="miss-dialog" class="pmd" aria-labelledby="miss-title"><form method="dialog" class="pmx"><button type="submit" aria-label="Stäng">×</button></form><h3 id="miss-title">Saknas din kommun?</h3><div class="pmp"><p>Då har den ingen e-förslagstjänst, eller en vars data vi inte kunde hämta. Skriv vilken det är så försöker vi få med den.</p><label for="miss-k">Din kommun</label><input id="miss-k" type="text" autocomplete="address-level2" placeholder="Till exempel Ystad"><a id="miss-send" class="btn" href="mailto:${MAIL}">Skicka mejl</a><small>Eller mejla själv: <span class="addr2">${MAIL}</span></small></div></dialog>`);
  // An email to us with the Kommun the reader typed already filled in.
  const input = $("miss-k"), send = $("miss-send"), dialog = $("miss-dialog");
  const update = () => {
    const k = input.value.trim();
    const subject = k ? `Saknas: ${k}` : "Saknas min kommun";
    const body = `Hej!\n\n${k || "Min kommun"} saknas på sidan om e-förslag. Kan ni ta med den?\n\n`;
    send.href = `mailto:${MAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  };
  input.addEventListener("input", update);
  update();
  document.addEventListener("click", (e) => { if (e.target.closest && e.target.closest("#miss-open, [data-miss]")) { dialog.showModal(); input.focus(); } });
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
}
