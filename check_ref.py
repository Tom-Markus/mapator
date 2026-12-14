"""Vérification indépendante : Dijkstra de scipy sur le graphe augmenté (point A → … → point B).
Usage : python3 check_ref.py graph.json pairs.json"""
import sys, json
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

recs = json.load(open(sys.argv[1]))
pairs = json.load(open(sys.argv[2]))
meta = recs[0]
N = meta['nodes']
E = [r for r in recs if isinstance(r, list) and r[0] == 'e']
u = np.array([r[1] for r in E]); v = np.array([r[2] for r in E]); fl = np.array([r[3] for r in E])
cost = {'time': np.array([r[5] for r in E]) / 10, 'dist': np.array([r[6] for r in E]) / 10}
S, T = N, N + 1
bad = checked = 0
for crit in ('time', 'dist'):
    c = cost[crit]
    for p in pairs:
        eA, tA = p['A'][0], p['A'][1]
        eB, tB = p['B'][0], p['B'][1]
        rows, cols, w = [], [], []
        f = fl & 1 > 0; b = fl & 2 > 0
        rows += list(u[f]); cols += list(v[f]); w += list(c[f])
        rows += list(v[b]); cols += list(u[b]); w += list(c[b])
        if fl[eA] & 1: rows.append(S); cols.append(v[eA]); w.append((1 - tA) * c[eA])
        if fl[eA] & 2: rows.append(S); cols.append(u[eA]); w.append(tA * c[eA])
        if fl[eB] & 1: rows.append(u[eB]); cols.append(T); w.append(tB * c[eB])
        if fl[eB] & 2: rows.append(v[eB]); cols.append(T); w.append((1 - tB) * c[eB])
        direct = np.inf
        if eA == eB:
            if tB >= tA and fl[eA] & 1: direct = (tB - tA) * c[eA]
            if tB <= tA and fl[eA] & 2: direct = min(direct, (tA - tB) * c[eA])
        w = np.array(w, float) + 1e-12            # scipy ignore les poids nuls explicites
        M = csr_matrix((w, (rows, cols)), shape=(N + 2, N + 2))
        M.sum_duplicates()
        # sum_duplicates additionne les arêtes parallèles : on garde plutôt le minimum
        from scipy.sparse import coo_matrix
        coo = coo_matrix((w, (rows, cols)), shape=(N + 2, N + 2))
        order = np.lexsort((coo.data, coo.col, coo.row))
        r_, c_, d_ = coo.row[order], coo.col[order], coo.data[order]
        keep = np.ones(len(r_), bool); keep[1:] = (r_[1:] != r_[:-1]) | (c_[1:] != c_[:-1])
        M = csr_matrix((d_[keep], (r_[keep], c_[keep])), shape=(N + 2, N + 2))
        ref = min(dijkstra(M, indices=S)[T], direct)
        got = p[crit]
        checked += 1
        if (got is None) != (not np.isfinite(ref)) or (got is not None and abs(got - ref) > 1e-6 * max(1, ref) + 1e-9 * 1e3):
            bad += 1
            if bad < 5: print('ÉCART', crit, p, 'ref', ref)
print(f'{checked} trajets vérifiés contre scipy : {bad} écarts')
