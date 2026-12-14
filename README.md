# Itinéraire le plus rapide — Bruxelles, Brabant wallon, Vlaams-Brabant

Une carte routière interactive qui calcule, directement dans le navigateur, l'itinéraire le plus rapide (ou le plus court) entre deux points n'importe où dans la Région de Bruxelles-Capitale, le Brabant wallon et le Vlaams-Brabant. Le calcul est **exact** : A* trouve toujours le même coût que Dijkstra et qu'un Dijkstra indépendant (scipy), ce qui est vérifié à chaque construction.

**Page en ligne :** https://tom-markus.github.io/mapator/ (une fois GitHub Pages activé, voir plus bas)

| Course A* contre Dijkstra | Carte des temps | Téléphone |
| :-: | :-: | :-: |
| ![Course A* contre Dijkstra](docs/ordinateur-course.jpg) | ![Carte des temps depuis un point](docs/ordinateur-carte-des-temps.jpg) | ![Version téléphone](docs/telephone.jpg) |

## Ce que fait la page

- **Itinéraire** : touche la carte (ou tape une commune) pour placer le départ A et l'arrivée B. Critère « le plus rapide » ou « le plus court », algorithme A* ou Dijkstra (même résultat, A* examine beaucoup moins de tronçons).
- **Animation de la recherche** : les tronçons examinés apparaissent dans l'ordre où l'algorithme les traite, en « comète » (front lumineux, traîne, zone déjà vue en retrait), puis le chemin se dessine derrière un point lumineux.
- **Course A* contre Dijkstra** (facultative) : les deux recherches s'animent en même temps, au même rythme ; un encadré compte les tronçons de chacun et donne le rapport à la fin.
- **Feuille de route** : consignes de navigation (« Tourne à gauche sur… », « Au rond-point, prends la 2e sortie », « Prends la bretelle vers E411 », « Fais demi-tour »…). Un clic sur une consigne centre la carte sur la manœuvre.
- **Autre itinéraire** : un deuxième trajet vraiment différent (au plus 70 % de route en commun, au plus 35 % plus long), affiché en retrait avec l'écart (« +3 min ») ; un bouton permet de le prendre.
- **Sans autoroute** : case à cocher qui exclut les autoroutes et leurs bretelles.
- **Ma position** : le bouton viseur prend la position GPS du téléphone comme départ (page en https obligatoire, ce qui est le cas sur GitHub Pages).
- **Carte des temps** : depuis A, chaque bout de route est coloré selon le temps pour l'atteindre (12 min, 30 min ou 1 h, en 6 bandes), avec les kilomètres de route par bande ; au survol de la souris, le temps exact.
- **Téléphone** : carte plein écran et panneau en tiroir qui, replié, ne montre que l'essentiel (temps, distance, autre itinéraire). Thèmes clair et sombre.

## Comment ça marche

