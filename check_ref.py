"""Vérification indépendante : Dijkstra de scipy sur le graphe des états (point A → … → point B),
avec les interdictions de tourner traitées par une méthode différente de celle de la page.

La page (index.html) reconnaît les motifs interdits avec un automate d'Aho-Corasick. Ici, un état est le plus long
suffixe du trajet parcouru qui est le début d'un motif interdit (au moins l'arc courant) ; à chaque arc ajouté, on
compare directement tous les suffixes aux motifs. C'est plus lent mais simple à vérifier, et sans code commun.
Usage : python3 check_ref.py graph.json pairs.json"""
import sys, json
from collections import defaultdict, deque
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

recs = json.load(open(sys.argv[1]))
pairs = json.load(open(sys.argv[2]))
meta = recs[0]
E = [r for r in recs if isinstance(r, list) and r[0] == 'e']
u = np.array([r[1] for r in E]); v = np.array([r[2] for r in E]); fl = np.array([r[3] for r in E])
cost = {'time': np.array([r[5] for r in E]) / 10, 'dist': np.array([r[6] for r in E]) / 10}
nE = len(E)

# arcs : 2e = sens u→v (si flags & 1), 2e+1 = sens v→u (si flags & 2)
def arc(s):
    return 2 * s if s >= 0 else 2 * (~s) + 1
def tail(a):
    return int(u[a >> 1] if a % 2 == 0 else v[a >> 1])
def head(a):
    return int(v[a >> 1] if a % 2 == 0 else u[a >> 1])
def exists(a):
    return a >> 1 < nE and bool(fl[a >> 1] & (1 if a % 2 == 0 else 2))

pats = set()
bad_pats = 0
for r in recs:
    if isinstance(r, list) and r[0] == 'r':
        p = tuple(arc(s) for s in r[1:])
        if len(p) < 2 or not all(exists(a) for a in p) or any(head(p[i]) != tail(p[i + 1]) for i in range(len(p) - 1)):
            bad_pats += 1
        pats.add(p)
prefixes = {p[:k] for p in pats for k in range(2, len(p))}
maxL = max((len(p) for p in pats), default=1)

outs = defaultdict(list)
for e in range(nE):
    if fl[e] & 1: outs[int(u[e])].append(2 * e)
    if fl[e] & 2: outs[int(v[e])].append(2 * e + 1)

def step(state, y):
    """état suivant après l'arc y, ou None si le trajet finit alors par un motif interdit"""
    w = state + (y,)
    for k in range(2, len(w) + 1):
        if w[-k:] in pats:
            return None
    for k in range(min(len(w), maxL - 1), 1, -1):
        if w[-k:] in prefixes:
            return w[-k:]
    return (y,)

# tous les états atteignables depuis un arc quelconque
sid = {}
order = []
dq = deque()
for e in range(nE):
    for a, ok in ((2 * e, fl[e] & 1), (2 * e + 1, fl[e] & 2)):
        if ok:
            sid[(a,)] = len(order); order.append((a,)); dq.append((a,))
rows, cols, ys = [], [], []
while dq:
    s = dq.popleft()
    for y in outs[head(s[-1])]:
        t = step(s, y)
        if t is None:
            continue
        if t not in sid:
            sid[t] = len(order); order.append(t); dq.append(t)
        rows.append(sid[s]); cols.append(sid[t]); ys.append(y)
NS = len(order)
rows = np.array(rows); cols = np.array(cols); ys = np.array(ys)
by_head = defaultdict(list)
for t, i in sid.items():
    by_head[head(t[-1])].append(t)
print(f'graphe des états : {NS} états ({NS - int((fl & 1 > 0).sum() + (fl & 2 > 0).sum())} intermédiaires), {len(rows)} enchaînements autorisés, {len(pats)} motifs interdits')

S, T = NS, NS + 1
bad = checked = 0
for crit in ('time', 'dist'):
    c = cost[crit]
    base_w = c[ys >> 1]
    for p in pairs:
        eA, tA = p['A'][0], p['A'][1]
        eB, tB = p['B'][0], p['B'][1]
        extra = {}
        def add(r_, c_, w_):
            k = (r_, c_)
            if w_ < extra.get(k, np.inf):
                extra[k] = w_
        if fl[eA] & 1: add(S, sid[(2 * eA,)], (1 - tA) * c[eA])
        if fl[eA] & 2: add(S, sid[(2 * eA + 1,)], tA * c[eA])
        for aB, wB in ((2 * eB, tB * c[eB]), (2 * eB + 1, (1 - tB) * c[eB])):
            if not exists(aB):
                continue
            for s in by_head[tail(aB)]:
                if step(s, aB) is not None:
                    add(sid[s], T, wB)
        direct = np.inf
        if eA == eB:
            if tB >= tA and fl[eA] & 1: direct = (tB - tA) * c[eA]
            if tB <= tA and fl[eA] & 2: direct = min(direct, (tA - tB) * c[eA])
        er = np.array([k[0] for k in extra], np.int64); ec = np.array([k[1] for k in extra], np.int64)
        ew = np.array(list(extra.values()), float)
        w = np.concatenate([base_w, ew]) + 1e-12            # scipy ignore les poids nuls explicites
        M = csr_matrix((w, (np.concatenate([rows, er]), np.concatenate([cols, ec]))), shape=(NS + 2, NS + 2))
        ref = min(dijkstra(M, indices=S)[T], direct)
        got = p[crit]
        checked += 1
        if (got is None) != (not np.isfinite(ref)) or (got is not None and abs(got - ref) > 1e-6 * max(1, ref) + 1e-9 * 1e3):
            bad += 1
            if bad < 5: print('ÉCART', crit, p, 'ref', ref)
print(f'motifs interdits invalides : {bad_pats}')
print(f'{checked} trajets vérifiés contre scipy : {bad} écarts')
