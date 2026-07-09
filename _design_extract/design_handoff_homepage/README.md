# Handoff: Mitt Förslag — Startsida (hero + trending + så funkar det)

## Overview
Startsida (homepage) for "Mitt Förslag", a national aggregator of Swedish citizen proposals (medborgarförslag/e-förslag) from ~100 municipalities. This page's job: explain the product in one glance, let people find their municipality, show trending proposals nationally, and explain the "hitta → läs → rösta (eller glo och sno)" flow.

## About the Design Files
The files in this bundle (`Startsida.dc.html`, `data.js`) are **design references** — an HTML/React-flavored prototype built in a proprietary component format for reviewing look and behavior. They are NOT production code to copy-paste. Recreate this design in your actual codebase's stack (React, Vue, Svelte, etc.) using its existing component/styling conventions. `Startsida.dc.html` is plain-enough HTML+inline-styles that you can read it directly in a browser or editor to see the exact markup and values — treat it as a high-fidelity visual/behavioral spec, not a dependency.

## Fidelity
**High-fidelity.** Colors, type sizes, spacing, and copy below are final for this screen. Recreate pixel-close using your own component library / CSS approach.

## Screens / Views
Two viewport variants of the same homepage, sharing structure:
- **Desktop** (`#3a` in the file, card width 1180px design width)
- **Mobile** (`#6a` in the file, 390px design width)

### 1. Header
- Logo "Mitt Förslag", bold, 20px (desktop) / 18px (mobile), color `#F7EFE9` on plum background.
- Desktop only: right-aligned nav — search pill ("⌕ Sök din kommun…"), "Utforska", "Kategorier", "Om projektet" links, 14px, ~85% opacity.
- Mobile: just a small "Utforska" pill button, top right.

