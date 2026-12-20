# Vad händer med e-förslagen?

A public page that collects e-förslag from Swedish kommuner, shows statistics on them, and makes them searchable. It is also a tool for exploring the material, such as the many ways kommuner label what happened to a förslag.

## Language

Each term's _Code_ line is its one English name in code, file and column names (PCR-0002). Values and anything shown stay Swedish.

**Förslag**:
A citizen proposal as published on a Kommun's e-förslag system, copied here for statistics and search. Voting and submitting stay on the Kommun's own system.
_Avoid_: Proposal (in Swedish-facing text), e-förslag (for one item)
_Code_: `proposal`

**Kommun**:
A Swedish municipality listed in `data/kommuner.json`, whose Förslag are fetched every night.
_Avoid_: Ansluten kommun, staged kommun (no such states here)
_Code_: `municipality`

**Etikett**:
The text a Kommun puts on a Förslag after voting, shown verbatim. Not always a decision: some Etiketter only name the archive the Förslag sits in ("Tidigare inlämnade förslag", "Arkiverade e-förslag").
_Avoid_: Status (the old system's), Förlopp, Utfall (our readings of it, below); Beslut; raw decision
_Code_: `label`

**Tillstånd**:
Where a Förslag actually is in the process, one of eight: röstning; stoppad for för få röster, avvisat or fel kanal; beredning; beslut ja, delvis or nej. Every Förslag is in exactly one, whether or not its Etikett says which. On the page a Tillstånd is called a läge ("Varje ruta är ett läge"), and one that ends the Förslag a slutläge.
_Avoid_: Steg, fas; grupp (the earlier one-column grouping it replaced); läge for anything but a Tillstånd
_Code_: `state`

**Möjliga Tillstånd**:
The Tillstånd a Förslag's Etikett leaves open, read by this project, not stated by the Kommun. "Avslag" leaves one; "Vidare" leaves beredning and every beslut; an archive name leaves all after the vote. The votes then narrow it, trusting the Kommun's Tröskel: with votes above zero but below the Tröskel, a Förslag that may have stopped for too few votes did; at or above it, it did not. Where the votes and the Etikett disagree, the Etikett stands. Not knowing is a larger set, never a value of its own, so every count over them is a range: at least those that are surely in, at most those that may be.
_Avoid_: Kategori, grupp; "okänd" as a Tillstånd
_Code_: `possible_states` (`label_states` before the votes narrow them)

**Aktiv** / **Arkiverad**:
The Kommun's list a Förslag is on: aktiv while open for votes, arkiverad after. Göteborg's third list, Förslag under behandling, counts as arkiverad. The Kommun's lists, not our reading; written as the list's name, never confused with the Etikett "Arkiverat" some Kommuner use.
_Avoid_: Öppen, avslutad (avslutad is also an Etikett); röstning pågår (the old Status)
_Code_: `feed`, with the values `aktiv` and `arkiverad`

**Förlopp**:
Whether a Förslag is still under way, read off its Möjliga Tillstånd: pågår (röstning or beredning), klart (stopped or decided), or okänt when they disagree. Never empty: an aktiv Förslag is pågår. Aktiv or Arkiverad then tells röstning from beredning. Our reading, not the Kommun's word.
_Avoid_: Läge (the page's word for a Tillstånd); Status (the old system's national set), under beredning, avslutad (both also Etiketter); reading Förlopp pågår as the old Status "Röstning pågår"
_Code_: `stage`

**Utfall**:
What was decided, read off the Möjliga Tillstånd: ja, delvis, nej, beslutat men okänt utfall, ej beslutat, or okänt (not even whether there was a decision). Our reading, not the Kommun's word; not the old system's Utfall set.
_Avoid_: Beslut; merging ej beslutat with okänt
_Code_: `outcome`

**Skäl**:
Why a Förslag stopped without a decision: för få röster (below the Tröskel), avvisat (stopped by the rules before the vote, such as outside the Kommun's Rådighet), or fel kanal (handed to the förvaltning as a fråga, synpunkt or felanmälan instead). Only for a Förslag surely stopped.
_Avoid_: calling avvisat or fel kanal a nej (no one decided against the idea)
_Code_: `reason`

**Tröskel**:
The number of votes a Förslag must reach for the Kommun to take it further. Belongs to the Kommun, not to a Förslag. Either verifierad (checked by hand against the Kommun's own rules) or uppskattad (estimated from the Kommun's past Förslag).
_Avoid_: voting_threshold (storage label); presenting an uppskattad Tröskel as verifierad
_Code_: `threshold` (`threshold_kind` for verifierad or uppskattad)

**Senast hämtad**:
The date a Kommun's Förslag were last fetched successfully. Shown per Kommun; a Kommun whose fetch fails keeps its older date and data.
_Avoid_: updated_at, senast uppdaterad (a Förslag can be unchanged though fetched)
_Code_: `last_fetched`

**Ej längre listad**:
A Förslag the Kommun's feeds no longer list. It is kept, with the date it was last seen.
_Avoid_: Borttagen, raderad (the Kommun may still have it; it just stopped listing it)
_Code_: `no_longer_listed`

**Genomförbarhet**:
Our judgement of how realistic a Förslag is to carry out, graded on three axes: kostnad, tid and Rådighet. Made by this project, not by the Kommun.
_Avoid_: Bedömning (on its own), feasibility (in Swedish-facing text); presenting it as the Kommun's view
_Code_: `feasibility`

**Rådighet**:
Whether the Kommun has the power to decide and carry out what a Förslag asks: inom (alone), delvis (only together with another body), or utanför (it belongs to the state, the region or a company).
_Avoid_: Ansvar (a Kommun can have Rådighet over something it isn't obliged to do)
_Code_: `authority`

**Gäller**:
The broad area a Förslag concerns, one of the fixed labels in `data/galler.json`, such as "Trafik och kommunikationer". Set by this project, not by the Kommun.
_Avoid_: Kategori, topic; Ämne (the old system's field)
_Code_: `area`

**Nyckelord**:
One to three specific things a Förslag is about, below its Gäller, such as skolmat, rondell or hastighetsbegränsning. Written in lowercase singular base form, and merged so one thing has one word. Set by this project.
_Avoid_: Ämne, tagg, kategori
_Code_: `keywords` (one is a `keyword`)

**Kortbeskrivning**:
Our 8–40 word description of what a Förslag asks the Kommun to do. Göteborg's Förslag have none: the text Göteborg publishes is already its own sammanfattning.
_Avoid_: Sammanfattning, summary (Göteborg's word for its own published text)
_Code_: `short_description`

## Relationships

- A **Kommun** has many **Förslag** and at most one **Tröskel**
- A **Förslag** is in exactly one **Tillstånd**; its **Etikett** leaves one or more **Möjliga Tillstånd** open
- A **Förslag** has at most one **Etikett**; many Förslag across Kommuner can share the same Etikett text without meaning the same thing
- A **Kommun** has exactly one **Senast hämtad** date, once first fetched
- A **Förslag** that is **Ej längre listad** keeps its last known **Etikett** and vote count
- A **Förslag** has at most one **Genomförbarhet**, and a **Genomförbarhet** has exactly one **Rådighet**
- A **Förslag** has at most one **Gäller**, one to three **Nyckelord** once graded, and at most one **Kortbeskrivning** (none in Göteborg)

## Example dialogue

> **Dev:** "Ånge says 'Utreds ej, för få röster' and Falun says 'Arkiverat'. Can I count both as rejected?"
> **Domain expert:** "No. Show each **Etikett** as the **Kommun** wrote it. 'Arkiverat' only says where the **Förslag** went, not what was decided."
> **Dev:** "And a **Förslag** that was in yesterday's feed but not today's?"
> **Domain expert:** "It's **Ej längre listad** from today. Keep it and show when it was last seen."
> **Dev:** "'Sänk hastigheten på väg 611 genom byn' got 900 votes. Is that outside the Kommun's **Rådighet**?"
> **Domain expert:** "No, **delvis**. The road is the state's, but the Kommun can ask for the change. **Utanför** is for things it can't act on at all, like vaccinations."

## Flagged ambiguities

- "sammanfattning" could mean Göteborg's published text or ours. Resolved: Göteborg's is its sammanfattning, the Förslag's own text; ours is the **Kortbeskrivning**.
- "beslut" was used for every Etikett, including archive names that state no decision. Resolved: the verbatim text is the **Etikett**; "beslut" is not a term here.
- "nej" covered a decision against, too few votes, and a Förslag sent to the wrong channel; "utreds" covered both "being investigated" and "passed on, never updated". Resolved: a Förslag has one **Tillstånd**, its Etikett leaves a set of **Möjliga Tillstånd** open, and **Förlopp**, **Utfall** and **Skäl** are read off that set. The Kommun's own list, **Aktiv** or **Arkiverad**, is kept apart from these, in words that clash with no Etikett.
- "läge" was the name of our pågår/klart/okänt reading, while the page says läge for a Tillstånd ("Varje ruta är ett läge", "slutlägen"). Resolved: on the page läge is a **Tillstånd**; the pågår/klart/okänt reading is **Förlopp** (code unchanged, `stage`).
