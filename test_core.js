// Teste le cœur (accrochage + A*) extrait de index.html.
// Usage : node test_core.js graph.json pairs_out.json [nb_paires]
// - nb_paires trajets au hasard, plus jusqu'à 200 trajets « ciblés » qui partent du premier tronçon d'une interdiction
//   de tourner et arrivent sur son dernier tronçon (le chemin le plus direct est justement interdit) ;
// - pour chaque trajet et chaque critère : A* = Dijkstra, coût reconstitué = coût trouvé, tracé continu,
//   arcs bien enchaînés et aucun motif interdit dans la suite des arcs parcourus.
const fs = require('fs');
const { performance } = require('perf_hooks');
const html = fs.readFileSync(__dirname + '/index.html', 'utf8');
const core = html.split('/*CORE-START*/')[1].split('/*CORE-END*/')[0];
const C = new Function('performance', core + '; return { parseGraph, buildSnapGrid, snap, route, slicePiece };')(performance);
const [, , graphPath, outPath, nPairsArg] = process.argv;
const t0 = performance.now();
const G = C.parseGraph(JSON.parse(fs.readFileSync(graphPath, 'utf8')));
C.buildSnapGrid(G);
console.log(`graphe : ${G.N} sommets, ${G.E} arêtes, ${G.gx.length} points, vmax ${(G.vmax * 3.6).toFixed(1)} km/h, ${G.patterns.length} motifs interdits, ${G.S - 2 * G.E} états intermédiaires, chargé en ${(performance.now() - t0).toFixed(0)} ms`);
let seed = 42;
const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
for (let n = 0; n < G.N; n++) { x0 = Math.min(x0, G.nx[n]); x1 = Math.max(x1, G.nx[n]); y0 = Math.min(y0, G.ny[n]); y1 = Math.max(y1, G.ny[n]); }

const forbidden = new Set(G.patterns.map(p => p.join(',')));
const maxLen = G.patterns.reduce((m, p) => Math.max(m, p.length), 0);
const head = a => (a & 1) ? G.eu[a >> 1] : G.ev[a >> 1], tail = a => (a & 1) ? G.ev[a >> 1] : G.eu[a >> 1];
const at = (e, t) => { const q = []; C.slicePiece(G, e, t, t, q); return { e, t, x: q[0], y: q[1] }; };

const out = [];
function run(pairs) {
  const s = { n: pairs.length, mism: 0, notFound: 0, pieceErr: 0, contErr: 0, viol: 0, chainErr: 0, settledA: 0, settledD: 0, msA: 0, msD: 0 };
  for (const [A, B] of pairs) {
    const rec = { A: [A.e, A.t, A.x, A.y], B: [B.e, B.t, B.x, B.y] };
    for (const crit of ['time', 'dist']) {
      const ra = C.route(G, A, B, crit, 'astar');
      const rd = C.route(G, A, B, crit, 'dijkstra');
      rec[crit] = ra.found ? ra.cost : null;
      if (ra.found !== rd.found) s.mism++;
      if (!ra.found) { s.notFound++; continue; }
      if (Math.abs(ra.cost - rd.cost) > 1e-7 * Math.max(1, ra.cost)) s.mism++;
      // le coût des morceaux reconstitués doit égaler le coût trouvé
      const sum = ra.pieces.reduce((t, [e, a, b]) => t + Math.abs(b - a) * (crit === 'time' ? G.etime[e] : G.elen[e]), 0);
      if (Math.abs(sum - ra.cost) > 1e-6 * Math.max(1, ra.cost)) s.pieceErr++;
      // arcs : un par morceau, bien enchaînés, et aucun motif interdit dans la suite
      const arcs = ra.arcs;
      if (arcs.length !== ra.pieces.length || arcs[0] >> 1 !== A.e || arcs[arcs.length - 1] >> 1 !== B.e ||
          ra.pieces.some((p, i) => p[0] !== arcs[i] >> 1) || arcs.some((a, i) => i > 0 && tail(a) !== head(arcs[i - 1]))) s.chainErr++;
      for (let i = 0; i < arcs.length; i++) for (let L = 2; L <= maxLen && i + L <= arcs.length; L++) if (forbidden.has(arcs.slice(i, i + L).join(','))) s.viol++;
      // continuité géométrique du tracé
      const pts = [];
      for (const [e, a, b] of ra.pieces) { const before = pts.length; C.slicePiece(G, e, a, b, pts); if (before > 0 && Math.hypot(pts[before] - pts[before - 2], pts[before + 1] - pts[before - 1]) > 0.5) s.contErr++; }
      if (Math.hypot(pts[0] - A.x, pts[1] - A.y) > 0.5 || Math.hypot(pts[pts.length - 2] - B.x, pts[pts.length - 1] - B.y) > 0.5) s.contErr++;
      if (crit === 'time') { s.settledA += ra.settled; s.settledD += rd.settled; s.msA += ra.ms; s.msD += rd.ms; }
    }
    out.push(rec);
  }
  return s;
}

// 1. trajets au hasard
const nPairs = +nPairsArg || 300;
const random = [];
let snapMs = 0;
for (let i = 0; i < nPairs; i++) {
  let A = null, B = null;
  while (!A) { const t = performance.now(); A = C.snap(G, x0 + rnd() * (x1 - x0), y0 + rnd() * (y1 - y0)); snapMs += performance.now() - t; }
  while (!B) B = C.snap(G, x0 + rnd() * (x1 - x0), y0 + rnd() * (y1 - y0));
  if (i % 37 === 0) B = at(A.e, Math.min(1, A.t + 0.3));   // même tronçon
  random.push([A, B]);
}
const r = run(random);
console.log(`${r.n} paires × 2 critères : écarts A*/Dijkstra = ${r.mism}, sans trajet = ${r.notFound}, erreurs de reconstitution = ${r.pieceErr}, ruptures de tracé = ${r.contErr}`);
console.log(`moyenne (temps) : A* ${Math.round(r.settledA / r.n)} tronçons, ${(r.msA / r.n).toFixed(1)} ms | Dijkstra ${Math.round(r.settledD / r.n)} tronçons, ${(r.msD / r.n).toFixed(1)} ms | accrochage ${(snapMs / r.n).toFixed(2)} ms`);

// 2. trajets ciblés sur des interdictions (répartis sur toute la liste des motifs)
const targeted = [];
const nT = Math.min(200, G.patterns.length);
for (let k = 0; k < nT; k++) {
  const p = G.patterns[Math.floor(k * G.patterns.length / nT)];
  targeted.push([at(p[0] >> 1, 0.5), at(p[p.length - 1] >> 1, 0.5)]);
}
const q = run(targeted);
console.log(`${q.n} paires ciblées sur des interdits × 2 critères : écarts A*/Dijkstra = ${q.mism}, sans trajet = ${q.notFound}, erreurs de reconstitution = ${q.pieceErr}, ruptures de tracé = ${q.contErr}`);
console.log(`interdits : ${G.patterns.length} motifs, violations = ${r.viol + q.viol}, enchaînements invalides = ${r.chainErr + q.chainErr}`);
fs.writeFileSync(outPath, JSON.stringify(out));
