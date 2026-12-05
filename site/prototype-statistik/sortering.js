// PROTOTYPE (#126), throwaway. A first-pass sort of every recorded Etikett,
// made by an LLM (Claude) from the Etikett text alone, for a human to check.
// The Etikett itself stays verbatim (ADR-0002); this sits beside it.
//
// Groups:  rost   = stopped by too few votes
//          ja     = clearly approved (fully or partly)
//          nej    = clearly denied (after a decision, or rejected before voting)
//          utreds = clearly under investigation or passed on, no outcome yet
//          oklart = we can't tell from the text how it went
// "" (no Etikett) is its own group and is not listed here.
//
// Each entry: [group, note]. A note marks a call made on more than the text,
// worth checking. Keys are the Etikett text; "kommun-id|text" overrides one Kommun.
window.SORT = {
  // ---- rost: the text says too few votes
  "Utreds inte, för få röster": ["rost"],
  "Utreds ej, för få röster": ["rost"],
  "Utreds ej - för få röster": ["rost"],
  "För få underskrifter": ["rost"],
  "För få röster": ["rost"],
  "Avslutat, för få röster": ["rost"],
  "Förslag går inte till beredning, fått för få röster": ["rost"],
  "Förslag har fått för få röster och kommer inte att behandlas": ["rost"],
  "Arkiverat (Ej uppnådda antal röster)": ["rost"],
  "Förslaget har inte uppnått nog med röster.": ["rost"],
  "Förslaget har inte fått nog med röster för att lyftas i nämnden. Ärendet avslutas.": ["rost"],
  "Inte vidare efter röstning": ["rost", "Säger inte 'för få röster', men 'efter röstning' pekar dit"],
  // the text doesn't say votes, but the count matches the Förslag under the Tröskel
  "Ej vidare": ["rost", "Säger inte varför; antalet stämmer med dem under Tröskeln"],
  "Diarieförd, har ej gått vidare till beslut": ["rost", "Säger inte varför; antalet stämmer med dem under Tröskeln"],
  "Förslag som ej gått vidare": ["rost", "Säger inte varför; antalet stämmer med dem under Tröskeln"],
  "Arkiverad - Bereds ej": ["rost", "Säger inte varför; antalet stämmer med dem under Tröskeln"],
  "Förslaget gick inte vidare": ["rost", "Säger inte varför; antalet stämmer med dem under Tröskeln"],

  // ---- ja: the text says it was approved or carried out
  "Godkänd": ["ja"],
  "Bifall": ["ja"],
  "Avslutat - Bifalles": ["ja"],
  "Arkiverat - Beviljat": ["ja"],
  "Antaget av nämnd": ["ja"],
  "Genomförs": ["ja"],
  "Genomförs fullt ut": ["ja"],
  "Genomförs - beslutat av nämnd": ["ja"],
  "Direkt verkställt": ["ja"],
  "Genomförs delvis": ["ja", "Bara delvis"],
  "Genomförs delvis - beslutat av nämnd": ["ja", "Bara delvis"],

  // ---- nej: the text says it was denied or rejected
  "Avslag": ["nej"],
  "Avslaget av nämnd": ["nej"],
  "Avslutat - Avslag": ["nej"],
  "Arkiverat - Avslag": ["nej"],
  "Genomförs ej": ["nej"],
  "Genomförs inte": ["nej"],
  "Genomförs ej - beslutat av nämnd": ["nej"],
  "Avvisat": ["nej", "Avvisat före röstning, inte efter beslut"],
  "Avvisat utan publicering": ["nej", "Avvisat före röstning, inte efter beslut"],
  "2b Förslag avvisat": ["nej", "Avvisat före röstning, inte efter beslut"],
  "Förslag avvisat och arkiverat": ["nej", "Avvisat före röstning, inte efter beslut"],
  "Uppfyller ej regelverket": ["nej", "Avvisat före röstning, inte efter beslut"],
  "Uppfyller inte kraven för Nybroförslag.": ["nej", "Avvisat före röstning, inte efter beslut"],
  "Uppfyller ej kraven för Nybroförslag.Någon har lämnat ett snarlikt förslag till kommunen under de senaste 12 månaderna.": ["nej", "Avvisat före röstning, inte efter beslut"],
  "Ingen omröstning. Förslaget bryter mot någon lag eller annan författning.": ["nej", "Avvisat före röstning, inte efter beslut"],
  "Ingen omröstning. Förslaget rör en fråga som hanteras av till exempel riksdagen, en statlig myndighet eller ett statligt verk och ligger därför utanför kommunens ansvar.": ["nej", "Avvisat före röstning, inte efter beslut"],
  "Förslag som ej gått vidare - ligger utanför kommunens ansvarsområde": ["nej", "Avvisat, utanför kommunens ansvar"],
  "Förslag som ej gått vidare - redan hanterats politiskt": ["nej", "Inte vidare, redan hanterat"],

  // ---- oklart: a decision or a hand-over, but not which way it went
  "Beslutat": ["oklart"], "Beslutad": ["oklart"], "Beslut": ["oklart"], "Beslut taget": ["oklart"],
  "Beslut fattat": ["oklart"], "Utreds/beslutade": ["oklart"],
  "Nämnden har fattat beslut gällande ditt Vännäsförslag": ["oklart"],
  "Beslut i kommunfullmäktige": ["oklart"],
  "Besvarad": ["oklart"], "Besvarat": ["oklart"], "Färdigbehandlat": ["oklart"],
  "Avslutad": ["oklart"], "Avslutade E-förslag": ["oklart"],
  "Utreds": ["utreds"], "Förslaget ska utredas": ["utreds"], "Utreds inför beslut": ["utreds"],
  "Aktivt, utreds vidare": ["utreds"], "Under behandling": ["utreds"],
  "Fler än 100 röster, Utreds": ["utreds"],
  "Väntar på beslut": ["utreds"], "Inväntar beslut": ["utreds"], "Inväntar beslut från nämnd": ["utreds"],
  "Diarieförd, väntar på beslut": ["utreds"], "Röstning avslutad": ["oklart"],
  "Vidare": ["utreds"], "Vidare för beslut": ["utreds"], "Förslag som gått vidare": ["utreds"],
  "Förslag går till beredning": ["utreds"], "Förslag vidare till politisk beredning": ["utreds"],
  "Arkiverad - Vidare till beredning": ["utreds"],
  "Förslaget har fått tillräckligt med röster för att lyftas i nämnden": ["utreds"],
  "Inbjudan till kommunfullmäktige": ["utreds"],
  "Skickat till politiken": ["utreds"],
  "Överlämnat till Kommunstyrelsen": ["utreds"],
  "Överlämnat till Teknik- och servicenämnden": ["utreds"],
  "Överlämnat till Barn- och utbildningsnämnden": ["utreds"],
  "Överlämnat till Kultur- och fritidsnämnden": ["utreds"],
  "Överlämnat till Omsorgsnämnden": ["utreds"],
  "Skickad till Samhällsbyggnadsnämnden": ["utreds"],
  "Skickad till Omsorgsnämnden": ["utreds"],
  "Ingen omröstning. Förslaget hanteras som en fråga, synpunkt eller felanmälan och skickas direkt till berörd förvaltning för hantering.": ["oklart", "Ingen röstning, skickat till förvaltningen"],
  "Ingen omröstning. Förslaget rör ett ärende som kommunen redan arbetar med eller som nyligen beslutats och skickas till ansvarig förvaltning för kännedom.": ["oklart", "Ingen röstning, skickat till förvaltningen"],
  "Ingen omröstning. Förslaget handlar om kommunens interna organisation eller personalfrågor och skickas till ansvarig förvaltning för kännedom.": ["oklart", "Ingen röstning, skickat till förvaltningen"],
  "Överfört till Synpunktshantering": ["oklart"],
  "Redan omhändertaget": ["oklart"],
  "Tas med i framtida planering": ["oklart", "Kan läsas som delvis ja"],
  "Genomförs inte just nu men tas vidare som underlag till nämndens kommande budgetplanering": ["oklart", "Kan läsas som nej"],
  // archive names: say where it sits, not what happened
  "Arkiverat": ["oklart", "Arkivnamn"], "Arkiverade förslag": ["oklart", "Arkivnamn"],
  "Arkiverade e-förslag": ["oklart", "Arkivnamn"], "Arkiverat men synligt": ["oklart", "Arkivnamn"],
  "Tidigare inlämnade förslag": ["oklart", "Arkivnamn"],
};
