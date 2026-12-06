# Vad ett e-förslag får och inte får vara: regler i de 53 kommunerna i data/kommuner.json

Genomgång 2026-12-05, länkar tillagda 2026-12-06. Källor: varje kommuns e-tjänstsida (`<base_url-värd>/oversikt/overview/<service_number>`), kommunens info-sida om e-förslag och, där den finns publicerad, kommunens riktlinje. Kommunnamnen i tabellen länkar till kommunens info-sida; "regler" länkar till styrdokumentet. Samma länkar finns maskinläsbart bredvid den här filen: [`eforslag_info_urls.csv`](eforslag_info_urls.csv). Rättslig grund först.

## Rådighet: var finns "policyn"?

Det finns ingen nationell lag eller policy för e-förslag. E-förslag är en frivillig konstruktion som varje kommun reglerar själv (riktlinje, regler, eller en paragraf i fullmäktiges arbetsordning). Det som i praktiken avgör rådighet är den kommunala kompetensen:

1. **Kommunallagen (2017:725) 2 kap. 1 §**: kommunen får ha hand om angelägenheter av allmänt intresse med anknytning till kommunens område eller medlemmar (allmän kompetens, lokaliseringsprincipen).
2. **KL 2 kap. 2 §**: kommunen får inte ha hand om det som enbart staten, region, annan kommun eller någon annan ska sköta. Det är här "Trafikverkets väg", "vården", "kollektivtrafiken", "riksdagsfrågor" hamnar.
3. **KL 2 kap. 3 §** (likställighet) och **2 kap. 9 §** + **lag (2009:47) om vissa kommunala befogenheter** + speciallagar (skollagen, socialtjänstlagen, PBL, miljöbalken m.fl.): specialreglerad kompetens.
4. **Kommunens egna reglementen** (vilken nämnd ansvarar för vad), delegationsordning, samt **bolagsordning/ägardirektiv** för kommunala bolag. Det är här man ser *vem* i kommunen som har rådighet i en viss fråga. Exempel: Karlskogas och Marks nämndreglementen anger uttryckligen att nämnden beslutar om e-förslag inom sitt område.
5. **Medborgarförslag** (KL 8 kap.) är något annat än e-förslag. Göteborg och Kiruna skriver uttryckligen att deras e-förslag inte är medborgarförslag i KL:s mening; Finspång kallar dem en "variant av medborgarförslag". Flera kommuner (Ånge, Hudiksvall, Ovanåker, Högsby) kallar fortfarande sin e-tjänst "medborgarförslag".
6. **Hur granskningen får gå till**: JO 7393-2022 (Nybro, 2023-09-26) prövade Nybroförslagets riktlinje mot objektivitetsprincipen (RF 1 kap. 9 §), likställighetsprincipen (KL 2 kap. 3 §) och serviceskyldigheten (förvaltningslagen 6 §). Kritik för att e-legitimation krävdes utan realistiskt alternativ och för felaktig information till en medborgare.

Gävles riktlinje (KF 2021-06-21) återger nästan ordagrant KL 2 kap. 1 §, vilket visar varifrån "kommunens ansvar"-kriteriet kommer. Ingen av de lästa riktlinjerna citerar KL 2 kap. uttryckligen; de skriver "svensk lag eller annan författning" och "kommunens ansvarsområde".

## Återkommande undantagskategorier (koder i tabellen)

| Kod | Får inte vara... |
|---|---|
| A | utanför kommunens ansvar / annan huvudman (stat, region, Trafikverket, vård, kollektivtrafik, privat mark) |
| M | myndighetsutövning mot enskild, enskilt ärende, enskild person (bygglov, bistånd) |
| L | lagstridigt, diskriminerande, kränkande, odemokratiskt, olämpligt |
| D | dubblett eller nyligen behandlat (tidsfönster i parentes) |
| P | pågående politisk process eller rättsprocess, redan planerat |
| K | marknadsföring, kommersiell verksamhet |
| I | intern organisation, personalfrågor, arbetsgivar-/arbetstagarrelation |
| F | felanmälan, synpunkt, klagomål, fråga |
| E | flera frågor i samma förslag |
| B | kommunala bolag (undantagna) |
| S | personuppgifter eller sekretessbelagt |
| G | bidragsansökan / fördelning av bidrag |

## Fyra mallar som går igen

