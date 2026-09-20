import pandas as pd, numpy as np, re, math
from collections import Counter, defaultdict
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize

df = pd.read_csv('proposals.csv')
df['kommun'] = df.municipality_safe_name.str.rsplit('-', n=1).str[0]
df = df.reset_index(drop=True)
text = (df.title.fillna('') + ' . ' + df.description.fillna('')).str.lower().values
N = len(df)

SW = set("och att det som en for den till av pa ar de inte har vi om ett man kan sa vid fran men eller dar nar alla aven vara sig detta denna dessa vad hur samt mycket flera andra gora bli blir".split())
def tok(s):
    s = re.sub(r'[^a-zåäöé0-9 ]', ' ', str(s).lower())
    return [w for w in s.split() if len(w) > 2 and w not in SW]

# ---------- BM25 ----------
docs = [tok(t) for t in text]
avgdl = sum(len(d) for d in docs) / N
dfr = Counter()
for d in docs: dfr.update(set(d))
idf = {w: math.log(1 + (N - c + .5) / (c + .5)) for w, c in dfr.items()}
inv = defaultdict(list)
for i, d in enumerate(docs):
    tf = Counter(d); L = len(d)
    for w, f in tf.items(): inv[w].append((i, f, L))
def bm25(q, topk):
    sc = defaultdict(float)
    for w in set(q):
        if w not in inv: continue
        iw = idf[w]
        for i, f, L in inv[w]:
            sc[i] += iw * (f * 2.5) / (f + 1.5 * (.25 + .75 * L / avgdl))
    return [i for i, _ in sorted(sc.items(), key=lambda x: -x[1])[:topk]]

# ---------- char TF-IDF (morfologi) ----------
print('bygger char-tfidf ...', flush=True)
vec_c = TfidfVectorizer(analyzer='char_wb', ngram_range=(3,5), min_df=3, max_features=300000, sublinear_tf=True)
Xc = normalize(vec_c.fit_transform(text))

# ---------- LSA (dense) ----------
print('bygger LSA ...', flush=True)
svd = TruncatedSVD(n_components=300, random_state=0)
Xd = normalize(svd.fit_transform(Xc))
print(f'  forklarad varians: {svd.explained_variance_ratio_.sum():.2f}', flush=True)

def topk_sparse(qtext, topk):
    q = normalize(vec_c.transform([qtext]))
    s = (Xc @ q.T).toarray().ravel()
    return np.argpartition(-s, topk+1)[:topk+1][np.argsort(-s[np.argpartition(-s, topk+1)[:topk+1]])]
def topk_dense(qtext, topk):
    q = normalize(svd.transform(normalize(vec_c.transform([qtext]))))
    s = (Xd @ q.T).ravel()
    return np.argpartition(-s, topk+1)[:topk+1][np.argsort(-s[np.argpartition(-s, topk+1)[:topk+1]])]

def rrf(lists, topk, k=60):
    sc = defaultdict(float)
    for L in lists:
        for r, i in enumerate(L): sc[i] += 1.0 / (k + r + 1)
    return [i for i, _ in sorted(sc.items(), key=lambda x: -x[1])[:topk]]

# ---------- guldmangder ----------
def key(s):
    s = re.sub(r'[^a-zåäö ]', ' ', str(s).lower())
    return ' '.join(sorted(set(w for w in s.split() if len(w) > 3)))
df['k'] = df.title.map(key)
v = df[df.k.str.len() > 6]
G_cross  = [g.index.tolist() for _, g in v.groupby('k') if g.kommun.nunique() > 1]
G_within = [g.index.tolist() for _, g in v.groupby(['kommun','k']) if len(g) > 1]

KS = (1,5,10,20); POOL = 40
def run(groups, cross_only, label):
    stats = {m: {'h': {k:0 for k in KS}, 'rr': []} for m in ['BM25','char-TFIDF','LSA','hybrid']}
    n = 0
    for grp in groups:
        for q in grp:
            d = df.at[q, 'description']
            if not isinstance(d, str) or len(d) < 60: continue
            rel = set(grp) - {q}
            if cross_only: rel = {r for r in rel if df.at[r,'kommun'] != df.at[q,'kommun']}
            if not rel: continue
            qt = d.lower()
            r_b = [i for i in bm25(tok(d), POOL) if i != q][:POOL]
            r_c = [i for i in topk_sparse(qt, POOL) if i != q][:POOL]
            r_d = [i for i in topk_dense(qt, POOL) if i != q][:POOL]
            r_h = [i for i in rrf([r_b, r_c, r_d], POOL) if i != q][:POOL]
            n += 1
            for m, res in [('BM25',r_b),('char-TFIDF',r_c),('LSA',r_d),('hybrid',r_h)]:
                for k in KS:
                    if rel & set(res[:k]): stats[m]['h'][k] += 1
                rank = next((j+1 for j,i in enumerate(res) if i in rel), None)
                stats[m]['rr'].append(1/rank if rank else 0.0)
    print(f'\n{label}   (n={n})')
    print(f'{"metod":12s} {"@1":>6s} {"@5":>6s} {"@10":>6s} {"@20":>6s} {"MRR":>7s}')
    for m in ['BM25','char-TFIDF','LSA','hybrid']:
        h = stats[m]['h']
        print(f'{m:12s} ' + ' '.join(f'{h[k]/n:6.2f}' for k in KS) + f' {np.mean(stats[m]["rr"]):7.3f}')

run(G_cross,  True,  'C. Fraga = bara beskrivningen  ->  samma forslag i ANNAN kommun')
run(G_within, False, 'D. Fraga = bara beskrivningen  ->  dubblett inom samma kommun')
