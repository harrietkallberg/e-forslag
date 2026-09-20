# Handoff: riktningsändring i Mitt Förslag

Skriven 2026-09-16. För en ny agent som ska driva utvecklings- och avvecklingsarbetet i kodbasen efter ett riktningsbeslut.

## Vad som ändrats

Produkten går från **bläddra-först** till **söka-först**. Den primära ytan blir en sökning över alla förslag, tvärs kommuner, som visar utfall. Inte en rekommendationsmotor.

Bakgrund, fynd och siffror finns i projektdokumenten och ska inte upprepas här:

- `claude/lage-och-plan.md` — läget, besluten och planen (läs först)
- `claude/utforskande-analys-forslag-och-enkat.md` — dataanalysen
- `claude/forslagshjalpen-byggplan.md` — byggplanen för retrieval och klassificering

Beslut som redan är fattade i repot: `docs/adr/0001`–`0015`. Särskilt relevanta: `0002` (delisted_at), `0003`/`0014` (Ämne, 0014 pausad), `0010` (tröskel), `0015` (Status/Utfall som skilda axlar).

## Designprinciper som styr arbetet

1. **Sortera på likhet, aldrig på utfall.** Rankar man upp det som lyckats bygger man in snedvridning.
2. **Visa alltid precedensen, aldrig bara en siffra.** Hämtningen är produktetiken, inte en teknikdetalj.
3. **Varje svar ska sluta i en handling.** Annars är verktyget en avskräckningsmaskin.
4. **Modellen får organisera och peka, aldrig dra slutsatser.** Ingen genererad översikt ovanför träfflistan; den aggregerade raden beräknas.
5. **Aldrig "utred / utred ej".** Beslutsstöd visar fakta. Ett utlåtande närmar sig automatiserat beslutsfattande i offentlig förvaltning.

## Att bygga

### Backend

- **Sökning.** Char-n-gram är mätt bäst på det realistiska testet (0,61 recall@10 mot BM25:s 0,36). `pg_trgm` finns i Postgres — utvärdera det före extern modell. Naiv RRF-hybrid blev sämre än bästa enskilda metod; väg eller låt bli.
- **Evalueringsharness.** Guldmängderna finns i datan: 99 grupper med samma titel i olika kommuner, 106 dubbletter inom kommun. Bygg dem som fixtures och mät recall@k/MRR innan något annat retrieval-arbete.
- **Aggregatrad** ovanför träfflistan: antal liknande förslag, antal kommuner, hur många som nådde röstgränsen, hur många som har ett beslut, hur många som genomfördes. Beräknad, inte genererad.
- **Rådighetslager (senare).** `plats` extraheras redan per ADR 0014 → geokodning → NVDB väghållare (öppet API, avgiftsfritt). Täcker ~40 % av förslagen. Lantmäteriets geodata är avgiftsfri sedan feb 2025.

### Vokabulär

- **Status ner till fem.** `Ej längre listad` lyfts ur Status-mängden; `delisted_at` är redan fältet och `proposals_public` härleder redan värdet ur det (ADR 0002). Ändringen är att sluta behandla det som ett Status-värde. Kräver ny ADR + migration i `backend/migrations/neon/`.
- **`Beslut fattat` stannar.** Den bär 23 % av korpusen och är mätvärdet på datakvalitetsproblemet. Ta inte bort den.
- **Två trösklar på Ämne.** Hög tröskel för att visa chip (ADR 0014:s regel, oförändrad), låg tröskel för att expandera retrieval. Egen ADR.

### Frontend

Nuvarande rutter i `frontend/src/App.tsx`:

| Rutt | Sida | Åtgärd |
|---|---|---|
| `/`, `/startsida` | `Landing` | Byggs om till sökingång; tomma tillståndet blir insiktsytan |
| `/forslag/:municipality_safe_name` | `Proposals` | Blir en filtrerad vy av sökningen, inte en egen lista |
| `/utforska` | `Explore` | Utvärdera: absorberas av sökningen eller blir insiktsytan |
| `/pattern-test` | `PatternTest` | **Avvecklas** — utvecklingsartefakt |
| `/fancy-cat-ops/*` | `FancyCatOps` | Behålls, men skalas ned (se nedan) |

Komponenter som **bär ADR-beslut och ska behållas**: `ProposalCard`, `Forslagsdetalj`, `MunicipalityContext`, `HemkommunSwitcher`, `OmforeslaDialog`, `lib/api.ts`, `lib/omforesla.ts`. Särskilt Omföreslå — det är den enda funktionen som ger besökaren handlingsutrymme, och den beror på att avslutade förslag går att bläddra.

**Skrota inte komponentlagret.** Riktningsändringen gäller ingången, inte datamodellen.

## Att avveckla eller skala ned

- `/pattern-test` och `PatternTest.tsx`.
- **Annoteringsomfånget i FancyCatOps.** Förslagstyp behövde tusentals annoteringar som träningsdata. Efter riktningsändringen behövs bara en *andelsskattning*: ~250 blinda annoteringar ger ±5 procentenheter vid 95 % konfidens. Skala ned målet, behåll verktyget.
- **Routing-klassificerare för kanal.** Byggs inte. Kanalrekommendationen ska vila på kommunens riktlinjer och precedens, inte på en nationell fyrvärdig taxonomi.
- **Kontrollera om ADR 0003:s cosinus-prototyp fortfarande är aktiv i koden.** ADR 0014 ersätter den men är pausad, så den kan ligga kvar och sätta Ämne. Avgör om den ska frysas eller tas bort innan sökningen byggs.

## Kritiska beroenden

- **Göteborgs beskrivningar saknas helt** — 1 740 rader, 22,6 % av korpusen, bara titel. De söker sämre än resten och de begränsar ämnesklassificeraren. Ta reda på om beskrivningen ligger i feeden eller i detaljhämtningen (jfr ADR 0013, som hoppar över detaljhämtning för oförändrade avslutade förslag). Det finns API-nyckel mot Göteborg.
- **Göteborgs röstlänkar kan uppgraderas.** CONTEXT.md definierar Röstlänk för Göteborg som en delad portal. Mönstret `ViewFeedBasic.aspx?FeedId={1 aktiva, 2 arkiverade}&ItemId={matter_id}` ger riktiga djuplänkar för alla 1 740. Kräver ADR-ändring, inte en tyst patch.
- **Plattformsspåret får inte blockera bygget.** En extern förfrågan om ett obligatoriskt utfallsfält ligger hos Open ePlatforms användarförening. Sökningen byggs på egen normalisering och väntar inte på svar.

## Suggested skills

- `codebase-design` och `domain-modeling` — inför Status-ändringen och de två nya ADR:erna. Vokabuläret är domänmodellen här, och CONTEXT.md är den normativa texten.
- `to-spec` följt av `to-tickets` — riktningsändringen är för stor för en enda PR.
- `tdd` — retrieval-harnessen är ett naturligt testfall; skriv evalueringen före implementationen.
- `code-review` — samma klass av fel som fasgranskningarna fångade tidigare: lagrat värde som borde härledas, delad skrivning, test som cementerar en defekt.
- `neon-postgres-branches` — migrationerna körs aldrig mot production.

## Anteckningar

Inga hemligheter i det här dokumentet. `.env.local` och `backend/.env.local` finns i repot men har inte lästs.

Kommunernas e-förslag är publicerade handlingar. Enkätsvaren innehåller namngivna kommuner och e-postadresser och ska inte läggas i repot.
