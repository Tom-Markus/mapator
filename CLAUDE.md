# Carte d'itinéraire — Bruxelles, Brabant wallon, Vlaams-Brabant

Réponds à Tom en français, de façon directe. Il est débutant en Python : explique la logique avant la syntaxe quand tu lui montres du code.

## Objectif

Une page (`index.html` + `graph.json` dans le même dossier) où l'on place n'importe quel point A et B dans les trois entités, et où A* trouve toujours le chemin le plus rapide (même coût que Dijkstra et qu'un Dijkstra indépendant de scipy).

**Ta mission dans cette session** : produire le vrai `graph.json` à partir d'OpenStreetMap, prouver qu'il est juste, et le pousser dans le repo. **La publication en artefact se fera ensuite dans la conversation claude.ai de Tom**, pas ici : un artefact Claude Code est une seule page HTML autonome (16 Mio maximum une fois rendue), alors que cette page charge `graph.json` à côté d'elle.

## Fichiers

- `index.html` : carte canvas + cœur (entre `/*CORE-START*/` et `/*CORE-END*/`) : `parseGraph` (dont l'automate des interdictions de tourner), `buildSnapGrid`, `snap`, `route` (A* ou Dijkstra sur les arcs = tronçons orientés), `slicePiece` ; animation de la recherche (`startAnim`, `drawExplored`).
- `build_graph.py` : extrait OSM (.osm.pbf ou .osm) → `graph.json`. Options : `--bbox` (tests seulement), `--simplify M` (0 = tracé exact). Lit aussi les barrières (nœuds `barrier=*`) et les relations `type=restriction`.
- `test_core.js` : A* contre Dijkstra (extrait le cœur de `index.html`) sur des trajets au hasard + des trajets ciblés sur des interdictions ; vérifie qu'aucun trajet ne contient de motif interdit ; écrit `pairs.json`.
- `check_ref.py` : Dijkstra de scipy sur les mêmes paires, avec sa propre gestion des interdits (comparaison des suffixes, sans automate).
- `test_interdits.py` : quartier 3 × 3 fait main, réponses connues d'avance (sens des interdits, via chemin, potelet, leurre poids lourds).
- `pipeline.sh` : tout enchaîne (téléchargement, construction en tracé exact puis allègement automatique 2 → 5 → 10 m si > 20 Mio, tests, `verifier.py`).
- `verifier.py` : écrit `RAPPORT.md` et sort en erreur si un critère manque.
- `make_synth.py`, `check_page.py` : fichier OSM synthétique et rendu de la page dans Chromium sans interface (Playwright).
- `ci/build-graph.yml` : plan B GitHub Actions.

## Déjà fait (session claude.ai du 14 décembre 2026)

- v2 de `build_graph.py` : limites prises seulement si `boundary=administrative` ; plus grande surface si plusieurs candidats ; journal avec relation retenue et surface comparée à l'attendu (≈ 162 / 2 118 / 1 097 km², alerte au-delà de ±5 %). En v1 le dernier objet portant le code ISO gagnait (bug reproduit sur données synthétiques).
- `index.html` : régions remplies en `evenodd`.
- Tests sur fichier synthétique (3 limites, Bruxelles en enclave, objet parasite) : 0 écart sur 400 trajets × 2 critères, 0 écart contre scipy, page OK en clair et en sombre, ordinateur et mobile.
- Jamais testé sur la vraie Belgique : le réseau de la session claude.ai bloquait Geofabrik.

## Fait (session Claude Code du 14 décembre 2026)

- Geofabrik restait bloqué par le proxy de la session (même après ajout du domaine) : `graph.json` a été construit par le plan B. Le workflow est actif dans `.github/workflows/build-graph.yml` (copie dans `ci/`) : il se lance au push de `build_graph.py`, `pipeline.sh`, `verifier.py`, `test_core.js`, `check_ref.py`, `index.html` ou du workflow, et repousse `graph.json`, `RAPPORT.md` et `journaux/` même en cas d'échec (le proxy de la session ne laisse lire ni les journaux ni l'API Actions ; l'état se lit avec `gh api repos/Tom-Markus/mapator/commits/<sha>/check-runs`).
- Résultat réel : tous les critères OK dès `--simplify 2` (9,4 Mio, 119 791 sommets, 148 479 arêtes). Relations retenues : 54094 Région de Bruxelles-Capitale (162,0 km²), 58004 Vlaams-Brabant (2 114,8 km²), 78748 Brabant wallon (1 090,5 km²). Aucun changement de code ni d'encodage n'a été nécessaire.
- Revérifié dans la session : `test_core.js` (300 paires × 2 critères, 0 écart) et `check_ref.py` (0 écart sur 600) ; page rendue dans Chromium (trajet par défaut Bruxelles → Louvain-la-Neuve : 32 min, 32 km).

## Étapes

1. Crée `.gitignore` : `*.osm.pbf`, `*.osm`, `*.part`, `pairs*.json`, `*.log`, `__pycache__/`. Le .pbf (≈ 670 Mo) ne doit jamais être commité (GitHub refuse au-delà de 100 Mo).
2. Vérifie l'accès : `curl -sSI https://download.geofabrik.de/europe/belgium-latest.osm.pbf`. Si c'est refusé, arrête-toi et va à « Si Geofabrik est bloqué ».
3. Lance la chaîne **en arrière-plan** (téléchargement + 3 lectures complètes du fichier : plus long que la limite d'une commande) :
   `nohup bash pipeline.sh > pipeline.log 2>&1 &` puis surveille avec `tail -n 20 pipeline.log` jusqu'à la fin. La VM (4 vCPU, 16 Go) suffit.
4. Lis `RAPPORT.md`. Critères (tous obligatoires) :
   - 3 limites trouvées, surfaces à ±5 % de l'attendu, et relations retenues plausibles (Région de Bruxelles-Capitale, provinces du Brabant wallon et du Vlaams-Brabant) ;
   - ≥ 300 trajets, 0 écart A*/Dijkstra, 0 trajet introuvable, coût reconstitué = coût trouvé, tracé continu ;
   - 0 écart contre scipy ;
   - `graph.json` ≤ 20 Mio.
5. Si un critère échoue : trouve la cause, corrige, relance. N'assouplis jamais un contrôle pour le faire passer. Si les limites sont mal détectées, regarde ce que contient réellement le fichier (par exemple avec pyosmium : objets portant `ISO3166-2` = BE-BRU/BE-WBR/BE-VBR, leurs tags `boundary`, `admin_level`, `type`) et corrige `build_graph.py`.
6. Si `graph.json` dépasse encore 20 Mio avec `--simplify 10` : passe à un encodage plus compact, en respectant les règles ci-dessous, en adaptant `parseGraph` (index.html), `check_ref.py` et au besoin `test_core.js`, puis relance tous les tests. Montre à Tom l'avant/après en Mo.
7. Si possible, rends la page avec le vrai graphe : `pip install playwright && python3 -m playwright install chromium`, puis `python3 check_page.py <dossier avec index.html et graph.json> captures`. Si Chromium ne s'installe pas (réseau), dis-le simplement.
8. Commit et push : `graph.json`, `RAPPORT.md`, `.gitignore` et tes changements de code. Message final à Tom : résumé de `RAPPORT.md`, taille de `graph.json`, hash du commit, et ce qu'il doit dire dans la conversation claude.ai pour la publication.

## Interdictions de tourner et barrières (14 décembre 2026, après la première construction)

- `graph.json` contient des enregistrements `["r", a0, a1, …]` : suite d'arcs interdite (n° d'arête = sens u→v, `~n°` = sens v→u). Un `only_` y est déjà converti en un motif par sortie non autorisée. Relations écartées : exception pour les voitures, conditionnelles (horaires), autres véhicules, via pas au bout du chemin, hors zone ; le détail est dans le journal.
- Barrière infranchissable (potelet, bloc, chaîne… ou barrière avec `access=no/private`) : la route est coupée à ce nœud (un sommet distinct par tronçon). `gate`, `lift_gate`, `kerb`, péage… restent franchissables sauf tag d'accès contraire.
- La composante gardée est la plus grande composante fortement connexe du graphe des états (arcs + états intermédiaires des interdits sur plusieurs tronçons), recalculée jusqu'à stabilité.
- Demi-tour permis à tout carrefour sans surcoût (aucune pénalité de temps ajoutée : règle ci-dessous).
- Résultat réel (construit par GitHub Actions, 14 décembre 2026) : tous les critères OK, tracé exact (`--simplify 0`), `graph.json` de 12,3 Mio, 120 717 sommets, 148 732 arêtes, 854 413 points ; 1 338 motifs interdits (dont 32 sur plusieurs tronçons) issus de 1 252 relations ; 1 571 barrières infranchissables (aucune sur autoroute, voie express, route principale ou secondaire). Revérifié dans la session : 0 écart sur 300 + 200 trajets ciblés, 0 écart contre scipy sur 1 000, 0 violation ; sur les 1 338 trajets « juste avant / juste après » un interdit, 1 148 sont rallongés et aucun n'est raccourci.
- Preuve que le calcul des temps n'a pas bougé : sur le fichier synthétique, ancien et nouveau `build_graph.py` donnent classe, temps et longueur identiques pour les 13 549 tronçons communs ; seuls diffèrent les tronçons coupés par une barrière.

## Fonctions ajoutées (14 décembre 2026, suite)

- `graph.json` contient en plus un enregistrement `["o", n°…]` : les tronçons de rond-point (`junction=roundabout/circular`), pour les consignes « prends la 2e sortie ». Aucun champ des tronçons ne change. Sans cet enregistrement (ancien fichier), la page prend les tronçons nommés « rond-point ».
- Cœur (`index.html`) : `route(G, A, B, crit, algo, costOver)` accepte des coûts remplacés (tous ≥ aux vrais, donc h reste admissible) ; `isochrone(G, A, limit)` (Dijkstra sans arrivée, mêmes interdits, entrée la plus tôt sur chaque tronçon dans chaque sens) et `isoAt(G, I, e, x)` ; `alternative(G, A, B, crit, best)` (pénalités ×1,4 / ×2 / ×4 sur le meilleur trajet, gardé si ≤ 70 % partagé et ≤ +35 %).
- Interface : mode « Carte des temps » (12 / 30 / 60 min, 6 bandes d'une seule teinte, clair et sombre validés au contraste), course A* contre Dijkstra (case facultative), animation « comète » + point lumineux sur le trajet, consignes de navigation (`buildSteps` : angle sur ~20 m de part et d'autre du carrefour, sorties de rond-point comptées sur les carrefours de l'anneau d'où part une route), itinéraire alternatif affiché en retrait.
- Résultat réel (GitHub Actions, commit `d2eda4f`) : tous les critères OK, `graph.json` 12,4 Mio, 5 852 tronçons de rond-point ; tronçons, sommets et interdits identiques à la construction précédente (seules la ligne meta et la liste `o` diffèrent) ; 662 points de carte des temps = route(), 188 alternatifs sur 200 sans interdit. Le téléchargement réessaie maintenant aussi quand Geofabrik refuse la connexion (`--retry-all-errors`), ce qui a fait échouer un premier essai.
- `test_core.js` vérifie en plus : temps de la carte des temps = coût de `route()` vers le même point (800 points), et itinéraire alternatif sans interdit, bien enchaîné, jamais meilleur que le meilleur. `verifier.py` en fait deux critères obligatoires.

## Position, sans autoroute, téléphone (14 décembre 2026, suite)

- « Sans autoroute » : `costs(G, crit, true)` met un coût infini aux classes 0 (autoroute) et 8 (bretelle d'autoroute) ; les autres coûts sont les vrais, donc h reste admissible et le résultat exact. Utilisé par `route`, `alternative` et `isochrone` (qui ne note aucune entrée sur un tronçon de coût infini). `test_core.js` vérifie : A* = Dijkstra, aucun tronçon 0/8, jamais meilleur qu'avec autoroutes, aucun interdit, alternatif correct, carte des temps = route() ; critère obligatoire dans `verifier.py`. Sur le vrai graphe : 300 trajets, 0 sans trajet, 0 erreur.
- « Ma position » (bouton viseur sur la carte) : `navigator.geolocation` (https obligatoire : GitHub Pages l'est), conversion lon/lat → mètres avec `lon0, lat0, kx, ky` de la ligne meta, A accroché à la route la plus proche, point bleu + cercle de précision suivis avec `watchPosition`.
- Téléphone (≤ 860 px) : carte plein écran, choix Itinéraire / Carte des temps flottant en haut, panneau en tiroir (poignée : toucher ou glisser) ; replié, il ne montre que les éléments `.pk` (temps, distance, consigne de touche, légende compacte de la carte des temps, autre itinéraire) et sa hauteur `--peek` est mesurée ; `fit` et `centerOn` centrent dans la partie visible de la carte. Toucher la carte quand le tiroir est ouvert le replie. `check_page.py` ouvre/replie le tiroir et simule une position GPS à Wavre.

## Règles

- **Ne touche pas au calcul des temps** : vitesses par défaut (`DEFAULT`), coefficients (`FACTOR`), `ZONE_SPEED`, `parse_speed`, longueur haversine sur le tracé d'origine, arrondis `ceil` en décisecondes et décimètres. La simplification et tout changement de format ne doivent modifier aucun champ `u, v, flags, classe, temps_ds, longueur_dm, nom` d'un tronçon (vérifie-le en comparant deux sorties).
- **Heuristique d'A*** : `h = 0,99 × (distance − 0,1 m) / vmax`. Elle reste admissible parce que la projection locale déforme de moins de 1 % sur la zone et que les coordonnées sont au décimètre. Si tu changes la précision des coordonnées, adapte la marge de 0,1 m en conséquence.
- Pas de `--bbox` pour le vrai graphe : la zone doit venir des 3 limites + 3 km de marge.
- Licence : données © contributeurs OpenStreetMap, ODbL (déjà cité dans la page).

## Si Geofabrik est bloqué

1. **Réglage de l'environnement** (à faire par Tom) : sur claude.ai/code, ouvrir l'environnement (sélecteur sous la zone de message, ou menu ⋯ de la session → Edit environment) → Network access : **Limited**, garder **Allow package managers** coché, et dans **Allowed domains** : `download.geofabrik.de` et `overpass-api.de`, un par ligne. Une session en cours suit le nouveau réglage en une minute environ ; sinon, nouvelle session.
2. **Plan B, GitHub Actions** : copie `ci/build-graph.yml` dans `.github/workflows/build-graph.yml`, pousse, et demande à Tom de lancer « Construire graph.json » depuis l'onglet Actions du repo. Le workflow lance `pipeline.sh` et pousse `graph.json` + `RAPPORT.md`. Ensuite, `git pull` et relance `test_core.js` + `check_ref.py` ici pour confirmer.
3. **Plan C, Overpass** (si overpass-api.de passe mais pas Geofabrik) : enregistre le résultat avec l'extension `.osm` (pyosmium lit le XML OSM, `build_graph.py` n'a pas besoin d'être modifié), puis `bash pipeline.sh zone.osm`. Requête (POST sur `https://overpass-api.de/api/interpreter`, champ `data`) :

```
[out:xml][timeout:1800][maxsize:2000000000];
(
  way["highway"~"^(motorway|trunk|primary|secondary|tertiary)(_link)?$|^(unclassified|residential|living_street)$"](50.45,3.80,51.12,5.35);
  node["place"~"^(city|town|village|suburb)$"](50.45,3.80,51.12,5.35);
  rel["boundary"="administrative"]["ISO3166-2"~"^BE-(BRU|WBR|VBR)$"];
);
(._;>;);
out body;
```
