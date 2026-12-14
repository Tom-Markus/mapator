# Rapport de construction — 2026-12-14 16:00

Source : `belgium.osm.pbf`

**Résultat : tout est bon**

| État | Critère | Détail |
| :- | :- | :- |
| OK | 3 limites trouvées (BE-BRU, BE-VBR, BE-WBR) | bru, vbr, wbr |
| OK | surface bru à ±5 % | 162.0 km² (attendu ≈ 162) — relation 54094 « Région de Bruxelles-Capitale - Brussels Hoofdstedelijk Gewest », admin_level=4 |
| OK | surface vbr à ±5 % | 2,114.8 km² (attendu ≈ 2118) — relation 58004 « Vlaams-Brabant », admin_level=6 |
| OK | surface wbr à ±5 % | 1,090.5 km² (attendu ≈ 1097) — relation 78748 « Brabant wallon », admin_level=6 |
| OK | graph.json construit | 120717 sommets, 148732 arêtes, 854413 points, vmax 110.4 km/h |
| OK | taille ≤ 20.0 Mio | 12.4 Mio (simplify 0 m : tracé exact) |
| OK | interdictions de tourner prises en compte | 1338 motifs interdits dont 32 sur plusieurs tronçons ; 1252 relations retenues sur 7730 |
| info | barrières infranchissables (potelets, barrières fermées…) | 1571 sur les routes gardées |
| OK | au moins 300 trajets | 300 |
| OK | écarts A* / Dijkstra = 0 | 0 |
| OK | aucun trajet introuvable (graphe fortement connexe) | 0 |
| OK | coût reconstitué = coût trouvé | 0 |
| OK | tracé continu | 0 |
| OK | trajets ciblés sur des interdits : 0 écart, 0 introuvable, 0 erreur | 200 paires : écarts 0, sans trajet 0, reconstitution 0, ruptures 0 |
| OK | aucun trajet ne passe par un interdit | violations 0, enchaînements invalides 0 |
| OK | motifs interdits cohérents (contrôle scipy) | 0 |
| OK | test du quartier fait main (sens des interdits, barrières) | tout est bon |
| OK | écarts contre scipy = 0 | 0 sur 1000 |
| OK | carte des temps = temps des trajets calculés | 662 points : écarts 0 ; 138 points au-delà de 30 min : erreurs 0 |
| OK | itinéraire alternatif : aucun interdit, jamais meilleur que le meilleur | 188 proposés sur 200 trajets ; violations 0, enchaînements 0, plus rapides 0, reconstitution 0, ruptures 0 |
| OK | sans autoroute : exact, aucune autoroute, aucun interdit | 300 trajets (0 sans trajet possible) : écarts 0, autoroute 0, meilleurs 0, reconstitution 0, enchaînements 0, violations 0, alternatifs 0 ; carte des temps 293 points, écarts 0 |

Performance moyenne : A* 73144 tronçons, 17.4 ms | Dijkstra 141210 tronçons, 31.5 ms | accrochage 0.02 ms
