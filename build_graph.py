"""Construit le graphe routier (voitures) de Bruxelles + Brabant wallon + Vlaams-Brabant
à partir d'un extrait OpenStreetMap (.osm.pbf), et l'écrit en JSON (un enregistrement par ligne).

Usage : python3 build_graph.py <fichier.osm.pbf> <sortie.json> [--bbox lon1,lat1,lon2,lat2] [--simplify mètres]
Sans --bbox, la zone est l'union des 3 entités administratives (ISO3166-2 BE-BRU, BE-WBR, BE-VBR)
élargie de BUFFER_M mètres.
"""
import sys, json, math, re, time
from collections import defaultdict
import numpy as np
import osmium
import shapely
from shapely.geometry import box, Polygon, MultiPolygon
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

T0 = time.time()
def log(*a):
    print(f"[{time.time()-T0:6.1f}s]", *a, flush=True)

PBF, OUT = sys.argv[1], sys.argv[2]
BBOX = None
if '--bbox' in sys.argv:
    BBOX = [float(v) for v in sys.argv[sys.argv.index('--bbox') + 1].split(',')]

ISO = {'BE-BRU': 'bru', 'BE-WBR': 'wbr', 'BE-VBR': 'vbr'}
BUFFER_M = 3000          # routes gardées autour de la zone (pour les trajets qui frôlent la frontière)
# tolérance de simplification du tracé (dessin + accrochage) ; --simplify M pour alléger le fichier.
# Les temps et longueurs des tronçons sont calculés sur le tracé d'origine : la simplification ne les change pas.
SIMPLIFY_M = float(sys.argv[sys.argv.index('--simplify') + 1]) if '--simplify' in sys.argv else 2.0
R = 6371008.8

# ---------------------------------------------------------------- types de routes
# classe : 0 autoroute, 1 voie express, 2 principale, 3 secondaire, 4 tertiaire,
#          5 non classée, 6 résidentielle, 7 zone de rencontre, 8 bretelle d'autoroute, 9 autre bretelle
CLASS = {'motorway': 0, 'trunk': 1, 'primary': 2, 'secondary': 3, 'tertiary': 4,
         'unclassified': 5, 'residential': 6, 'living_street': 7, 'motorway_link': 8,
         'trunk_link': 9, 'primary_link': 9, 'secondary_link': 9, 'tertiary_link': 9}
# vitesse légale par défaut (km/h) si le tag maxspeed manque : [Bruxelles, Flandre, Wallonie]
DEFAULT = {0: [90, 120, 120], 1: [50, 70, 90], 2: [50, 70, 70], 3: [50, 70, 70], 4: [30, 50, 50],
           5: [30, 50, 50], 6: [30, 50, 50], 7: [20, 20, 20], 8: [50, 60, 60], 9: [50, 50, 50]}
# coefficient « vitesse réellement roulée / limitation » (carrefours, priorités, virages)
FACTOR = {0: 0.92, 1: 0.85, 2: 0.80, 3: 0.75, 4: 0.70, 5: 0.70, 6: 0.70, 7: 0.60, 8: 0.75, 9: 0.70}
ZONE_SPEED = {'BE:motorway': 120, 'BE-BRU:motorway': 90, 'BE-VLG:rural': 70, 'BE-WAL:rural': 90,
              'BE:rural': 90, 'BE:urban': 50, 'BE-VLG:urban': 50, 'BE-WAL:urban': 50,
              'BE-BRU:urban': 30, 'BE:zone30': 30, 'BE:living_street': 20, 'BE:trunk': 120,
              'walk': 6}
NO = {'no', 'private', 'agricultural', 'forestry', 'delivery', 'emergency', 'customers'}
YES = {'yes', 'designated', 'permissive', 'destination'}

def parse_speed(v):
    if not v:
        return None
    v = v.split(';')[0].strip()
    if v in ZONE_SPEED:
        return ZONE_SPEED[v]
    m = re.match(r'^(\d+(?:\.\d+)?)\s*(mph)?$', v)
    if not m:
        return None
    s = float(m.group(1)) * (1.609 if m.group(2) else 1)
    return s if 5 <= s <= 140 else None

