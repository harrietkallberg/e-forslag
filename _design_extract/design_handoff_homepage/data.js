// Sample data for Mitt Förslag prototype — real proposals, trimmed/curated.
export const municipalities = {
  "goteborg-1480": "Göteborg",
  "ostersund-2380": "Östersund",
  "karlshamn-1082": "Karlshamn",
  "gavle-2180": "Gävle",
  "norrkoping-581": "Norrköping",
  "motala-583": "Motala",
  "mark-1463": "Mark",
  "vastervik-883": "Västervik",
  "hudiksvall-2184": "Hudiksvall",
  "ornskoldsvik-2284": "Örnsköldsvik",
};

export const categories = [
  "Gata, park och lekplatser",
  "Trafik och kommunikationer",
  "Miljö och hälsa",
  "Skola och utbildning",
  "Kultur och fritid",
  "Bygga och bo",
  "Trygghet och säkerhet",
  "Övrigt/Annat",
];

function inferCategory(p) {
  if (p.concerns) return p.concerns;
  const t = (p.title + " " + (p.description || "")).toLowerCase();
  if (/cykel|väg|trafik|hastighet|gata|korsning|övergångsställe|buss|parkering/.test(t)) return "Trafik och kommunikationer";
  if (/park|lekplats|brygga|gym|utegym|torg/.test(t)) return "Gata, park och lekplatser";
  if (/skola|elev|läxhjälp/.test(t)) return "Skola och utbildning";
  if (/miljö|klimat|solcell|förorening/.test(t)) return "Miljö och hälsa";
  if (/museum|konst|festival|bibliotek|kultur/.test(t)) return "Kultur och fritid";
  if (/bygg|hus|fastighet|köpcentrum/.test(t)) return "Bygga och bo";
  if (/trygg|belysning|säkerhet/.test(t)) return "Trygghet och säkerhet";
  return "Övrigt/Annat";
}

// Normalized 4-stage status derived from progress_num + standardized_decision.
// 1: avvisad/ej publicerad, 2: inkommen (röstning pågår), 3: under beredning, 4: avgjord
export function normalizeStatus(p) {
  if (p.progress_num === 1) return { stage: 1, label: "Avvisat", tone: "gray" };
  if (p.progress_num === 2) return { stage: 2, label: "Röstning pågår", tone: "blue" };
  if (p.progress_num === 3) return { stage: 3, label: "Under beredning", tone: "amber" };
  // stage 4 — split into positive / negative outcome
  const d = (p.standardized_decision || "").toLowerCase();
  if (/genomförs$|beslut fattat/.test(d)) return { stage: 4, label: "Beslutat / genomförs", tone: "green" };
  if (/genomförs ej|avvisat/.test(d)) return { stage: 4, label: "Avslaget", tone: "red" };
  return { stage: 4, label: "Avslutat", tone: "gray" };
}

