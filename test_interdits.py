"""Test du sens des interdictions de tourner et des barrières, sur un quartier construit à la main
dont on connaît la bonne réponse.

Quartier : 3 × 3 carrefours J(x, y), reliés par des rues à double sens H(x, y) (de J(x, y) à J(x+1, y))
et V(x, y) (de J(x, y) à J(x, y+1)). Carrefour central C = J(1, 1).
Interdictions et barrières posées, et ce qu'on vérifie :
  1. no_left_turn de H01 (arrivée par l'ouest) vers V11 (nord) via C : interdit dans ce sens, permis en sens inverse ;
  2. only_straight_on de V10 (sud) vers V11 (nord) via C : tourner vers H11 (est) est interdit, tout droit permis ;
  3. no_left_turn via chemin : H00 puis H10 puis V20 interdit ; H10 puis V20 seul reste permis ;
  4. potelet au milieu de V21 : on ne passe pas, il faut contourner ;
  5. leurre restriction:hgv (poids lourds) de H11 vers V10 : aucun effet pour une voiture ;
  6. barrière privée sur H02 (coupe la rue) ; barrière ouverte sur H12 (ne coupe rien).
Usage : python3 test_interdits.py   (sortie 0 si tout est bon)"""
import os, sys, json, subprocess, tempfile
import osmium
from osmium.osm.mutable import Node, Way, Relation

here = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(prefix='interdits_')
pbf, out = os.path.join(tmp, 'quartier.osm.pbf'), os.path.join(tmp, 'graph.json')

nodes, ways, rels = [], [], []
def node(lon, lat, tags=None):
    nodes.append(Node(id=len(nodes) + 1, location=(lon, lat), tags=tags or {}))
    return len(nodes)
J = {(x, y): node(4.50 + 0.003 * x, 50.80 + 0.002 * y) for x in range(3) for y in range(3)}
MID_TAGS = {'V21': {'barrier': 'bollard'}, 'H02': {'barrier': 'gate', 'access': 'private'}, 'H12': {'barrier': 'gate'}}
wid = {}
def street(name, a, b):
    la, lb = nodes[J[a] - 1].location, nodes[J[b] - 1].location
    m = node((la[0] + lb[0]) / 2, (la[1] + lb[1]) / 2, MID_TAGS.get(name))
    ways.append(Way(id=len(ways) + 1, nodes=[J[a], m, J[b]], tags={'highway': 'residential', 'name': name}))
    wid[name] = len(ways)
for y in range(3):
    for x in range(2):
        street(f'H{x}{y}', (x, y), (x + 1, y))
for x in range(3):
    for y in range(2):
        street(f'V{x}{y}', (x, y), (x, y + 1))
def restriction(tags, fr, to, via_node=None, via_way=None):
    m = [('w', wid[fr], 'from'), ('n', via_node, 'via') if via_node else ('w', wid[via_way], 'via'), ('w', wid[to], 'to')]
    rels.append(Relation(id=len(rels) + 1, members=m, tags=dict(tags, type='restriction')))
C = J[1, 1]
restriction({'restriction': 'no_left_turn'}, 'H01', 'V11', via_node=C)
restriction({'restriction': 'only_straight_on'}, 'V10', 'V11', via_node=C)
restriction({'restriction': 'no_left_turn'}, 'H00', 'V20', via_way='H10')
restriction({'restriction:hgv': 'no_left_turn'}, 'H11', 'V10', via_node=C)
w = osmium.SimpleWriter(pbf)
for n in nodes: w.add_node(n)
for x in ways: w.add_way(x)
for r in rels: w.add_relation(r)
w.close()

b = subprocess.run([sys.executable, os.path.join(here, 'build_graph.py'), pbf, out, '--bbox', '4.49,50.79,4.52,50.81', '--simplify', '0'],
                   capture_output=True, text=True)
print(b.stdout.strip().splitlines()[-1] if b.returncode == 0 else b.stdout + b.stderr)
if b.returncode != 0:
    sys.exit(1)

