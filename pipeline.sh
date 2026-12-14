#!/usr/bin/env bash
# Chaîne complète : téléchargement -> graph.json (allégé si besoin) -> tests -> RAPPORT.md
# Usage : bash pipeline.sh [fichier .osm.pbf ou .osm]   (défaut : belgium.osm.pbf, téléchargé s'il manque)
# Variables facultatives : TAILLE_MAX_OCTETS (défaut 20 Mio), PAIRES (défaut 300)
# Code de sortie : 0 = tout est bon ; 1 = un contrôle a échoué (voir RAPPORT.md) ; 2 = téléchargement impossible
set -euo pipefail
cd "$(dirname "$0")"
SRC="${1:-belgium.osm.pbf}"
MAX="${TAILLE_MAX_OCTETS:-20971520}"
PAIRES="${PAIRES:-300}"

python3 -c "import osmium, shapely, numpy, scipy" 2>/dev/null || \
  pip install --break-system-packages osmium shapely numpy scipy || pip install osmium shapely numpy scipy

if [ ! -s "$SRC" ]; then
  echo "Téléchargement de $SRC depuis Geofabrik (environ 670 Mo)…"
  if ! curl -fL --retry 6 --retry-delay 30 --retry-all-errors -o "$SRC.part" https://download.geofabrik.de/europe/belgium-latest.osm.pbf; then
    rm -f "$SRC.part"
    echo "ÉCHEC : Geofabrik injoignable. Voir CLAUDE.md, section « Si Geofabrik est bloqué »." >&2
    exit 2
  fi
  mv "$SRC.part" "$SRC"
fi

# Tracé exact (0) d'abord ; on n'allège que si nécessaire : seul le tracé dessiné change, jamais les temps (voir CLAUDE.md)
for S in 0 2 5 10; do
  python3 build_graph.py "$SRC" graph.json --simplify "$S" 2>&1 | tee build.log
  T=$(stat -c %s graph.json)
  echo "simplify=$S m -> $T octets"
  if [ "$T" -le "$MAX" ]; then break; fi
done

# les tests ne coupent pas la chaîne : verifier.py lit leurs journaux et décide
node test_core.js graph.json pairs.json "$PAIRES" 2>&1 | tee test_core.log || true
python3 check_ref.py graph.json pairs.json 2>&1 | tee check_ref.log || true
python3 test_interdits.py 2>&1 | tee test_interdits.log || true
python3 verifier.py --simplify "$S" --max "$MAX" --source "$SRC"
