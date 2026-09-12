# Mitt Förslag

A national discovery layer that aggregates and standardizes citizen proposals from Swedish municipalities' e-förslag systems, so more people can find and engage with local politics. Voting and submitting proposals happen on the municipality's own system; Mitt Förslag points there.

## Language

**Förslag**:
A citizen proposal mirrored from a municipality's e-förslag system for discovery on Mitt Förslag. Mitt Förslag does not host the act of voting or submitting; those stay with the municipality.
_Avoid_: User proposal, draft (not product concepts yet)

**Aktivt förslag**:
A Förslag currently open for voting on the Kommun's system. Exactly those whose Status is Röstning pågår. Kommunsida and filters default to these.
_Avoid_: Open, live (as product terms); any Status other than Röstning pågår as Aktivt

**Avslutat förslag**:
A Förslag that is no longer open for voting on the Kommun's system. Visitor lists show these when the filter includes Avslutade — useful to Omföreslå on one's Hemkommun — except Förslag whose Status is Avvisat utan publicering or Ej längre listad, which are omitted from all visitor surfaces.
_Avoid_: Inactive, old (as the sole product term); listing abandoned or unpublished-rejected Förslag as Avslutade the visitor can see

**Status**:
Where a Förslag sits in the municipal process. A closed national set of six values (below). What the Kommun decided is a separate axis, Utfall. Each Kommun's raw labels map onto this set, and can be remapped; the set itself does not vary by Kommun and is extended only by a product decision, never from ops.
_Avoid_: Kategori, category (for process position); treating a Kommun's raw label as Status; per-kommun Status vocabularies; Genomförs, Genomförs ej as Status (they are Utfall); Inkommen, Under beredning, Avvisad, Avslag, Beslutad, Genomfört, Utreds ej, För få röster (as product Status)

**Röstning pågår**:
Open for voting on the Kommun's system. Exactly Aktivt förslag.
_Avoid_: Inkommen (old label)

**Utredning pågår**:
The Kommun is investigating after voting closed. Avslutat on Mitt Förslag.
_Avoid_: Under beredning (old label)

**Beslut fattat**:
A municipal decision exists. What was decided, when the Kommun says so, is the Förslag's Utfall; a raw label that only says the matter is closed (Arkiverat, Besvarad) gives Beslut fattat with no Utfall.
_Avoid_: Beslutad (old label); inferring an Utfall the Kommun did not state

**Utreds ej, för få röster**:
The Kommun will not investigate, typically because too few people voted. Shown to visitors.
_Avoid_: Utreds ej and För få röster as two Status values

**Avvisat utan publicering**:
Rejected without being published on the Kommun's system. Omitted from all visitor surfaces, including the public proposals API.
_Avoid_: showing it as Avslutat the visitor can see

**Ej längre listad**:
The Kommun stopped listing the Förslag without a formal archive outcome. Omitted from all visitor surfaces, including the public proposals API.
_Avoid_: visitor badge; listing it as Avslutat for Omföreslå

**Utfall**:
What the Kommun decided about a Förslag. A closed national set of four values (below). Optional, and only alongside Status Beslut fattat. A Kommun's raw label maps onto a Status and, when the label states the decision, an Utfall. Visitors see one label per Förslag: its Utfall when known, otherwise its Status. The set does not vary by Kommun and is extended only by a product decision, never from ops.
_Avoid_: Beslut (as the name of this axis; it collides with Beslut fattat); Resultat; an Utfall without Status Beslut fattat; per-kommun Utfall vocabularies

**Genomförs**:
The Kommun has decided to implement the Förslag in full.
_Avoid_: Genomfört, Bifall, Godkänd (as product Utfall)

**Genomförs delvis**:
The Kommun has decided to implement part of the Förslag.
_Avoid_: collapsing it into Genomförs

**Tas med i framtida planering**:
The Kommun will not implement the Förslag now but carries it into future planning or budget work.
_Avoid_: collapsing it into Genomförs or Genomförs ej

**Genomförs ej**:
The Kommun has decided not to implement the Förslag.
_Avoid_: Avslag, Avvisad (as product Utfall)

