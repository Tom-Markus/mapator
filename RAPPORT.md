# Rapport de construction — 2026-12-14 11:22

Source : `belgium.osm.pbf`

**Résultat : tout est bon**

| État | Critère | Détail |
| :- | :- | :- |
| OK | 3 limites trouvées (BE-BRU, BE-VBR, BE-WBR) | bru, vbr, wbr |
| OK | surface bru à ±5 % | 162.0 km² (attendu ≈ 162) — relation 54094 « Région de Bruxelles-Capitale - Brussels Hoofdstedelijk Gewest », admin_level=4 |
| OK | surface vbr à ±5 % | 2,114.8 km² (attendu ≈ 2118) — relation 58004 « Vlaams-Brabant », admin_level=6 |
| OK | surface wbr à ±5 % | 1,090.5 km² (attendu ≈ 1097) — relation 78748 « Brabant wallon », admin_level=6 |
| OK | graph.json construit | 119791 sommets, 148479 arêtes, 449296 points, vmax 110.4 km/h |
| OK | taille ≤ 20.0 Mio | 9.4 Mio (simplify 2 m) |
| OK | au moins 300 trajets | 300 |
| OK | écarts A* / Dijkstra = 0 | 0 |
| OK | aucun trajet introuvable (graphe fortement connexe) | 0 |
| OK | coût reconstitué = coût trouvé | 0 |
| OK | tracé continu | 0 |
| OK | écarts contre scipy = 0 | 0 sur 600 |

Performance moyenne : A* 35350 carrefours, 9.4 ms | Dijkstra 67136 carrefours, 17.1 ms | accrochage 0.01 ms
