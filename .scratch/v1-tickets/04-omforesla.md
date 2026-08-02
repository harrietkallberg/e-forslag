## Parent

Part of #18 (Spec: V1 product shell — Hemkommun, Kommunsida, Hela Sverige)

## What to build

Kommuner expose a Lämnalänk; Kommunsida can include Avslutade förslag; visitors get "Lämna ett förslag" CTA and a single Omföreslå action that copies title and text, shows which Hemkommun will open, and opens that Hemkommun's Lämnalänk (correctable via switcher).

## Acceptance criteria

- [ ] Lämnalänk is stored on the Kommun and exposed via the municipalities API (not scrape feed URLs)
- [ ] Proposals API can return Avslutade as well as Aktiva (default remains Aktiva on Kommunsida)
- [ ] Kommunsida has leave-proposal CTA via Hemkommun Lämnalänk
- [ ] Omföreslå is one primary action: copy, brief confirm, show Hemkommun name, open Lämnalänk
- [ ] Visitor can fix wrong Hemkommun via switcher before or instead of continuing

## Blocked by

- Hemkommun + Kommunsida listing Aktiva förslag
