"""
Räknar om varje siffra Claude påstått i chatten, mot proposals.csv och svar.xlsx.
Kör:  python verifiera.py
Kräver: pandas, numpy, scipy, scikit-learn
Varje rad skriver PÅSTOD (vad Claude sa) och RÄKNAT (vad din data säger).
"""
import pandas as pd, numpy as np, re, math
from collections import Counter, defaultdict

df = pd.read_csv('proposals.csv')
df['kommun'] = df.municipality_safe_name.str.rsplit('-', n=1).str[0]
d = df.raw_decision.fillna('')
txt = (df.title.fillna('') + ' ' + df.description.fillna('')).str.lower()

def rad(namn, pastod, raknat):
    flagga = '' if str(pastod) == str(raknat) else '   <-- SKILJER'
    print(f'{namn:52s} PÅSTOD {str(pastod):>12s}   RÄKNAT {str(raknat):>12s}{flagga}')

print('\n=== KORPUS ===')
rad('antal förslag', 7696, len(df))
rad('antal kommuner', 53, df.kommun.nunique())
rad('förslag med röstetal', 6946, int(df.votes.notna().sum()))
rad('medianröster', 24.0, df.votes.median())
rad('Göteborg saknar beskrivning (alla)', 1740, int(df[(df.kommun=='goteborg')].description.isna().sum()))

print('\n=== DATAKVALITET ===')
rad('distinkta raw_decision', 98, df.raw_decision.nunique())
bif = d.str.contains('genomförs fullt ut|genomförs delvis|^genomförs$|genomförd|bifall|tas med i framtida planering', case=False, regex=True)
avs = d.str.contains('genomförs ej|genomförs inte|avslag|avslås', case=False, regex=True)
rad('rader med läsbart utfall', 623, int((bif|avs).sum()))
rad('andel utan läsbart utfall %', 91.9, round((1-(bif|avs).mean())*100, 1))
beslut_ord = d.str.contains(r'^beslut', case=False, regex=True)
rad('etiketter som bara säger "Beslut"', 440, int(beslut_ord.sum()))

print('\n=== GÖTEBORGS TRATT ===')
g = df[df.kommun == 'goteborg']
rad('Göteborg: inkomna', 1740, len(g))
cleared = g[~g.raw_decision.fillna('').str.contains('För få underskrifter', case=False)]
rad('Göteborg: klarade tröskeln', 426, len(cleared))
rad('Göteborg: genomförs fullt ut', 27, int(g.raw_decision.fillna('').str.contains('Genomförs fullt ut').sum()))
rad('Göteborg: andel genomförda %', 1.6, round(27/len(g)*100, 1))

print('\n=== RÖSTER PREDICERAR INTE UTFALL ===')
from scipy.stats import mannwhitneyu
c = cleared.dropna(subset=['raw_decision']).copy()
ja = c[c.raw_decision.str.contains('fullt ut|delvis', case=False)].votes.dropna()
nej = c[c.raw_decision.str.contains('Genomförs ej|Genomförs inte', case=False)].votes.dropna()
u, p = mannwhitneyu(ja, nej)
rad('medianröster genomförda', 225.0, ja.median())
rad('medianröster ej genomförda', 232.0, nej.median())
rad('Mann-Whitney p', 0.39, round(p, 2))

print('\n=== TRÖSKLAR ===')
print('  tröskeln = högsta nedröstade + 1, snappad till närmaste runda tal.')
print('  kontrollen är att högsta nedröstade ligger strax UNDER lägsta som gick vidare.')
fail = d.str.contains('för få|för lite|ej uppnådda|underskrift|inte tillräckligt', case=False)
pas = d.str.contains('utreds|bereds|beslut|gått vidare|diarieförd|genomförs|remiss|nämnd', case=False) & ~fail
for k, pastad_troskel in [('goteborg',200),('sundsvall',150),('soderhamn',90),('gavle',50),('boden',50),
                          ('karlshamn',25),('horby',15),('harjedalen',10),('nordanstig',10)]:
    mf = df[(df.kommun==k) & fail].votes.max()
    mp = df[(df.kommun==k) & pas].votes.min()
    ok = 'ok' if pd.notna(mf) and pd.notna(mp) and mf < mp else 'ÖVERLAPP'
    print(f'  {k:14s} påstådd tröskel {pastad_troskel:4d}   högsta nedröstade {mf:6.0f}   lägsta vidare {mp:6.0f}   {ok}')

