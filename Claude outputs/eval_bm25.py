import pandas as pd, numpy as np, re, math
from collections import Counter, defaultdict

df = pd.read_csv('proposals.csv')
df['kommun'] = df.municipality_safe_name.str.rsplit('-', n=1).str[0]
df = df.reset_index(drop=True)

SW = set("och att det som en för med den till av på är de inte har vi om ett man kan så vid från men eller där när alla även vara sig detta denna dessa vad hur samt mycket flera andra göra bli blir".split())
def tok(s):
    s = str(s).lower()
    s = re.sub(r'[^a-zåäöé0-9 ]', ' ', s)
    return [w for w in s.split() if len(w) > 2 and w not in SW]

# --- index over title + description ---
docs = [tok(f"{t} {d}") for t, d in zip(df.title.fillna(''), df.description.fillna(''))]
N = len(docs)
avgdl = sum(len(d) for d in docs) / N
dfreq = Counter()
for d in docs:
    dfreq.update(set(d))
idf = {w: math.log(1 + (N - c + 0.5) / (c + 0.5)) for w, c in dfreq.items()}
inv = defaultdict(list)
for i, d in enumerate(docs):
    tf = Counter(d); L = len(d)
    for w, f in tf.items():
        inv[w].append((i, f, L))

k1, b = 1.5, 0.75
def search(qtoks, exclude=None, kommun_mask=None, topk=10):
    sc = defaultdict(float)
    for w in set(qtoks):
        if w not in inv: continue
        iw = idf[w]
        for i, f, L in inv[w]:
            if exclude is not None and i in exclude: continue
            sc[i] += iw * (f * (k1 + 1)) / (f + k1 * (1 - b + b * L / avgdl))
    return sorted(sc.items(), key=lambda x: -x[1])[:topk]

# --- gold sets ---
def key(s):
    s = str(s).lower(); s = re.sub(r'[^a-zåäö ]', ' ', s)
    return ' '.join(sorted(set(w for w in s.split() if len(w) > 3)))
df['k'] = df.title.map(key)
valid = df[df.k.str.len() > 6]

groups_cross = [g.index.tolist() for _, g in valid.groupby('k') if g.kommun.nunique() > 1]
groups_within = [g.index.tolist() for (km, k), g in valid.groupby(['kommun', 'k']) if len(g) > 1]

def evaluate(groups, use_desc_only, cross_only, ks=(1,5,10,20)):
    hits = {k: 0 for k in ks}; rr = []; n = 0
    for grp in groups:
        for q in grp:
            if use_desc_only:
                dsc = df.at[q, 'description']
                if not isinstance(dsc, str) or len(dsc) < 60: continue
                qt = tok(dsc)
            else:
                qt = tok(df.at[q, 'title'])
            if len(qt) < 2: continue
            rel = set(grp) - {q}
            if cross_only:
                rel = {r for r in rel if df.at[r, 'kommun'] != df.at[q, 'kommun']}
            if not rel: continue
            res = [i for i, _ in search(qt, exclude={q}, topk=max(ks))]
            n += 1
            for k in ks:
                if rel & set(res[:k]): hits[k] += 1
            rank = next((j+1 for j, i in enumerate(res) if i in rel), None)
            rr.append(1/rank if rank else 0.0)
    return n, {k: hits[k]/n for k in ks}, float(np.mean(rr))

print("BM25-baslinje (titel+beskrivning indexerat)\n")
for label, groups, desc_only, cross in [
    ("A. Dubblett inom kommun — fraga = titel", groups_within, False, False),
    ("B. Samma forslag i annan kommun — fraga = titel", groups_cross, False, True),
    ("C. SVART: fraga = endast beskrivning -> hitta samma forslag i ANNAN kommun", groups_cross, True, True),
    ("D. SVART: fraga = endast beskrivning -> hitta dubblett inom kommun", groups_within, True, False),
]:
    n, rec, mrr = evaluate(groups, desc_only, cross)
    print(f"{label}\n  n={n}  recall@1={rec[1]:.2f}  @5={rec[5]:.2f}  @10={rec[10]:.2f}  @20={rec[20]:.2f}  MRR={mrr:.3f}\n")
