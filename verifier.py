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

build, core, ref, inter = read('build.log'), read('test_core.log'), read('check_ref.log'), read('test_interdits.log')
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
check(0 < size <= max_bytes, f'taille ≤ {max_bytes / 1048576:.1f} Mio', f'{size / 1048576:.1f} Mio (simplify {simplify} m' + (' : tracé exact)' if simplify == '0' else ')'))
ri = re.search(r"interdictions de tourner : (\d+) retenues sur (\d+) ; écartées : (\{.*?\})", build)
rw = re.search(r"interdits écrits : (\d+) motifs \((\d+) sur plusieurs tronçons\), (\d+) barrières infranchissables", build)
check(bool(rw) and int(rw.group(1)) > 0, 'interdictions de tourner prises en compte',
      (f"{rw.group(1)} motifs interdits dont {rw.group(2)} sur plusieurs tronçons ; {ri.group(1)} relations retenues sur {ri.group(2)}" if rw and ri else 'absent du journal'))
if rw:
    lines.append(f"| info | barrières infranchissables (potelets, barrières fermées…) | {rw.group(3)} sur les routes gardées |")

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
t = re.search(r"(\d+) paires ciblées sur des interdits × 2 critères : écarts A\*/Dijkstra = (\d+), sans trajet = (\d+), erreurs de reconstitution = (\d+), ruptures de tracé = (\d+)", core)
check(bool(t) and int(t.group(1)) > 0 and all(int(x) == 0 for x in t.groups()[1:]), 'trajets ciblés sur des interdits : 0 écart, 0 introuvable, 0 erreur',
      (f"{t.group(1)} paires : écarts {t.group(2)}, sans trajet {t.group(3)}, reconstitution {t.group(4)}, ruptures {t.group(5)}" if t else 'résultat absent du journal'))
v = re.search(r"interdits : (\d+) motifs, violations = (\d+), enchaînements invalides = (\d+)", core)
check(bool(v) and v.group(2) == '0' and v.group(3) == '0', 'aucun trajet ne passe par un interdit',
      (f"violations {v.group(2)}, enchaînements invalides {v.group(3)}" if v else 'résultat absent du journal'))
mi = re.search(r"motifs interdits invalides : (\d+)", ref)
check(bool(mi) and mi.group(1) == '0', 'motifs interdits cohérents (contrôle scipy)', mi.group(1) if mi else 'résultat absent du journal')
check('test des interdits : tout est bon' in inter, 'test du quartier fait main (sens des interdits, barrières)',
      'tout est bon' if 'test des interdits : tout est bon' in inter else (inter.strip().splitlines() or ['journal absent'])[-1])
r = re.search(r"(\d+) trajets vérifiés contre scipy : (\d+) écarts", ref)
check(bool(r) and int(r.group(2)) == 0, 'écarts contre scipy = 0', f"{r.group(2)} sur {r.group(1)}" if r else 'résultat absent du journal')
iso = re.search(r"carte des temps : (\d+) points à moins de 30 min, écarts avec route\(\) = (\d+) ; (\d+) points au-delà, erreurs = (\d+)", core)
check(bool(iso) and int(iso.group(1)) > 0 and iso.group(2) == '0' and iso.group(4) == '0', 'carte des temps = temps des trajets calculés',
      (f"{iso.group(1)} points : écarts {iso.group(2)} ; {iso.group(3)} points au-delà de 30 min : erreurs {iso.group(4)}" if iso else 'résultat absent du journal'))
alt = re.search(r"itinéraire alternatif : (\d+) trouvés sur (\d+), violations = (\d+), enchaînements invalides = (\d+), plus rapides que le meilleur = (\d+), erreurs de reconstitution = (\d+), ruptures de tracé = (\d+)", core)
check(bool(alt) and all(x == '0' for x in alt.groups()[2:]), 'itinéraire alternatif : aucun interdit, jamais meilleur que le meilleur',
      (f"{alt.group(1)} proposés sur {alt.group(2)} trajets ; violations {alt.group(3)}, enchaînements {alt.group(4)}, plus rapides {alt.group(5)}, reconstitution {alt.group(6)}, ruptures {alt.group(7)}" if alt else 'résultat absent du journal'))
nm = re.search(r"sans autoroute : (\d+) trajets, sans trajet = (\d+), écarts A\*/Dijkstra = (\d+), tronçons d'autoroute = (\d+), meilleurs qu'avec autoroutes = (\d+), erreurs de reconstitution = (\d+), enchaînements invalides = (\d+), violations = (\d+), alternatifs incorrects = (\d+), carte des temps : (\d+) points, écarts = (\d+)", core)
check(bool(nm) and all(nm.group(i) == '0' for i in (3, 4, 5, 6, 7, 8, 9, 11)) and int(nm.group(10)) > 0, 'sans autoroute : exact, aucune autoroute, aucun interdit',
      (f"{nm.group(1)} trajets ({nm.group(2)} sans trajet possible) : écarts {nm.group(3)}, autoroute {nm.group(4)}, meilleurs {nm.group(5)}, reconstitution {nm.group(6)}, enchaînements {nm.group(7)}, violations {nm.group(8)}, alternatifs {nm.group(9)} ; carte des temps {nm.group(10)} points, écarts {nm.group(11)}" if nm else 'résultat absent du journal'))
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
