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
ways = []      # (refs np.int64, lon np.float64, lat np.float64, cls, fwd, bwd, maxspeed, label)
places = []
fp = (osmium.FileProcessor(PBF).with_locations('sparse_mem_array')
      .with_filter(osmium.filter.KeyFilter('highway', 'place')))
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
                     parse_speed(t.get('maxspeed')), label))
    elif o.is_node():
        t = o.tags
        pl = t.get('place')
        if pl in ('city', 'town', 'village', 'suburb') and t.get('name'):
            name = t.get('name')
            if ' - ' in name and t.get('name:fr'):
                name = t.get('name:fr')
            places.append((name, o.location.lon, o.location.lat, pl, int(t.get('population', '0').replace(' ', '').split(';')[0] or 0) if t.get('population', '').replace(' ', '').split(';')[0].isdigit() else 0))
log(f'{len(ways)} routes carrossables lues dans le fichier, {len(places)} lieux')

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

vid = {}
vx, vy = [], []
def vertex(ref, x, y):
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
for w in ways:
    refs, lon, lat, cls, fwd, bwd, ms, label = w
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
                edges.append((u, v, fwd, bwd, cls, speed, L, li,
                              np.column_stack([x[start:k + 1], y[start:k + 1]])))
            start = k
log(f'{len(vx)} sommets, {len(edges)} arêtes avant nettoyage')

# ---------------------------------------------------------------- 5. plus grande composante fortement connexe
rows, cols = [], []
for u, v, f, b, *_ in edges:
    if f: rows.append(u); cols.append(v)
    if b: rows.append(v); cols.append(u)
n = len(vx)
G = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n)).tocsr()
nc, lab = connected_components(G, directed=True, connection='strong')
big = np.bincount(lab).argmax()
keepv = lab == big
edges = [e for e in edges if keepv[e[0]] and keepv[e[1]]]
newid = -np.ones(n, np.int64)
newid[np.where(keepv)[0]] = np.arange(keepv.sum())
vx = np.array(vx)[keepv]; vy = np.array(vy)[keepv]
log(f'composante principale : {len(vx)} sommets, {len(edges)} arêtes ({nc} composantes au départ)')

# ---------------------------------------------------------------- 6. simplification + écriture
lines = shapely.linestrings(np.vstack([e[8] for e in edges]),
                            indices=np.repeat(np.arange(len(edges)), [len(e[8]) for e in edges]))
simp = shapely.simplify(lines, SIMPLIFY_M, preserve_topology=False)
coords = [shapely.get_coordinates(g) for g in simp]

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
        'labels': len(used_labels),
        'fields_node': ['n', 'x', 'y'],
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

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('[\n' + ',\n'.join(out) + '\n]\n')
pts = sum(len(c) for c in coords)
log(f'écrit {OUT} : {len(vx)} sommets, {len(edges)} arêtes, {pts} points de tracé, vmax {vmax:.1f} km/h')