def allowed(t):
    for k in ('motorcar', 'motor_vehicle', 'vehicle', 'access'):
        v = t.get(k)
        if v is None:
            continue
        if v in YES:
            return True
        if v in NO:
            return False
    return True

def clean_ref(s):
    return re.sub(r'\s+', '', s) if s else s

# ---------------------------------------------------------------- barrières et interdictions de tourner
# Barrière posée sur un nœud de route : la voiture ne peut pas traverser ce nœud.
# Les tags d'accès du nœud décident d'abord (même ordre que pour les routes) ; sinon le type de barrière.
BARRIER_BLOCK = {'bollard', 'block', 'jersey_barrier', 'chain', 'rope', 'bar', 'barrier_board', 'cycle_barrier',
                 'motorcycle_barrier', 'debris', 'fence', 'wall', 'log', 'planter', 'stile', 'turnstile',
                 'full-height_turnstile', 'kissing_gate', 'horse_stile', 'bus_trap', 'sump_buster', 'yes'}

def node_blocks(t):
    b = t.get('barrier')
    if not b:
        return False
    for k in ('motorcar', 'motor_vehicle', 'vehicle', 'access'):
        v = t.get(k)
        if v is None:
            continue
        if v in YES:
            return False
        if v in NO:
            return True
    return b in BARRIER_BLOCK

# Relation type=restriction : la valeur la plus précise pour les voitures gagne.
RESTR_KEYS = ('restriction:motorcar', 'restriction:motor_vehicle', 'restriction:vehicle', 'restriction')

def restriction_mode(t):
    """('no' | 'only', valeur) si la relation s'applique aux voitures en permanence, sinon (None, raison)."""
    if t.get('type') not in ('restriction', 'restriction:motorcar'):
        return None, None
    exc = set((t.get('except') or '').replace(' ', '').split(';'))
    if exc & {'motorcar', 'motor_vehicle', 'vehicle'}:
        return None, 'exception pour les voitures'
    if any(k in t for k in ('day_on', 'day_off', 'hour_on', 'hour_off')):
        return None, 'conditionnelle (horaire)'
    for k in RESTR_KEYS:
        v = t.get(k)
        if v:
            v = v.split(';')[0].strip()
            if v.endswith('_on_red'):
                return None, 'feu rouge'
            if v.startswith('no_'):
                return 'no', v
            if v.startswith('only_'):
                return 'only', v
            return None, 'valeur inconnue'
    if 'restriction:conditional' in t:
        return None, 'conditionnelle (horaire)'
    return None, 'pas pour les voitures'

# ---------------------------------------------------------------- 1. limites administratives
regions = {}
# surfaces officielles approximatives (km²), pour contrôler que la bonne limite a été prise
EXPECTED_KM2 = {'bru': 162, 'vbr': 2118, 'wbr': 1097}
if BBOX is None:
    log('lecture des limites administratives…')
    wkb = osmium.geom.WKBFactory()
    flt = osmium.filter.TagFilter(*[('ISO3166-2', k) for k in ISO])
    cands = defaultdict(list)
    for o in osmium.FileProcessor(PBF).with_areas(flt).with_filter(flt):
        if not (o.is_area() and o.tags.get('ISO3166-2') in ISO):
            continue
        code = ISO[o.tags['ISO3166-2']]
        what = f"{'relation' if not o.from_way() else 'chemin'} {o.orig_id()} « {o.tags.get('name', '?')} »"
        if o.tags.get('boundary') != 'administrative':
            log(f'  ignoré pour {code} (boundary={o.tags.get("boundary")}) : {what}')
            continue
        try:
            g = shapely.from_wkb(bytes.fromhex(wkb.create_multipolygon(o)))
        except RuntimeError as err:
            log(f'  géométrie invalide pour {code} : {what} ({err})')
            continue
        cands[code].append((g, what, o.tags.get('admin_level')))
    for code, lst in cands.items():
        # plusieurs candidats : on garde la plus grande surface (comparaison en degrés², même latitude)
        lst.sort(key=lambda c: c[0].area, reverse=True)
        regions[code] = lst[0][0]
        for g, what, lvl in lst[1:]:
            log(f'  candidat écarté pour {code} (plus petit) : {what}, admin_level={lvl}')
        log(f'  {code} : {lst[0][1]}, admin_level={lst[0][2]}')
    log('régions trouvées :', sorted(regions))
    assert len(regions) == 3, f'il faut les 3 entités BE-BRU, BE-WBR, BE-VBR ; trouvé : {sorted(regions)}'
    union = shapely.union_all(list(regions.values()))
    minx, miny, maxx, maxy = union.bounds
