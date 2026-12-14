"""Génère un petit .osm.pbf synthétique pour tester build_graph.py hors ligne.
- 3 relations boundary=administrative avec ISO3166-2 BE-BRU / BE-VBR / BE-WBR,
  dont Bruxelles en enclave (trou) dans le Vlaams-Brabant et une frontière partagée VBR/WBR,
  chaque frontière étant faite de plusieurs chemins comme dans OSM ;
- des leurres : un nœud place=state avec ISO3166-2=BE-BRU et une relation boundary=statistical BE-BRU ;
- une grille de routes de toutes classes, avec sens uniques, maxspeed, accès interdits, rond-point,
  boucle, aire piétonne, et points intermédiaires légèrement décalés (pour la simplification) ;
- des barrières (potelets, barrières privées ou ouvertes) sur des points intermédiaires ;
- des interdictions de tourner (via nœud et via chemin, no_ et only_, no_entry, demi-tour) et des leurres
  (poids lourds seulement, exception pour les voitures, conditionnelle, via au milieu d'un chemin).
Usage : python3 make_synth.py sortie.osm.pbf
"""
import sys, random, os
import osmium
from osmium.osm.mutable import Node, Way, Relation

random.seed(7)
out = sys.argv[1]
if os.path.exists(out):
    os.remove(out)
w = osmium.SimpleWriter(out)

nid = [0]
nodes = []
def node(lon, lat, tags=None):
    nid[0] += 1
    nodes.append(Node(id=nid[0], location=(round(lon, 7), round(lat, 7)), tags=tags or {}))
    return nid[0]

# ---------------- limites (rectangles simplifiés)
# BRU : 4.25–4.48 × 50.77–50.92 ; VBR : 4.00–5.20 × 50.75–51.05 avec BRU en trou ; WBR : 4.00–5.20 × 50.55–50.75
def ring_pts(x0, y0, x1, y1, n=8):
    pts = []
    for i in range(n): pts.append((x0 + (x1 - x0) * i / n, y0))
    for i in range(n): pts.append((x1, y0 + (y1 - y0) * i / n))
    for i in range(n): pts.append((x1 - (x1 - x0) * i / n, y1))
    for i in range(n): pts.append((x0, y1 - (y1 - y0) * i / n))
    return pts

bru_ids = [node(x, y) for x, y in ring_pts(4.25, 50.77, 4.48, 50.92)]
# frontière commune VBR/WBR à lat 50.75, de 4.00 à 5.20
shared = [node(4.00 + 1.2 * i / 20, 50.75) for i in range(21)]
vbr_north = [shared[-1]] + [node(5.20, 50.75 + 0.3 * i / 6) for i in range(1, 7)] + \
            [node(5.20 - 1.2 * i / 12, 51.05) for i in range(1, 13)] + \
            [node(4.00, 51.05 - 0.3 * i / 6) for i in range(1, 6)] + [shared[0]]
wbr_south = [shared[-1]] + [node(5.20, 50.75 - 0.2 * i / 4) for i in range(1, 5)] + \
            [node(5.20 - 1.2 * i / 12, 50.55) for i in range(1, 13)] + \
            [node(4.00, 50.55 + 0.2 * i / 4) for i in range(1, 4)] + [shared[0]]
state_node = node(4.36, 50.85, {'place': 'state', 'name': 'Région de Bruxelles-Capitale', 'ISO3166-2': 'BE-BRU'})
decoy_ids = [node(x, y) for x, y in ring_pts(4.30, 50.80, 4.32, 50.81, 2)]

# ---------------- grille de routes : lon 3.90–5.30, lat 50.48–51.12, pas 0.01°
LONS = [round(3.90 + 0.01 * i, 4) for i in range(141)]
LATS = [round(50.48 + 0.01 * j, 4) for j in range(65)]
grid = {}
for j, la in enumerate(LATS):
    for i, lo in enumerate(LONS):
        grid[i, j] = node(lo + random.uniform(-0.0008, 0.0008), la + random.uniform(-0.0005, 0.0005))

def mids(a, b, k=3):
    """k points intermédiaires légèrement décalés entre deux nœuds de grille"""
    la, lb = nodes[a - 1].location, nodes[b - 1].location
    res = []
    for q in range(1, k + 1):
        t = q / (k + 1)
        r = random.random()
        tags = ({'barrier': 'bollard'} if r < 0.004 else {'barrier': 'gate', 'access': 'private'} if r < 0.006 else
                {'barrier': 'gate'} if r < 0.008 else {'barrier': 'bollard', 'motor_vehicle': 'yes'} if r < 0.009 else
                {'barrier': 'kerb'} if r < 0.010 else None)
        res.append(node(la[0] + (lb[0] - la[0]) * t + random.uniform(-0.00003, 0.00003),
                        la[1] + (lb[1] - la[1]) * t + random.uniform(-0.00003, 0.00003), tags))
    return res