**Ämne**:
What a Förslag is about (trafik, skola, park, …). Mitt Förslag owns the field and vocabulary. A Kommun-supplied topic label (e.g. Göteborg's Gäller / `concerns`) may be copied into Ämne when present; otherwise Mitt Förslag may assign one. The national vocabulary is seeded from Göteborg's small fixed label set and may grow when Göteborg introduces a new label. Optional — a Förslag can have none. Övrigt/Annat is never an Ämne: a Förslag labelled or classified as Övrigt/Annat has no Ämne. Separate axis from Status. Shown on proposal cards (Kommunsida, Hela Sverige, and Startsida trending) and Förslagsdetalj when present (design mocks may label this “kategori”; the product term is Ämne). Filter-by-Ämne is not a product surface yet.
_Avoid_: Kategori, category, topic (as the product term); treating Ämne as required; reading `concerns` in the product as if it were Ämne; letting arbitrary non-Göteborg source strings expand the national vocabulary; conflating Ämne with Status; showing Övrigt/Annat as an Ämne

**Ämnesannotering**:
An operator's own judgement of which Ämne a Förslag belongs to, made blind: from its title and opening text alone, without seeing the Kommun, any Kommun-supplied topic label, or the Förslag's current Ämne. Uses the Ämne vocabulary, where Övrigt/Annat means it fits nowhere, and may be marked unsure or carry a note. It is the reference for judging Ämne quality, both Mitt Förslag's assigned Ämne and Göteborg's own labels. It never sets a Förslag's Ämne and is never shown to visitors.
_Avoid_: facit, ground truth (as the product term); treating a Kommun-supplied label as an Ämnesannotering; showing annotations on visitor surfaces

**Förslagstypsannotering**:
An operator's own judgement of which Förslagstyp a Förslag is, made blind: from its title and opening text alone, without seeing the Kommun, any raw label, its Status or Utfall, or any other annotation of it. Uses the four Förslagstyp values, and may be marked unsure or carry a note. It is the reference for later analysis of how common each Förslagstyp is. It never sets anything on the Förslag and is never shown to visitors.
_Avoid_: facit, ground truth (as the product term); treating a raw label that names a Förslagstyp as a Förslagstypsannotering; showing annotations on visitor surfaces

**Förslagstyp**:
What kind of submission a Förslag really is, whatever the Kommun's system called it: an E-förslag, a Synpunkt, a Felanmälan or a Fråga. Collected by an operator through Förslagstypsannotering, which is blind like Ämnesannotering. It has no visitor effect yet: whether a Synpunkt or Felanmälan should be hidden, badged or filtered is a later product decision, made once annotation shows how common they are. Some Kommuner already state it in a raw label (e.g. "hanteras som en fråga, synpunkt eller felanmälan"). Such a label maps to a Status like any other, and that doesn't make it a Förslagstyp.
_Avoid_: Kategori; Ämne (a separate axis); hiding or badging Förslag by Förslagstyp before that decision

**Röstlänk**:
The best public URL Mitt Förslag can give for engaging with a specific Förslag on the Kommun's system. Usually the readable matter page; for odd providers such as Göteborg, the shared portal where their proposals live. Attached when data is aggregated; may remain on Avslutade förslag; the UI only opens it.
_Avoid_: Login URL; provider checks in the UI

**Lämnalänk**:
The Kommun's public e-tjänst entry to leave a new proposal on its own system. For Anslutna kommuner on the standard provider it shares host and service id with that Kommun's list feeds, on a leave-specific path — not the scrape feed URLs themselves. Used by Omföreslå and "Lämna ett förslag hos kommunen". Belongs to the Kommun; separate from Röstlänk.
_Avoid_: Login URL; scrape/list feed URL; provider checks in the UI

**Omföreslå**:
The shared engage-elsewhere flow shown as two steps so the visitor feels in control: (1) an explicit **Kopiera** of the Förslag's title and text, then (2) **Omföreslå i {Hemkommun}**, which opens that Kommun's Lämnalänk. Step 2 always copies again immediately before opening, so skipping Kopiera is still safe. The UI must show which Hemkommun will be opened so the visitor can correct it via the switcher before or instead of continuing. Used for Avslutade förslag at home and for Förslag from other kommuner on Hela Sverige ("glo och sno" is the friendly name for the same flow).
_Avoid_: Republish, repost; separate sno-flow vs omföreslå-flow; making Kopiera the only clipboard write (Omföreslå must re-copy); second step as "search another kommun" instead of opening Hemkommun's Lämnalänk

**Kommun**:
A Swedish municipality whose proposals Mitt Förslag can aggregate and present. The Kommun owns the official channels for leaving and voting on Förslag.
_Avoid_: City, council (as product terms)

**Hemkommun**:
The municipality the visitor declares as home. It is a soft preference (no login, no proof of residence), persisted client-side. First visit: set from the Startsida (search or map). Later changes: only via the switcher/search — never by browsing Hela Sverige. It drives the Kommunsida and which Förslag offer a direct vote link.
_Avoid_: Selected municipality, aktuell kommun, last-visited kommun

**Startsida**:
The entry surface that explains the product and, on first visit, collects Hemkommun via search or map (both write Hemkommun and open the Kommunsida). If Hemkommun is already set, arriving at `/` goes straight to the Kommunsida. The Startsida remains reachable later (e.g. logo, breadcrumb “Startsida”) without clearing Hemkommun — so return visitors can re-read the product story and still keep their home. Hela Sverige is the non-committing national browse. Wrong pick is fixed via the switcher.
_Avoid_: Browsing mode (on the Startsida); treating logo/breadcrumb as a Hemkommun reset

**Kommunsida**:
The page for the visitor's Hemkommun only. When the Hemkommun is Ansluten: list Förslag (default Aktivt; visitor can include Avslutade), with deep links to vote or submit on the Kommun's own system. When it is not Ansluten: a short guide explaining that Mitt Förslag does not mirror Förslag for that Kommun (website out-link deferred until kommun URLs are collected — see issue tracker). Other kommuner do not get their own Kommunsida.
_Avoid_: Per-municipality browse page for arbitrary kommuner

**Ansluten kommun**:
A Kommun whose Förslag Mitt Förslag currently aggregates and can list. The map only offers these as click targets; search can still choose any Kommun as Hemkommun.
_Avoid_: in_system (storage label)

**Efterfrågan**:
A signal that visitors want a non-Ansluten Kommun connected. Counted as distinct anonymous client tokens (not raw set-events) that have had that Kommun as Hemkommun while it was non-Ansluten — for outreach ("N people looked for you here"), not as verified citizens.
_Avoid_: User account, signup, waitlist (as names for this signal)

**Förslagsdetalj**:
The inline inspect surface for a selected Förslag on Kommunsida or Hela Sverige — not a separate page or popup. One shared content shell (title, summary/description, Status, votes); only the actions change by context (Rösta via Röstlänk, or Omföreslå). Closing returns to the same list or grid. Deep links may pre-select a Förslag (e.g. query on Hela Sverige) without inventing a detail route.
_Avoid_: Proposal detail page; modal/popup as the default inspect; per-surface one-off detail layouts with different content structure; a progress bar as a second encoding of Status

**Hela Sverige**:
The national exploration surface for Förslag across Anslutna kommuner. Inspiration and Omföreslå ("glo och sno") live here. Browsing here never changes Hemkommun.
_Avoid_: Other municipality pages, secondary kommunsida

**Tröskel**:
The number of votes a Förslag must reach on the Kommun's system for the Kommun to take it further. The Kommun owns the value; Mitt Förslag only estimates it from that Kommun's historical Förslag and asks an operator to confirm or override before it is trusted. Belongs to the Kommun, not to a Förslag. A Kommun may have changed its Tröskel over time, so a weak estimate usually means the history spans more than one value — not that the estimate is wrong.
_Avoid_: voting_threshold (storage label); treating an estimate as confirmed; per-Förslag thresholds; presenting a Tröskel Mitt Förslag inferred as if the Kommun stated it

**Staged kommun**:
A Kommun whose feed URLs are saved and whose Förslag have been mirrored, but which an operator has not yet confirmed as Ansluten. Its Förslag are in Mitt Förslag but reach no visitor surface. Staging is a working state, not a resting one: it is shown to operators with its age, and expires if never confirmed.
_Avoid_: Ansluten (until confirmed); treating staged Förslag as visitor-visible; leaving staging invisible on ops surfaces