else:
    minx, miny, maxx, maxy = BBOX
    union = box(*BBOX)

LON0, LAT0 = (minx + maxx) / 2, (miny + maxy) / 2
KX = math.cos(math.radians(LAT0)) * R * math.pi / 180
KY = R * math.pi / 180

def proj(lon, lat):
    return (np.asarray(lon) - LON0) * KX, (np.asarray(lat) - LAT0) * KY

def to_metric(geom):
    return shapely.transform(geom, lambda c: np.column_stack(proj(c[:, 0], c[:, 1])))

union_m = to_metric(union)
zone_m = union_m.buffer(BUFFER_M, 16)
shapely.prepare(zone_m)
regions_m = {k: to_metric(g) for k, g in regions.items()}
for k, g in regions_m.items():
    shapely.prepare(g)
    km2 = g.area / 1e6
    exp = EXPECTED_KM2.get(k)
    ok = exp is None or abs(km2 / exp - 1) < 0.05
    log(f'  surface {k} : {km2:,.1f} km² (attendu ≈ {exp} km²){"" if ok else "  <-- ATTENTION : écart > 5 %"}')

# rectangle lon/lat de la zone élargie, pour écarter tôt les routes lointaines
_m = BUFFER_M / 111000 + 0.01
BB = (minx - _m / math.cos(math.radians(LAT0)), miny - _m, maxx + _m / math.cos(math.radians(LAT0)), maxy + _m)

# ---------------------------------------------------------------- 2. routes + lieux
log('lecture des routes et des lieux…')
ways = []      # (refs np.int64, lon np.float64, lat np.float64, cls, fwd, bwd, maxspeed, label, id OSM, rond-point)
places = []
barrier_nodes = set()      # nœuds-barrières infranchissables en voiture
restr_raw = []             # (id relation, mode, valeur, from, via nœuds, via chemins, to)
restr_skipped = defaultdict(int)
fp = (osmium.FileProcessor(PBF).with_locations('sparse_mem_array')
      .with_filter(osmium.filter.KeyFilter('highway', 'place', 'barrier', 'type')))
for o in fp:
    if o.is_way():
        t = o.tags
        hw = t.get('highway')
        if hw not in CLASS or t.get('area') == 'yes' or not allowed(t):
            continue
        cls = CLASS[hw]
        ow = t.get('oneway')
        if ow == 'reversible':
            continue
        fwd = bwd = True
        if ow in ('yes', 'true', '1') or (ow is None and (hw == 'motorway' or t.get('junction') in ('roundabout', 'circular'))):
            bwd = False
        elif ow == '-1' or ow == 'reverse':
            fwd = False
        try:
            locs = [(n.ref, n.lon, n.lat) for n in o.nodes]
        except osmium.InvalidLocationError:
            continue
        if len(locs) < 2:
            continue
        a = np.array(locs)
        if a[:, 1].max() < BB[0] or a[:, 1].min() > BB[2] or a[:, 2].max() < BB[1] or a[:, 2].min() > BB[3]:
            continue
        name = t.get('name:fr') if (' - ' in (t.get('name') or '') and t.get('name:fr')) else t.get('name')
        ref = clean_ref(t.get('int_ref')) if cls in (0, 8) and t.get('int_ref') else clean_ref(t.get('ref'))
        if ref and ';' in ref:
            ref = ref.split(';')[0]
        if cls in (0, 8):
            label = ref or name or ''
        else:
            label = f"{name} ({ref})" if (name and ref) else (name or ref or '')
        if not label and t.get('junction') in ('roundabout', 'circular'):
            label = 'rond-point'
        ways.append((a[:, 0].astype(np.int64), a[:, 1], a[:, 2], cls, fwd, bwd,
                     parse_speed(t.get('maxspeed')), label, o.id, t.get('junction') in ('roundabout', 'circular')))
    elif o.is_relation():
        mode, val = restriction_mode(o.tags)
        if mode is None:
            if val:
                restr_skipped[val] += 1
            continue
        fr, vn, vw, to = [], [], [], []
        for m in o.members:
            if m.role == 'from' and m.type == 'w': fr.append(m.ref)
            elif m.role == 'to' and m.type == 'w': to.append(m.ref)
            elif m.role == 'via' and m.type == 'n': vn.append(m.ref)
            elif m.role == 'via' and m.type == 'w': vw.append(m.ref)
        restr_raw.append((o.id, mode, val, fr, vn, vw, to))
    elif o.is_node():
        t = o.tags
        if node_blocks(t):
            barrier_nodes.add(o.id)
        pl = t.get('place')
        if pl in ('city', 'town', 'village', 'suburb') and t.get('name'):
            name = t.get('name')
            if ' - ' in name and t.get('name:fr'):
                name = t.get('name:fr')
            places.append((name, o.location.lon, o.location.lat, pl, int(t.get('population', '0').replace(' ', '').split(';')[0] or 0) if t.get('population', '').replace(' ', '').split(';')[0].isdigit() else 0))