### 2. Hero
- Background: linear-gradient `#6B1235` → `#7A1640` (dark wine/plum), full-bleed.
- Headline, two lines, centered within its own column (matches the width of the subtitle paragraph below it, NOT the full hero column):
  - Line 1: "Hitta och rösta på" (plain text)
  - Line 2: an animated rotating word + "förslag" — see Interactions below. Rotating words: `mitt, ditt, grannens, kompisens, mormors, farfars, dotterns, sonens, farsans, morsans` (family/community angle — anyone's proposal, not just yours).
  - Desktop: 38px/58px line-height, bold 700, max-width 480px, centered.
  - Mobile: 27px/32px line-height, bold 800, centered, no max-width constraint needed (fits in 390px column).
- Subtitle (desktop only): "Vi samlar medborgarförslag från ca 100 svenska kommuner på ett ställe — sök upp din kommun och se vad som är på gång, tvärs kommungränser." 16px, ~88% opacity, max-width 480px.
- Search input (visual only, not wired): white/cream pill, "⌕ Sök din kommun, t.ex. Göteborg…" placeholder, 14–16px.
- Sweden map image (`assets/sverige-karta.png`) placed beside (desktop, 230px wide) or below (mobile, full width) the headline — a static illustration showing municipalities with active proposals highlighted in orange on the plum map. **Needs a real data-driven map eventually** — this is a static reference image for now.

### 3. Trending ("Trendar just nu")
- Section heading "Trendar just nu" / subheading "Mest röstade förslag nationellt", 20px/13.5px (desktop), 15px/12.5px (mobile).
- Horizontally auto-scrolling marquee/carousel of proposal cards (continuous, right-to-left, looping, pauses on hover on desktop). See Interactions.
- Card: white bg, 1px border `#EAE0E4` (desktop) / `#EEE0E6` (mobile), 14px radius, 18px padding (desktop) / 14–15px (mobile). Contains:
  - Municipality pill (11px bold, plum text `#3B1530` on `#F3E7EE` bg, pill radius 20px)
  - Category label (11px, gray `#8a7d84`)
  - Title (15–15.5px, 600 weight, `#241019`)
  - Status row: colored 7px dot + status label (12px, 600) + "{votes} röster" (12px, gray)
- Below the carousel: a full-width text CTA "Utforska alla förslag i Sverige →" — plum text `#6B1235`, bold, underlined (2px `#F3E7EE` border-bottom), centered, no background fill (kept deliberately light/subtle so it doesn't compete visually with the "3" step below).

### 4. "Så funkar det" (How it works)
Three steps (desktop: horizontal row with number circles + text; mobile: same but each ~stacked/narrower):
1. **Hitta förslag** — circle bg `#F3E7EE`, number color `#3B1530`. Text: "Hitta förslag i din kommun eller nationellt" (mobile) / "Sök din kommun eller bläddra nationellt" (desktop).
2. **Läs förslaget** — same colors. Text: "Se status, kategori och antal röster" (desktop) / "Läs och förstå förslaget" (mobile).
3. **Rösta — eller glo och sno** — circle bg `#FBE4CE`, number color `#9A4A0F` (warm orange-brown, distinct from steps 1–2). This step covers BOTH outcomes branching from step 2, since they depend on whether the visitor lives in that municipality:
   - Text: "Bor du här? Rösta direkt. Annars: glo och sno idén." — i.e., if you live in the municipality, vote directly on their site; if not, take ("glo och sno" = playfully "peek and pinch") the idea back to propose in your own municipality. This directly supports the product's cross-municipality inspiration goal.

### 5. Stats banner (closing section, desktop only in current mocks — recommend adding to mobile too)
- Plum (`#6B1235`) rounded banner, 3 stat columns, centered text:
  - Number (36px, 800 weight, orange `#F2A65A`) + label (13.5px, ~85% opacity) beneath.
  - Labels: "anslutna kommuner", "förslag samlade", "registrerade röster".
  - **These are LIVE aggregate counts** computed from the dataset (municipality count, total proposal count, sum of votes) — not hardcoded copy. See Data below.

## Interactions & Behavior

### Rotating headline word ("rullgardin"/rolling effect)
- A two-phase state machine avoids width-jump and animation-reset bugs:
  - Every ~1.7s: enter "sliding" phase → the visible word slides up (`translateY(-lineHeight)`) over 600ms (`cubic-bezier(.65,0,.35,1)`) to reveal the next word underneath it in a vertically-stacked 2-word window.
  - After the transition completes (~650ms), swap to "idle" phase: advance the word index, reset `translateY` to 0 with `transition: none` (instant, no visible jump — the word that was sliding-in is now rendered at position 0).
  - The word box has a **fixed width** (210px desktop / 168px mobile) sized to fit the longest word ("kompisens") — this prevents "förslag" from jumping position when a longer word appears. The word itself is **right-aligned** inside that fixed box, so any leftover slack shows as leading whitespace before the word (not as a gap between the word and "förslag").
  - Only 2 words are ever mounted at once (current + next) — NOT all 10 stacked — otherwise the box shrink-to-fits to the widest of all 10 words even when a short word is showing, creating a large dead gap.

### Trending marquee
- Continuous horizontal auto-scroll, `translateX(0)` → `translateX(-50%)`, linear, infinite, ~70s desktop / ~52s mobile (slow, ambient — not attention-grabbing).
- The proposal list is **duplicated end-to-end** (`list.concat(list)`) so the loop is seamless at the `-50%` mark.
- Desktop: pauses on hover (`animation-play-state: paused`).
- Both edges of the marquee are masked with a `mask-image: linear-gradient(90deg, transparent, #000 36px, #000 calc(100% - 36px), transparent)` so cards fade in/out at the container edges instead of hard-clipping.

### Stats banner numbers
- Computed at load time from the dataset: `municipalityCount = Object.keys(municipalities).length`, `proposalCount = proposals.length`, `totalVotes = sum of all proposals' votes`. In production these should come from a live backend aggregate query, refreshed periodically (data updates via background scraping per the product brief — the UI should tolerate slightly-stale numbers without looking broken, e.g. no "0" flash before data loads).

### Search input
- Visual only in this prototype — not wired to real autocomplete/geolocation. Needs: municipality name autocomplete, ideally geolocation-assisted, and persistence of "last selected municipality" (no login, so use localStorage/cookie) per the product brief.

### CTA links
- "Utforska alla förslag i Sverige" (below trending) and the nav "Utforska" link both point to the not-yet-built `/utforska` national browse page.
- Search box / municipality pill should route to `/kommun/[kommun-namn]`.

## State Management
- `wordIndex` (int) — current rotating word index.
- `phase` ('idle' | 'sliding') — drives the rotate animation state machine described above.
- `trending` (array) — top-N proposals by vote count, currently client-computed from the bundled sample dataset; in production this should be a backend query (e.g. "top 8 by votes, updated hourly").
- Aggregate stats (municipality/proposal/vote counts) — computed once from the dataset at load.

## Design Tokens

**Colors**
- Plum (primary): `#6B1235` (base), `#7A1640` (gradient end), `#3B1530` (darker text variant used for category pill text on white cards), `#241019` (near-black body text on light bg), `#F7EFE9` (cream text-on-plum)
- Plum tints: `#F3E7EE` (light pill bg), `#EAE0E4` / `#EEE0E6` (card borders)
- Orange (accent): `#F2A65A` (rotating word color, stat numbers), `#FBE4CE` (step-3 circle bg / CTA text-link underline), `#9A4A0F` (step-3 icon/text color)
- Status dot colors: blue `#2563EB`, amber `#D97706`, green `#16A34A`, red `#DC2626`, gray `#9CA3AF`
- Neutral grays on light bg: `#7a6d74` (secondary text), `#8a7d84` (tertiary/meta text)

**Typography**
- Font stack: `-apple-system, BlinkMacSystemFont, "Helvetica Neue", Helvetica, Arial, sans-serif` (system grotesk, no custom font loaded)
- Headline: 38px/700 (desktop), 27px/800 (mobile)
- Section heading: 20px/700 (desktop), 15px/700 (mobile)
- Body/subtitle: 16px (desktop), 13–14.5px (mobile)
- Meta/label text: 11–13px

**Radius**
- Cards: 14px
- Buttons/pills: 12px (rect), 20–24px (pill)
- Stat banner: 16px

**Spacing**
- Desktop section padding: 36–56px horizontal, 20–56px vertical
- Mobile section padding: 18px horizontal, 8–26px vertical
- Card gaps: 16px (desktop trending grid), 10px (mobile steps)

## Assets
- `assets/sverige-karta.png` — static Sweden map illustration, plum background with municipalities-with-active-proposals highlighted in orange. User-provided reference image. **Should eventually be replaced with a data-driven map** (e.g. SVG choropleth) reflecting live municipality participation, per the product brief's "map of Sweden with active municipalities marked" requirement.

## Files
- `Startsida.dc.html` — full markup + logic (template + a small state-machine class) for both desktop and mobile variants. Search for `id="3a"` (desktop) and `id="6a"` (mobile) to find each variant's markup.
- `data.js` — sample dataset (10 municipalities, 24 proposals) used to drive the trending list and stats banner. Replace with real API calls in production; the shape (`proposals[]` with `municipality_safe_name`, `title`, `summary`, `votes`, `progress_num`, `standardized_decision`, etc., plus a `normalizeStatus()` helper mapping raw per-municipality decision text onto a standardized 4-stage scale) shows the intended status-normalization logic described in the product brief — municipalities describe their process differently, so this normalizes to: 1 = avvisad/ej publicerad, 2 = inkommen/röstning pågår, 3 = under beredning, 4 = avgjord (with sub-branching by `standardized_decision` text into positive/negative/neutral outcome for the status dot color).