places = [('Bruxelles - Brussel', 'Bruxelles', 4.352, 50.846, 'city', '1222637'),
          ('Leuven', None, 4.70, 50.88, 'city', '102275'),
          ('Wavre', None, 4.61, 50.717, 'town', '34000'),
          ('Louvain-la-Neuve', None, 4.615, 50.668, 'suburb', ''),
          ('Ixelles - Elsene', 'Ixelles', 4.37, 50.83, 'suburb', '87000'),
          ('Halle', None, 4.23, 50.735, 'town', '40 000'),
          ('Nivelles', None, 4.33, 50.597, 'town', '28000'),
          ('Tienen', None, 4.94, 50.807, 'town', '35000'),
          ('Lille (hors zone)', None, 3.06, 50.63, 'city', '230000')]
for name, fr, lo, la, pl, pop in places:
    t = {'place': pl, 'name': name}
    if fr: t['name:fr'] = fr
    if pop: t['population'] = pop
    node(lo, la, t)

wid = [0]
ways = []
def way(refs, tags):
    wid[0] += 1
    ways.append(Way(id=wid[0], nodes=refs, tags=tags))
    return wid[0]

# limites
w_bru = way(bru_ids + [bru_ids[0]], {})
w_shared = way(shared, {})
w_vn = way(vbr_north, {})
w_ws = way(wbr_south, {})
w_decoy = way(decoy_ids + [decoy_ids[0]], {})