JS = r"""
const fs = require('fs');
const html = fs.readFileSync(process.argv[2] + '/index.html', 'utf8');
const core = html.split('/*CORE-START*/')[1].split('/*CORE-END*/')[0];
const C = new Function('performance', core + '; return { parseGraph, route, slicePiece };')(require('perf_hooks').performance);
const G = C.parseGraph(JSON.parse(fs.readFileSync(process.argv[3], 'utf8')));
const byName = n => { const r = []; for (let e = 0; e < G.E; e++) if (G.labels[G.el[e]] === n) r.push(e); return r; };
const one = n => { const r = byName(n); if (r.length !== 1) throw new Error(n + ' : ' + r.length + ' tronçons'); return r[0]; };
const at = (e, t) => { const q = []; C.slicePiece(G, e, t, t, q); return { e, t, x: q[0], y: q[1] }; };
let fails = 0;
const check = (ok, label) => { console.log((ok ? 'OK    ' : 'ÉCHEC ') + label); if (!ok) fails++; };
const trip = (eA, eB, tA = 0.5, tB = 0.5) => C.route(G, at(eA, tA), at(eB, tB), 'time', 'astar');
const direct = (eA, eB, tA = 0.5, tB = 0.5) => (1 - tA) * G.etime[eA] + tB * G.etime[eB];   // sens u→v puis u→v
const near = (a, b) => Math.abs(a - b) < 1e-6;
const names = r => r.pieces.map(p => G.labels[G.el[p[0]]]).join(' → ');
const D = (eA, eB, r, base) => `${names(r)} : ${r.cost.toFixed(1)} s (direct ${base.toFixed(1)} s)`;

// chaque rue va de J(x,y) vers J(x+1,y) ou J(x,y+1) : sens u→v = vers l'est ou vers le nord
const H01 = one('H01'), V11 = one('V11'), V10 = one('V10'), H11 = one('H11'), H00 = one('H00'), H10 = one('H10'), V20 = one('V20');
let r = trip(H01, V11), d = direct(H01, V11);
check(r.found && r.cost > d + 1e-6 && !names(r).startsWith('H01 → V11'), '1. ouest → nord à C interdit (tourne-à-gauche) : ' + D(H01, V11, r, d));
r = C.route(G, at(V11, 0.5), at(H01, 0.5), 'time', 'astar'); d = 0.5 * G.etime[V11] + 0.5 * G.etime[H01];
check(r.found && near(r.cost, d), '1b. nord → ouest à C permis (sens inverse) : ' + D(V11, H01, r, d));
r = trip(V10, H11); d = direct(V10, H11);
check(r.found && r.cost > d + 1e-6, '2. sud → est à C interdit (only_straight_on) : ' + D(V10, H11, r, d));
r = trip(V10, V11); d = direct(V10, V11);
check(r.found && near(r.cost, d), '2b. sud → nord à C permis (tout droit) : ' + D(V10, V11, r, d));
r = trip(H00, V20); d = 0.5 * G.etime[H00] + G.etime[H10] + 0.5 * G.etime[V20];
check(r.found && r.cost > d + 1e-6, '3. H00 → H10 → V20 interdit (via chemin) : ' + D(H00, V20, r, d));
r = trip(H10, V20); d = direct(H10, V20);
check(r.found && near(r.cost, d), '3b. H10 → V20 seul permis : ' + D(H10, V20, r, d));
const v01 = byName('V21');
check(v01.length === 2 && new Set([G.eu[v01[0]], G.ev[v01[0]], G.eu[v01[1]], G.ev[v01[1]]]).size === 4, '4. potelet : V21 coupée en 2 tronçons sans sommet commun');
const [lo, hi] = G.ny[G.eu[v01[0]]] < G.ny[G.eu[v01[1]]] ? v01 : [v01[1], v01[0]];
r = trip(lo, hi, 0.2, 0.8); d = 0.8 * G.etime[lo] + 0.8 * G.etime[hi];
check(r.found && r.cost > d + 1e-6 && !r.pieces.slice(1, -1).some(p => p[0] === lo || p[0] === hi), '4b. potelet : contournement obligatoire : ' + D(lo, hi, r, d));
r = C.route(G, at(H11, 0.5), at(V10, 0.5), 'time', 'astar'); d = 0.5 * G.etime[H11] + 0.5 * G.etime[V10];
check(r.found && near(r.cost, d), '5. leurre poids lourds sans effet pour une voiture : ' + D(H11, V10, r, d));
check(byName('H02').length === 2 && byName('H12').length === 1, '6. barrière privée coupe H02, barrière ouverte laisse H12 entière');
check(G.patterns.length === 1 + 3 + 1, '7. motifs : 1 (no_left_turn) + 3 (only_straight_on : ouest, est, demi-tour) + 1 (via chemin) = ' + G.patterns.length);
process.exit(fails ? 1 : 0);
"""
res = subprocess.run(['node', '-', here, out], input=JS, capture_output=True, text=True)
print(res.stdout + res.stderr)
print('test des interdits :', 'tout est bon' if res.returncode == 0 else 'ÉCHEC')
sys.exit(res.returncode)