- **"Lycksele-mallen"** (7 kriterier: L, A, M, F, P, D 12 mån, K): Lycksele, Sorsele, Orust, Ljusdal, Ånge.
- **"Nybro-mallen"** (F, P, D 12 mån, L, M, A, I, K): Nybro, Oskarshamn.
- **"Lerum/Motala-mallen"** (A med exempellista, D 24 mån, P, L, F): Lerum, Motala.
- **Open ePlatforms standardtext** ("plan- och byggfrågor, miljö, turism, näringsliv...", inga personuppgifter/sekretess, konstruktiv ton): Karlshamn, Karlskoga, Sölvesborg, Lilla Edet, Nybro, Mark.

## Per kommun

| Kommun | Styrdokument hittat | Tröskel / period | Undantag |
|---|---|---|---|
| [Ånge](https://invanare.ange.se/kommun-och-politik/politik-och-demokrati/dialog-och-synpunkter/medborgarforslag.html) | Riktlinjer för medborgarförslag, KF 2022-11-28 (KS 22/315) ([regler](https://invanare.ange.se/download/18.7feee6e3194ad03f9c498790/1738309746503/Riktlinjer%20f%C3%B6r%20medborgarf%C3%B6rslag%20(KF%20221118%20%C2%A7%20114%20).pdf)) | 25 / 30 dagar | A, M, L, D(12), P, K, F, E |
| [Åre](https://www.are.se/kommun-och-politik/politik-och-demokrati/paverka-och-engagera-dig/jag-vill-forbattra-are-kommun/e-forslag) | Riktlinjer för e-förslag, KF 2024-04-23 § 34 ([regler](https://www.visitare.com/download/18.25c48a5b194a7cb85182373/1738050426044/Riktlinje%20f%C3%B6r%20E-f%C3%B6rslag%20(1).pdf)) | 15 / 1 mån | A, M, L, D(18), P, I, G, B, interna driftfrågor |
| [Arvidsjaur](https://arvidsjaur.se/kommunpolitik/demokratiochmedborgarinflytande/medborgarforslag.837.html) | Endast webbsida | 12 / 90 dagar | L (rasistiskt/odemokratiskt), E |
| [Åtvidaberg](https://www.atvidaberg.se/kommun-och-politik/politik-och-demokrati/dialog-och-synpunkter/e-forslag) | KF:s arbetsordning 33 § + webb ([regler](https://www.atvidaberg.se/download/18.36f3aa99183cb1ab1c0e27fb/1724937989151/arbetsordning-for-kommunfullmaktige.pdf)) | 40 / 90 dagar | A, M, L, E |
| [Boden](https://boden.se/steg-for-steg-guider/lamna-ett-bodenforslag) | Webbguide | 50 / 3 mån | A, M, L, D(2 år), P, G, I; anställda/förtroendevalda ej om egen nämnd |
| [Bollnäs](https://bollnas.se/kommun-och-politik/politik-och-demokrati/dialog-och-synpunkter/lamna-e-forslag) | Webb | 25 / 30 dagar | A, P, D(1 år), L; lämna: folkbokförd i Gävleborgs län |
| [Bromölla](https://www.bromolla.se/kommun-och-politik/e-forslag/) | "Tillämpningsföreskrifter e-förslag" (finns, ej hittad online) + webb | 50 / ej angivet | A, L |
| [Falun](https://www.falun.se/kommun--demokrati/politik-och-demokrati/sa-kan-du-paverka/faluforslaget.html) | Webb + Ärendehandbok (riktlinje nämns, ej länkad) | 40 / 90 dagar | A, M, D(6 mån efter avslag), E, L, F |
| [Finspång](https://finspang.se/kommunochpolitik/politikochpaverkan/paverka.4.421f7e0816662b0123c7854b.html) | KF:s arbetsordning 34 § ([regler](https://finspang.se/download/18.4698e23c16faf150b54e86a/1703081351144/Kommunfullm%C3%A4ktige%20-%20arbetsordning.pdf)) | 30 / ej angivet | ej specificerat; blir informationsärende i KF |
| [Flen](https://flen.se/kommun--politik/sa-kan-du-gora-din-rost-hord/forslag-och-synpunkter) | Webb | 10 / 3 mån | A, M; vem som helst med e-post får lämna |
| [Gävle](https://www.gavle.se/tyck-till-och-paverka-gavle/lamna-in-forslag/) | Riktlinjer för e-petitioner, KF 2021-06-21 | 50 / 60 dagar | A (vård, kollektivtrafik, utrikes, lagstiftning), M, S, L, D |
| [Göteborg](https://goteborg.se/wps/portal/start/kommun-och-politik/politik-och-demokrati/sa-kan-du-paverka-och-vara-delaktig/goteborgsforslaget/om-goteborgsforslaget) | Riktlinje för Göteborgsförslaget (KS 2016, rev. 2020/2023) ([regler](https://goteborg.se/wps/wcm/connect/00cac63a-e576-4a66-9721-b7672ee527cb/G%C3%B6teborgs+Stads+riktlinje+f%C3%B6r+G%C3%B6teborgsf%C3%B6rslaget+(2023).pdf?MOD=AJPERES)) | 200 / 90 dagar | A, M, L, I, K, S; otydliga/flera frågor returneras |
| [Gotland](https://gotland.se/synpunktochforslag) | E-tjänst + webb | 50 / 30 dagar | "kriterierna" ej publicerade |
| [Gullspång](https://gullspang.se/gullspangsforslaget) | Riktlinje för Gullspångsförslaget (PDF, ej läst) + webb ([regler](https://gullspang.se/download/18.2e87ec9919b2bd1773919a2b/1768554399066/Riktlinje%20f%C3%B6r%20Gullsp%C3%A5ngsf%C3%B6rslaget.pdf)) | 40 / 90 dagar | A, M, L, D(9 mån), S, I |
| [Håbo](https://www.habo.se/kommun-och-politik/dialog-synpunkter-och-forslag/haboforslaget.html) | KF:s arbetsordning 32 § (KF 2024-12-09 § 172) + webb ([regler](https://www.habo.se/download/18.4c34d49019430801e8c9b2b0/1736932410320/Kommunfullm%C3%A4ktiges%20arbetsordning%20antagen%202024-12-09.pdf)) | 30 / 30 dagar | L (+ kommunens styrdokument), M, D(6 mån), K, E, F |
| [Härjedalen](https://e-tjanster.harjedalen.se/oversikt/overview/388) | E-tjänst (ingen infosida på kommunens webb) | ej angivet | A |
| [Högsby](https://hogsby.se/Kommun-och-politik/Demokrati-och-politik/Medborgarfoerslag/) | Webb ("Högsbyrösten") | 20 / ej angivet | A (bolag ingår) |
| [Hörby](https://www.horby.se/kommun-och-politik/politik-och-demokrati/lamna-in-ett-horbyforslag/) | Webb | >20 / ej angivet | L (+ styrdokument), M, K, A, I, F |
| [Hudiksvall](https://hudiksvall.se/Sidor/Kommun--politik/Delta-och-paverka/Elektroniskt-medborgarforslag.html) | Webb + e-tjänst | 37 (1 promille) / 3 mån | A (vård, utrikes, lagstiftning), M, S, L, D(2 år) |
| [Karlshamn](https://karlshamn.se/kommun-och-politik/demokrati-och-insyn/karlshamnsforslaget) | "Regler för Karlshamnsförslag" 2025-09-29 (förf.saml. 7.56, ej läst) ([regler](https://www.karlshamn.se/kommun-och-politik/kommunfakta/forfattningssamling/styrdokument/)) | ej angivet på webb | A, S, F |
| [Karlskoga](https://www.karlskoga.se/kommun--politik/dialog-och-synpunkter/karlskogaforslag.html) | Webb + politikerhandbok ([regler](https://karlskoga.se/kommun--politik/politik-och-demokrati/politikerhandbok/kommunfullmaktige---politikerhandboken/initiativratt.html)) | 50 / 90 dagar | A, L, S, M |
| [Kävlinge](https://www.kavlinge.se/kommun-och-politik/sa-kan-du-paverka/e-forslag) | Webb | 50 / 90 dagar (sänkt från 100 jan 2025) | A |
| [Köping](https://koping.se/kommun--politik/demokrati-insyn-och-paverka/forslag-till-politiken.html) | Riktlinje för e-förslag, KF 2024-12-16 § 165 ([regler](https://koping.se/download/18.7d64009619390148984e93a7/1734531421087/Riktlinje%20f%C3%B6r%20e-f%C3%B6rslag.pdf)) | ej angivet | M, L (diskrimineringsgrunder), E, P, D(12), F; endast privatpersoner |
| [Kristinehamn](https://www.kristinehamn.se/kommun-och-politik/synpunkter-felanmalan-och-kristinehamnsforslag/kristinehamnsforslag/) | Webb | >50 / ej angivet | A, L, P |
| [Kungsör](https://kungsor.se/e-forslag) | Webb | 30 / 60 dagar | A, B, M, D(24) |
| [Lerum](https://lerum.se/kommun-och-politik/politik-och-demokrati/lamna-in-och-rosta-pa-e-forslag) | Webb | 500 / 30 dagar | A (exempellista), D(24), P, L, F |
| [Lilla Edet](https://www.lillaedet.se/kommun-och-politik/dialog-och-synpunkter/e-forslag) | Riktlinjer för e-förslag, v1.0 2022-02-23 ([regler](http://lillaedet.se/download/18.bfa8f9c1817fcd67e8272d7/1661515490385/Riktlinjer%20f%C3%B6r%20e-f%C3%B6rslag.pdf)) | 60 / 60 dagar | L, M, D(12), E, B; ej folkinitiativ enligt KL |
| [Ljusdal](https://www.ljusdal.se/kommunpolitik/paverkadinkommun/eforslagljusdalskommun.4.70c640ea172a13ccc24c948.html) | Riktlinjer för e-förslag, KF 2023-11-30 § 223 ([regler](https://www.ljusdal.se/download/18.5dafba6319cff6d80ec21efa/1774267889314/Antagen%20riktlinje%20f%C3%B6r%20e-f%C3%B6rslag)) | 19 / 90 dagar | L, A, M, F, P, D(2 år), K, otydligt |
| [Lycksele](https://www.lycksele.se/kommun/kommun-och-politik/delta-och-paverka/e-forslag/) | Riktlinje för e-förslag, KF 2022-06-13 § 74 ([regler](https://www.lycksele.se/globalassets/sjalvserviceportal/blanketter/riktlinje-for-e-forslag.pdf)) | 25 / 90 dagar | L, A, M, F, P, D(12), K |
| [Lysekil](https://lysekil.se/kommun-och-politik/politik-och-demokrati/dialog-och-synpunkter) | Riktlinjer för e-förslag (på styrdokumentsidan, ej läst) ([regler](https://lysekil.se/kommun-och-politik/kommunfakta/styrande-dokument)) | 20 / 60 dagar | A |
| [Mark](https://www.mark.se/kommun-och-politik/politik-och-demokrati/dialog-och-synpunkter/markforslaget) | Riktlinje för Markförslaget (på styrdokumentsidan, ej läst) + nämndreglemente 11 § ([regler](https://www.mark.se/kommun-och-politik/kommunfakta/regler-och-styrande-dokument/styrdokument-for-kommunens-namnder-bolag-och-rad)) | 50 / 60 dagar | A, M, L |
| [Motala](https://www.motala.se/kommun-och-politik/dialog-och-synpunkter/motalaforslaget-e-forslag/) | Webb | 200 / 60 dagar | A (exempellista), D(24), P, L, F |
| [Nordanstig](https://nordanstig.se/eforslag) | Webb | 20 / 3 mån | A, F, E |
| [Norrköping](https://norrkoping.se/e-forslag) | Webb | 200 / 60 dagar | A (riksdag, regering, myndighet, region), M, L, I, F, D(1 år) |
| [Nybro](https://nybro.se/kommun-politik/delaktighet-medborgarservice/paverka/nybroforslaget/) | Riktlinje, KF 2019-11-18 (KS 2022-175) ([regler](https://minasidor.nybro.se/oversikt/flowoverview/281)) | 50 / 60 dagar | F, P, D(12), L, M, A, I, K |
| [Örnsköldsvik](https://www.ornskoldsvik.se/om-kommunen/medverka-och-vara-delaktig/e-forslag) | Webb | 50 / 90 dagar | A, D(12); minoritetsfrågor går direkt utan röstning |
| [Orust](https://www.orust.se/kommun-och-politik/dialog-och-synpunkter/orustforslaget) | Riktlinjer, KS 2019-11-27 § 252 ([regler](https://www.orust.se/download/18.1c4985fe183bfdb97a25f4/1665396995901/E-f%C3%B6rslag%20-%20riktlinjer.pdf)) | 25 / 90 dagar | L, A, M, F, P, D(12), K |
| [Oskarshamn](https://www.oskarshamn.se/eforslag) | Riktlinjer för e-förslag (förf.saml., PDF) | 30 / 60 dagar | F, P, D(12), L, M, A, I, K, E |
| [Östersund](https://www.ostersund.se/kommun-och-politik/dialog-och-synpunkter/ostersundsforslag.html) | Webb + e-tjänst | 65 / 1 mån (25 före 2026) | A, M, L, E, D(2 år), P |
| [Ovanåker](https://www.ovanaker.se/omkommunen/politikochdemokrati/saharkandupaverka/medborgarforslageforslag.14095.html) | Webb ("medborgarförslag") | 30 / 2 mån | A, L, M |
| [Piteå](https://www.pitea.se/piteforslag) | "Bestämmelse för Piteförslag" §§ 1–7 | 42 (1 promille) / 2 mån | M, A, I, D(2 år), P, L, E |
| [Robertsfors](https://www.robertsfors.se/kommunochpolitik/varorganisationochverksamhet/paverkakommunen/lamnamedborgarforslag.1134.html) | Webb | 25 / 30 dagar | A, M, I, D, D(12, politiskt beslut), E |
| [Sala](https://www.sala.se/info/4301/) | KF:s arbetsordning kap. 9; separat riktlinje finns men hittades ej ([regler](https://www.sala.se/resources/files/_Nystruktur/Styrdokument/01%20Arbetsordning%20och%20reglementen/Arbetsordning%20f%C3%B6r%20kommunfullm%C3%A4ktige.pdf)) | ej angivet (röstning 60 dagar) | ej publicerat |
| [Söderhamn](https://www.soderhamn.se/sidor/kommun-och-politik/politik-och-demokrati/forslag-synpunkter-dialog/e-forslag.html) | Webb | 100 / 3 mån | A, L, M; driftfrågor blir synpunkt |
| [Sollefteå](https://www.solleftea.se/e-tjanster--blanketter/kommun--politik/dialog-och-synpunkter/e-forslag) | Webb | 25 / 3 mån | M, G, P, D(2 år), L, A, I |
| [Sölvesborg](https://www.solvesborg.se/kommun-och-politik-/politik-och-demokrati/dialog-och-synpunkter/medborgarforslag/lagar-och-regler-for-medborgarforslag.html) | Webb "Lagar och regler för medborgarförslag" | ej angivet | L (+ styrdokument), M, K, P, D(12), A |
| [Sorsele](https://www.sorsele.se/kommun-och-politik/delta-och-paaverka/e-foerslag-tidigare-medborgarfoerslag/) | Riktlinjer för e-förslag, KS 2025-11-25 § 215 ([regler](https://www.sorsele.se/media/ewgdk5gr/riktlinjer-foer-e-foerslag-antagen-ks-251125-215_2.pdf)) | 20 / 90 dagar | L, A, M, F, P, D(12), K |
| [Sundbyberg](https://www.sundbyberg.se/kommun-och-politik/politik-och-demokrati/dialog-och-synpunkter/e-forslag) | Webb + e-tjänst | 100 / 60 dagar | A, D(12), L, M, S, F, E; får inte likna en ansökan |
| [Sundsvall](https://sundsvall.se/sundsvallsforslaget) | Webb | 150 / 90 dagar | L, M, D(24), A |
| [Tierp](https://www.tierp.se/tierp.se/kommun-och-politik/dialog-och-forslag/mitt-forslag.html) | Webb ("Mitt förslag") | 30 / 60 dagar | A, D(12); ledamöter i KF/KS får ej lämna |
| [Vännäs](https://vannas.se/vannasforslaget) | Webb | 25 / 60 dagar | L, M, D(24), F |
| [Västervik](https://vastervik.se/e-forslag/) | Webb | 30 / 90 dagar | A (bolag ingår), L |
| [Vingåker](https://vingaker.se/kommun--politik/synpunkter-och-klagomal) | Webb + e-tjänst | 15 / 90 dagar | A; minst 16 år för att lämna |

## Avvikelser mot `troskel` i kommuner.json

Värden där källan säger något annat än filen: Ånge (fil 15, riktlinje 25), Ljusdal (15 / 19), Östersund (25 / 65 från 2026), Gotland (30 / 50), Bromölla (70 / 50), Västervik (20 / 30), Mark (45 / 50), Motala (190 / 200), Piteå (40 / 42), Vännäs (20 / 25), Hörby (15 / fler än 20). Arvidsjaur saknar tröskel i filen; webbsidan anger 12.

## Ej läst / att följa upp

Riktlinje-PDF:er som finns men inte lästs: Gullspång, Oskarshamn, Karlshamn (7.56), Köping, Lysekil, Mark, Göteborg (2023). Bromöllas tillämpningsföreskrifter och Salas riktlinje hittades inte online. Gotland publicerar inte sina kriterier. Härjedalen har ingen infosida utanför e-tjänsten.