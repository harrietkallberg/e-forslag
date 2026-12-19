// Every Etikett the Kommuner use, verbatim, with our reading of it. Reads
// stats.json, which fetch/build_stats.py writes beside this page (ADR-0007,
// ADR-0013). #k<n> in the address picks the Kommun with that index.
// The state names and their tags come from shared.js.

function show(S) {
  const select = $("k");
  select.innerHTML = '<option value="-1">Alla kommuner</option>' + S.municipalities.map((m, i) => `<option value="${i}">${esc(m)}</option>`).join("");
  const fromHash = () => {
    const m = /^#k(\d+)$/.exec(location.hash);
    select.value = m && S.municipalities[+m[1]] ? m[1] : "-1";
  };
  // Förslag with no etikett are shown, and counted, as one etikett called "Ingen etikett", as on the start page.
  const name = (i) => (S.labels[i][0] === NO_LABEL ? "Ingen etikett" : S.labels[i][0]);
  // A clear reading is its own state; anything else is shown as its group, with the reading beneath.
  const tag = (reading) => CLEAR.has(reading) || reading === UNREAD ? stag(reading) : stag(BIN_NAMES[bin(reading)], esc(reading));

  function draw() {
    const m = +select.value, q = $("q").value.toLowerCase();
    const counts = {}, users = {};
    Object.entries(S.label_counts.all).forEach(([mi, rows]) => rows.forEach(([i, n]) => {
      if (m >= 0 && +mi !== m) return;
      counts[i] = (counts[i] || 0) + n;
      (users[i] = users[i] || []).push(S.municipalities[mi]);
    }));
    const ids = Object.keys(counts).map(Number)
      .filter((i) => !q || name(i).toLowerCase().includes(q))
      .sort((a, b) => bin(S.labels[a][1]) - bin(S.labels[b][1]) || counts[b] - counts[a]);
    $("n").textContent = ids.length === 1 ? "1 etikett" : `${ids.length} etiketter`;
    $("t").innerHTML = `<table class="lt"><tr><th>Etikett</th><th>Vår tolkning</th><th class="cm">Kommentar</th>${m < 0 ? '<th class="cm">Kommuner</th>' : ""}<th class="nm">Förslag</th></tr>${ids.map((i) => {
      const [, reading, note] = S.labels[i];
      return `<tr><td><b>${esc(name(i))}</b></td><td>${tag(reading)}</td><td class="ln cm">${esc(note || "")}</td>${m < 0 ? `<td class="ln cm">${users[i].map(esc).join(", ")}</td>` : ""}<td class="nm">${counts[i].toLocaleString("sv-SE")}</td></tr>`;
    }).join("")}</table>`;
  }

  fromHash();
  select.onchange = () => { try { history.replaceState(history.state, "", select.value >= 0 ? "#k" + select.value : location.pathname); } catch (e) {} draw(); };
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
