"""Lit build.log, test_core.log, check_ref.log et graph.json, écrit RAPPORT.md,
et sort avec le code 1 si un critère d'acceptation n'est pas rempli.
Usage : python3 verifier.py --simplify M --max OCTETS [--source FICHIER]
Variable CONTROLE_SURFACES=0 : ne pas exiger les surfaces réelles (uniquement pour le fichier synthétique)."""
import os, re, sys, time

def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default

simplify = arg('--simplify', '?')
max_bytes = int(arg('--max', 20971520))
source = arg('--source', '?')
check_surf = os.environ.get('CONTROLE_SURFACES', '1') != '0'

def read(p):
    try:
        return open(p, encoding='utf-8').read()
    except FileNotFoundError:
        return ''

build, core, ref = read('build.log'), read('test_core.log'), read('check_ref.log')
size = os.path.getsize('graph.json') if os.path.exists('graph.json') else -1
fails, lines = [], []

def check(ok, label, detail):
    lines.append(f"| {'OK' if ok else '**ÉCHEC**'} | {label} | {detail} |")
    if not ok:
        fails.append(label)

# 1. limites administratives
m = re.search(r"régions trouvées : \[(.*?)\]", build)
found = sorted(re.findall(r"'(\w+)'", m.group(1))) if m else []
check(found == ['bru', 'vbr', 'wbr'], '3 limites trouvées (BE-BRU, BE-VBR, BE-WBR)', ', '.join(found) or 'aucune')
for code in ('bru', 'vbr', 'wbr'):
    rel = re.search(rf"  {code} : (.*)", build)
    surf = re.search(rf"surface {code} : ([\d,\.]+) km² \(attendu ≈ (\d+) km²\)(.*)", build)
    if surf:
        bad = 'ATTENTION' in surf.group(3)
        det = f"{surf.group(1)} km² (attendu ≈ {surf.group(2)}) — {rel.group(1) if rel else '?'}"
        check(not bad or not check_surf, f'surface {code} à ±5 %', det + (' — contrôle désactivé' if bad and not check_surf else ''))
    else:
        check(False, f'surface {code} à ±5 %', 'absente du journal')
ignored = re.findall(r"(ignoré pour .*|candidat écarté pour .*)", build)

# 2. graphe écrit
g = re.search(r"écrit graph\.json : (\d+) sommets, (\d+) arêtes, (\d+) points de tracé, vmax ([\d\.]+) km/h", build)
check(bool(g), 'graph.json construit', f"{g.group(1)} sommets, {g.group(2)} arêtes, {g.group(3)} points, vmax {g.group(4)} km/h" if g else 'ligne finale absente')
check(0 < size <= max_bytes, f'taille ≤ {max_bytes / 1048576:.1f} Mio', f'{size / 1048576:.1f} Mio (simplify {simplify} m)')

# 3. tests
c = re.search(r"(\d+) paires × 2 critères : écarts A\*/Dijkstra = (\d+), sans trajet = (\d+), erreurs de reconstitution = (\d+), ruptures de tracé = (\d+)", core)
if c:
    n, mism, nf, piece, cont = map(int, c.groups())
    check(n >= 300, 'au moins 300 trajets', str(n))
    check(mism == 0, 'écarts A* / Dijkstra = 0', str(mism))
    check(nf == 0, 'aucun trajet introuvable (graphe fortement connexe)', str(nf))
    check(piece == 0, 'coût reconstitué = coût trouvé', str(piece))
    check(cont == 0, 'tracé continu', str(cont))
else:
    check(False, 'test_core.js', 'résultat absent du journal')
r = re.search(r"(\d+) trajets vérifiés contre scipy : (\d+) écarts", ref)
check(bool(r) and int(r.group(2)) == 0, 'écarts contre scipy = 0', f"{r.group(2)} sur {r.group(1)}" if r else 'résultat absent du journal')
perf = re.search(r"moyenne \(temps\) : (.*)", core)

out = [f"# Rapport de construction — {time.strftime('%Y-%m-%d %H:%M')}", '',
       f"Source : `{source}`", '',
       f"**Résultat : {'tout est bon' if not fails else 'ÉCHEC — ' + ', '.join(fails)}**", '',
       '| État | Critère | Détail |', '| :- | :- | :- |', *lines, '']
if ignored:
    out += ['Objets écartés lors de la détection des limites :', '', *[f'- {x}' for x in ignored], '']
if perf:
    out += [f'Performance moyenne : {perf.group(1)}', '']
open('RAPPORT.md', 'w', encoding='utf-8').write('\n'.join(out))
print('\n'.join(out))
sys.exit(1 if fails else 0)