1. **Le graphe.** `build_graph.py` lit l'extrait OpenStreetMap de la Belgique (Geofabrik), garde les routes carrossables des trois entités (+ 3 km de marge) et écrit `graph.json` : environ 120 700 carrefours et 148 700 tronçons, au tracé exact.
2. **Le temps d'un tronçon** = longueur (calculée sur le tracé d'origine) ÷ vitesse estimée. Vitesse estimée = limitation OpenStreetMap, sinon la limite par défaut de la région (Bruxelles, Flandre, Wallonie), × un coefficient selon le type de route (0,92 sur autoroute, 0,8 sur route principale, 0,7 en rue résidentielle) pour tenir compte des carrefours.
3. **Les interdits.** Sens uniques, interdictions de tourner d'OpenStreetMap (y compris celles qui portent sur plusieurs tronçons, reconnues par un automate d'Aho-Corasick) et potelets ou barrières fermées. Pour les respecter, la recherche avance de tronçon orienté en tronçon orienté, pas de carrefour en carrefour.
4. **A\*** examine toujours en premier l'état au plus petit `f = g + h`, où `g` est le temps déjà roulé et `h = 0,99 × (distance à vol d'oiseau − 0,1 m) ÷ vitesse maximale du réseau`. Comme `h` ne surestime jamais le temps restant, le premier chemin complet trouvé est le plus rapide. Dijkstra, c'est la même chose avec `h = 0`.
5. **Tout tourne dans le navigateur** : la page charge `graph.json` (≈ 12 Mo, compressé pendant le transfert) puis calcule chaque trajet en quelques dizaines de millisecondes.

## Ce qui est vérifié à chaque construction

`pipeline.sh` construit le graphe puis lance les tests ; `verifier.py` écrit [`RAPPORT.md`](RAPPORT.md) et échoue si un seul critère manque :

- les 3 limites administratives trouvées, surfaces à ±5 % de l'attendu (162 / 2 118 / 1 097 km²) ;
- 300 trajets au hasard × 2 critères + 200 trajets ciblés sur des interdictions : 0 écart A*/Dijkstra, 0 trajet introuvable, coût reconstitué = coût trouvé, tracé continu, aucun interdit traversé ;
- 0 écart contre un Dijkstra indépendant écrit avec scipy (1 000 trajets) ;
- un quartier fait main dont on connaît les réponses (sens des interdictions, potelets, interdiction réservée aux poids lourds ignorée) ;
- carte des temps : le temps lu sur la carte = le temps du trajet calculé vers le même point ;
- autre itinéraire et « sans autoroute » : aucun interdit, aucune autoroute quand on les évite, jamais meilleur que le vrai meilleur trajet ;
- `graph.json` ≤ 20 Mio.

## Mettre la page en ligne (GitHub Pages)

`index.html`, `graph.json` et `.nojekyll` sont à la racine de `main`. Sur GitHub : **Settings → Pages → Build and deployment → Source : « Deploy from a branch » → Branch : `main`, dossier `/ (root)` → Save**. Une à deux minutes plus tard, la page est à `https://tom-markus.github.io/mapator/`.

Pour l'essayer sur ton ordinateur : `python3 -m http.server` dans le dossier, puis ouvrir http://localhost:8000 (ouvrir `index.html` en double-cliquant ne marche pas : le navigateur refuse de charger `graph.json` depuis le disque).

## Reconstruire le graphe

- **Automatiquement** : le workflow GitHub Actions « Construire graph.json » se lance à chaque push de `build_graph.py`, `pipeline.sh`, `verifier.py`, `test_core.js`, `check_ref.py`, `test_interdits.py`, `index.html` ou du workflow (ou à la main depuis l'onglet Actions). Il télécharge l'extrait Geofabrik, lance `pipeline.sh` et repousse `graph.json`, `RAPPORT.md` et `journaux/`.
- **À la main** (Python 3 + Node.js, et accès à download.geofabrik.de) :

```bash
bash pipeline.sh
```

Code de sortie : 0 = tout est bon, 1 = un critère échoue (voir `RAPPORT.md`), 2 = Geofabrik injoignable. Le fichier `.osm.pbf` (≈ 670 Mo) n'est jamais commité.

## Fichiers

| Fichier | Rôle |
| :- | :- |
| `index.html` | la page : carte en canvas, cœur du calcul entre `/*CORE-START*/` et `/*CORE-END*/` (graphe, interdits, A*, carte des temps, autre itinéraire), interface |
| `graph.json` | le réseau routier (sommets, tronçons, interdits, rond-points, limites, communes) |
| `build_graph.py` | OpenStreetMap → `graph.json` |
| `pipeline.sh`, `verifier.py` | chaîne complète et rapport `RAPPORT.md` |
| `test_core.js` | A* contre Dijkstra, interdits, carte des temps, autre itinéraire, sans autoroute (cœur extrait de `index.html`) |
| `check_ref.py` | Dijkstra indépendant avec scipy |
| `test_interdits.py` | quartier fait main aux réponses connues |
| `make_synth.py`, `check_page.py` | fichier OSM synthétique pour tester hors ligne ; rendu de la page dans Chromium (Playwright) avec captures |
| `.github/workflows/build-graph.yml` | construction et tests sur GitHub Actions |
| `LISEZMOI.md`, `CLAUDE.md` | notes détaillées (historique, choix techniques, règles à respecter) |

## Limites

Pas de trafic en temps réel, pas de temps perdu aux feux ni dans les virages, demi-tour possible à tout carrefour sans surcoût. Le point touché est accroché à la route la plus proche, hors autoroute. Les consignes de navigation dépendent des noms et des tracés d'OpenStreetMap et peuvent être un peu bavardes par endroits.

## Données

Réseau routier © [contributeurs OpenStreetMap](https://www.openstreetmap.org/copyright), licence ODbL, extrait de Geofabrik.