print('\n=== ÖSTERSUND 25 -> 65 ===')
os_ = df[(df.kommun=='ostersund') & df.votes.notna()].votes
rad('Östersund: klarade vid 25', 191, int((os_>=25).sum()))
rad('Östersund: klarar vid 65', 55, int((os_>=65).sum()))
rad('Östersund: bortfall', 136, int((os_>=25).sum()-(os_>=65).sum()))

print('\n=== RÅDIGHET: VÄGHÅLLARFRÅGANS STORLEK ===')
vag = txt.str.contains('väg|gata|gatan|korsning|trottoar|rondell|hastighet|farthinder|fartgupp|'
                       'övergångsställe|cykelväg|cykelbana|belysning|gatlyse|busshållplats|hållplats|'
                       'parkering|p-plats', regex=True)
rad('andel som rör väg/gata %', 40.6, round(vag.mean()*100, 1))

print('\n=== UNGDOMSKONTROLLEN ===')
ung = txt.str.contains('ungdom|unga |fritidsgård|ungdomsgård|skatepark|skejt|pumptrack|gymnasie|högstadi|tonår|ungdomar', regex=True)
rad('ungdomsförslag: antal', 1051, int(ung.sum()))
rad('ungdomsförslag: medianröster', 35.0, df[ung].votes.median())
rad('alla: medianröster', 24.0, df.votes.median())
rad('ungdom andel som föll %', 30.9, round(df[ung].raw_decision.fillna('').str.contains('för få|underskrift|uppnådda', case=False).mean()*100, 1))
rad('alla andel som föll %', 42.8, round(fail.mean()*100, 1))

print('\n=== GULDMÄNGDER FÖR RETRIEVAL ===')
def key(s):
    s = re.sub(r'[^a-zåäö ]', ' ', str(s).lower())
    return ' '.join(sorted(set(w for w in s.split() if len(w) > 3)))
df['k'] = df.title.map(key)
v = df[df.k.str.len() > 6]
cross = [g.index.tolist() for _, g in v.groupby('k') if g.kommun.nunique() > 1]
within = [g.index.tolist() for _, g in v.groupby(['kommun','k']) if len(g) > 1]
rad('grupper: samma titel, olika kommun', 99, len(cross))
rad('grupper: dubbletter inom kommun', 106, len(within))
print('  OBS: guldmängderna är MIN konstruktion. Att de är rätt sort av facit')
print('  är en bedömning du behöver göra själv, inte en siffra att kontrollera.')

print('\n=== ÄMNESKLASSIFICERARE PÅ ENBART TITEL ===')
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.model_selection import cross_val_predict, StratifiedKFold
    from sklearn.metrics import accuracy_score, f1_score
    gg = df[(df.kommun=='goteborg') & df.concerns.notna()]
    gg = gg[~gg.concerns.str.contains(';')]
    pipe = make_pipeline(TfidfVectorizer(analyzer='char_wb', ngram_range=(2,5), min_df=2, sublinear_tf=True),
                         LogisticRegression(max_iter=2000, C=5, class_weight='balanced'))
    pred = cross_val_predict(pipe, gg.title.values, gg.concerns.values,
                             cv=StratifiedKFold(5, shuffle=True, random_state=0))
    rad('titel-klassificerare accuracy', 0.495, round(accuracy_score(gg.concerns, pred), 3))
    rad('titel-klassificerare macro-F1', 0.405, round(f1_score(gg.concerns, pred, average='macro'), 3))
except ImportError:
    print('  sklearn saknas, hoppar över')

print('\nRetrieval-siffrorna (BM25 0,36 vs char-TFIDF 0,61 recall@10) ligger i')
print('eval_bm25.py och eval_dense.py. Kör dem separat mot samma proposals.csv.')
