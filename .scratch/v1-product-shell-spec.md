# Spec: V1 product shell — Hemkommun, Kommunsida, Hela Sverige

## Problem Statement

Citizens who want to engage with local politics through e-förslag / medborgarförslag face a high threshold: municipal sites bury voting and submission behind many steps, and there is no good national place to discover ideas. Mitt Förslag already aggregates Förslag from Anslutna kommuner, but the current webapp still centers an old logged-in / likes / swipe flow and an outdated municipality page. Visitors cannot reliably set a Hemkommun, land on a clear Kommunsida, browse the country without changing home, or deep-link into the Kommun's own system to vote or leave a proposal.

## Solution

Rebuild the visitor-facing shell around discovery and routing — not voting hosted on Mitt Förslag.

- **Startsida** explains the product and, on first visit, sets **Hemkommun** via search or map, then opens the **Kommunsida**.
- If Hemkommun is already set, `/` goes straight to the Kommunsida.
- **Kommunsida** is only for the visitor's Hemkommun: list Förslag (default **Aktiva**, optional **Avslutade**), Rösta via **Röstlänk**, leave/omföreslå via **Lämnalänk**. Non-Ansluten Hemkommun gets a guide + engage link and records **Efterfrågan**.
- **Hela Sverige** is national browse / inspiration; it never writes Hemkommun. **Omföreslå** ("glo och sno") is one flow: copy title+text, confirm which Hemkommun will open, open that Kommun's Lämnalänk (correct Hemkommun via switcher if wrong).
- Strip legacy accounts, likes, user-uploaded proposals, and swipe-as-primary UX from the product surface.
- Attach **Röstlänk** on each Förslag at aggregation time (UI stays provider-blind); store **Lämnalänk** on each Kommun. Göteborg and other odd providers get aggregation rules later without UI special cases.

Domain language: see root `CONTEXT.md`.

## User Stories

