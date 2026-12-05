// PROTOTYPE (#126), throwaway. First-pass judgements by an LLM (Claude) from the
// TITLE ONLY, for a human to check. Numbers are indexes into window.F.
//
// BILLIG: Förslag that got 80-100 % of the Tröskel and look cheap to carry out
// (small one-off cost or a rule change: a bench, lighting, a sign, a crossing,
// a parking rule). Not judged: everything else in that band.
window.BILLIG = [167, 245, 518, 541, 568, 802, 846, 856, 933, 1129, 1465, 1619, 2947, 3631, 3739, 3769, 3770, 3838, 3892, 3897, 3980, 4102, 4357, 4518, 4605, 4692, 4968, 5087, 5295, 6021, 6034, 6258, 6328, 6499, 6558, 6666, 6775, 6792, 6858, 7019, 7140, 7913, 7995, 8057, 8103];

// RADIGHET: Förslag with at least 5x the Tröskel where the Kommun cannot decide
// alone. "utanför": it is another body's matter (state, region, a company).
// "delvis": the Kommun can act only together with one (a state road, the region's
// public transport, a seller). Every other Förslag in that set was judged "inom".
window.RADIGHET = {
  17: ["utanför", "Pantamera drivs av ett privat bolag"],
  1661: ["utanför", "Vaccination är regionens ansvar"],
  3584: ["utanför", "SMS-livräddning är regionens ansvar"],
  3796: ["utanför", "Kärnkraft beslutas av staten och bolag"],
  6539: ["utanför", "En tankstation drivs av ett privat bolag"],
  708: ["delvis", "Väg 611 är en statlig väg"],
  888: ["delvis", "Väg 850 är en statlig väg"],
  6372: ["delvis", "Väg 160 är en statlig väg"],
  8038: ["delvis", "Väg 810 är en statlig väg"],
  736: ["delvis", "Troligen längs statlig väg"],
  1303: ["delvis", "Flygtrafik drivs av bolag"],
  5373: ["delvis", "Kollektivtrafiken är regionens"],
  1419: ["delvis", "Kollektivtrafiken är regionens"],
  7191: ["delvis", "Kollektivtrafiken är regionens"],
  6462: ["delvis", "Kollektivtrafiken är regionens"],
  1402: ["delvis", "Skärgårdstrafik ofta regionens"],
  6703: ["delvis", "Fyrverkerier regleras mest i lag"],
  4877: ["delvis", "Fyrverkerier regleras mest i lag"],
  1543: ["delvis", "Kommunen kan bara säga nej till enskilda verk"],
  4082: ["delvis", "Kräver stöd i lag"],
  7222: ["delvis", "Tolktjänst är regionens ansvar"],
  4878: ["delvis", "Kräver en säljare"],
  7972: ["delvis", "Kräver en säljare"],
  7181: ["delvis", "Beror på vem som äger husen"],
  1395: ["delvis", "Laddboxar i bostadsrätter styrs av föreningen"],
};
