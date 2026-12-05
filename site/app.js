// Lists every Kommun from kommuner.json, which the build step writes beside
// this page (fetch/build_site.py, ADR-0007).

const tbody = document.querySelector("#kommuner tbody");

function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  return td;
}

function showMessage(text) {
  const row = document.createElement("tr");
  const td = cell(text, "meddelande");
  td.colSpan = 3;
  row.append(td);
  tbody.replaceChildren(row);
}

async function showKommuner() {
  const response = await fetch("kommuner.json");
  if (!response.ok) throw new Error(`kommuner.json: ${response.status}`);
  const kommuner = await response.json();
  kommuner.sort((a, b) => a.name.localeCompare(b.name, "sv"));

  const rows = kommuner.map((kommun) => {
    const row = document.createElement("tr");
    row.append(
      cell(kommun.name),
      cell(kommun.forslag.toLocaleString("sv-SE"), "tal"),
      kommun.senast_hamtad
        ? cell(kommun.senast_hamtad)
        : cell("aldrig hämtad", "aldrig"),
    );
    return row;
  });
  tbody.replaceChildren(...rows);
}

showKommuner().catch((error) => {
  console.error(error);
  showMessage("Kunde inte läsa in kommunerna.");
});