log(f'{len(ways)} routes carrossables lues dans le fichier, {len(places)} lieux, '
    f'{len(barrier_nodes)} barrières infranchissables, {len(restr_raw)} interdictions de tourner pour voitures')

# ---------------------------------------------------------------- 3. découpe à la zone
keep = []
allx, ally, owner = [], [], []
for i, w in enumerate(ways):
    x, y = proj(w[1], w[2])
    allx.append(x); ally.append(y); owner.append(np.full(len(x), i))
allx = np.concatenate(allx); ally = np.concatenate(ally); owner = np.concatenate(owner)
inside = shapely.contains_xy(zone_m, allx, ally)
keep_way = np.zeros(len(ways), bool)
keep_way[owner[inside]] = True
ways = [w for w, k in zip(ways, keep_way) if k]
log(f'{len(ways)} routes dans la zone')

def region_of(x, y):
    for k in ('bru', 'vbr', 'wbr'):
        if k in regions_m and shapely.contains_xy(regions_m[k], x, y):
            return k
    if not regions_m:
        return 'vbr'
    p = shapely.points(x, y)
    return min(regions_m, key=lambda k: shapely.distance(regions_m[k], p))

REG_IDX = {'bru': 0, 'vbr': 1, 'wbr': 2}

# ---------------------------------------------------------------- 4. sommets du graphe
count = defaultdict(int)
for w in ways:
    refs = w[0]
    for r in refs:
        count[int(r)] += 1
    count[int(refs[0])] += 1
    count[int(refs[-1])] += 1
    if len(set(refs.tolist())) < len(refs):           # boucle : chaque répétition devient un sommet
        seen = set()
        for r in refs.tolist():
            if r in seen:
                count[r] += 2
            seen.add(r)
barrier_used = defaultdict(int)
for w in ways:
    for r in w[0].tolist():
        if r in barrier_nodes:
            count[r] += 2                             # la route est coupée à la barrière
            barrier_used[w[3]] += 1

vid = {}
vx, vy = [], []
def vertex(ref, x, y):
    if ref in barrier_nodes:                          # barrière : un sommet distinct par tronçon, donc pas de passage
        vx.append(x); vy.append(y)
        return len(vx) - 1
    i = vid.get(ref)
    if i is None:
        i = vid[ref] = len(vx)
        vx.append(x); vy.append(y)
    return i

def haversine(lon, lat):
    lo, la = np.radians(lon), np.radians(lat)
    d = np.sin(np.diff(la) / 2) ** 2 + np.cos(la[:-1]) * np.cos(la[1:]) * np.sin(np.diff(lo) / 2) ** 2
    return float(np.sum(2 * R * np.arcsin(np.sqrt(d))))

