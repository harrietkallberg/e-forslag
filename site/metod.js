// Så gjorde vi: only the date the numbers were built comes from stats.json,
// which fetch/build_stats.py writes beside this page (ADR-0007).

"use strict";

fetch("stats.json")
  .then((response) => (response.ok ? response.json() : null))
  .then((stats) => {
    if (stats && stats.built_on) document.getElementById("built-on").textContent = stats.built_on;
  })
  .catch(() => {});
