## Parent

Part of #18 (Spec: V1 product shell — Hemkommun, Kommunsida, Hela Sverige)

## What to build

Visitors can set Hemkommun from the Startsida (search or map), land on a Kommunsida that lists Aktiva förslag for that home, change Hemkommun only via the switcher, and return to `/` straight into Kommunsida when Hemkommun is already set. Map clicks only work for Anslutna kommuner; search can choose any Kommun.

## Acceptance criteria

- [ ] First visit: Startsida search or Ansluten map click sets Hemkommun and opens Kommunsida
- [ ] Returning visit: `/` opens Kommunsida when Hemkommun is set
- [ ] Hemkommun changes only via switcher/search — not by browsing other surfaces as last-visited
- [ ] Kommunsida lists Aktiva förslag with normalized Status for an Ansluten Hemkommun
- [ ] Map is clickable only for Anslutna; search includes all kommuner as Hemkommun candidates

## Blocked by

- #19 Strip legacy visitor surface (accounts, likes, upload)