labels = {'': 0}
label_list = ['']
edges = []   # u, v, fwd, bwd, cls, speed_kmh(effective), length_m, label, coords(x,y metric)
way_segs = {}   # id OSM -> (liste des nœuds, [(début, fin, n° d'arête)]) pour placer les interdictions
for w in ways:
    refs, lon, lat, cls, fwd, bwd, ms, label, wid, rb = w
    segs = way_segs[wid] = (refs.tolist(), [])
    x, y = proj(lon, lat)
    reg = region_of(float(x[len(x) // 2]), float(y[len(y) // 2]))
    legal = ms if ms else DEFAULT[cls][REG_IDX[reg]]
    speed = legal * FACTOR[cls]
    li = labels.get(label)
    if li is None:
        li = labels[label] = len(label_list); label_list.append(label)
    start = 0
    for k in range(1, len(refs)):
        if count[int(refs[k])] >= 2 or k == len(refs) - 1:
            u = vertex(int(refs[start]), float(x[start]), float(y[start]))
            v = vertex(int(refs[k]), float(x[k]), float(y[k]))
            L = haversine(lon[start:k + 1], lat[start:k + 1])
            if L > 0:
                segs[1].append((start, k, len(edges)))
                edges.append((u, v, fwd, bwd, cls, speed, L, li,
                              np.column_stack([x[start:k + 1], y[start:k + 1]]), rb))
            start = k
log(f'{len(vx)} sommets, {len(edges)} arêtes avant nettoyage ; barrières sur les routes gardées, par classe : {dict(sorted(barrier_used.items()))}')

# ---------------------------------------------------------------- 5. interdictions de tourner + plus grande composante fortement connexe
# Un « arc » est un tronçon parcouru dans un sens : 2i = sens u→v de l'arête i, 2i+1 = sens v→u.
# Une interdiction devient un « motif » : une suite d'arcs consécutifs qu'aucun trajet n'a le droit d'enchaîner
# (2 arcs pour un via nœud, plus pour un via chemin ; un only_ devient un motif par sortie non autorisée).
nE = len(edges)
nV = len(vx)
EU = np.array([e[0] for e in edges], np.int64)
EV = np.array([e[1] for e in edges], np.int64)
alive = np.zeros(2 * nE, bool)
alive[0::2] = [e[2] for e in edges]
alive[1::2] = [e[3] for e in edges]
TAIL = np.empty(2 * nE, np.int64); HEAD = np.empty(2 * nE, np.int64)
TAIL[0::2] = EU; TAIL[1::2] = EV
HEAD[0::2] = EV; HEAD[1::2] = EU

def arc_into(wid, n):
    """arc du chemin wid qui arrive au nœud OSM n (n doit être un bout du chemin)"""
    w = way_segs.get(wid)
    if w is None:
        return None, 'hors zone'
    refs, segs = w
    if not segs:
        return None, 'tronçon de longueur nulle'
    if refs[0] == refs[-1]:
        return None, 'chemin fermé'
    if refs[-1] == n:
        s0, k, ei = segs[-1]
        return (2 * ei, None) if k == len(refs) - 1 else (None, 'tronçon de longueur nulle')
    if refs[0] == n:
        s0, k, ei = segs[0]
        return (2 * ei + 1, None) if s0 == 0 else (None, 'tronçon de longueur nulle')
    return None, 'via pas au bout du chemin'

def arc_out(wid, n):
    """arc du chemin wid qui part du nœud n : l'inverse de celui qui y arrive"""
    a, why = arc_into(wid, n)
    return (a ^ 1, None) if a is not None else (None, why)

def arcs_along(wid, n):
    """tous les arcs du chemin wid parcouru en entier depuis son bout n, et l'autre bout"""
    w = way_segs.get(wid)
    if w is None:
        return None, None, 'hors zone'
    refs, segs = w
    if not segs or refs[0] == refs[-1]:
        return None, None, 'chemin fermé'
    if not (segs[0][0] == 0 and segs[-1][1] == len(refs) - 1 and all(segs[i][1] == segs[i + 1][0] for i in range(len(segs) - 1))):
        return None, None, 'tronçon de longueur nulle'
    if refs[0] == n:
        return [2 * ei for _, _, ei in segs], refs[-1], None
    if refs[-1] == n:
        return [2 * ei + 1 for _, _, ei in reversed(segs)], refs[0], None
    return None, None, 'via pas au bout du chemin'

restr = []                     # ('no', [arcs]) ou ('only', [arcs avant le choix], arc imposé)
restr_bad = defaultdict(int)
for rid, mode, val, fr, vn, vw, to in restr_raw:
    if not fr or not to:
        restr_bad['membre from/to manquant'] += 1; continue
    if mode == 'only' and (len(fr) != 1 or len(to) != 1):
        restr_bad['only_ avec plusieurs from/to'] += 1; continue
    if len(fr) > 1 and len(to) > 1:
        restr_bad['plusieurs from et plusieurs to'] += 1; continue
    if len(vn) == 1 and not vw:
        via_node = vn[0]
    elif vw and not vn:
        via_node = None
    else:
        restr_bad['via invalide'] += 1; continue
    for f in fr:
        for t in to:
            if via_node is not None:
                a0, why = arc_into(f, via_node)
                if a0 is None:
                    restr_bad[why] += 1; continue
                seq, J = [a0], via_node
            else:
                wf, wv = way_segs.get(f), way_segs.get(vw[0])
                if wf is None or wv is None:
                    restr_bad['hors zone'] += 1; continue
                common = {wf[0][0], wf[0][-1]} & {wv[0][0], wv[0][-1]}
                if len(common) != 1:
                    restr_bad['via pas au bout du chemin'] += 1; continue
                J = common.pop()
                a0, why = arc_into(f, J)
                if a0 is None:
                    restr_bad[why] += 1; continue
                seq = [a0]
                for w_ in vw:
                    arcs, J2, why = arcs_along(w_, J)
                    if arcs is None:
                        break
                    seq += arcs; J = J2
                if arcs is None:
                    restr_bad[why] += 1; continue
            at, why = arc_out(t, J)
            if at is None:
                restr_bad[why] += 1; continue
            full = seq + [at]
            if any(HEAD[full[i]] != TAIL[full[i + 1]] for i in range(len(full) - 1)):
                restr_bad['barrière sur le passage'] += 1; continue
            if not all(alive[a] for a in seq):
                restr_bad['sans objet (sens unique)'] += 1; continue
            if not alive[at]:
                restr_bad['sans objet (sens unique)' if mode == 'no' else 'only_ vers un sens interdit'] += 1; continue
            restr.append(('no', full) if mode == 'no' else ('only', seq, at))
log(f'interdictions de tourner : {len(restr)} retenues sur {len(restr_raw)} ; écartées : {dict(sorted(restr_bad.items()))} ; '
    f'non applicables aux voitures : {dict(sorted(restr_skipped.items()))}')


class TrieNode:
    __slots__ = ('nxt', 'fail', 'out', 'depth', 'arc', 'sid')

    def __init__(self, depth, arc):
        self.nxt, self.fail, self.out, self.depth, self.arc, self.sid = {}, None, False, depth, arc, -1


def build_ac(patterns):
    """automate d'Aho-Corasick sur l'alphabet des arcs : reconnaît chaque motif interdit dès son dernier arc"""
    root = TrieNode(0, -1)
    for p in patterns:
        cur = root
        for a in p:
            nx = cur.nxt.get(a)
            if nx is None:
                nx = cur.nxt[a] = TrieNode(cur.depth + 1, a)
            cur = nx
        cur.out = True
    queue = []
    for c in root.nxt.values():
        c.fail = root
        queue.append(c)
    i = 0
    while i < len(queue):
        u = queue[i]; i += 1
        for y, v in u.nxt.items():
            f = u.fail
            while f is not root and y not in f.nxt:
                f = f.fail
            g = f.nxt.get(y)
            v.fail = g if (g is not None and g is not v) else root
            v.out = v.out or v.fail.out
            queue.append(v)
    return root, queue


def ac_goto(root, t, y):
    g = t
    while g is not root and y not in g.nxt:
        g = g.fail
    return g.nxt.get(y)


passe = 0
while True:
    passe += 1
    A = np.flatnonzero(alive)
    order = A[np.argsort(TAIL[A], kind='stable')]
    cnt = np.bincount(TAIL[A], minlength=nV)
    off = np.concatenate([[0], np.cumsum(cnt)])
    pats = set()
    for r in restr:
        if not all(alive[a] for a in r[1]):
            continue
        if r[0] == 'no':
            if alive[r[1][-1]]:
                pats.add(tuple(r[1]))
        else:
            n = HEAD[r[1][-1]]
            for y in order[off[n]:off[n + 1]].tolist():
                if y != r[2]:
                    pats.add(tuple(r[1]) + (y,))
    patterns = sorted(pats)
    root, tnodes = build_ac(patterns)
    virt = [t for t in tnodes if t.depth >= 2 and not t.out]
    for k, t in enumerate(virt):
        t.sid = 2 * nE + k
    S = 2 * nE + len(virt)
    # transitions ordinaires : arc x -> tout arc y qui part du bout de x (demi-tour compris)
    special = np.array(sorted(root.nxt.keys()), np.int64)
    Xd = A[~np.isin(A, special)]
    deg = cnt[HEAD[Xd]]
    rows = np.repeat(Xd, deg)
    within = np.arange(deg.sum()) - np.repeat(np.cumsum(deg) - deg, deg)
    cols = order[np.repeat(off[HEAD[Xd]], deg) + within]
    er, ec = [], []
    def add_state(sid, t, x):
        h = HEAD[x]
        for y in order[off[h]:off[h + 1]].tolist():
            r = ac_goto(root, t, y)
            if r is None or r.depth == 1:
                er.append(sid); ec.append(y)
            elif not r.out:
                er.append(sid); ec.append(r.sid)
    for x in special.tolist():
        add_state(x, root.nxt[x], x)
    for t in virt:
        add_state(t.sid, t, t.arc)
    rows = np.concatenate([rows, np.array(er, np.int64)])
    cols = np.concatenate([cols, np.array(ec, np.int64)])
    M = coo_matrix((np.ones(len(rows), np.int8), (rows, cols)), shape=(S, S)).tocsr()
    nc, lab = connected_components(M, directed=True, connection='strong')
    big = np.bincount(lab[A]).argmax()
    new = alive.copy()
    new[A] = lab[A] == big
    removed = int(alive.sum() - new.sum())
    log(f'  passe {passe} : {len(patterns)} motifs interdits, {len(virt)} états intermédiaires, '
        f'{removed} sens de circulation hors de la composante principale')
    alive = new
    if removed == 0:
        break

keepE = alive[0::2] | alive[1::2]
old2new = -np.ones(nE, np.int64)
old2new[keepE] = np.arange(int(keepE.sum()))
usedV = np.zeros(nV, bool)
usedV[EU[keepE]] = True; usedV[EV[keepE]] = True
newid = -np.ones(nV, np.int64)
newid[usedV] = np.arange(int(usedV.sum()))
edges = [(e[0], e[1], bool(alive[2 * i]), bool(alive[2 * i + 1])) + tuple(e[4:]) for i, e in enumerate(edges) if keepE[i]]
vx = np.array(vx)[usedV]; vy = np.array(vy)[usedV]
def arc_new(a):
    e = int(old2new[a >> 1])
    return e if a % 2 == 0 else ~e
restr_out = [[arc_new(a) for a in p] for p in patterns]
log(f'composante principale : {len(vx)} sommets, {len(edges)} arêtes, {len(restr_out)} motifs interdits '
    f'({int(alive.sum())} sens de circulation)')

# ---------------------------------------------------------------- 6. simplification + écriture
lines = shapely.linestrings(np.vstack([e[8] for e in edges]),
                            indices=np.repeat(np.arange(len(edges)), [len(e[8]) for e in edges]))
if SIMPLIFY_M > 0:
    lines = shapely.simplify(lines, SIMPLIFY_M, preserve_topology=False)
coords = [shapely.get_coordinates(g) for g in lines]      # --simplify 0 : tracé exact (tous les nœuds OSM)

DM = 10   # décimètres
NX = np.round(vx * DM).astype(np.int64)
NY = np.round(vy * DM).astype(np.int64)
vmax = max(e[5] for e in edges)

out = []
used_labels = sorted({e[7] for e in edges})
lmap = {old: i for i, old in enumerate(used_labels)}

def ring_records(code, geom):
    res = []
    g = shapely.simplify(geom, 25)
    polys = g.geoms if hasattr(g, 'geoms') else [g]
    for p in polys:
        for ring in [p.exterior, *p.interiors]:
            c = np.round(np.asarray(ring.coords) * DM).astype(np.int64)
            d = np.diff(c, axis=0, prepend=[[0, 0]])
            res.append(['b', code] + d.ravel().tolist())
    return res

meta = {'type': 'meta', 'source': 'OpenStreetMap', 'licence': 'ODbL',
        'lon0': LON0, 'lat0': LAT0, 'kx': KX, 'ky': KY, 'unit': 'decimetre',
        'vmax_kmh': vmax, 'nodes': int(len(vx)), 'edges': len(edges),
        'labels': len(used_labels), 'restrictions': len(restr_out), 'simplify_m': SIMPLIFY_M,
        'fields_node': ['n', 'x', 'y'],
        'fields_roundabout': ['o', 'n° des tronçons de rond-point…'],
        'fields_restriction': ['r', 'arcs interdits à la suite (n° d\'arête = sens u→v, ~n° = sens v→u)'],
        'fields_edge': ['e', 'u', 'v', 'flags(1=sens u→v, 2=sens v→u)', 'classe', 'temps_ds', 'longueur_dm', 'nom', 'tracé dx,dy…'],
        'built': time.strftime('%Y-%m-%d')}
out.append(json.dumps(meta, ensure_ascii=False))
for l in used_labels:
    out.append(json.dumps(['s', label_list[l]], ensure_ascii=False))
for code, g in regions_m.items():
    for r in ring_records(code, g):
        out.append(json.dumps(r, separators=(',', ':')))
rank = {'city': 0, 'town': 1, 'suburb': 2, 'village': 3}
pl_out = []
for name, lon, lat, pl, pop in places:
    x, y = proj(lon, lat)
    if shapely.contains_xy(union_m, float(x), float(y)):
        pl_out.append((rank[pl], -pop, name, int(round(float(x) * DM)), int(round(float(y) * DM))))
pl_out.sort()
for r, negpop, name, x, y in pl_out:
    out.append(json.dumps(['p', name, x, y, r, -negpop], ensure_ascii=False, separators=(',', ':')))
for i in range(len(vx)):
    out.append(f'["n",{NX[i]},{NY[i]}]')
for e, c in zip(edges, coords):
    u, v, f, b, cls, speed, L, li = e[:8]
    nu, nv = int(newid[u]), int(newid[v])
    t_ds = math.ceil(L / (speed / 3.6) * 10)
    l_dm = math.ceil(L * 10)
    mid = np.round(c[1:-1] * DM).astype(np.int64)
    prev = np.array([[NX[nu], NY[nu]]])
    d = np.diff(np.vstack([prev, mid]), axis=0).ravel().tolist() if len(mid) else []
    flags = (1 if f else 0) | (2 if b else 0)
    out.append('["e",' + ','.join(map(str, [nu, nv, flags, cls, t_ds, l_dm, lmap[li]] + d)) + ']')
for p in restr_out:
    out.append('["r",' + ','.join(map(str, p)) + ']')
# tronçons de rond-point (pour les consignes « prendre la 2e sortie ») : une liste à part, les tronçons ne changent pas
out.append(json.dumps(['o'] + [i for i, e in enumerate(edges) if e[9]], separators=(',', ':')))

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('[\n' + ',\n'.join(out) + '\n]\n')
pts = sum(len(c) for c in coords)
log(f'écrit {OUT} : {len(vx)} sommets, {len(edges)} arêtes, {pts} points de tracé, vmax {vmax:.1f} km/h')
log(f'interdits écrits : {len(restr_out)} motifs ({sum(1 for p in restr_out if len(p) > 2)} sur plusieurs tronçons), '
    f'{sum(barrier_used.values())} barrières infranchissables sur les routes, simplify {SIMPLIFY_M:g} m')