const raw = [
  { id:"1", municipality_safe_name:"ostersund-2380", matter_id:15266, title:"Sänk hastighetsbegränsningen på Önevägen", summary:"Förläng 30 km/h-zonen på Önevägen för att skydda barnfamiljer och gångtrafikanter.", end_date:"2021-07-10", votes:28, standardized_decision:"Utredning pågår", voting_active:false, progress_num:3 },
  { id:"2", municipality_safe_name:"goteborg-1480", matter_id:13451, title:"Offentliga schackbord", concerns:"Gata, park och lekplatser", summary:"Förslag om offentliga schackbord i Seminarieparken.", end_date:"2026-03-10", votes:17, voting_active:true, progress_num:2 },
  { id:"3", municipality_safe_name:"gavle-2180", matter_id:356874, title:"Rondell och gångväg vid Hillevallsvägen", summary:"Bygg rondell och gångväg för säkrare trafik vid Hillevallsvägen/Björkevägen.", end_date:"2025-02-01", votes:137, standardized_decision:"Beslut fattat", voting_active:false, progress_num:4 },
  { id:"4", municipality_safe_name:"karlshamn-1082", matter_id:35768, title:"Återinför kommunal service på Tärnö", summary:"Sätt tillbaka toaletter och sophantering vid Tärnös båtbrygga för besökare.", end_date:"2023-12-03", votes:218, standardized_decision:"Utredning pågår", voting_active:false, progress_num:3 },
  { id:"5", municipality_safe_name:"goteborg-1480", matter_id:12658, title:"Övergångsställe mellan Engdahlsgatan och Gibraltarvallen", concerns:"Trafik och kommunikationer", summary:"Nytt övergångsställe för studenter som dagligen korsar gatan.", end_date:"2022-11-14", votes:16, standardized_decision:"Utreds ej, för få röster", voting_active:false, progress_num:4 },
  { id:"6", municipality_safe_name:"norrkoping-581", matter_id:334017, title:"Begränsa hastighet på Albrektsvägen", summary:"Farthinder och övergångsställen på en sträcka som ofta körs som racerbana.", end_date:"2026-03-14", votes:41, voting_active:true, progress_num:2 },
  { id:"7", municipality_safe_name:"motala-583", matter_id:22474, title:"Aktivitetspark i Bondebacka", summary:"Skatepark, DJ-bås, lekplats och fotbollsplan i Bondebacka, Motala.", end_date:"2026-02-02", votes:6, voting_active:true, progress_num:2 },
  { id:"8", municipality_safe_name:"goteborg-1480", matter_id:308, title:"Glasgolv i linbanegondol", concerns:"Trafik och kommunikationer", summary:"Utrusta en gondol i linbanan med glasgolv för en hisnande färd till Hisingen.", end_date:"2017-05-28", votes:9, standardized_decision:"Utreds ej, för få röster", voting_active:false, progress_num:4 },
  { id:"9", municipality_safe_name:"mark-1463", matter_id:22877, title:"Stationskiosken i Kinna som turistbyrå", summary:"Bevara den gamla stationskiosken och gör om den till turistbyrå istället för att riva.", end_date:"2025-02-08", votes:57, standardized_decision:"Utredning pågår", voting_active:false, progress_num:3 },
  { id:"10", municipality_safe_name:"vastervik-883", matter_id:22207, title:"Konstgräsplan vid Näktergalens skola", summary:"Ersätt grusplan med konstgräs för säkrare lek och idrott.", end_date:"2025-02-03", votes:62, standardized_decision:"Beslut fattat", voting_active:false, progress_num:4 },
  { id:"11", municipality_safe_name:"hudiksvall-2184", matter_id:46859, title:"Badbryggor längs strandpromenaden", summary:"Fler badbryggor efterfrågas längs den populära strandpromenaden.", end_date:"2022-11-09", votes:24, standardized_decision:"Utreds ej, för få röster", voting_active:false, progress_num:4 },
  { id:"12", municipality_safe_name:"goteborg-1480", matter_id:5281, title:"Gör Linnégatan cykelvänlig", concerns:"Trafik och kommunikationer", summary:"Cykelbana på Linnégatan för att avlasta gångbanan och öka trafiksäkerheten.", end_date:"2021-02-24", votes:281, standardized_decision:"Genomförs", voting_active:false, progress_num:4 },
  { id:"13", municipality_safe_name:"norrkoping-581", matter_id:288708, title:"Ny hundrastgård i Kneippen", summary:"Flytta och upprusta den otrygga hundrastgården till en mer naturlig plats.", end_date:"2025-03-10", votes:58, standardized_decision:"Diarieförd, har ej gått vidare till beslut", voting_active:false, progress_num:4 },
  { id:"14", municipality_safe_name:"ostersund-2380", matter_id:72288, title:"Vattenfontän på Stortorget", summary:"Skapa en vattenfontän med Storsjöodjuret som blickfång på Stortorget.", end_date:"2025-09-18", votes:50, standardized_decision:"Utredning pågår", voting_active:false, progress_num:3 },
  { id:"15", municipality_safe_name:"karlshamn-1082", matter_id:1503, title:"Belysning under brovalven", summary:"Belys brovalven över Mieån för en vackrare kvällspromenad längs ån.", end_date:"2020-09-20", votes:194, standardized_decision:"Utredning pågår", voting_active:false, progress_num:3 },
  { id:"16", municipality_safe_name:"goteborg-1480", matter_id:12747, title:"Kullersten på Haga Nygata", concerns:"Gata, park och lekplatser", summary:"Åtgärda kullerstenen på Haga Nygata som gör gatan otillgänglig för rullstolsburna.", end_date:"2023-06-02", votes:225, standardized_decision:"Genomförs", voting_active:false, progress_num:4 },
  { id:"17", municipality_safe_name:"gavle-2180", matter_id:306566, title:"Konstgräsplan i Södra Bomhus", summary:"Ny konstgräsplan för barn och ungdomar i Södra Bomhus.", end_date:"2024-05-25", votes:92, standardized_decision:"Beslut fattat", voting_active:false, progress_num:4 },
  { id:"18", municipality_safe_name:"motala-583", matter_id:18935, title:"Cykelförvaring vid stationen", summary:"Säker cykelförvaring vid pendlarstationen, likt Tranås och Linköping.", end_date:"2025-11-01", votes:160, standardized_decision:"Utreds ej, för få röster", voting_active:false, progress_num:4 },
  { id:"19", municipality_safe_name:"mark-1463", matter_id:23945, title:"Sänk åldern för avgiftsfria fritidskort", summary:"Låt fritidskorten gälla redan från sommarlovet mellan åk 7 och åk 8.", end_date:"2025-05-06", votes:54, standardized_decision:"Utredning pågår", voting_active:false, progress_num:3 },
  { id:"20", municipality_safe_name:"ornskoldsvik-2284", matter_id:71492, title:"Upprustning av Herrgårdsparken", summary:"Arboretum, nya entréer och friluftsscen i den 10-åriga Herrgårdsparken.", end_date:"2024-10-31", votes:59, standardized_decision:"Beslut fattat", voting_active:false, progress_num:4 },
  { id:"21", municipality_safe_name:"norrkoping-581", matter_id:225649, title:"Badbussar från Hageby och Klockaretorpet", summary:"Gratis sommarbussar till badplatser för barn i socioekonomiskt utsatta områden.", end_date:"2023-11-04", votes:250, standardized_decision:"Beslut fattat", voting_active:false, progress_num:4 },
  { id:"22", municipality_safe_name:"goteborg-1480", matter_id:13366, title:"Studenter stöttar studenter", concerns:"Skola och utbildning", summary:"Läxhjälpsprogram där universitetsstudenter stöttar högstadieelever i Tynnered.", end_date:"2025-11-21", votes:253, voting_active:false, progress_num:1 },
  { id:"23", municipality_safe_name:"vastervik-883", matter_id:35099, title:"Nya hastighetsgränser i Västervik", summary:"Sänk till 40 km/h på tre gator med många utfarter, höj på Östersjövägen.", end_date:"2026-04-23", votes:12, voting_active:true, progress_num:2 },
  { id:"24", municipality_safe_name:"hudiksvall-2184", matter_id:66071, title:"Rastplats på riksväg 84", summary:"Ny rastplats vid Södra Dellen för turister på väg 84.", end_date:"2023-11-21", votes:32, standardized_decision:"Utreds ej, för få röster", voting_active:false, progress_num:4 },
];

export const proposals = raw.map((p) => ({
  ...p,
  category: inferCategory(p),
  municipality: municipalities[p.municipality_safe_name] || p.municipality_safe_name,
  status: normalizeStatus(p),
}));

export function daysLeft(endDate) {
  const d = new Date(endDate) - new Date("2026-01-24");
  return Math.max(0, Math.round(d / 86400000));
}