1. As a first-time visitor, I want to search for my Kommun on the Startsida, so that I can set Hemkommun and reach my Kommunsida in one step.
2. As a first-time visitor, I want to click an Ansluten kommun on the Startsida map, so that I set Hemkommun the same way as search.
3. As a returning visitor, I want `/` to open my Kommunsida when Hemkommun is set, so that I get back to voting quickly.
4. As a visitor who picked the wrong Hemkommun, I want to change it via the switcher/search, so that my home and CTAs stay correct.
5. As a visitor browsing Hela Sverige, I want browsing not to change my Hemkommun, so that curiosity does not silently move my home.
6. As a resident of an Ansluten Hemkommun, I want to see Aktiva förslag by default on the Kommunsida, so that I can vote on what is open now.
7. As a resident, I want to optionally include Avslutade förslag, so that I can Omföreslå old ideas.
8. As a resident viewing an Aktivt förslag, I want a Rösta action that opens the Röstlänk (readable matter page, not a login wrapper), so that I stay in control and sign in on the Kommun's site.
9. As a resident (or national browser), I want one Omföreslå action that copies title and text, confirms briefly, shows which Hemkommun will open, and opens that Hemkommun's Lämnalänk, so that I can submit on the Kommun's system without friction.
10. As a visitor about to Omföreslå, I want to see and correct Hemkommun (e.g. via the top switcher) before continuing, so that I do not open the wrong Kommun's leave-proposal flow.
11. As a visitor whose Hemkommun is not Ansluten, I want the Kommunsida to explain how that Kommun handles e-förslag and link out to engage, so that I am not stuck on an empty fake list.
12. As a visitor who sets a non-Ansluten Hemkommun, I want that interest recorded as Efterfrågan (distinct anonymous client token), so that Mitt Förslag can tell kommuner how many people looked for them.
13. As a visitor, I want the map to only make Anslutna kommuner clickable, so that the map reflects what is live to browse as Förslag lists.
14. As a visitor, I want search to include all kommuner (including non-Anslutna) as Hemkommun, so that I can still declare home and signal demand.
15. As a national browser on Hela Sverige, I want to inspect Förslag from Anslutna kommuner (including detail inline/on that surface), so that I can get inspired without opening other Kommunsidor.
16. As a national browser, I want Omföreslå on Hela Sverige to use the same copy→Lämnalänk flow as on Kommunsida, so that I learn one pattern.
17. As a visitor on Kommunsida, I want a clear "Lämna ett förslag hos kommunen" path via Lämnalänk, so that I can submit new ideas on the Kommun's system.
18. As a visitor, I want Status shown in normalized form across kommuner, so that I understand where a Förslag sits in the process without raw municipal jargon.
19. As a visitor, I do not want to create an account or like proposals in v1, so that the product stays a lightweight discovery layer.
20. As a product operator, I want legacy Account / Mina / Upload / likes removed from the UI and nav, so that the app matches the no-login product.
21. As a product operator, I want Röstlänk written at aggregation for the standard show-URL pattern, so that the UI never encodes provider rules.
22. As a product operator, I want Lämnalänk stored on the Kommun (overview/start e-tjänst entry), so that Omföreslå and leave-proposal CTAs have a stable target.
23. As a product operator, I want Göteborg (and similar) to be handled later at aggregation with a shared portal Röstlänk if needed, without changing the UI contract.
24. As a visitor with Hemkommun unset who tries Omföreslå on Hela Sverige, I want to be prompted to set Hemkommun first, so that Lämnalänk has a target.
25. As a visitor, I want design fidelity for Startsida and Kommunsida guided by the existing handoffs, adjusted for Hemkommun-only Kommunsida and Hela Sverige as the national doorway (not per-kommun pages for every kommun).
26. As a developer, I want the proposals API to be able to return Avslutade as well as Aktiva (filterable), so that Kommunsida and Hela Sverige can honor the default-active rule.
27. As a developer, I want municipalities API to expose Ansluten plus Lämnalänk (and any public fields needed for CTAs), so that the client is not scraping private feed URLs.
28. As a visitor sorting on Kommunsida, I want sensible sorts (e.g. most voted, newest, closing soon) for Aktiva, so that I can find what matters.
29. As a visitor, I want trending / national inspiration on Startsida (when shown) to deep-link into Hela Sverige or Förslag detail without setting Hemkommun unless I explicitly choose a Kommun as home.
30. As a maintainer, I want vocabulary in code and tickets to match CONTEXT.md (Förslag, Hemkommun, Kommunsida, Hela Sverige, Röstlänk, Lämnalänk, Omföreslå, Ansluten, Efterfrågan, Status, Ämne deferred), so that agents and humans stay aligned.

## Implementation Decisions

