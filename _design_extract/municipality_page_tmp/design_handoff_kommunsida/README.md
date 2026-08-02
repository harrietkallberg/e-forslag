# Handoff: Mitt Förslag — Kommunsida (desktop)

## Overview
Kommunsida (`/kommun/[kommun-namn]`) for "Mitt Förslag" — the page a user lands on after choosing a municipality. Job: list that kommun's active proposals, let the user filter/sort/inspect them inline, and always offer two clear next actions: vote on the kommun's own site, or (if the visitor lives elsewhere) copy the idea to bring to their own kommun.

## About the Design Files
`Kommunsida.dc.html` is a **design reference**, not production code — plain HTML + inline styles, viewable directly in a browser. `data.js` is the sample dataset used only to pick representative copy/values for the mock. Recreate this in your own stack/component library; treat the file as a high-fidelity visual + interaction spec.

## Fidelity
**High-fidelity.** Colors, spacing, type sizes and copy are final for this screen. Interactive states (dropdowns, selected-card border, detail panel) are shown as commented alternate markup blocks next to their default state — see inline `<!-- ... -->` comments in the file for exact "how it looks when open/selected" markup.

## Layout (desktop, 1180px design width)
1. **Header** — logo, kommun/Sverige switcher pill, "Om projektet", "Kontakt".
2. **Breadcrumb** — "Startsida / Norrköping".
3. **Kommun header** — round avatar (kommun initial as placeholder for a real vapen/ikon), editable title, "N aktiva förslag · uppdaterad för X timmar sedan" meta line, and a primary CTA "Lämna ett förslag hos kommunen →" (external link to the kommun's own submission form).
4. **Filter/sort bar** — two pill triggers, each opening a dropdown panel below.
5. **List + detail split** — proposal cards in a single column; clicking one narrows the list to 440px and opens a detail panel beside it.
6. **Fallback link** — "Hittar du inget intressant? Utforska förslag i hela Sverige istället!" at the bottom.

## Key Interactions

### Kommun/Sverige switcher (header)
A pill split into two equal segments, `Norrköping` (currently active kommun, plum fill) and `Hela Sverige` (national browse, transparent/muted). Clicking "Hela Sverige" swaps the active segment. Clicking the pencil icon on the active kommun segment (or clicking it again when Sverige is active) swaps that segment **in place** — same box size and position — into a small search input (⌕ icon + "Sök kommun…" placeholder, white text on the same plum fill) with an autocomplete dropdown appearing below the whole pill (max ~5 municipality matches, click to select and close). Clicking outside the pill closes the search and reverts to the pill state. The pill's overall width never changes between states.

### Kommun title edit
Same pattern as the switcher: the "Norrköping" H1 has a small pencil icon beside it; click opens a slightly larger search input + the same autocomplete dropdown in place of the title. This and the header switcher should stay in sync (both represent "change municipality") — consider driving them off one shared piece of state rather than two.

### Filter dropdown
Click "▤ Filter ▾" opens a checklist of categories (checkboxes on the left, label on the right). Categories the kommun has zero proposals in render greyed-out/disabled (not clickable). Multi-select. Click outside or the trigger again to close.

### Sort dropdown
Click "⇅ Sortera: {label} ▾" opens three options: Mest röstade (default), Nyast, Snart stängande. Selecting one closes the menu and updates the trigger label; the active option is bold + plum-colored in the list.

### Proposal card select → detail panel
Clicking a card: (1) gives it a plum border (`#3B1530`, others stay `#EAE0E4`), (2) shrinks the list column from `100%` to `440px` width (animated, `transition: width .3s ease`), (3) opens a detail panel to the right showing the full proposal — category tag, title, status + votes, progress bar, full description, primary vote CTA, and the "Bor du inte i {kommun}?" card. The detail panel is `position: sticky` so it stays visible while the list scrolls, with its own internal scroll (`max-height` + `overflow-y: auto`) if content is long. A ✕ in the top-right of the panel closes it (reverts list to full width).

### "Bor du inte i {kommun}?" card
Split into two visually distinct sections by a **border-top divider only** (not a background color change) inside a single warm-orange (`#FBE4CE`) rounded card:
- **Top half ("läs")**: heading + numbered 1–2–3 steps (copy title/text → find your kommun and click "Lämna förslag" → paste and submit), then an OBS disclaimer ("don't forget to read carefully and change kommun-specific details so the proposal is your own") — the OBS line sits at the END of this half, right before the divider.
- **Bottom half ("gör")**: the actual action — a "Kopiera titel & text" button (white bg, `#E0A868` border, plum-orange text `#9A4A0F`) that copies `"{title}\n\n{summary}"` to the clipboard and swaps its own label to "Kopierat till urklipp ✓" for ~2.5s, then a "Sök din kommun…" input below it (visual reference to the header switcher, not a separate live search in this component).

## Data / Status normalization
Cards and the detail panel use a **normalized 4-stage status scale** (not the raw per-kommun text) — see `data.js`'s `normalizeStatus()` pattern from the Startsida handoff: stage 1 = avvisad/ej publicerad, 2 = inkommen/röstning pågår, 3 = under beredning, 4 = avgjord, each mapped to a status dot/progress-bar color:
- Blue `#2563EB` = inkommen / röstning pågår
- Amber `#D97706` = under beredning / utredning pågår
- Green `#16A34A` = beslutad / genomförs
- Red `#DC2626` = avslagen / genomförs ej
- Gray `#9CA3AF` = avvisad / för få röster

Progress bar width = `stage / 4 * 100%`.

## Design Tokens
Same palette as the Startsida handoff — reuse those tokens:
- Plum: `#6B1235` / `rgb(112,12,57)` (primary), `#3B1530` (darker text/border variant), `#241019` (body text), `#F7EFE9` (cream on plum)
- Plum tints: `#F3E7EE` (category pill bg), `#EAE0E4` (borders)
- Orange/warm accent: `#FBE4CE` (card bg), `#9A4A0F` (icon/text), `#E0A868` (border), `#a17c58` (OBS text)
- Neutral text: `#7a6d74`, `#8a7d84`, `#5c4a52`
- Font stack: `-apple-system, BlinkMacSystemFont, "Helvetica Neue", Helvetica, Arial, sans-serif`
- Radius: cards 14px, pills 18–22px, detail panel 16px
- This screen's header/switcher exactly matches the Startsida's header component — build them as one shared component if your codebase supports it.

## Still to design (flagged, not in this handoff)
- Mobile layout for this page (filter/sort likely need to become a bottom sheet per the product brief).
- Empty state (kommun with 0 active proposals).
- Pagination/infinite-scroll behavior if a kommun has many more than ~9 proposals.

## Files
- `Kommunsida.dc.html` — full markup for the desktop kommunsida, default + selected-card + detail-panel states inline; commented alternate markup blocks show the switcher/dropdown "open" states in place next to their default/closed state.
- `data.js` — sample dataset (same file as the Startsida handoff) for reference only; shows the `status.stage`/`status.tone` shape used to derive progress % and dot color.