hway, vway = {}, {}   # (ligne, colonne de début) -> id du chemin horizontal ; (colonne, ligne de début) -> vertical
CLS = ['residential', 'tertiary', 'unclassified', 'secondary', 'residential', 'living_street', 'primary', 'residential']
for j in range(len(LATS)):
    for i0 in range(0, len(LONS) - 1, 5):
        i1 = min(i0 + 5, len(LONS) - 1)
        refs = []
        for i in range(i0, i1):
            refs += [grid[i, j]] + mids(grid[i, j], grid[i + 1, j])
        refs.append(grid[i1, j])
        hw = 'primary' if j % 10 == 0 else 'secondary' if j % 5 == 0 else CLS[(i0 // 5 + j) % len(CLS)]
        t = {'highway': hw, 'name': f'Rue H{j}-{i0}'}
        r = random.random()
        if r < 0.12: t['oneway'] = 'yes'
        elif r < 0.16: t['oneway'] = '-1'
        elif r < 0.18: t['access'] = 'private'
        elif r < 0.19: t['oneway'] = 'reversible'
        if random.random() < 0.3: t['maxspeed'] = random.choice(['30', '50', '70', 'BE-VLG:urban', 'BE:zone30', '90'])
        if j % 10 == 0: t['ref'] = f'N {j}'
        hway[j, i0] = way(refs, t)
for i in range(len(LONS)):
    for j0 in range(0, len(LATS) - 1, 4):
        j1 = min(j0 + 4, len(LATS) - 1)
        refs = []
        for j in range(j0, j1):
            refs += [grid[i, j]] + mids(grid[i, j], grid[i, j + 1], 2)
        refs.append(grid[i, j1])
        hw = 'trunk' if i % 20 == 0 else 'tertiary' if i % 4 == 0 else CLS[(j0 // 4 + i) % len(CLS)]
        t = {'highway': hw}
        if random.random() < 0.5: t['name'] = f'Avenue V{i}-{j0}'
        r = random.random()
        if r < 0.12: t['oneway'] = 'yes'
        elif r < 0.15: t['motor_vehicle'] = 'no'
        elif r < 0.16: t['motor_vehicle'] = 'destination'
        vway[i, j0] = way(refs, t)

# autoroute en diagonale (deux chaussées), avec bretelles reliant la grille
diag = [(i, int(i * 64 / 140)) for i in range(0, 141, 2)]
mw_n = [node(LONS[i] + 0.003, LATS[j] + 0.002) for i, j in diag]
mw_s = [node(LONS[i] + 0.003, LATS[j] - 0.002) for i, j in diag]
way(mw_n, {'highway': 'motorway', 'ref': 'E 40', 'int_ref': 'E 40;E 314'})
way(list(reversed(mw_s)), {'highway': 'motorway', 'ref': 'A 3'})
for k in range(3, len(diag) - 3, 8):
    i, j = diag[k]
    way([grid[i, j], mw_n[k]], {'highway': 'motorway_link', 'oneway': 'yes'})
    way([mw_n[k + 1], grid[diag[k + 1][0], diag[k + 1][1]]], {'highway': 'motorway_link', 'oneway': 'yes'})
    way([grid[i, j], mw_s[k + 1]], {'highway': 'motorway_link', 'oneway': 'yes'})
    way([mw_s[k], grid[diag[k][0], diag[k][1]]], {'highway': 'motorway_link', 'oneway': 'yes'})

# rond-point fermé sans oneway explicite, et boucle (raquette)
c = grid[46, 37]
rp = [node(4.36 + 0.0015 * dx, 50.85 + 0.001 * dy) for dx, dy in [(1, 0), (0, 1), (-1, 0), (0, -1)]]
way(rp + [rp[0]], {'highway': 'primary', 'junction': 'roundabout'})
way([c, rp[2]], {'highway': 'residential'})
loop = [node(4.70 + 0.002 * dx, 50.88 + 0.002 * dy) for dx, dy in [(0, 0), (1, 1), (2, 0), (1, -1)]]
way([grid[80, 40]] + loop + [loop[0]], {'highway': 'residential', 'name': 'Clos de la Boucle'})
way(loop[:1] + [grid[80, 40]], {'highway': 'residential'})
# aire piétonne et route hors zone isolée
way([grid[60, 30], grid[61, 30], grid[61, 31], grid[60, 31], grid[60, 30]], {'highway': 'residential', 'area': 'yes'})
iso = [node(4.5 + 0.001 * q, 50.7) for q in range(4)]
way(iso, {'highway': 'service'})

for n in nodes: w.add_node(n)
for x in ways: w.add_way(x)
def member(t, r, role): return (t, r, role)
# interdictions de tourner aux carrefours en croix (bouts de chemins horizontaux et verticaux)
restr = []
def rel_restr(tags, fr, to, via_n=None, via_w=()):
    m = [member('w', f, 'from') for f in fr]
    m += [member('n', via_n, 'via')] if via_n else [member('w', v, 'via') for v in via_w]
    m += [member('w', t, 'to') for t in to]
    restr.append((m, dict(tags, type='restriction')))
crosses = [(i, j) for i in range(5, 136, 5) for j in range(4, 61, 4)]
random.shuffle(crosses)
for i, j in crosses[:220]:
    W, E, S, N = hway[j, i - 5], hway[j, i], vway[i, j - 4], vway[i, j]
    c = grid[i, j]
    k = random.random()
    if k < 0.25: rel_restr({'restriction': 'no_left_turn'}, [W], [N], c)
    elif k < 0.40: rel_restr({'restriction': 'only_straight_on'}, [S], [N], c)
    elif k < 0.50: rel_restr({'restriction': 'no_u_turn'}, [E], [E], c)
    elif k < 0.58: rel_restr({'restriction': 'no_entry'}, [W, S], [E], c)
    elif k < 0.64: rel_restr({'restriction': 'only_right_turn'}, [N], [W], c)
    elif k < 0.80 and (i + 5, j) in grid and i + 5 <= 135:      # via chemin : W puis E jusqu'à la croix suivante, puis vers le nord
        rel_restr({'restriction': 'no_left_turn'}, [W], [vway[i + 5, j]], via_w=[E])
    elif k < 0.84: rel_restr({'restriction:hgv': 'no_left_turn'}, [W], [N], c)           # leurre : poids lourds
    elif k < 0.88: rel_restr({'restriction': 'no_right_turn', 'except': 'motorcar;bicycle'}, [S], [E], c)
    elif k < 0.92: rel_restr({'restriction:conditional': 'no_left_turn @ (Mo-Fr 07:00-09:00)'}, [E], [S], c)
    elif k < 0.96: rel_restr({'restriction:motorcar': 'no_straight_on', 'restriction': 'no_left_turn'}, [W], [E], c)
    else: rel_restr({'restriction': 'no_left_turn'}, [W], [N], grid[i - 2, j])           # invalide : via au milieu
rels = [
    Relation(id=1, members=[member('w', w_bru, 'outer')],
             tags={'type': 'boundary', 'boundary': 'administrative', 'admin_level': '4', 'name': 'Région de Bruxelles-Capitale - Brussels Hoofdstedelijk Gewest', 'ISO3166-2': 'BE-BRU'}),
    Relation(id=2, members=[member('w', w_vn, 'outer'), member('w', w_shared, 'outer'), member('w', w_bru, 'inner'), member('n', state_node, 'label')],
             tags={'type': 'boundary', 'boundary': 'administrative', 'admin_level': '6', 'name': 'Vlaams-Brabant', 'ISO3166-2': 'BE-VBR'}),
    Relation(id=3, members=[member('w', w_shared, 'outer'), member('w', w_ws, 'outer')],
             tags={'type': 'boundary', 'boundary': 'administrative', 'admin_level': '6', 'name': 'Brabant wallon', 'ISO3166-2': 'BE-WBR'}),
    # leurre : même code ISO mais limite statistique minuscule (placée après la vraie dans le fichier)
    Relation(id=4, members=[member('w', w_decoy, 'outer')],
             tags={'type': 'boundary', 'boundary': 'statistical', 'name': 'Leurre', 'ISO3166-2': 'BE-BRU'}),
]
rels += [Relation(id=100 + k, members=m, tags=t) for k, (m, t) in enumerate(restr)]
for r in rels: w.add_relation(r)
w.close()
print(f'{len(nodes)} nœuds, {len(ways)} chemins, {len(rels)} relations -> {out}')