- **Product boundary**: Mitt Förslag owns aggregation and presentation; Kommun owns vote and submit. No logged-in users in v1; drafts/accounts deferred but architecture should not paint into a corner.
- **Hemkommun**: Single client-persisted preference (evolve today's selected-municipality localStorage into Hemkommun semantics). Written only by Startsida search/map and the switcher — never by Hela Sverige or by opening arbitrary kommun routes.
- **Routing**: Kommunsida is the Hemkommun page (not a forest of `/kommun/:any`). Hela Sverige is the national surface. Returning visitors with Hemkommun set: `/` → Kommunsida.
- **Strip from product surface**: Account, Mina, Upload, likes, swipe-as-primary municipality UX, user-proposal APIs from the visitor app. DB cleanup of liked/user_proposals tables may follow but is not required to ship the shell if UI/nav/API exposure is gone.
- **Förslag list rules**: Default `voting_active` / Aktiva; client or API flag to include Avslutade. Current API hard-filters Aktiva only — extend it.
- **Röstlänk**: Persist on each Förslag at sync/aggregation. Standard case: readable matter/show URL derived from kommun base + matter id. UI only opens the field. Do not link login wrappers. Missing Röstlänk → softer CTA, not a broken URL.
- **Lämnalänk**: Persist on each Kommun (e.g. e-tjänst overview entry). Distinct from scrape activedata/archived URLs. Used by Omföreslå and leave-proposal CTA.
- **Göteborg / odd providers**: No UI branches. Aggregation may set a shared portal URL as Röstlänk; full Göteborg polish can trail standard kommuner.
- **Efterfrågan**: On setting Hemkommun to a non-Ansluten kommun, upsert interest keyed by anonymous client token + kommun so counts are distinct tokens, not raw set-events. Reuse or introduce a stable anonymous id (today's local user-id pattern is a candidate token store, without login product).
- **Non-Ansluten Kommunsida**: Guide + link out; v1 may be minimal copy; rich per-kommun editorial can improve later.
- **Ämne**: Out of v1. Kommunsida "category" filters in the design handoff that mean topics are deferred; Status remains the process axis (existing standardized_decision / progress_num).
- **Omföreslå UX**: One primary CTA; copy title+text; brief confirmation; show Hemkommun name; open Lämnalänk; switcher available to fix home.
- **API modules**: Extend existing proposals and municipalities HTTP routers and the frontend API client — single FE↔BE seam. Aggregation/normalize path attaches Röstlänk; municipality setup/migration supplies Lämnalänk.
- **Design references**: Startsida and Kommunsida handoffs under `_design_extract/` are visual/interaction guides; navigation model follows CONTEXT (Hemkommun-only Kommunsida, Hela Sverige for other kommuner) where it diverges from "every kommun has a page."
- **Map**: Clickable only for Ansluten; search lists all.

## Testing Decisions

- **Good tests**: Assert external behavior only (HTTP responses, stored link fields after sync with fixtures, navigation/Hemkommun rules in thin browser tests). Do not assert provider-specific UI branches or internal scrape parsing details beyond the aggregation contract.
- **Primary seam — HTTP API**: Proposals filter Aktiva vs include Avslutade; each Förslag can expose Röstlänk; municipalities expose Ansluten + Lämnalänk; Efterfrågan endpoint (or equivalent) counts distinct tokens.
- **Secondary seam — aggregation**: Given fixture raw matter + kommun base, sync/normalize yields the expected Röstlänk for the standard show-URL case.
- **Thin app-shell tests (sparingly)**: `/` redirects when Hemkommun set; Hela Sverige does not write Hemkommun; Omföreslå copies and targets Hemkommun Lämnalänk with Hemkommun identified in UI.
- **Prior art**: None in-repo (no vitest/jest/playwright yet). Introduce a runner at the API seam first; add browser tests only where API cannot express the behavior.
- **Avoid**: Live hits to municipal provider sites in CI; prefer fixtures.

## Out of Scope

- User accounts, drafts authored on Mitt Förslag, likes, swipe decks as primary UX
- Ämne / topic categorization and topic filter checkboxes
- Rich editorial "how this kommun runs e-förslag" content beyond a minimal non-Ansluten guide
- Perfect Röstlänk coverage for every odd provider (including full Göteborg UX) in the first slice
- Replacing municipal voting or submission systems
- Building separate Kommunsidor for every kommun
- Notifications / email when a kommun becomes Ansluten
- Native apps
- Formal ADR filing (recommended follow-up for Röstlänk-at-aggregation) unless done alongside implementation

## Further Notes

- Glossary of record: root `CONTEXT.md` (written during `/grill-with-docs`).
- Approximate coverage today: ~51 Anslutna of ~290 kommuner; empty/Efterfrågan path matters.
- Design zips/handoffs: homepage + kommunsida under `_design_extract/`; treat navigation decisions in this spec as authoritative over handoff assumptions that every kommun has a full page.
- Suggested follow-up after this spec: `/to-tickets` to split into tracer-bullet issues with blocking edges; optional ADR for persisting Röstlänk/Lämnalänk at source vs computing in the UI.
