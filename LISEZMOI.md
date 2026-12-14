# Carte itinéraire Bruxelles + Brabant wallon + Vlaams-Brabant

Contenu :
- `index.html` : la page (carte en canvas, A* exact, Dijkstra pour comparer, feuille de route). Elle charge `graph.json` posé à côté d'elle.
- `build_graph.py` : transforme l'extrait OpenStreetMap de la Belgique en `graph.json` (routes carrossables, sens uniques, vitesses, découpe aux 3 entités + 3 km de marge).
- `test_core.js` et `check_ref.py` : vérifient qu'A* donne exactement le même coût que Dijkstra et qu'un Dijkstra indépendant (scipy), sur des centaines de trajets au hasard et sur des trajets ciblés sur des interdictions de tourner.
- `test_interdits.py` : petit quartier fait main dont on connaît la réponse (interdictions de tourner dans le bon sens, potelets).

Le réseau respecte les sens uniques, les interdictions de tourner d'OpenStreetMap (y compris sur plusieurs tronçons) et les potelets ou barrières fermées. Le tracé est exact (pas de simplification tant que le fichier reste sous 20 Mio). La page peut animer la recherche : on voit les tronçons examinés par A* (ou Dijkstra) dans l'ordre, puis le chemin retenu.

Fonctions de la page :
- **Itinéraire** : le plus rapide ou le plus court, avec A* ou Dijkstra (même résultat, A* examine moins de tronçons). L'animation montre la recherche en « comète » (front lumineux, traîne, zone déjà vue en retrait), puis le chemin se dessine derrière un point lumineux.
- **Course A* contre Dijkstra** (case à cocher, facultative) : les deux recherches s'animent en même temps, au même rythme (autant de tronçons par seconde) ; un encadré compte les tronçons de chacun et donne le rapport à la fin.
- **Feuille de route** : consignes de navigation (tourne à gauche, prends légèrement à droite, au rond-point prends la 2e sortie, prends la bretelle, rejoins l'autoroute, prends la sortie, fais demi-tour), calculées sur l'angle réel entre les tronçons. Un clic sur une consigne centre la carte sur la manœuvre.
- **Autre itinéraire** : on rallonge les tronçons du meilleur trajet (×1,4, puis ×2, puis ×4) et on relance A* ; proposé seulement s'il partage au plus 70 % de sa longueur avec le meilleur et coûte au plus 35 % de plus. Bouton « Prendre celui-ci » pour l'afficher en principal.
- **Ma position** : le bouton viseur sur la carte prend la position du téléphone (GPS) comme départ et l'affiche en point bleu. Il faut que la page soit en https (c'est le cas sur GitHub Pages) et accepter la demande du navigateur.
- **Sans autoroute** : case à cocher ; les autoroutes et leurs bretelles sont exclues (itinéraire, autre itinéraire et carte des temps). Les voies rapides (N4, R0 hors autoroute…) restent permises.
- **Sur téléphone** : la carte prend tout l'écran ; le panneau devient un tiroir qui, replié, ne montre que l'essentiel (temps, distance, autre itinéraire). On le tire vers le haut pour la feuille de route et les réglages.
- **Carte des temps** : depuis A, chaque bout de route est coloré selon le temps pour l'atteindre (12 min, 30 min ou 1 h, en 6 bandes), avec la longueur de route par bande ; au survol de la souris, le temps exact. Même calcul que l'itinéraire (Dijkstra sans arrivée, mêmes interdits) : `test_core.js` vérifie que le temps lu sur la carte = le temps du trajet calculé.

## Mettre la page en ligne avec GitHub Pages

Les deux fichiers `index.html` et `graph.json` sont à la racine de la branche `main` (le fichier `.nojekyll` évite un traitement inutile par Jekyll). Dans le repo sur GitHub : Settings → Pages → Build and deployment → Source : « Deploy from a branch » → Branch : `main`, dossier `/ (root)` → Save. Après une à deux minutes, la page est à l'adresse `https://<compte>.github.io/<repo>/`.
- `make_synth.py` et `check_page.py` : test hors ligne (fichier OSM synthétique avec les 3 limites, puis rendu de la page dans Chromium sans interface).

Le plus simple : `bash pipeline.sh` fait tout (téléchargement, construction, allègement si > 20 Mio, tests sur 300 trajets) et écrit `RAPPORT.md` ; code de sortie 0 = tout est bon, 1 = un critère échoue, 2 = Geofabrik injoignable. Pour une session Claude Code, tout est décrit dans `CLAUDE.md` ; `ci/build-graph.yml` est le plan B GitHub Actions.

Étapes détaillées (il faut que download.geofabrik.de soit joignable depuis l'environnement d'exécution) :

```
pip install --break-system-packages osmium shapely numpy scipy
curl -L -o belgium.osm.pbf https://download.geofabrik.de/europe/belgium-latest.osm.pbf
python3 build_graph.py belgium.osm.pbf graph.json
node test_core.js graph.json pairs.json 300
python3 check_ref.py graph.json pairs.json
```

Si `graph.json` dépasse environ 20 Mo : relancer `build_graph.py` avec `--simplify 5` (ou plus). Seul le tracé dessiné est simplifié ; les temps, longueurs, sens et noms des tronçons sont calculés sur le tracé d'origine et ne changent pas (vérifié : records identiques entre `--simplify 2` et `--simplify 8`).

Puis publier `index.html` + `graph.json` ensemble comme artefact (même dossier).

## Limites administratives (v2)

Au premier lancement, le journal affiche pour chaque code la relation retenue (id OSM, nom, admin_level) et sa surface, comparée à la surface attendue (≈ 162 km² pour BE-BRU, 2 118 pour BE-VBR, 1 097 pour BE-WBR ; alerte si l'écart dépasse 5 %).

Corrections par rapport à la v1 :
- seuls les objets `boundary=administrative` sont pris ; s'il y en a plusieurs pour un même code, le plus grand est gardé et les autres sont listés. En v1, le dernier objet portant le code ISO gagnait : un objet parasite pouvait remplacer la vraie limite (reproduit sur le fichier synthétique : Bruxelles devenait un carré de 1,6 km², et ses rues auraient reçu les vitesses par défaut flamandes) ;
- la page remplit les régions avec la règle `evenodd`, pour que le trou de Bruxelles dans le Vlaams-Brabant reste visible quel que soit le sens des anneaux.

## Déjà testé

- Monaco (v1, avec `--bbox`) : 0 écart sur 400 trajets.
- Fichier synthétique (v2, sans `--bbox`, donc avec détection des 3 limites, enclave de Bruxelles et objet parasite) : 0 écart A*/Dijkstra et 0 écart contre scipy sur 400 trajets × 2 critères, tracé continu ; page affichée et trajet calculé dans Chromium, en clair et en sombre, sur ordinateur et sur téléphone.
- Vraie Belgique (14 décembre 2026, construit par GitHub Actions) : 3 limites correctes (surfaces à moins de 0,7 % de l'attendu), 119 791 sommets, 148 479 arêtes, `graph.json` de 9,4 Mio avec `--simplify 2` ; 0 écart A*/Dijkstra sur 300 trajets × 2 critères, 0 écart contre scipy sur 600. Détails dans `RAPPORT.md` et `journaux/`.

```
python3 make_synth.py synth.osm.pbf
python3 build_graph.py synth.osm.pbf graph.json
node test_core.js graph.json pairs.json 400
python3 check_ref.py graph.json pairs.json
```
