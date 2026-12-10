// Every Etikett the Kommuner use, verbatim, with our reading of it. Reads
// stats.json, which fetch/build_stats.py writes beside this page (ADR-0007,
// ADR-0013). #k<n> in the address picks the Kommun with that index.

"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

const BIN_NAMES = ["Beviljat", "Avslag", "Under beredning", "Stoppat", "Okänt utfall"];
const BIN_COLOURS = ["var(--c-granted)", "var(--c-rejected)", "var(--c-pending)", "var(--c-stopped)", "var(--grey-1)"];
const bin = (reading) => /^Beviljat/.test(reading) ? 0 : reading === "Avslag" ? 1 : reading === "Under beredning" ? 2 : /^Stoppat/.test(reading) ? 3 : 4;

function show(S) {
  const select = $("k");
  select.innerHTML = '<option value="-1">Alla kommuner</option>' + S.municipalities.map((m, i) => `<option value="${i}">${esc(m)}</option>`).join("");
  const fromHash = () => {
    const m = /^#k(\d+)$/.exec(location.hash);
    select.value = m && S.municipalities[+m[1]] ? m[1] : "-1";
  };

  function draw() {
    const m = +select.value, q = $("q").value.toLowerCase();
    const counts = {}, users = {};
    Object.entries(S.label_counts.all).forEach(([mi, rows]) => rows.forEach(([i, n]) => {
      if (m >= 0 && +mi !== m) return;
      counts[i] = (counts[i] || 0) + n;
      (users[i] = users[i] || []).push(S.municipalities[mi]);
    }));
    const ids = Object.keys(counts).map(Number)
      .filter((i) => !q || S.labels[i][0].toLowerCase().includes(q))
      .sort((a, b) => bin(S.labels[a][1]) - bin(S.labels[b][1]) || counts[b] - counts[a]);
    $("n").textContent = `${ids.length} etiketter`;
    $("t").innerHTML = `<table class="lt"><tr><th>Etikett</th><th>Vår tolkning</th><th>Kommentar</th>${m < 0 ? "<th>Kommuner</th>" : ""}<th class="nm">Förslag</th></tr>${ids.map((i) => {
      const [label, reading, note] = S.labels[i], b = bin(reading);
      return `<tr><td><b>${esc(label)}</b></td><td><span class="rc" style="background:${BIN_COLOURS[b]}">${BIN_NAMES[b]}</span>${BIN_NAMES[b] !== reading ? `<div class="ln">${esc(reading)}</div>` : ""}</td><td class="ln">${esc(note || "")}</td>${m < 0 ? `<td class="ln">${users[i].map(esc).join(", ")}</td>` : ""}<td class="nm">${counts[i].toLocaleString("sv-SE")}</td></tr>`;
    }).join("")}</table>`;
  }

  fromHash();
  select.onchange = () => { history.replaceState(null, "", select.value >= 0 ? "#k" + select.value : location.pathname); draw(); };
  addEventListener("hashchange", () => { fromHash(); draw(); });
  $("q").oninput = draw;
  draw();
}

fetch("stats.json")
  .then((response) => {
    if (!response.ok) throw new Error(`stats.json: ${response.status}`);
    return response.json();
  })
  .then(show)
  .catch((error) => {
    console.error(error);
    $("t").innerHTML = '<p class="note">Etiketterna kunde inte läsas in. Försök igen om en stund.</p>';
  });
